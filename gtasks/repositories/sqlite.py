import sqlite3
from contextlib import closing, contextmanager
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from gtasks.models.task import Task
from gtasks.recurrence import complete_occurrence, edit_recurrence
from gtasks.models.task_list import TaskList
from gtasks.repositories.base import TaskRepository
from gtasks.repositories.task_details import ensure_details_column, encode_details, decode_details
from gtasks.transfer import missing_items


class SQLiteTaskRepository(TaskRepository):
    """Persistent storage for lists and tasks saved on this device."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with self._database() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS task_lists (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    list_id TEXT NOT NULL REFERENCES task_lists(id),
                    title TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0
                );
                """
            )

            ensure_details_column(db, "tasks")

    @contextmanager
    def _database(self):
        # GUI snapshots and local mutations may run on different threads.
        # Each operation owns its connection and transaction.
        with closing(sqlite3.connect(self._path)) as db:
            db.execute("PRAGMA foreign_keys = ON")
            with db:
                yield db

    def list_lists(self) -> list[TaskList]:
        with self._database() as db:
            return self._read_lists(db)

    @staticmethod
    def _read_lists(db) -> list[TaskList]:
        rows = db.execute("SELECT id, name FROM task_lists ORDER BY rowid").fetchall()
        return [TaskList(id=row[0], name=row[1]) for row in rows]

    def create_list(self, name: str) -> TaskList:
        item = TaskList(id=str(uuid4()), name=name)
        with self._database() as db:
            db.execute(
                "INSERT INTO task_lists (id, name) VALUES (?, ?)",
                (item.id, item.name),
            )
        return item

    def rename_list(self, list_id: str, name: str) -> TaskList:
        with self._database() as db:
            cursor = db.execute(
                "UPDATE task_lists SET name = ? WHERE id = ?", (name, list_id)
            )
            if cursor.rowcount == 0:
                raise KeyError(list_id)
        return TaskList(id=list_id, name=name)

    def delete_list(self, list_id: str) -> None:
        with self._database() as db:
            db.execute("DELETE FROM tasks WHERE list_id = ?", (list_id,))
            cursor = db.execute("DELETE FROM task_lists WHERE id = ?", (list_id,))
            if cursor.rowcount == 0:
                raise KeyError(list_id)

    def list_tasks(self, list_id: str) -> list[Task]:
        with self._database() as db:
            return self._read_tasks(db, list_id)

    @staticmethod
    def _read_tasks(db, list_id: str) -> list[Task]:
        rows = db.execute(
            "SELECT id, title, completed, details FROM tasks WHERE list_id = ? ORDER BY rowid",
            (list_id,),
        ).fetchall()
        return [
            Task(id=row[0], list_id=list_id, title=row[1], completed=bool(row[2]),
                 **decode_details(row[3]))
            for row in rows
        ]

    def create_task(self, list_id: str, title: str) -> Task:
        task = Task(id=str(uuid4()), list_id=list_id, title=title)
        with self._database() as db:
            db.execute(
                "INSERT INTO tasks (id, list_id, title) VALUES (?, ?, ?)",
                (task.id, task.list_id, task.title),
            )
        return task

    def set_completed(self, list_id: str, task_id: str, completed: bool) -> Task:
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            task = self._read_task(db, list_id, task_id)
            finished, following = complete_occurrence(task, completed)
            db.execute(
                "UPDATE tasks SET completed = ?, details = ? WHERE id = ? AND list_id = ?",
                (int(finished.completed), encode_details(finished), task_id, list_id),
            )
            if following is not None:
                db.execute(
                    "INSERT INTO tasks (id, list_id, title, details) VALUES (?, ?, ?, ?)",
                    (following.id, list_id, following.title, encode_details(following)),
                )
            return finished

    def import_lists(self, lists: list[tuple[TaskList, list[Task]]]) -> list[TaskList]:
        """Add what is missing in one transaction and return the lists that changed."""
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = [(item, self._read_tasks(db, item.id)) for item in self._read_lists(db)]
            new_lists, new_tasks = missing_items(existing, lists)
            db.executemany("INSERT INTO task_lists (id, name) VALUES (?, ?)",
                           [(item.id, item.name) for item in new_lists])
            # Completed repeats must not create occurrences, so rows are written as they are.
            db.executemany(
                "INSERT INTO tasks (id, list_id, title, completed, details) VALUES (?, ?, ?, ?, ?)",
                [(task.id, task.list_id, task.title, int(task.completed), encode_details(task))
                 for task in new_tasks],
            )
            changed = {item.id for item in new_lists} | {task.list_id for task in new_tasks}
            return [item for item in self._read_lists(db) if item.id in changed]

    def _find_task(self, list_id, task_id) -> Task:
        with self._database() as db:
            return self._read_task(db, list_id, task_id)

    @staticmethod
    def _read_task(db, list_id, task_id) -> Task:
        row = db.execute(
            "SELECT title, completed, details FROM tasks WHERE list_id = ? AND id = ?",
            (list_id, task_id),
        ).fetchone()
        if row is None:
            raise KeyError(task_id)
        return Task(id=task_id, list_id=list_id, title=row[0], completed=bool(row[1]),
                    **decode_details(row[2]))

    def update_task(self, list_id: str, task_id: str, title: str,
                    notes: str | None, due: str | None, *, recurrence: str | None = None) -> Task:
        with self._database() as db:
            db.execute("BEGIN IMMEDIATE")
            original = self._read_task(db, list_id, task_id)
            rule, anchor = edit_recurrence(original, due, recurrence)
            task = replace(original, title=title, notes=original.notes if notes is None else notes,
                           due=due, recurrence=rule, recurrence_day=anchor)
            db.execute(
                "UPDATE tasks SET title = ?, details = ? WHERE list_id = ? AND id = ?",
                (title, encode_details(task), list_id, task_id),
            )
        return task

    def _subtree(self, list_id, task_id) -> list[Task]:
        self._find_task(list_id, task_id)
        tasks = self.list_tasks(list_id)
        ids = {task_id}
        while True:
            expanded = ids | {task.id for task in tasks if task.parent in ids}
            if expanded == ids:
                return [task for task in tasks if task.id in ids]
            ids = expanded

    def delete_task(self, list_id: str, task_id: str) -> None:
        tasks = self._subtree(list_id, task_id)
        with self._database() as db:
            db.executemany(
                "DELETE FROM tasks WHERE list_id = ? AND id = ?",
                [(list_id, task.id) for task in tasks],
            )

    def create_subtask(self, list_id: str, parent: str, title: str) -> Task:
        self._find_task(list_id, parent)
        task = Task(id=str(uuid4()), list_id=list_id, title=title, parent=parent)
        with self._database() as db:
            db.execute(
                "INSERT INTO tasks (id, list_id, title, details) VALUES (?, ?, ?, ?)",
                (task.id, list_id, title, encode_details(task)),
            )
        return task

    def move_task(self, list_id: str, task_id: str, destination: str) -> Task:
        if not any(item.id == destination for item in self.list_lists()):
            raise KeyError(destination)
        moved = [replace(task, list_id=destination,
                         parent=None if task.id == task_id else task.parent)
                 for task in self._subtree(list_id, task_id)]
        with self._database() as db:
            db.executemany(
                "UPDATE tasks SET list_id = ?, details = ? WHERE id = ? AND list_id = ?",
                [(destination, encode_details(task), task.id, list_id) for task in moved],
            )
        return next(task for task in moved if task.id == task_id)
