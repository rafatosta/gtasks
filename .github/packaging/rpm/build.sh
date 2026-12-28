#!/usr/bin/env bash
# Build the noarch RPM and the source RPM, which Copr rebuilds, into dist.
# Needs the packages listed in the rpm job of packages.yml.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
VERSION="$("${SCRIPT_DIR}/../common/version.sh")"
DIST_DIR="${ROOT_DIR}/dist"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "${WORK_DIR}"' EXIT
mkdir -p "${WORK_DIR}/SOURCES" "${WORK_DIR}/SPECS" "${DIST_DIR}"

# Archive the working tree, so that a staged Google OAuth client is included.
tar -C "${ROOT_DIR}" \
  --exclude=./.git --exclude=./.github --exclude=./dist --exclude=./build \
  --exclude=./build-dir --exclude=./.flatpak-builder --exclude=./repo \
  --exclude=./.snapcraft-project --exclude=__pycache__ \
  --transform "s|^\.|gtasks-${VERSION}|" \
  -czf "${WORK_DIR}/SOURCES/gtasks-${VERSION}.tar.gz" .

sed "s/^Version:.*/Version:        ${VERSION}/" "${SCRIPT_DIR}/gtasks.spec" \
  > "${WORK_DIR}/SPECS/gtasks.spec"

rpmbuild --define "_topdir ${WORK_DIR}" -ba "${WORK_DIR}/SPECS/gtasks.spec"
find "${WORK_DIR}/RPMS" "${WORK_DIR}/SRPMS" -name '*.rpm' -exec cp -v {} "${DIST_DIR}/" \;
