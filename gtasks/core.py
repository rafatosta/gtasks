"""Shared application composition. Desktop toolkits only supply callback dispatch."""
import os
from pathlib import Path

from gi.repository import Gio

from gtasks.auth.goa import GoaAuthProvider
from gtasks.controllers.task_controller import TaskController
from gtasks.repositories.cache import RemoteTaskCache
from gtasks.repositories.google import GoogleTasksRepository
from gtasks.repositories.registry import RepositoryRegistry
from gtasks.repositories.sqlite import SQLiteTaskRepository
from gtasks.services.task_service import TaskService

APP_ID = "io.github.rafatosta.gtasks"
VERSION = "0.1.0"


def create_settings() -> Gio.Settings:
    return Gio.Settings.new(APP_ID)


def create_controller(dispatch, database: Path | None = None) -> TaskController:
    if database is None:
        data_dir = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
        database = data_dir / "gtasks" / "tasks.db"
    storage = SQLiteTaskRepository(database)
    cache = RemoteTaskCache(database)
    auth = GoaAuthProvider()

    def discover():
        return [
            (account.source, account.identity, GoogleTasksRepository(account, auth))
            for account in auth.list_accounts()
        ]

    registry = RepositoryRegistry({"local": storage}, discover_remote=discover, cache=cache)
    return TaskController(TaskService(registry), dispatch=dispatch)
