#!/usr/bin/env bash
# Install a local snap and open it under confinement.
# usage: smoke-test.sh <gtasks.snap> <screenshot.png>
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

sudo snap install --dangerous "$1"
# snapd only connects these by itself for snaps that come from the store.
sudo snap connect gtasks:gnome-core26 gnome-core26:gnome-core26
sudo snap connect gtasks:gpu-2604 mesa-2604:gpu-2604
sudo snap connect gtasks:accounts-service
snap connections gtasks

# Spell checking needs libspelling, the enchant layout and the bundled dictionaries.
snap run --shell gtasks -c 'python3 -' <<'PY'
import gi
gi.require_version("Spelling", "1")
from gi.repository import Spelling

Spelling.init()
provider = Spelling.Provider.get_default()
missing = [code for code in ("ar", "en_US", "es_ES", "fr_FR", "hi_IN", "pt_BR")
           if not provider.supports_language(code)]
assert not missing, f"dictionaries not found: {missing}"
PY

"${SCRIPT_DIR}/../common/smoke-test.sh" "$2" snap run gtasks
