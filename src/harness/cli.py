import argparse
import sys
from pathlib import Path

from . import __version__
from .check import run_stage
from .init import run_init
from .run import run_task
from .config import ConfigError, load_config, version_warning
from .git import toplevel


def _root() -> Path:
    cwd = Path.cwd()
    return toplevel(cwd) or cwd


def _check(stage: str) -> int:
    root = _root()
    try:
        cfg = load_config(root)
    except ConfigError as e:
        print(e, file=sys.stderr)
        return 2
    warning = version_warning(cfg)
    if warning:
        print(warning, file=sys.stderr)
    result = run_stage(cfg, root, stage)
    print(result.output, end="")
    return 0 if result.ok else 1


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="harness")
    parser.add_argument("--version", action="version", version=f"harness {__version__}")
    sub = parser.add_subparsers(dest="command")
    check = sub.add_parser("check", help="단계의 체크를 실행한다")
    check.add_argument("stage", choices=["step", "final"])
    run = sub.add_parser("run", help="작업의 step을 차례로 실행한다")
    run.add_argument("task")
    run.add_argument("--from", dest="from_step", type=int, default=None)
    init = sub.add_parser("init", help="이 저장소에 harness를 셋팅한다")
    init.add_argument("--dry-run", action="store_true", help="할 일 목록만 보여 준다")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    try:
        args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    except SystemExit as e:
        return e.code if isinstance(e.code, int) else 2
    if args.command == "check":
        return _check(args.stage)
    if args.command == "run":
        return run_task(_root(), args.task, args.from_step)
    if args.command == "init":
        return run_init(_root(), args.dry_run)
    parser.print_usage(sys.stderr)
    return 2
