import json
import tempfile
import unittest
from pathlib import Path

from gtasks.controllers.task_controller import TaskController
from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.repositories.memory import InMemoryTaskRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.repositories.sqlite import SQLiteTaskRepository
from gtasks.services.task_service import TaskService


def snapshot(tasks):
    positions = {task.id: index for index, task in enumerate(tasks)}
    return [(task.title, task.completed, task.notes, task.due, positions.get(task.parent),
             task.recurrence, task.recurrence_day) for task in tasks]


class ListTransferTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.service = self.create_service("local.db")

    def create_service(self, name):
        repository = SQLiteTaskRepository(self.folder / name)
        return TaskService(RepositoryRegistry({"local": repository}))

    def create_list(self):
        service = self.service
        item = service.create_list("Casa & família")
        rent = service.create_task(item, "Aluguel")
        service.update_task(item, rent.id, "Aluguel", "Linha 1\nação", "2027-01-31",
                            recurrence="monthly")
        service.set_completed(item, rent.id, True)
        parent = service.create_task(item, "Mercado")
        child = service.create_subtask(item, parent.id, "Frutas")
        service.set_completed(item, child.id, True)
        return item

    def content(self, *tasks, **changes):
        return json.dumps({"format": "gtasks-lists", "version": 1,
                           "lists": [{"id": "lista", "name": "Lista", "tasks": list(tasks)}], **changes}).encode()

    def test_round_trip_restores_every_field_on_another_device(self):
        item = self.create_list()
        original = snapshot(self.service.get_tasks(item))
        self.assertEqual(len(original), 4)
        other = self.create_service("other.db")
        restored, = other.import_lists(self.service.export_lists())
        self.assertEqual(restored.name, item.name)
        self.assertEqual(snapshot(other.get_tasks(restored)), original)

    def state(self, service=None):
        service = service or self.service
        return [(item, service.get_tasks(item)) for item in service.get_lists()]

    def test_importing_again_changes_nothing(self):
        self.create_list()
        self.service.create_list("Casa & família")  # Same name, but a different list.
        content, before = self.service.export_lists(), self.state()
        self.assertEqual(self.service.import_lists(content), [])
        self.assertEqual(self.state(), before)
        other = self.create_service("other.db")
        self.assertEqual(len(other.import_lists(content)), 2)
        restored = self.state(other)
        self.assertEqual(other.import_lists(content), [])
        self.assertEqual(self.state(other), restored)

    def test_changes_made_after_the_export_are_kept(self):
        item = self.create_list()
        content = self.service.export_lists()
        parent = next(task for task in self.service.get_tasks(item) if task.title == "Mercado")
        rent = next(task for task in self.service.get_tasks(item)
                    if task.title == "Aluguel" and not task.completed)
        self.service.update_task(item, parent.id, "Feira", "Sábado", None)
        self.service.set_completed(item, rent.id, True)
        target = self.service.create_list("Compras")
        self.service.move_task(item, parent.id, target)
        self.service.rename_list(item, "Lar")
        before = self.state()
        self.assertEqual(self.service.import_lists(content), [])
        self.assertEqual(self.state(), before)

    def test_only_missing_tasks_are_restored(self):
        item = self.create_list()
        content, before = self.service.export_lists(), self.service.get_tasks(item)
        fruit = next(task for task in before if task.title == "Frutas")
        self.service.delete_task(item, fruit.id)
        extra = self.service.create_task(item, "Nova")
        self.assertEqual(self.service.import_lists(content), [item])
        restored = self.service.get_tasks(item)
        self.assertCountEqual(restored, [*before, extra])

    def test_restored_subtask_follows_its_moved_parent(self):
        item = self.create_list()
        content, tasks = self.service.export_lists(), self.service.get_tasks(item)
        parent = next(task for task in tasks if task.title == "Mercado")
        fruit = next(task for task in tasks if task.title == "Frutas")
        self.service.delete_task(item, fruit.id)
        target = self.service.create_list("Compras")
        self.service.move_task(item, parent.id, target)
        self.assertEqual(self.service.import_lists(content), [target])
        self.assertEqual([(task.title, task.parent) for task in self.service.get_tasks(target)],
                         [("Mercado", None), ("Frutas", parent.id)])

    def test_list_with_the_same_name_receives_only_different_tasks(self):
        item = self.service.create_list("Lista")
        kept = self.service.create_task(item, "Pão")
        changed = self.service.import_lists(self.content(
            {"id": "a", "title": "Pão"}, {"id": "b", "title": "Pão", "notes": "Integral"}))
        self.assertEqual(changed, [item])
        self.assertEqual([(task.id, task.notes) for task in self.service.get_tasks(item)],
                         [(kept.id, ""), ("b", "Integral")])

    def test_every_local_list_goes_in_one_file_without_remote_lists(self):
        service = TaskService(RepositoryRegistry({
            "local": InMemoryTaskRepository(), "google:a": InMemoryTaskRepository("google:a")}))
        for name in ("Casa", "Vazia", "Compras"):
            service.create_list(name)
        service.create_task(service.get_lists()[2], "Pão")
        service.create_list("Trabalho", "google:a")
        restored = self.service.import_lists(service.export_lists())
        self.assertEqual([item.name for item in restored], ["Casa", "Vazia", "Compras"])
        self.assertEqual([len(self.service.get_tasks(item)) for item in restored], [0, 0, 1])
        self.assertEqual(self.service.get_lists(), restored)

    def test_invalid_files_are_rejected_without_changes(self):
        task = {"id": "a", "title": "Tarefa"}
        cases = {
            "not json": b"{oops", "not text": b"\xff\xfe\x00", "other json": b"[]",
            "too deep": b"[" * 200000, "other format": self.content(format="other"),
            "no lists": self.content(lists=[]), "newer": self.content(version=2),
            "empty title": self.content({**task, "title": " "}),
            "title type": self.content({**task, "title": 3}),
            "surrogate": self.content({**task, "title": "\ud800"}),
            "null character": self.content({**task, "notes": "a\0b"}),
            "date": self.content({**task, "due": "amanhã"}),
            "rule": self.content({**task, "due": "2027-01-01", "recurrence": "hourly"}),
            "rule without date": self.content({**task, "recurrence": "daily"}),
            "day": self.content({**task, "due": "2027-01-01", "recurrence": "monthly",
                                 "recurrence_day": 40}),
            "missing parent": self.content({**task, "parent": "z"}),
            "repeated id": self.content(task, task),
            "cycle": self.content({**task, "parent": "b"}, {**task, "id": "b", "parent": "a"}),
            "id type": self.content({**task, "id": 1}),
            "missing id": self.content({"title": "Tarefa"}),
            "repeated list": self.content(lists=[{"id": "l", "name": "A", "tasks": []}] * 2),
            "id in two lists": self.content(lists=[
                {"id": "l", "name": "A", "tasks": [task]},
                {"id": "m", "name": "B", "tasks": [task]}]),
            "second list": self.content(lists=[{"id": "l", "name": "A", "tasks": [task]}, {"id": "m", "name": ""}]),
        }
        for name, content in cases.items():
            with self.subTest(name):
                with self.assertRaises(ValueError) as raised:
                    self.service.import_lists(content)
                self.assertIn("GTasks", str(raised.exception))
                self.assertIs(type(raised.exception), ValueError)
        self.assertEqual(self.service.get_lists(), [])

    def test_failed_write_leaves_nothing_behind(self):
        repository = SQLiteTaskRepository(self.folder / "atomic.db")
        item = repository.create_list("Original")
        task = Task("nova", "outra", "Tarefa")
        with self.assertRaises(Exception):
            repository.import_lists([(TaskList("outra", "Nova"), [task, task])])
        self.assertEqual(repository.list_lists(), [item])

    def test_controller_selects_the_imported_list(self):
        controller = TaskController(TaskService(RepositoryRegistry(
            {"local": InMemoryTaskRepository()})))
        errors, results = [], []
        controller.import_lists_async(lambda: self.content({"id": "a", "title": "Tarefa"}),
                                      results.append, errors.append)
        controller._local_executor.shutdown(wait=True)
        self.assertEqual(errors, [])
        self.assertEqual(controller.selected_list, results[0][0])
        self.assertEqual([task.title for task in controller.get_tasks()], ["Tarefa"])


if __name__ == "__main__":
    unittest.main()
