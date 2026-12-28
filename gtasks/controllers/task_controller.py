from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
import queue
import threading
from typing import TypeVar

from gtasks.i18n import _
from gtasks.models.task import Task
from gtasks.models.task_list import TaskList
from gtasks.services.task_service import TaskService

T = TypeVar("T")


class _BackgroundExecutor:
    """A small thread pool whose daemon threads never delay the end of the process.

    ThreadPoolExecutor threads are joined when Python exits, so a closed window
    stayed in memory while a sync waited for Google or GNOME Online Accounts.
    Only work that can be dropped safely (reads and synchronization) runs here.
    """

    def __init__(self, max_workers: int, name: str) -> None:
        self._max_workers = max_workers
        self._name = name
        self._queue: queue.SimpleQueue = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._threads = 0
        self._shutdown = False

    def submit(self, action: Callable[[], T]) -> Future[T]:
        future: Future[T] = Future()
        with self._lock:
            if self._shutdown:
                raise RuntimeError("cannot schedule new futures after shutdown")
            self._queue.put((future, action))
            if self._threads < self._max_workers:
                self._threads += 1
                threading.Thread(target=self._work, name=f"{self._name}_{self._threads}",
                                 daemon=True).start()
        return future

    def _work(self) -> None:
        while (item := self._queue.get()) is not None:
            future, action = item
            if not future.set_running_or_notify_cancel():
                continue
            try:
                result = action()
            except BaseException as error:
                future.set_exception(error)
            else:
                future.set_result(result)

    def shutdown(self) -> None:
        with self._lock:
            self._shutdown = True
            while True:
                try:
                    item = self._queue.get_nowait()
                except queue.Empty:
                    break
                if item is not None:
                    item[0].cancel()
            for _ in range(self._threads):
                self._queue.put(None)


