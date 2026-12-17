"""Internal Qt process entry. The launcher owns the clean fallback environment."""
import logging
import os
import sys

from gtasks import launcher


def run(argv, events):
    initialized = False

    def ready():
        nonlocal initialized
        if not initialized:
            events.write(b"R")
            events.flush()
            initialized = True

    try:
        from gtasks_qt.application import run as run_frontend
        status = run_frontend(argv, ready)
    except Exception:
        if initialized:
            raise
        logging.exception("KDE interface failed to initialize")
        events.write(b"F")
        return 1
    if initialized and status == 0 and launcher._restart_requested:
        events.write(b"S")
    return status


if __name__ == "__main__":
    fd = int(sys.argv[1])
    os.set_inheritable(fd, False)
    with os.fdopen(fd, "wb") as output:
        result = run(sys.argv[2:], output)
    raise SystemExit(result)
