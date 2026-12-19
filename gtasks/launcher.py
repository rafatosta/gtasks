"""Select one desktop frontend without importing either widget toolkit."""
import importlib.util
import json
import logging
import os
from pathlib import Path
import signal
import subprocess
import sys
import sysconfig
from dataclasses import dataclass

from gtasks.i18n import _


APP_ID = "io.github.rafatosta.gtasks"
EXTENSION_API = 1
EXTENSION_DIR = Path("/app/extensions/kde")
_restart_requested = False
_fallback = None


def preferred_interface(preference, desktop):
    """XDG lists desktop names in order of preference."""
    if preference in ("gtk", "qt"):
        return preference
    for token in desktop.split(":"):
        name = token.strip().casefold()
        if name in ("kde", "plasma"):
            return "qt"
        if name == "gnome":
            return "gtk"
    return "gtk"


@dataclass(frozen=True)
class KdeExtension:
    """The fixed GTasks extension layout, or a native development checkout."""
    root: Path | None

    def environment(self):
        env = os.environ.copy()

        def prepend(key, paths, default=""):
            tail = env.get(key) or default
            env[key] = os.pathsep.join([*(str(path) for path in paths), *([tail] if tail else [])])

        # The worker imports exactly the same Core as the installed launcher.
        core = Path(__file__).resolve().parents[1]
        root = self.root
        if root is None:
            prepend("PYTHONPATH", [core])
        else:
            prepend("PYTHONPATH", [core, root / "python"])
            prepend("LD_LIBRARY_PATH", [root / "lib"])
            prepend("QT_PLUGIN_PATH", [root / "lib/qt6/plugins"])
            prepend("QML_IMPORT_PATH", [root / "lib/qt6/qml"])
            prepend("PATH", [root / "bin"])
            prepend("XDG_DATA_DIRS", [root / "share"], "/app/share:/usr/local/share:/usr/share")
        return env


def _native_qml_roots(binding_directory):
    yield from (Path(item) for item in os.environ.get("QML_IMPORT_PATH", "").split(os.pathsep) if item)
    yield Path(binding_directory) / "Qt/qml"
    yield Path("/usr/lib64/qt6/qml")
    yield Path("/usr/lib/qt6/qml")
    multiarch = sysconfig.get_config_var("MULTIARCH")
    if multiarch:
        yield Path("/usr/lib") / multiarch / "qt6/qml"


