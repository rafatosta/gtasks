#!/bin/sh
# Development shortcuts used by the VS Code launch configurations (F5): install the
# Flatpak build, preview the checkout without installing it, run the installed
# application, or run the checkout natively.
set -eu

usage() {
    printf 'Uso: %s install|preview|run|native\n' "$0"
    printf 'install compila e instala a cópia local.\n'
    printf 'preview compila e abre a cópia local sem instalar.\n'
    printf 'run abre o Flatpak instalado por install.\n'
    printf 'native roda a cópia local com o Python e o GTK do sistema.\n'
}

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
app_id=io.github.rafatosta.gtasks
[ "$#" -eq 1 ] || { usage >&2; exit 2; }
action=$1

case "$action" in
    install|preview|run|native) ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
esac

if command -v flatpak-builder >/dev/null 2>&1; then
    builder() { flatpak-builder "$@"; }
else
    builder() { flatpak run org.flatpak.Builder "$@"; }
fi

# GTasks keeps one instance: an open window would receive the launch instead.
running() {
    gdbus call --session --dest org.freedesktop.DBus --object-path /org/freedesktop/DBus \
        --method org.freedesktop.DBus.NameHasOwner "$app_id" 2>/dev/null | grep -q true
}
require_closed() {
    if running; then
        printf 'Erro: feche o GTasks aberto e tente de novo.\n' >&2
        exit 1
    fi
}

cd "$project_dir"
case "$action" in
    install)
        printf 'Instalando %s a partir da cópia local…\n' "$app_id"
        builder --user --install --force-clean --install-deps-from=flathub \
            build-dir/main "$app_id.json"
        ;;
    run)
        require_closed
        exec flatpak run --branch=master "$app_id"
        ;;
    preview)
        require_closed
        printf 'Compilando %s sem instalar…\n' "$app_id"
        builder --user --install-deps-from=flathub --force-clean build-dir/preview "$app_id.json"
        exec builder --run build-dir/preview "$app_id.json" gtasks
        ;;
    native)
        require_closed
        native=build-dir/native
        mkdir -p "$native/schemas"
        glib-compile-schemas --targetdir="$native/schemas" data
        while read -r language; do
            mkdir -p "$native/locale/$language/LC_MESSAGES"
            msgfmt -o "$native/locale/$language/LC_MESSAGES/gtasks.mo" "po/$language.po"
        done < po/LINGUAS
        export GTASKS_LOCALEDIR="$project_dir/$native/locale"
        export GSETTINGS_SCHEMA_DIR="$project_dir/$native/schemas"
        exec python3 -m gtasks.main
        ;;
esac
