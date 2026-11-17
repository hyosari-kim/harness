import sys

from . import __version__


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--version"]:
        print(f"harness {__version__}")
        return 0
    print("사용법: harness --version", file=sys.stderr)
    return 2
