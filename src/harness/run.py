"""step 하나를 돌린다. 완료 판정은 에이전트가 아니라 하네스(체크)가 한다."""
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .agent import run_agent
from .check import run_stage, tail
from .config import Config
from .git import commit_all, discard_changes, head, restore
from .prompt import build_prompt
from .report import Report, ReportError, read_report
from .state import DONE, STOPPED, State, StepState
from .tamper import find_violations
from .task import TaskFiles, step_title


@dataclass
class RunContext:
    root: Path
    cfg: Config
    files: TaskFiles
    out: Callable[[str], None]


def _previous_reports(ctx: RunContext, n: int, state: State) -> list[tuple[int, Report]]:
    reports = []
    for k in sorted(state.steps):
        if k < n and state.steps[k].status == DONE:
            try:
                reports.append((k, read_report(ctx.files.report_path(k))))
            except ReportError:
                continue
    return reports


def _stop(ctx: RunContext, n: int, start: str, reason: str, detail: str) -> StepState:
    files = ctx.files
    files.runs_dir.mkdir(parents=True, exist_ok=True)
    report = files.report_path(n)
    if report.is_file():
        shutil.copyfile(report, files.runs_dir / f"step{n}-report.json")
    discard_changes(ctx.root, start, files.runs_dir / f"step{n}-stopped.patch")
    return StepState(STOPPED, reason, detail)


def run_step(ctx: RunContext, n: int, state: State) -> StepState:
    files, cfg, root = ctx.files, ctx.cfg, ctx.root
    start = head(root)
    step_doc = files.step_doc(n).read_text(encoding="utf-8")
    prev_reports = _previous_reports(ctx, n, state)
    report_path = files.report_path(n)
    prev_failure: str | None = None

    for k in range(1, cfg.max_retries + 1):
        ctx.out(f"step {n} 시도 {k}/{cfg.max_retries}")
        report_path.unlink(missing_ok=True)
        files.runs_dir.mkdir(parents=True, exist_ok=True)
        prefix = files.runs_dir / f"step{n}-attempt{k}"
        prompt_path = prefix.with_suffix(".prompt.md")
        prompt_path.write_text(
            build_prompt(
                files.task, n, step_doc, files.report_relpath(n), prev_reports, prev_failure
            ),
            encoding="utf-8",
        )

        result = run_agent(
            cfg.agent_command,
            prompt_path,
            root,
            cfg.session_timeout,
            prefix.with_suffix(".agent.log"),
        )
        if result.failed:
            prev_failure = "에이전트 실행 실패:\n" + result.output_tail
            continue

        try:
            report = read_report(report_path)
        except ReportError as e:
            prev_failure = f"report 오류: {e}"
            continue

        if report.blocked is not None:
            return _stop(ctx, n, start, "blocked", report.blocked["reason"])
        if report.plan_invalid is not None:
            pi = report.plan_invalid
            return _stop(
                ctx, n, start, "plan_invalid",
                f"{pi['reason']}\n계획이 놓친 것: {pi['what_plan_missed']}",
            )

        violations = find_violations(root, start, cfg)
        if violations:
            restore(root, start, violations)
            prev_failure = "건드리면 안 되는 파일: " + ", ".join(violations)
            continue

        check = run_stage(cfg, root, "step", prefix.with_suffix(".check.log"))
        if not check.ok:
            prev_failure = "체크 실패:\n" + tail(check.output)
            continue

        title = step_title(files, n)
        message = f"feat({files.task}): step {n}" + (f" — {title}" if title else "")
        return StepState(DONE, commit=commit_all(root, message))

    return _stop(ctx, n, start, "failed", prev_failure or "")
