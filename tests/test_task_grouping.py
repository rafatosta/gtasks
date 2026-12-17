import unittest

from gtasks.models.task import Task
from gtasks.views.task_grouping import partition_tasks


def _task(
    task_id: str,
    title: str | None = None,
    *,
    completed: bool = False,
    parent: str | None = None,
) -> Task:
    return Task(
        id=task_id,
        list_id="list-1",
        title=title or task_id,
        completed=completed,
        parent=parent,
    )


class TaskGroupingTest(unittest.TestCase):
    def test_empty_list(self):
        self.assertEqual(partition_tasks([]), ([], []))

    def test_splits_top_level_active_and_completed_preserving_order(self):
        tasks = [
            _task("a1"),
            _task("c1", completed=True),
            _task("a2"),
            _task("c2", completed=True),
        ]
        active, completed = partition_tasks(tasks)
        self.assertEqual([(t.id, d) for t, d in active], [("a1", 0), ("a2", 0)])
        self.assertEqual([(t.id, d) for t, d in completed], [("c1", 0), ("c2", 0)])

    def test_completed_subtask_stays_under_active_parent(self):
        tasks = [
            _task("parent"),
            _task("child-done", completed=True, parent="parent"),
            _task("child-todo", parent="parent"),
            _task("done-top", completed=True),
        ]
        active, completed = partition_tasks(tasks)
        self.assertEqual(
            [(t.id, d) for t, d in active],
            [("parent", 0), ("child-done", 1), ("child-todo", 1)],
        )
        self.assertEqual([(t.id, d) for t, d in completed], [("done-top", 0)])

    def test_completed_parent_and_completed_subtasks_move_together(self):
        tasks = [
            _task("todo"),
            _task("parent-done", completed=True),
            _task("sub-done-1", completed=True, parent="parent-done"),
            _task("sub-done-2", completed=True, parent="parent-done"),
        ]
        active, completed = partition_tasks(tasks)
        self.assertEqual([(t.id, d) for t, d in active], [("todo", 0)])
        self.assertEqual(
            [(t.id, d) for t, d in completed],
            [("parent-done", 0), ("sub-done-1", 1), ("sub-done-2", 1)],
        )

    def test_incomplete_subtask_of_completed_parent_stays_active(self):
        tasks = [
            _task("parent-done", completed=True),
            _task("sub-todo", parent="parent-done"),
            _task("sub-done", completed=True, parent="parent-done"),
        ]
        active, completed = partition_tasks(tasks)
        self.assertEqual([(t.id, d) for t, d in active], [("sub-todo", 0)])
        self.assertEqual(
            [(t.id, d) for t, d in completed],
            [("parent-done", 0), ("sub-done", 1)],
        )

    def test_orphan_subtasks_group_by_completion_state(self):
        tasks = [
            _task("orphan-todo", parent="missing"),
            _task("orphan-done", completed=True, parent="missing"),
        ]
        active, completed = partition_tasks(tasks)
        self.assertEqual([(t.id, d) for t, d in active], [("orphan-todo", 0)])
        self.assertEqual([(t.id, d) for t, d in completed], [("orphan-done", 0)])

    def test_cycles_do_not_loop_or_drop_tasks(self):
        completed_cycle = [
            _task("x", completed=True, parent="y"),
            _task("y", completed=True, parent="x"),
        ]
        active, completed = partition_tasks(completed_cycle)
        self.assertEqual(active, [])
        self.assertEqual([(t.id, d) for t, d in completed], [("x", 0), ("y", 0)])

        mixed_cycle = [
            _task("a", completed=False, parent="b"),
            _task("b", completed=True, parent="a"),
        ]
        active, completed = partition_tasks(mixed_cycle)
        self.assertEqual([(t.id, d) for t, d in active], [("a", 0), ("b", 0)])
        self.assertEqual(completed, [])


if __name__ == "__main__":
    unittest.main()
