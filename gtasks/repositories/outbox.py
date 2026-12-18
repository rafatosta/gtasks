"""Durable Google creations. An interrupted POST stays unconfirmed."""
from contextlib import closing
from uuid import uuid4

from gtasks.i18n import _
from gtasks.models.task import Task


class TaskOutbox:
    def __init__(self, connect):
        self.connect = connect
        with closing(connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS google_outbox (
                    source TEXT NOT NULL, list_id TEXT NOT NULL, id TEXT PRIMARY KEY,
                    parent TEXT, title TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '',
                    due TEXT, state TEXT NOT NULL DEFAULT 'queued'
                )
            """)

    def tasks(self, task_list):
        with closing(self.connect()) as db:
            rows = db.execute("""
                SELECT id, parent, title, notes, due, state FROM google_outbox
                WHERE source = ? AND list_id = ? ORDER BY rowid
            """, (task_list.source, task_list.id)).fetchall()
        return [Task(id=id, list_id=task_list.id, parent=parent, title=title,
                     notes=notes, due=due, pending=state)
                for id, parent, title, notes, due, state in rows]

    def enqueue(self, task_list, parent, title):
        id = "offline:" + str(uuid4())
        with closing(self.connect()) as db, db:
            db.execute("""
                INSERT INTO google_outbox (source, list_id, id, parent, title) VALUES (?, ?, ?, ?, ?)
            """, (task_list.source, task_list.id, id, parent, title))
        return Task(id=id, list_id=task_list.id, parent=parent, title=title, pending="queued")

    def edit(self, task_list, id, title, notes, due):
        with closing(self.connect()) as db, db:
            cursor = db.execute("""
                UPDATE google_outbox SET title = ?, notes = COALESCE(?, notes), due = ?, state = 'queued'
                WHERE source = ? AND list_id = ? AND id = ? AND state != 'unconfirmed'
            """, (title, notes, due, task_list.source, task_list.id, id))
            if not cursor.rowcount:
                raise ValueError(_("This draft may already exist in Google Tasks. Check there before making another copy."))
        return next(task for task in self.tasks(task_list) if task.id == id)

    def relocate(self, task_list, id, destination, parent=None):
        with closing(self.connect()) as db, db:
            cursor = db.execute("""
                UPDATE google_outbox SET list_id = ?, parent = ?, state = 'queued'
                WHERE source = ? AND list_id = ? AND id = ? AND state != 'unconfirmed'
            """, (destination.id, parent, task_list.source, task_list.id, id))
            if not cursor.rowcount:
                raise ValueError(_("This draft may already exist in Google Tasks. Check there before making another copy."))
        return next(task for task in self.tasks(destination) if task.id == id)

    def state(self, task_list, id, state):
        with closing(self.connect()) as db, db:
            cursor = db.execute("""
                UPDATE google_outbox SET state = ?
                WHERE source = ? AND list_id = ? AND id = ? AND state != 'unconfirmed'
            """, (state, task_list.source, task_list.id, id))
            return bool(cursor.rowcount)

    def rejected(self, task_list, id, state):
        with closing(self.connect()) as db, db:
            db.execute("""
                UPDATE google_outbox SET state = ? WHERE source = ? AND list_id = ? AND id = ?
            """, (state, task_list.source, task_list.id, id))

    def discard(self, task_list, id):
        with closing(self.connect()) as db, db:
            db.execute("DELETE FROM google_outbox WHERE source = ? AND list_id = ? AND id = ?",
                       (task_list.source, task_list.id, id))
