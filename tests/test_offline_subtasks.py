from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.repositories.cache import RemoteTaskCache
from gtasks.repositories.google import GoogleTasksError, GoogleTasksRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.services.task_service import TaskService


class OfflineSubtasksTest(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "test.db"
        self.list = TaskList("work", "Work", "google:one")
        self.parent = Task("parent", self.list.id, "Parent")
        self.api = Mock(spec=GoogleTasksRepository)
        self.api.list_lists.return_value = [self.list]
        self.api.list_tasks.side_effect = GoogleTasksError("offline")
        self.api.send_draft.return_value = Task("confirmed", self.list.id, "Follow up", parent="parent")
        cache = RemoteTaskCache(self.db)
        cache.add_list(self.list)
        cache.replace_tasks(self.list, [self.parent])

    def service(self):
        registry = RepositoryRegistry({"local": Mock()}, cache=RemoteTaskCache(self.db))
        registry.register_remote([(self.list.source, "Google", self.api)])
        return TaskService(registry)

    def test_offline_draft_survives_restart_and_syncs_as_subtask(self):
        draft = self.service().create_subtask(self.list, self.parent.id, "Follow up")
        self.api.send_draft.assert_not_called()
        service = self.service()
        queued = service.cached_tasks(self.list)[-1]
        self.assertEqual(queued.pending, "queued")
        service.update_task(self.list, draft.id, "Follow up", "Notes", "2030-01-01")
        self.api.list_tasks.side_effect = None
        self.api.list_tasks.return_value = [self.parent]
        service.sync_source(self.list.source, lambda _: None)
        sent = self.api.send_draft.call_args.args[0]
        self.assertEqual((sent.parent, sent.notes, sent.due), ("parent", "Notes", "2030-01-01"))
        self.assertEqual(service.cached_tasks(self.list)[-1].id, "confirmed")
        self.api.update_task.assert_not_called()

    def test_ambiguous_upload_is_not_retried(self):
        self.api.list_tasks.side_effect = None
        self.api.list_tasks.return_value = [self.parent]
        self.api.send_draft.side_effect = GoogleTasksError("response lost")
        draft = self.service().create_subtask(self.list, self.parent.id, "Follow up")
        service = self.service()
        service.sync_source(self.list.source, lambda _: None)
        self.api.send_draft.assert_called_once()
        self.assertEqual(service.cached_tasks(self.list)[-1].pending, "unconfirmed")
        service.delete_task(self.list, draft.id)
        self.api.delete_task.assert_not_called()

    def test_missing_parent_can_be_recovered_as_standalone(self):
        draft = self.service().create_subtask(self.list, self.parent.id, "Follow up")
        self.api.list_tasks.side_effect = None
        self.api.list_tasks.return_value = []
        service = self.service()
        service.sync_source(self.list.source, lambda _: None)
        self.api.send_draft.assert_not_called()
        self.assertEqual(service.cached_tasks(self.list)[0].pending, "missing-parent")
        service.promote_draft(self.list, draft.id)
        service.sync_source(self.list.source, lambda _: None)
        self.assertIsNone(self.api.send_draft.call_args.args[0].parent)

    def test_reparent_draft_without_editing_either_remote_parent(self):
        draft = self.service().create_subtask(self.list, self.parent.id, "Follow up")
        other = Task("other", self.list.id, "Other")
        self.api.list_tasks.side_effect = None
        self.api.list_tasks.return_value = [other]
        service = self.service()
        service.sync_source(self.list.source, lambda _: None)
        service.reparent_draft(self.list, draft.id, other.id)
        service.sync_source(self.list.source, lambda _: None)
        self.assertEqual(self.api.send_draft.call_args.args[0].parent, other.id)
        self.api.update_task.assert_not_called()