def discover_extension():
    """Read metadata and verify installed files. Never dlopen Qt in GTK."""
    root = Path(os.environ.get("GTASKS_KDE_EXTENSION", EXTENSION_DIR))
    if not root.is_absolute():
        return None, "the KDE extension path must be absolute"
    metadata = root / "frontend-api.json"
    if not metadata.exists():
        if os.environ.get("GTASKS_DEVELOPMENT") == "1" and "GTASKS_KDE_EXTENSION" not in os.environ:
            binding = importlib.util.find_spec("PySide6")
            frontend = importlib.util.find_spec("gtasks_qt")
            if binding and binding.origin and frontend:
                for directory in _native_qml_roots(Path(binding.origin).parent):
                    if (directory / "org/kde/kirigami/qmldir").is_file():
                        return KdeExtension(None), ""
        return None, f"{metadata} is missing"
    try:
        info = json.loads(metadata.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return None, f"{metadata}: {error}"
    if not isinstance(info, dict) or type(info.get("api")) is not int or info["api"] != EXTENSION_API:
        return None, f"unsupported frontend API in {metadata}"
    python = f"{sys.version_info.major}.{sys.version_info.minor}"
    if info.get("python") != python and not (info.get("bindings") == "abi3" and info.get("minimum-python") == [3, 9] and sys.version_info >= (3, 9)):
        return None, f"extension at {root} requires a different Python ABI (expected {python})"
    for name in ("python/gtasks_qt/application.py", "python/PySide6/__init__.py",
                 "lib/qt6/qml/org/kde/kirigami/qmldir"):
        if not (root / name).is_file():
            return None, f"{root / name} is missing"
    return KdeExtension(root), ""


def qt_available():
    return _fallback != "startup" and discover_extension()[0] is not None


def effective_interface(preference):
    wanted = preferred_interface(preference, os.environ.get("XDG_CURRENT_DESKTOP", ""))
    if wanted == "qt" and not qt_available():
        return "gtk"
    return wanted


def request_restart():
    """The confirmed frontend has saved the preference and will exit normally."""
    global _restart_requested
    _restart_requested = True


def fallback_reason():
    if _fallback == "unavailable":
        return _("The KDE interface is unavailable. GTasks opened with the GNOME interface.")
    if _fallback == "startup":
        return _("The KDE interface could not start. GTasks opened with the GNOME interface.")
    return None


class ApplicationIdentity:
    """Publish standard GApplication desktop activation from the Qt process."""

    def __init__(self, present):
        from gi.repository import Gio
        self._app = Gio.Application(application_id=APP_ID)
        self._app.connect("activate", lambda _app: present())

    def register(self):
        self._app.register(None)
        if self._app.get_is_remote():
            self._app.activate()
            return False
        return True


@dataclass(frozen=True)
class QtExit:
    code: int
    startup_failed: bool
    restart: bool


def _qt_result(status, events):
    # Only an explicit bootstrap exception or a native crash before "ready"
    # is evidence that warrants fallback. --help and normal exits keep status.
    fatal = status in (-signal.SIGABRT, -signal.SIGSEGV, -signal.SIGBUS, -signal.SIGILL)
    failed = b"R" not in events and (b"F" in events or fatal)
    return QtExit(128 - status if status < 0 else status, failed, status == 0 and b"S" in events)


def _wait_for_qt(process):
    # Desktop launchers can signal the parent PID alone. Do not orphan its window.
    signals = (signal.SIGHUP, signal.SIGTERM, signal.SIGINT)
    saved = {}
    try:
        for number in signals:
            saved[number] = signal.getsignal(number)
            if saved[number] != signal.SIG_IGN:
                signal.signal(number, lambda signum, frame: process.send_signal(signum))
        return process.wait()
    finally:
        for number, handler in saved.items():
            signal.signal(number, handler)


def _run_qt(extension, argv):
    # A Qt platform-plugin error can abort C++ before Python can catch it.
    # This launcher remains toolkit-free and never imports the worker's libraries.
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "rb") as events:
        try:
            args = [sys.executable, "-m", "gtasks.qt_worker", str(write_fd), *argv]
            process = subprocess.Popen(args, env=extension.environment(), pass_fds=(write_fd,))
        finally:
            os.close(write_fd)
        with process:
            status = _wait_for_qt(process)
        return _qt_result(status, events.read())


def _run_gtk(argv):
    from gtasks.application import GTasksApplication
    return GTasksApplication().run(argv)


def launch(argv):
    global _fallback
    from gtasks.core import create_settings

    settings = create_settings()
    # Development runs choose the interface without touching the saved preference.
    preference = os.environ.get("GTASKS_INTERFACE") or settings.get_string("interface")
    wanted = preferred_interface(preference, os.environ.get("XDG_CURRENT_DESKTOP", ""))
    if wanted == "qt":
        extension, reason = discover_extension()
        if extension is None:
            logging.warning("Using GTK: %s", reason)
            _fallback = "unavailable"
        else:
            outcome = _run_qt(extension, argv)
            if outcome.restart:
                _restart()
            if not outcome.startup_failed:
                return outcome.code
            logging.warning("Using GTK after KDE startup failure (status %d)", outcome.code)
            _fallback = "startup"

    status = _run_gtk(argv)
    if status == 0 and _restart_requested:
        _restart()
    return status


def _restart():
    # Replace this process only after the former GUI has fully shut down.
    # orig_argv preserves interpreter flags and both script and -m entry points.
    # A switch made in the preferences wins over the interface forced at launch.
    os.environ.pop("GTASKS_INTERFACE", None)
    os.execv(sys.executable, [sys.executable, *sys.orig_argv[1:]])
