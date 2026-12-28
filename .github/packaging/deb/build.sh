#!/usr/bin/env bash
# Build dist/gtasks_<version>_all.deb. Needs the packages listed in build-deb.yml.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
VERSION="$("${SCRIPT_DIR}/../common/version.sh")"
DIST_DIR="${ROOT_DIR}/dist"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT
PACKAGE_DIR="${WORK_DIR}/package"

meson setup "${WORK_DIR}/build" "${ROOT_DIR}" --prefix=/usr
DESTDIR="${PACKAGE_DIR}" meson install -C "${WORK_DIR}/build"
find "${PACKAGE_DIR}" -name __pycache__ -type d -prune -exec rm -rf {} +

# Debian policy: call the system interpreter directly.
sed -i '1s|^#!.*|#!/usr/bin/python3|' "${PACKAGE_DIR}/usr/bin/gtasks"
install -Dm644 "${ROOT_DIR}/LICENSE" "${PACKAGE_DIR}/usr/share/doc/gtasks/copyright"

# GSettings schemas and the icon and desktop caches are refreshed by the
# triggers of libglib2.0, hicolor-icon-theme and desktop-file-utils.
mkdir -p "${PACKAGE_DIR}/DEBIAN"
cat > "${PACKAGE_DIR}/DEBIAN/control" <<EOF
Package: gtasks
Version: ${VERSION}
Section: gnome
Priority: optional
Architecture: all
Depends: python3 (>= 3.11), python3-gi, gir1.2-gtk-4.0, gir1.2-adw-1 (>= 1.8), gir1.2-gtksource-5 (>= 5.10), gir1.2-spelling-1 (>= 0.4.9), gir1.2-secret-1, hicolor-icon-theme
Recommends: gnome-online-accounts, gnome-keyring | org.freedesktop.secrets
Suggests: hunspell-dictionary
Installed-Size: $(du -sk "${PACKAGE_DIR}/usr" | cut -f1)
Maintainer: Rafael Tosta <rafa.ecomp@gmail.com>
Homepage: https://github.com/rafatosta/gtasks
Description: Organize local and Google tasks
 GTasks brings local lists and Google Tasks together in an adaptive
 application for GNOME. Local lists work offline, without an account.
EOF

mkdir -p "${DIST_DIR}"
OUTPUT="${DIST_DIR}/gtasks_${VERSION}_all.deb"
dpkg-deb --root-owner-group --build "${PACKAGE_DIR}" "${OUTPUT}"
echo "${OUTPUT}"
