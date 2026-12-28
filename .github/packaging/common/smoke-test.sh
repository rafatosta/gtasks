#!/usr/bin/env bash
# Open the installed application in a virtual display and save a screenshot.
# usage: smoke-test.sh <screenshot.png> <command> [arguments]
# Needs xvfb, xauth, x11-utils, ImageMagick and a session bus.
set -euo pipefail

if [ -z "${GTASKS_SMOKE_DISPLAY:-}" ]; then
  export GTASKS_SMOKE_DISPLAY=1
  exec xvfb-run -a -s "-screen 0 1280x900x24" "$0" "$@"
fi

SCREENSHOT="$1"
shift
LOG="$(mktemp)"

GDK_BACKEND=x11 "$@" >"${LOG}" 2>&1 &
APP=$!

for _ in $(seq 60); do
  if xwininfo -root -tree | grep -q '"GTasks"'; then
    sleep 3
    import -window root "${SCREENSHOT}"
    if ! kill -0 "${APP}" 2>/dev/null; then
      break
    fi
    kill "${APP}"
    cat "${LOG}"
    echo "GTasks opened its window."
    exit 0
  fi
  kill -0 "${APP}" 2>/dev/null || break
  sleep 1
done

cat "${LOG}"
echo "GTasks did not open its window." >&2
kill "${APP}" 2>/dev/null || true
exit 1
