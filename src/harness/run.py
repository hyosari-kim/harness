"""step 하나를 돌린다. 완료 판정은 에이전트가 아니라 하네스(체크)가 한다."""
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .agent import run_agent
from .check import run_stage, tail
from .config import Config, ConfigError, load_config, version_warning
from .git import (
    changes_since,
    commit_all,
    commit_paths,
    current_branch,
    discard_changes,
    GitError,
    head,
    is_clean,
    is_gitignore,
    is_ignored,
    reset_soft,
    revert,
    restore,
    switch_force,
)
from .paths import match_any
from .prompt import build_prompt
from .report import Report, ReportError, read_report
from .state import DONE, STOPPED, State, StepState, load_state, save_state
from .tamper import IgnoreRules, find_violations
from .task import TaskError, TaskFiles, list_steps, open_items, step_title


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
    # 바뀐 .gitignore가 새 파일을 숨기면 add -A가 놓쳐 트리가 더러워진다. 먼저 되돌린다.
    restore(ctx.root, start, [p for _, p in changes_since(ctx.root, start) if is_gitignore(p)])
    discard_changes(ctx.root, start, files.runs_dir / f"step{n}-stopped.patch")
    return StepState(STOPPED, reason, detail)


def _violations(ctx: RunContext, n: int, start: str) -> list[str]:
    bad = set(find_violations(ctx.root, start, ctx.cfg))
    task_dir = ctx.files.dir.relative_to(ctx.root).as_posix() + "/"
    own_report = ctx.files.report_relpath(n)
    for _, path in changes_since(ctx.root, start):
        if path.startswith(task_dir) and path != own_report:
            bad.add(path)
    return sorted(bad)


def _protected(ctx: RunContext) -> Callable[[str], bool]:
    """무인 세션이 숨기면 안 되는 경로: 가드 경로와 work/<task>/."""
    guarded = [p.lower() for p in ctx.cfg.guarded_paths]
    task_dir = ctx.files.dir.relative_to(ctx.root).as_posix() + "/"
    return lambda path: match_any(path.lower(), guarded) or path.startswith(task_dir)


def run_step(ctx: RunContext, n: int, state: State) -> StepState:
    files, cfg, root = ctx.files, ctx.cfg, ctx.root
    start = head(root)
    branch = current_branch(root)
    ignore_rules = IgnoreRules.take(root, _protected(ctx))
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
                files.task, n, step_doc, files.report_relpath(n), prev_reports, prev_failure,
                guarded_paths=cfg.guarded_paths, test_patterns=cfg.test_patterns,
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
        # 저장소 밖 ignore 설정은 다른 판정(add -A, 변조 검사)보다 먼저 되돌린다.
        ignore_bad = ignore_rules.restore_changed(root)
        note = ""
        if current_branch(root) != branch:
            switch_force(root, branch)
            prev_failure = "에이전트가 브랜치를 바꿨습니다 — 브랜치를 바꾸지 마세요"
            continue
        if head(root) != start:
            reset_soft(root, start)
            note = "\n에이전트가 커밋했습니다 — 커밋하지 마세요 (변경은 유지했습니다)"

        if result.failed:
            prev_failure = "에이전트 실행 실패:\n" + result.output_tail + note
            continue

        try:
            report = read_report(report_path)
        except ReportError as e:
            prev_failure = f"report 오류: {e}" + note
            continue

        if report.blocked is not None:
            return _stop(ctx, n, start, "blocked", report.blocked["reason"])
        if report.plan_invalid is not None:
            pi = report.plan_invalid
            return _stop(
                ctx, n, start, "plan_invalid",
                f"{pi['reason']}\n계획이 놓친 것: {pi['what_plan_missed']}",
            )

        bad_paths = _violations(ctx, n, start)
        if ignore_bad or bad_paths:
            restore(root, start, bad_paths)
            violations = ignore_bad + bad_paths
            prev_failure = "건드리면 안 되는 파일: " + ", ".join(violations) + note
            continue

        check = run_stage(cfg, root, "step", prefix.with_suffix(".check.log"))
        if not check.ok:
            prev_failure = "체크 실패:\n" + tail(check.output) + note
            continue
        # 체크 실행 중에도 파일이 바뀔 수 있다(테스트 코드가 import 시점에 덮어쓰기).
        ignore_bad = ignore_rules.restore_changed(root)
        bad_paths = _violations(ctx, n, start)
        if ignore_bad or bad_paths:
            restore(root, start, bad_paths)
            violations = ignore_bad + bad_paths
            prev_failure = "체크 중 건드리면 안 되는 파일이 바뀌었습니다: " + ", ".join(violations) + note
            continue

        title = step_title(files, n)
        message = f"feat({files.task}): step {n}" + (f" — {title}" if title else "")
        return StepState(DONE, commit=commit_all(root, message))

    return _stop(ctx, n, start, "failed", prev_failure or "")