class TaskController:
    """Dispatches completions on the frontend loop; workers perform network and disk writes."""

    def __init__(
        self,
        service: TaskService,
        dispatch: Callable[[Callable[[], None]], object] | None = None,
        *, browser_auth=None, goa_accounts=None, native_auth_available=None,
    ) -> None:
        self._service = service
        self._browser_auth = browser_auth
        self._goa_accounts = goa_accounts
        self._native_auth_available = native_auth_available or (lambda: False)
        self._signing_in = False
        self._selected_list_id: str | None = None
        self._selected_source: str | None = None
        self._dispatch = dispatch or (lambda callback: callback())
        # Remote edits still finish before the process exits; reads and syncs do not.
        self._executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="gtasks-remote")
        self._background = _BackgroundExecutor(3, "gtasks-sync")
        self._local_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gtasks-local")
        self._dispatch_lock = threading.Lock()
        self._closed = False
        self._syncing: set[str] = set()

    def close(self) -> None:
        if self._closed:
            return
        # Once this returns, no worker can call back into a frontend being destroyed.
        with self._dispatch_lock:
            self._closed = True
        # An accepted local edit must reach SQLite even if the window closes.
        self._local_executor.shutdown(wait=False)
        self._executor.shutdown(wait=False, cancel_futures=True)
        self._background.shutdown()

    def _run(
        self,
        action: Callable[[], T],
        on_success: Callable[[T], None],
        on_error: Callable[[Exception], None],
        source: str | None = None,
        *, background: bool = False,
    ) -> None:
        if self._closed:
            return

        def finish(future: Future[T]) -> None:
            if self._closed:
                return
            try:
                result = future.result()
            except Exception as error:
                on_error(error)
            else:
                on_success(result)

        if source == "local":
            executor = self._local_executor
        else:
            executor = self._background if background else self._executor
        future = executor.submit(action)

        def completed(done):
            with self._dispatch_lock:
                if not self._closed:
                    self._dispatch(lambda: finish(done))

        future.add_done_callback(completed)

    @property
    def selected_list(self) -> TaskList | None:
        return next(
            (
                item for item in self.get_lists()
                if item.id == self._selected_list_id
                and item.source == self._selected_source
            ),
            None,
        )

    def has_source(self, source: str) -> bool:
        return self._service.has_source(source)

    def get_lists(self) -> list[TaskList]:
        return self._service.get_lists()

    def select_list(self, list_id: str, source: str = "local") -> None:
        if not any(
            item.id == list_id and item.source == source for item in self.get_lists()
        ):
            raise KeyError((source, list_id))
        self._selected_list_id = list_id
        self._selected_source = source

    def create_list(self, name: str, source: str = "local") -> TaskList:
        """Synchronous operation used by domain tests."""
        task_list = self._service.create_list(name, source)
        self.select_list(task_list.id, source)
        return task_list

    def create_task(self, title: str) -> Task:
        selected = self.selected_list
        if selected is None:
            raise ValueError(_("Select a list first"))
        return self._service.create_task(selected, title)

    def get_tasks(self) -> list[Task]:
        selected = self.selected_list
        return self._service.get_tasks(selected) if selected else []

    def set_completed(self, task_id: str, completed: bool) -> Task:
        selected = self.selected_list
        if selected is None:
            raise ValueError(_("Select a list first"))
        return self._service.set_completed(selected, task_id, completed)

    def native_login_available(self):
        return self._native_auth_available()

    def browser_login_available(self):
        return self._browser_auth is not None and self._browser_auth.configured()

    def browser_accounts(self):
        return self._browser_auth.accounts() if self._browser_auth is not None else []

    def connect_google_async(self, on_success, on_error):
        if not self.browser_login_available() or self._signing_in:
            return
        self._signing_in = True

        def finish(callback, result):
            self._signing_in = False
            callback(result)

        self._run(lambda: self._browser_auth.sign_in(self._goa_accounts(), lambda: self._closed),
                  lambda result: finish(on_success, result), lambda error: finish(on_error, error),
                  background=True)

    def disconnect_google_async(self, subject, on_success, on_error):
        if self._browser_auth is None:
            return
        self._run(lambda: self._browser_auth.disconnect(subject), on_success, on_error)

    def discover_remote_async(self, on_success, on_error) -> None:
        def found(sources) -> None:
            self._service.register_remote(sources)
            on_success(self._service.remote_accounts())

        self._run(self._service.discover_remote, found, on_error, background=True)

    def load_remote_lists_async(self, source: str, on_success, on_error) -> None:
        def loaded(lists) -> None:
            self._service.cache_remote_lists(source, lists)
            on_success(lists)

        self._run(
            lambda: self._service.load_remote_lists(source),
            loaded, on_error, source=source, background=True,
        )

    def create_list_async(self, name: str, source: str, on_success, on_error) -> None:
        def created(task_list: TaskList) -> None:
            self.select_list(task_list.id, task_list.source)
            on_success(task_list)

        self._run(
            lambda: self._service.create_list(name, source),
            created, on_error, source=source,
        )

    def rename_list_async(self, task_list: TaskList, name: str, on_success, on_error) -> None:
        self._run(
            lambda: self._service.rename_list(task_list, name),
            on_success, on_error, source=task_list.source,
        )

    def delete_list_async(self, task_list: TaskList, on_success, on_error) -> None:
        def deleted(_result) -> None:
            if (self._selected_list_id == task_list.id
                    and self._selected_source == task_list.source):
                self._selected_list_id = None
                self._selected_source = None
            on_success(None)

        self._run(
            lambda: self._service.delete_list(task_list),
            deleted, on_error, source=task_list.source,
        )

    def export_list_async(self, task_list: TaskList, write: Callable[[bytes], None],
                          on_success, on_error) -> None:
        self._run(lambda: write(self._service.export_list(task_list)),
                  on_success, on_error, source="local")

    def import_lists_async(self, read: Callable[[], bytes], on_success, on_error) -> None:
        def imported(lists: list[TaskList]) -> None:
            self.select_list(lists[0].id, lists[0].source)
            on_success(lists)

        self._run(lambda: self._service.import_lists(read()),
                  imported, on_error, source="local")

    def cached_tasks(self, task_list: TaskList) -> list[Task] | None:
        return self._service.cached_tasks(task_list)

    def _dispatch_progress(self, callback) -> None:
        with self._dispatch_lock:
            if not self._closed:
                self._dispatch(lambda: callback() if not self._closed else None)

    def is_syncing(self, source: str) -> bool:
        return source in self._syncing

    def sync_account_async(
        self, source: str, on_progress, on_done, on_error
    ) -> None:
        # A single full refresh per account; selection never starts a second fetch.
        if source in self._syncing:
            return
        self._syncing.add(source)

        def action() -> None:
            self._service.sync_source(
                source,
                lambda item: self._dispatch_progress(lambda: on_progress(item)),
                should_stop=lambda: self._closed,
            )

        def succeeded(_result) -> None:
            self._syncing.discard(source)
            on_done()

        def failed(error: Exception) -> None:
            self._syncing.discard(source)
            on_error(error)

        self._run(action, succeeded, failed, source=source, background=True)

    def get_tasks_async(self, task_list: TaskList, on_success, on_error) -> None:
        self._run(
            lambda: self._service.get_tasks(task_list),
            on_success, on_error, source=task_list.source, background=True,
        )

    def create_task_async(
        self, task_list: TaskList, title: str, on_success, on_error
    ) -> None:
        self._run(
            lambda: self._service.create_task(task_list, title),
            on_success, on_error, source=task_list.source,
        )

    def set_completed_async(
        self, task_list: TaskList, task_id: str, completed: bool,
        on_success, on_error,
    ) -> None:
        self._run(
            lambda: self._service.set_completed(task_list, task_id, completed),
            on_success, on_error, source=task_list.source,
        )

    def update_task_async(self, task_list, task_id, title, notes, due, on_success, on_error,
                          *, recurrence=None):
        self._run(lambda: self._service.update_task(
                      task_list, task_id, title, notes, due, recurrence=recurrence),
                  on_success, on_error, source=task_list.source)

    def reparent_draft_async(self, task_list, task_id, parent, on_success, on_error):
        self._run(lambda: self._service.reparent_draft(task_list, task_id, parent),
                  on_success, on_error, source=task_list.source)

    def promote_draft_async(self, task_list, task_id, on_success, on_error):
        self._run(lambda: self._service.promote_draft(task_list, task_id),
                  on_success, on_error, source=task_list.source)

    def delete_task_async(self, task_list, task_id, on_success, on_error):
        self._run(lambda: self._service.delete_task(task_list, task_id),
                  on_success, on_error, source=task_list.source)

    def create_subtask_async(self, task_list, parent, title, on_success, on_error):
        self._run(lambda: self._service.create_subtask(task_list, parent, title),
                  on_success, on_error, source=task_list.source)

    def move_task_async(self, task_list, task_id, destination, on_success, on_error):
        self._run(lambda: self._service.move_task(task_list, task_id, destination),
                  on_success, on_error, source=task_list.source)
