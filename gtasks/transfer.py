"""File format used to back up and restore the lists saved on this device."""
import json
from collections import defaultdict
from dataclasses import replace
from datetime import date

from gtasks.i18n import _
from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.recurrence import RULES

FORMAT = "gtasks-lists"
VERSION = 1


def encode_lists(lists: list[tuple[TaskList, list[Task]]]) -> bytes:
    content = {"format": FORMAT, "version": VERSION, "lists": [
        {"id": item.id, "name": item.name, "tasks": _encode_tasks(tasks)}
        for item, tasks in lists
    ]}
    return (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode()


def _encode_tasks(tasks: list[Task]) -> list[dict]:
    ids = {task.id for task in tasks}
    return [
        {"id": task.id, "parent": task.parent if task.parent in ids else None,
         "title": task.title, "completed": task.completed, "notes": task.notes,
         "due": task.due, "recurrence": task.recurrence,
         "recurrence_day": task.recurrence_day}
        for task in tasks
    ]


def decode_lists(content: bytes) -> list[tuple[TaskList, list[Task]]]:
    """Check the whole file before anything is stored."""
    newer = False
    try:
        data = json.loads(content.decode("utf-8-sig"))
        if data["format"] != FORMAT or type(data["version"]) is not int:
            raise ValueError
        newer = data["version"] > VERSION
        if newer or data["version"] < 1 or not data["lists"]:
            raise ValueError
        lists = [_decode_list(item) for item in data["lists"]]
        list_ids = [item.id for item, _tasks in lists]
        task_ids = [task.id for _item, tasks in lists for task in tasks]
        if len(set(list_ids)) != len(list_ids) or len(set(task_ids)) != len(task_ids):
            raise ValueError
        return lists
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # Parser messages are technical and not translated.
        raise ValueError(
            _("This file was created by a newer version of GTasks.") if newer
            else _("This file does not contain valid GTasks lists.")
        ) from None


def _decode_list(item: dict) -> tuple[TaskList, list[Task]]:
    list_id = _text(item["id"], required=True)
    return (TaskList(list_id, _text(item["name"], required=True)),
            _decode_tasks(item["tasks"], list_id))


def _decode_tasks(items: list[dict], list_id: str) -> list[Task]:
    tasks = [_decode_task(item, list_id) for item in items]
    parents = {task.id: task.parent for task in tasks}
    checked = {None}
    for task_id in parents:
        path = set()
        while task_id not in checked:
            if task_id in path:
                raise ValueError
            path.add(task_id)
            task_id = parents[task_id]
        checked |= path
    return tasks


def _decode_task(item: dict, list_id: str) -> Task:
    parent, due = item.get("parent"), item.get("due")
    completed = item.get("completed", False)
    rule, day = item.get("recurrence", ""), item.get("recurrence_day")
    if type(completed) is not bool or rule not in RULES:
        raise ValueError
    if rule and (due is None or parent is not None):
        raise ValueError
    if day is not None and (type(day) is not int or not 1 <= day <= 31):
        raise ValueError
    return Task(
        id=_text(item["id"], required=True), list_id=list_id, title=_text(item["title"], required=True),
        completed=completed, notes=_text(item.get("notes", "")),
        due=None if due is None else date.fromisoformat(due).isoformat(),
        parent=parent,
        recurrence=rule, recurrence_day=day if rule else None,
    )


def _text(value, required: bool = False) -> str:
    value.encode()  # Rejects lone surrogates, which SQLite cannot store.
    if "\0" in value or (required and not value.strip()):
        raise ValueError
    return value


def missing_items(
    existing: list[tuple[TaskList, list[Task]]], imported: list[tuple[TaskList, list[Task]]]
) -> tuple[list[TaskList], list[Task]]:
    """Return the imported lists and tasks that this device does not have yet.

    Items are recognized by id, then lists by name and tasks by content, so a file
    can be imported again. What is already stored always wins and is never changed.
    """
    new_lists: list[TaskList] = []
    new_tasks: list[Task] = []
    stored = {task.id: task for _item, tasks in existing for task in tasks}
    file_ids = {task.id for _item, tasks in imported for task in tasks}
    similar = defaultdict(list)
    for task in stored.values():
        if task.id not in file_ids:
            parent = task.parent if task.parent in stored else None
            similar[task.list_id, parent, _content(task)].append(task)

    targets = _matching_lists([item for item, _tasks in existing],
                              [item for item, _tasks in imported])
    for item, tasks in imported:
        if item.id not in targets:
            new_lists.append(item)
        target = targets.get(item.id, item.id)
        children = defaultdict(list)
        for task in tasks:
            children[task.parent].append(task)
        placed: dict[str, Task] = {}
        pending = children[None][::-1]
        while pending:  # Parents come first: their match decides where subtasks go.
            task = pending.pop()
            pending.extend(reversed(children[task.id]))
            parent = placed.get(task.parent)
            # The parent may have been moved to another list since the export.
            list_id = parent.list_id if parent else target
            parent_id = parent.id if parent else None
            matches = similar[list_id, parent_id, _content(task)]
            if task.id in stored:
                placed[task.id] = stored[task.id]
            elif matches:
                placed[task.id] = matches.pop(0)
            else:
                placed[task.id] = replace(task, list_id=list_id, parent=parent_id)
        new_tasks.extend(placed[task.id] for task in tasks if placed[task.id].id not in stored)
    return new_lists, new_tasks


def _content(task: Task) -> tuple:
    # Completion is left out: finishing a task must not bring it back on import.
    return task.title, task.notes, task.due, task.recurrence


def _matching_lists(existing: list[TaskList], imported: list[TaskList]) -> dict[str, str]:
    """Map imported list ids to stored ones. Each stored list is used only once."""
    available = {item.id: item.name for item in existing}
    targets = {item.id: item.id for item in imported if available.pop(item.id, None) is not None}
    for item in imported:
        if item.id not in targets:
            match = next((key for key, name in available.items() if name == item.name), None)
            if match is not None:
                targets[item.id] = match
                del available[match]
    return targets