HOOK_NOTE = "참고: 하네스가 만드는 커밋에도 git hook(pre-commit 등)이 실행됩니다. hook 실패라면 hook을 확인하세요."


def _crashed(ctx: RunContext, n: int, start: str, error: Exception) -> StepState:
    """run_step 도중의 git/파일 오류. 다른 중단처럼 step 시작 지점으로 되돌린다."""
    detail = f"git/파일 오류: {error}"
    try:
        _stop(ctx, n, start, "failed", detail)
    except (GitError, OSError) as e:
        detail += f"\n정리 실패: {e} — 작업 트리를 직접 확인하세요"
    return StepState(STOPPED, "failed", detail)


def _refusal(root: Path, task: str, from_step: int | None, out) -> tuple[Config, TaskFiles, list[int]] | None:
    """시작 확인. 거부하면 이유를 출력하고 None."""
    files = TaskFiles(root, task)
    try:
        cfg = load_config(root)
        warning = version_warning(cfg)
        if warning:
            out(warning)
        if "{prompt_file}" not in cfg.agent_command:
            out("agent.command에 {prompt_file}이 없습니다. 설정을 확인하세요.")
            return None
        if not files.design.is_file():
            out(f"{files.design}이(가) 없습니다. 먼저 계획을 세우세요.")
            return None
        items = open_items(files.design.read_text(encoding="utf-8"))
        if items:
            out("design.md에 미결 사항이 남아 있습니다:\n" + "\n".join(items))
            return None
        steps = list_steps(files)
        if not steps:
            out(f"{files.steps_dir}에 step 파일이 없습니다.")
            return None
        if not is_clean(root):
            out("커밋되지 않은 변경이 있습니다. 먼저 커밋하세요.")
            return None
        if current_branch(root) != f"harness/{task}":
            out(f"브랜치가 harness/{task}이(가) 아닙니다 (현재 {current_branch(root)}).")
            return None
        if from_step is not None and from_step not in steps:
            out(f"--from {from_step}: 그런 step이 없습니다 (있는 step: {steps}).")
            return None
        rel = files.dir.relative_to(root).as_posix()
        for path in (f"{rel}/state.json", f"{rel}/state.json.x.tmp", f"{rel}/runs/x"):
            if not is_ignored(root, path):
                out(f".gitignore에 {rel}/state.json, {rel}/state.json.*, {rel}/runs/ 를 추가하고 커밋하세요.")
                return None
    except (ConfigError, TaskError, GitError) as e:
        out(str(e))
        return None
    return cfg, files, steps


def run_task(
    root: Path,
    task: str,
    from_step: int | None = None,
    out: Callable[[str], None] = print,
) -> int:
    checked = _refusal(root, task, from_step, out)
    if checked is None:
        return 2
    cfg, files, steps = checked
    try:
        state = load_state(files.state_path, steps)
    except TaskError as e:
        out(str(e))
        return 2
    if from_step is not None:
        if not revert(root, state.reset_from(from_step)):
            out("revert 충돌 — 직접 정리한 뒤 다시 실행하세요")
            return 1
        save_state(files.state_path, state)

    out(f"작업 {task}:")
    for n in steps:
        out(f"  step {n}: {step_title(files, n)} [{state.steps[n].status}]")

    ctx = RunContext(root, cfg, files, out)
    while (n := state.next_step()) is not None:
        start = head(root)
        crashed = False
        try:
            result = run_step(ctx, n, state)
        except (GitError, OSError) as e:
            result, crashed = _crashed(ctx, n, start, e), True
        state.steps[n] = result
        save_state(files.state_path, state)
        if result.status == STOPPED:
            out(f"step {n} 중단: {result.reason}\n{result.detail}\n로그: {files.runs_dir}")
            if crashed:
                out(HOOK_NOTE)
            return 1

    try:
        check = run_stage(cfg, root, "final", files.runs_dir / "final.check.log")
        if not check.ok:
            state.final = StepState(STOPPED, "final_failed", tail(check.output))
            save_state(files.state_path, state)
            out(f"final 체크 실패:\n{tail(check.output)}\n로그: {files.runs_dir / 'final.check.log'}")
            return 1
        if files.reports_dir.exists():
            reports = files.reports_dir.relative_to(root).as_posix()
            commit_paths(root, f"chore({task}): reports", [reports])
        leftover = sorted(p for _, p in changes_since(root, head(root)))
    except (GitError, OSError) as e:
        state.final = StepState(STOPPED, "failed", f"git/파일 오류: {e}")
        save_state(files.state_path, state)
        out(f"final 중단: git/파일 오류: {e}\n{HOOK_NOTE}\n작업 트리를 확인하세요.")
        return 1
    state.final = StepState(DONE)
    save_state(files.state_path, state)
    if leftover:
        out("커밋하지 않은 변경이 남아 있습니다(직접 확인하세요): " + ", ".join(leftover))
    out("모든 step과 final 체크를 통과했습니다. PR을 올리세요.")
    return 0
