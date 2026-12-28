#!/usr/bin/env bash
# Prepare .snapcraft-project. Then run "snapcraft pack" inside it.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
PROJECT_DIR="${ROOT_DIR}/.snapcraft-project"

rm -rf "${PROJECT_DIR}"
mkdir -p "${PROJECT_DIR}"
rsync -a \
  --exclude /.git --exclude /.snapcraft-project --exclude /dist \
  --exclude /build --exclude /build-dir --exclude /.flatpak-builder --exclude /repo \
  --exclude __pycache__ \
  "${ROOT_DIR}/" "${PROJECT_DIR}/"
cp "${SCRIPT_DIR}/snapcraft.yaml" "${PROJECT_DIR}/snapcraft.yaml"
