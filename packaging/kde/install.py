"""Stage the KDE SDK's Qt/Kirigami runtime and ABI3 bindings in the app extension."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

root = Path(sys.argv[1])
lib = root / "lib"
python = root / "python"
lib.mkdir(parents=True, exist_ok=True)
python.mkdir(parents=True, exist_ok=True)
qtpaths = next(p for p in ("qtpaths6", "qtpaths") if shutil.which(p))
def location(key):
    return Path(subprocess.check_output([qtpaths, "--query", key], text=True).strip())

qt_version = subprocess.check_output([qtpaths, "--query", "QT_VERSION"], text=True).strip()
wheels = sorted(Path.cwd().glob(f"*-{qt_version}-*.whl"))
if len(wheels) != 2:
    raise RuntimeError(f"Missing matching PySide6 and shiboken6 wheels for Qt {qt_version}")
print(f"Installing bindings for SDK Qt {qt_version}", flush=True)
for wheel in wheels:
    with ZipFile(wheel) as archive:
        for item in archive.namelist():
            if not item.startswith("PySide6/Qt/"):
                archive.extract(item, python)
shutil.copytree("gtasks_qt", python / "gtasks_qt", ignore=shutil.ignore_patterns("__pycache__"))
qml = location("QT_INSTALL_QML")
plugins = location("QT_INSTALL_PLUGINS")
for folder in ("QtQml", "QtQuick", "QtCore", "Qt5Compat", "Qt/labs/qmlmodels", "org/kde/kirigami", "org/kde/kirigamiaddons", "org/kde/coreaddons", "org/kde/kitemmodels", "org/kde/desktop", "org/kde/qqc2desktopstyle", "org/kde/sonnet"):
    if (qml / folder).exists():
        shutil.copytree(qml / folder, lib / "qt6/qml" / folder, dirs_exist_ok=True)
for folder in ("platforms", "imageformats", "iconengines", "platforminputcontexts", "wayland-shell-integration", "wayland-decoration-client", "wayland-graphics-integration-client", "styles", "kf6"):
    if (plugins / folder).exists():
        shutil.copytree(plugins / folder, lib / "qt6/plugins" / folder, dirs_exist_ok=True)

# Kirigami and Kirigami Addons translate their own labels from these catalogs.
# The launcher puts share/ in XDG_DATA_DIRS, where both loaders look for them.
locales = Path("/usr/share/locale")
for catalog in ("kirigami-addons6.mo", "libkirigami6_qt.qm"):
    for path in locales.glob(f"*/LC_MESSAGES/{catalog}"):
        target = root / "share/locale" / path.relative_to(locales)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)

# The GNOME runtime's Adwaita theme lacks KDE icon names such as configure or
# help-about, so ship the Breeze icons used by our QML and by Kirigami itself.
# The application uses Breeze outside Plasma (gtasks_qt.application).
KIRIGAMI_ICONS = {
    "application-menu", "applications-development", "arrow-down", "arrow-left", "arrow-right", "arrow-up",
    "checkmark", "clock", "computer", "dialog-close", "donate", "edit-clear", "edit-copy", "emblem-error",
    "emblem-information", "emblem-warning", "get-hot-new-stuff", "globe", "go-down", "go-next", "go-previous",
    "go-up", "help-contents", "im", "internet-services", "l10n", "license", "mail-sent", "open-link",
    "search", "tools-report-bug", "unknown", "user", "view-calendar", "window-close",
}
names = set(KIRIGAMI_ICONS)
for qml_file in Path("gtasks_qt/qml").glob("*.qml"):
    for line in qml_file.read_text().splitlines():
        if re.search(r"\bicon(\.name|Name)?\s*:|\bsource\s*:", line):
            names.update(re.findall(r'"([a-z0-9-]+)"', line))
names |= {f"{name}-symbolic" for name in names}
icons = Path("/usr/share/icons")
for theme in ("breeze", "breeze-dark"):
    if not (icons / theme / "index.theme").is_file():
        raise RuntimeError(f"The SDK has no {theme} icon theme")
    target = root / "share/icons" / theme
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy2(icons / theme / "index.theme", target / "index.theme")
    for path in (icons / theme).rglob("*"):
        if path.suffix in (".svg", ".png") and path.stem in names and path.exists():
            destination = target / path.relative_to(icons / theme)
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)
for notice in Path("/usr/share/licenses").glob("breeze-icons*/*"):
    destination = root / "share/licenses/breeze-icons" / notice.name
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(notice, destination)

# ldd resolves the transitive graph against the same SDK as the QML plugins.
# The GNOME runtime provides glibc, the graphics stack and the Freedesktop base.
for obj in list(root.rglob("*.so*")):
    if not obj.is_file():
        continue
    result = subprocess.run(["ldd", obj], text=True, capture_output=True)
    for name, path in re.findall(r"^\s*(\S+) => (/\S+)", result.stdout, re.M):
        if name.startswith(("libQt6", "libKF6", "libKirigami", "libkirigami", "libdouble-conversion", "libmd4c", "libb2", "libxcb-cursor", "libicu", "libpcre2-16", "libxkbcommon-x11")) and not (lib / name).exists():
            shutil.copy2(path, lib / name)
(root / "frontend-api.json").write_text(json.dumps({"api": 1, "bindings": "abi3", "minimum-python": [3, 9]}))
