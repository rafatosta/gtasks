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

# Install from the same two-ref remote into independent, empty user repositories.
# Select related refs normally, while leaving shared runtime installation to the host.
profiles=$(mktemp -d)
for desktop in GNOME KDE; do
    export FLATPAK_USER_DIR="$profiles/$desktop"
    export XDG_CURRENT_DESKTOP="$desktop"
    flatpak --user remote-add --no-gpg-verify gtasks-test "file://$PWD/multi-repo"
    flatpak --user install --no-deps --noninteractive gtasks-test "$app//master"
    if flatpak info --user "$ext//1" >/dev/null 2>&1; then
        test "$desktop" = KDE
    else
        test "$desktop" = GNOME
    fi
done
