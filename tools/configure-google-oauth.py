#!/usr/bin/env python3
"""Stage the optional Google Desktop OAuth client for Meson and Flatpak."""
import argparse
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gtasks.auth.browser import parse_desktop_client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--input", type=Path, help="Google OAuth Desktop JSON")
    group.add_argument("--clear", action="store_true", help="Remove staged build configuration")
    args = parser.parse_args()
    target = ROOT / "gtasks/auth/google-oauth.json"
    if args.clear:
        target.unlink(missing_ok=True)
        return
    try:
        raw = args.input.read_text() if args.input else os.environ.get("GTASKS_GOOGLE_OAUTH_JSON", "")
        if not raw:
            if args.input:
                raise ValueError
            return
        client = parse_desktop_client(json.loads(raw))
    except (OSError, KeyError, TypeError, ValueError):
        parser.exit(2, "Expected a Google OAuth Desktop client JSON.\n")
    target.write_text(json.dumps({"installed": client}) + "\n")


if __name__ == "__main__":
    main()
