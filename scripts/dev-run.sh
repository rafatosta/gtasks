#!/bin/sh
# Development shortcuts used by the VS Code launch configurations (F5): install the
# Flatpak builds, preview the checkout without installing it, run the installed
# application, or run the checkout natively, choosing the interface.
set -eu

usage() {
    printf 'Uso:\n'
    printf '  %s install app|kde|all\n' "$0"
    printf '  %s preview [auto|gtk|qt]\n' "$0"
    printf '  %s run [auto|gtk|qt]\n' "$0"
    printf '  %s native [auto|gtk|qt]\n' "$0"
    printf 'install kde precisa do aplicativo instalado por install app.\n'
    printf 'preview compila a cópia local sem instalar e usa a interface KDE já instalada.\n'
    printf 'native roda a cópia local com o Python, o GTK e o Kirigami do sistema.\n'
}

project_dir=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
app_id=io.github.rafatosta.gtasks
extension_id=$app_id.UI.Kde
action=${1:-}
target=${2:-}

case "$action" in
    install)
        [ "$#" -eq 2 ] || { usage >&2; exit 2; }
        case "$target" in app|kde|all) ;; *) usage >&2; exit 2 ;; esac
        ;;
    preview|run|native)
        [ "$#" -le 2 ] || { usage >&2; exit 2; }
        target=${target:-auto}
        case "$target" in auto|gtk|qt) ;; *) usage >&2; exit 2 ;; esac
        ;;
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

# "auto" follows the desktop; the forced interface lasts until a switch in Preferences.
interface_env() {
    printf 'GTASKS_INTERFACE=%s\n' "$target"
}

cd "$project_dir"
case "$action" in
    install)
        if [ "$target" = app ] || [ "$target" = all ]; then
            printf 'Instalando %s a partir da cópia local…\n' "$app_id"
            builder --user --install --force-clean --install-deps-from=flathub \
                build-dir/main "$app_id.json"
        fi
        if [ "$target" = kde ] || [ "$target" = all ]; then
            if ! flatpak info --user "$app_id//master" >/dev/null 2>&1; then
                printf 'Erro: instale antes o aplicativo local (install app).\n' >&2
                exit 1
            fi
            flatpak install --user --noninteractive flathub org.kde.Sdk//6.10
            printf 'Instalando a interface KDE %s…\n' "$extension_id"
            builder --user --install --force-clean \
                build-dir/kde "packaging/kde/$extension_id.json"
        fi
        ;;
    run)
        require_closed
        exec flatpak run --branch=master "--env=$(interface_env)" "$app_id"
        ;;
    preview)
        require_closed
        if [ "$target" != gtk ] && ! flatpak info --user "$extension_id//1" >/dev/null 2>&1; then
            printf 'Aviso: a interface KDE não está instalada; a pré-visualização vai abrir o GTK.\n' >&2
            printf 'Use "install all" uma vez para instalá-la.\n' >&2
        fi
        printf 'Compilando %s sem instalar…\n' "$app_id"
        builder --user --install-deps-from=flathub --force-clean build-dir/preview "$app_id.json"
        exec builder --run build-dir/preview "$app_id.json" env "$(interface_env)" gtasks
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
        export GTASKS_DEVELOPMENT=1 GTASKS_LOCALEDIR="$project_dir/$native/locale"
        export GSETTINGS_SCHEMA_DIR="$project_dir/$native/schemas"
        export "$(interface_env)"
        exec python3 -m gtasks.main
        ;;
esac
