import sys

from gtasks.application import GTasksApplication


def main() -> int:
    return GTasksApplication().run(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
