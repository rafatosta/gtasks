"""Task presentation rules that do not depend on GTK."""
from dataclasses import dataclass, replace
from datetime import date, timedelta

from gtasks.i18n import _
from gtasks.recurrence import RULES, labels
from gtasks.models.task import Task
from gtasks.models.task_list import TaskList


def partition_tasks(
    tasks: list[Task],
) -> tuple[list[tuple[Task, int]], list[tuple[Task, int]]]:
    """Split tasks into depth-first (task, depth) lists for active and completed sections.

    Completed subtasks whose parent (or any ancestor) is still incomplete remain
    nested under that active ancestor until the ancestor itself is completed.
    Incomplete subtasks of a completed parent stay in the active list at depth 0
    so pending work is never hidden inside a collapsed completed group.
    """
    by_id = {task.id: task for task in tasks}

    def has_active_ancestor(task: Task) -> bool:
        seen = {task.id}
        parent_id = task.parent
        while parent_id in by_id and parent_id not in seen:
            seen.add(parent_id)
            parent = by_id[parent_id]
            if not parent.completed:
                return True
            parent_id = parent.parent
        return False

    active_ids = {
        task.id for task in tasks
        if not task.completed or has_active_ancestor(task)
    }
    completed_ids = {task.id for task in tasks if task.id not in active_ids}

    def order_subset(subset_ids: set[str]) -> list[tuple[Task, int]]:
        children: dict[str | None, list[Task]] = {}
        for task in tasks:
            if task.id not in subset_ids:
                continue
            parent_id = task.parent if task.parent in subset_ids else None
            children.setdefault(parent_id, []).append(task)

        pending = [(task, 0) for task in reversed(children.get(None, []))]
        visited: set[str] = set()
        ordered: list[tuple[Task, int]] = []
        while pending:
            task, depth = pending.pop()
            if task.id in visited:
                continue
            visited.add(task.id)
            ordered.append((task, depth))
            pending.extend(
                (child, depth + 1)
                for child in reversed(children.get(task.id, []))
            )
        ordered.extend(
            (task, 0)
            for task in tasks
            if task.id in subset_ids and task.id not in visited
        )
        return ordered

    return order_subset(active_ids), order_subset(completed_ids)


@dataclass(frozen=True, slots=True)
class TaskRow:
    task: Task
    depth: int
    task_list: TaskList
    subtitle: str


@dataclass(frozen=True, slots=True)
class TaskSection:
    title: str
    subtitle: str
    rows: tuple[TaskRow, ...]


def sections_by_list(
    snapshots: list[tuple[TaskList, list[Task]]], origins: dict[str, str],
) -> list[TaskSection]:
    """Pending tasks of every list, one section per list that has any."""
    sections = []
    for task_list, tasks in snapshots:
        by_id = {task.id: task for task in tasks}
        active, _completed = partition_tasks([task for task in tasks if not task.completed])
        if active:
            sections.append(TaskSection(
                task_list.name, origins.get(task_list.source, ""),
                tuple(TaskRow(task, depth, task_list, task_subtitle(task, by_id))
                      for task, depth in active),
            ))
    return sections


def sections_by_date(
    snapshots: list[tuple[TaskList, list[Task]]], origins: dict[str, str], today: date,
) -> list[TaskSection]:
    """Pending tasks of every list, grouped by how soon they are due.

    A subtask stays below its pending parent unless it has a different date of its own.
    """
    names = [task_list.name for task_list, _tasks in snapshots]
    tomorrow = today + timedelta(days=1)
    overdue, due_today, due_tomorrow, upcoming, undated = groups = [[], [], [], [], []]
    for task_list, tasks in snapshots:
        by_id = {task.id: task for task in tasks}
        label = task_list.name
        if names.count(label) > 1 and origins.get(task_list.source):
            label = f"{label} ({origins[task_list.source]})"
        pending = []
        for task in tasks:
            if task.completed:
                continue
            parent = by_id.get(task.parent)
            separate = parent is not None and (
                parent.completed or task.due not in (None, parent.due))
            pending.append(replace(task, parent=None) if separate else task)
        block = None
        for task, depth in partition_tasks(pending)[0]:
            original = by_id[task.id]
            subtitle = " · ".join(filter(None, (label, task_subtitle(original, by_id))))
            row = TaskRow(original, depth, task_list, subtitle)
            if depth and block is not None:
                block.append(row)
                continue
            block = [row]
            due = date.fromisoformat(original.due) if original.due else None
            group = (undated if due is None else overdue if due < today
                     else due_today if due == today
                     else due_tomorrow if due == tomorrow else upcoming)
            group.append((due or today, block))
    titles = (_("Overdue"), _("Today"), _("Tomorrow"), _("Upcoming"), _("No Date"))
    return [
        TaskSection(title, "", tuple(
            row for _due, block in sorted(group, key=lambda item: item[0]) for row in block))
        for title, group in zip(titles, groups) if group
    ]


def task_clipboard_text(title: str, notes: str) -> str:
    """Keep URLs and line breaks intact in the plain-text clipboard."""
    return f"{title}\n\n{notes}" if notes.strip() else title


def task_subtitle(task: Task, by_id: dict[str, Task], show_parent: bool = True) -> str:
    parts = []
    if task.pending:
        parts.append({
            "queued": _("Waiting to sync"),
            "missing-list": _("List unavailable"),
            "missing-parent": _("Parent unavailable"),
            "rejected": _("Google rejected this draft"),
            "unconfirmed": _("Upload unconfirmed — check Google Tasks"),
        }[task.pending])
    if task.parent and show_parent:
        parent = by_id.get(task.parent)
        parts.append(_("Subtask of {title}").format(title=parent.title) if parent else _("Subtask"))
    if task.due:
        parts.append(_("Date: {date}").format(date=date.fromisoformat(task.due).strftime("%x")))
    if task.recurrence:
        parts.append(labels()[RULES.index(task.recurrence)])
    if task.notes:
        parts.append(task.notes.replace("\n", " "))
    return " · ".join(parts)


def move_destinations(lists: list[TaskList], selected: TaskList) -> list[TaskList]:
    return [item for item in lists if item.source == selected.source and item.id != selected.id]


def operation_error(error: Exception) -> str:
    if isinstance(error, KeyError):
        return _("The list or task is no longer available.")
    if isinstance(error, (ValueError, RuntimeError)):
        return str(error)
    return _("The operation could not be completed.")
