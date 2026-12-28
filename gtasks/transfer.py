"""File format used to back up and restore the lists saved on this device."""
import json
from datetime import date
from uuid import uuid4

from gtasks.i18n import _
from gtasks.models.task import Task
from gtasks.recurrence import RULES

FORMAT = "gtasks-lists"
VERSION = 1


def encode_lists(lists: list[tuple[str, list[Task]]]) -> bytes:
    content = {"format": FORMAT, "version": VERSION, "lists": [
        {"name": name, "tasks": _encode_tasks(tasks)} for name, tasks in lists
    ]}
    return (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode()


def _encode_tasks(tasks: list[Task]) -> list[dict]:
    # Database ids mean nothing outside this device; positions keep the hierarchy.
    positions = {task.id: position for position, task in enumerate(tasks, 1)}
    return [
        {"id": positions[task.id], "parent": positions.get(task.parent),
         "title": task.title, "completed": task.completed, "notes": task.notes,
         "due": task.due, "recurrence": task.recurrence,
         "recurrence_day": task.recurrence_day}
        for task in tasks
    ]


def decode_lists(content: bytes) -> list[tuple[str, list[Task]]]:
    """Check the whole file before anything is stored, giving every task a new id."""
    newer = False
    try:
        data = json.loads(content.decode("utf-8-sig"))
        if data["format"] != FORMAT or type(data["version"]) is not int:
            raise ValueError
        newer = data["version"] > VERSION
        if newer or data["version"] < 1 or not data["lists"]:
            raise ValueError
        return [(_text(item["name"], required=True), _decode_tasks(item["tasks"]))
                for item in data["lists"]]
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        # Parser messages are technical and not translated.
        raise ValueError(
            _("This file was created by a newer version of GTasks.") if newer
            else _("This file does not contain valid GTasks lists.")
        ) from None


def _decode_tasks(items: list[dict]) -> list[Task]:
    ids = {item["id"]: str(uuid4()) for item in items}
    if len(ids) != len(items):
        raise ValueError
    tasks = [_decode_task(item, ids) for item in items]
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


def _decode_task(item: dict, ids: dict) -> Task:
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
        id=ids[item["id"]], list_id="", title=_text(item["title"], required=True),
        completed=completed, notes=_text(item.get("notes", "")),
        due=None if due is None else date.fromisoformat(due).isoformat(),
        parent=None if parent is None else ids[parent],
        recurrence=rule, recurrence_day=day if rule else None,
    )


def _text(value, required: bool = False) -> str:
    value.encode()  # Rejects lone surrogates, which SQLite cannot store.
    if "\0" in value or (required and not value.strip()):
        raise ValueError
    return value
