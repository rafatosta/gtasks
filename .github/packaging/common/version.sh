#!/usr/bin/env bash
# Print the application version declared in meson.build.
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

VERSION="$(sed -n "s/^ *version: '\([^']*\)',\$/\1/p" "${ROOT_DIR}/meson.build" | head -n1)"
[ -n "${VERSION}" ] || { echo "Version not found in meson.build" >&2; exit 1; }
echo "${VERSION}"
