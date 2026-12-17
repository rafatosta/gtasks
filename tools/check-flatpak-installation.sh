#!/bin/sh
# Exercise a disposable CI installation exported to the local multi-repo remote.
set -eu
app=io.github.rafatosta.gtasks
ext=$app.UI.Kde
probe() {
    flatpak run --env=PYTHONPATH=/app/share/gtasks --command=python3 "$app" -c "$1"
}
flatpak --user uninstall --noninteractive "$ext//1"
probe 'import sys; from gtasks.launcher import effective_interface, qt_available; assert not qt_available(); assert effective_interface("qt") == "gtk"; assert "PySide6" not in sys.modules'
flatpak --user install --noninteractive gtasks-ci "$ext//1"
probe 'from gtasks.launcher import qt_available; assert qt_available()'
flatpak --user update --noninteractive "$app//master" "$ext//1"
