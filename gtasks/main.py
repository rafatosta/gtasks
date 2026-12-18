import sys

from gtasks.launcher import launch


def main() -> int:
    return launch(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
