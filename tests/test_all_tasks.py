import unittest
from datetime import date

from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.presentation import sections_by_date, sections_by_list

HOME = TaskList("home", "Home")
WORK = TaskList("work", "Work", "google:1")
ORIGINS = {"local": "On This Device", "google:1": "alex@example.org"}
TODAY = date(2026, 12, 28)


def shape(sections):
    return [(section.title, [(row.task.id, row.depth) for row in section.rows])
            for section in sections]


class AllTasksTest(unittest.TestCase):
    def test_by_list_shows_only_pending_tasks_and_keeps_order(self):
        sections = sections_by_list([
            (HOME, [Task("a", "home", "A"), Task("a1", "home", "A1", parent="a"),
                    Task("b", "home", "B", completed=True)]),
            (TaskList("empty", "Empty"), []),
            (WORK, [Task("c", "work", "C")]),
        ], ORIGINS)
        self.assertEqual(shape(sections), [("Home", [("a", 0), ("a1", 1)]), ("Work", [("c", 0)])])
        self.assertEqual([section.subtitle for section in sections],
                         ["On This Device", "alex@example.org"])
        self.assertEqual(sections[1].rows[0].task_list, WORK)

    def test_pending_subtask_of_a_completed_parent_names_its_parent(self):
        [section] = sections_by_list([(HOME, [
            Task("a", "home", "Trip", completed=True), Task("a1", "home", "Pack", parent="a"),
        ])], ORIGINS)
        self.assertEqual(shape([section]), [("Home", [("a1", 0)])])
        self.assertIn("Trip", section.rows[0].subtitle)

    def test_by_date_groups_and_sorts_across_lists(self):
        sections = sections_by_date([
            (HOME, [Task("none", "home", "N"), Task("later", "home", "L", due="2027-01-05"),
                    Task("old", "home", "O", due="2026-12-27")]),
            (WORK, [Task("older", "work", "O", due="2026-12-01"),
                    Task("today", "work", "T", due="2026-12-28"),
                    Task("tomorrow", "work", "T", due="2026-12-29"),
                    Task("soon", "work", "S", due="2026-12-30"),
                    Task("done", "work", "D", due="2026-12-28", completed=True)]),
        ], ORIGINS, TODAY)
        self.assertEqual(shape(sections), [
            ("Overdue", [("older", 0), ("old", 0)]), ("Today", [("today", 0)]),
            ("Tomorrow", [("tomorrow", 0)]), ("Upcoming", [("soon", 0), ("later", 0)]),
            ("No Date", [("none", 0)]),
        ])
        self.assertTrue(sections[0].rows[0].subtitle.startswith("Work"))

    def test_by_date_separates_only_subtasks_with_another_date(self):
        sections = sections_by_date([(HOME, [
            Task("a", "home", "A", due="2027-01-05"),
            Task("undated", "home", "U", parent="a"),
            Task("same", "home", "S", parent="a", due="2027-01-05"),
            Task("sooner", "home", "R", parent="a", due="2026-12-28"),
        ])], ORIGINS, TODAY)
        self.assertEqual(shape(sections), [
            ("Today", [("sooner", 0)]), ("Upcoming", [("a", 0), ("undated", 1), ("same", 1)]),
        ])
        self.assertEqual(sections[0].rows[0].task.parent, "a")

    def test_by_date_tells_lists_with_the_same_name_apart(self):
        [section] = sections_by_date([
            (HOME, [Task("a", "home", "A")]),
            (TaskList("other", "Home", "google:1"), [Task("b", "other", "B")]),
        ], ORIGINS, TODAY)
        self.assertEqual([row.subtitle for row in section.rows],
                         ["Home (On This Device)", "Home (alex@example.org)"])


if __name__ == "__main__":
    unittest.main()
