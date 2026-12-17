from gtasks.models.task import Task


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
