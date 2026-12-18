"""Calendar rules and occurrence transitions shared by local repositories."""
from calendar import monthrange
from dataclasses import replace
from datetime import date, timedelta
from uuid import uuid4

from gtasks.i18n import _

RULES = ("", "daily", "weekly", "monthly", "yearly")


def labels():
    return (_("Does not repeat"), _("Daily"), _("Weekly"), _("Monthly"), _("Yearly"))


def edit_recurrence(task, due, recurrence):
    rule = task.recurrence if recurrence is None else recurrence
    if task.completed and recurrence is None:
        return (task.recurrence, task.recurrence_day) if due == task.due else ("", None)
    if rule not in RULES:
        raise ValueError(_("Choose a valid repeat frequency."))
    if rule and not due:
        raise ValueError(_("Set a date before repeating a task."))
    if rule and (task.parent or task.completed):
        if rule == task.recurrence and due == task.due:
            return task.recurrence, task.recurrence_day
        raise ValueError(_("Only pending tasks without a parent can repeat."))
    anchor = task.recurrence_day if rule == task.recurrence and due == task.due else None
    return rule, (anchor or date.fromisoformat(due).day) if rule else None


def complete_occurrence(task, completed):
    if task.completed == completed:
        return task, None
    if not completed:
        return replace(task, completed=False, recurrence="", recurrence_day=None), None
    finished = replace(task, completed=True)
    if not task.recurrence:
        return finished, None
    return finished, replace(task, id=str(uuid4()), due=next_occurrence_due(task))


def next_occurrence_due(task):
    current = date.fromisoformat(task.due)
    try:
        if task.recurrence in ("daily", "weekly"):
            following = current + timedelta(days=1 if task.recurrence == "daily" else 7)
        else:
            months = 1 if task.recurrence == "monthly" else 12
            year, month = divmod(current.year * 12 + current.month - 1 + months, 12)
            month += 1
            day = min(task.recurrence_day or current.day, monthrange(year, month)[1])
            following = date(year, month, day)
    except (ValueError, OverflowError):
        raise ValueError(_("The next occurrence is outside the supported date range.")) from None
    return following.isoformat()
