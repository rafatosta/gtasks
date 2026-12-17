#!/bin/sh
# Merge Qt Quick literals into the same gettext template used by Meson.
set -eu
cd "$(dirname "$0")/.."
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
xgettext --language=JavaScript --from-code=UTF-8 -k -ktext:1 \
    -o "$temp/qml.pot" gtasks_qt/qml/*.qml
msgcat --use-first po/gtasks.pot "$temp/qml.pot" -o "$temp/gtasks.pot"
cp "$temp/gtasks.pot" po/gtasks.pot
while read -r lang; do
    msgmerge --update --backup=none "po/$lang.po" po/gtasks.pot
done < po/LINGUAS
