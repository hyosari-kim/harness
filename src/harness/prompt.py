from importlib.resources import files

from harness.report import Report


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) if items else "- (없음)"


def _code_bullets(items: list[str]) -> str:
    return _bullets([f"`{i}`" for i in items])


def _role_prompt(
    task: str, step: int, report_path: str, guarded_paths: list[str], test_patterns: list[str]
) -> str:
    text = (files("harness") / "templates/role_prompt.md").read_text(encoding="utf-8")
    return (
        text.replace("{task}", task)
        .replace("{step}", str(step))
        .replace("{report_path}", report_path)
        .replace("{guarded_paths}", _code_bullets(guarded_paths))
        .replace("{test_patterns}", _code_bullets(test_patterns))
    )


def build_prompt(
    task: str,
    step: int,
    step_doc: str,
    report_path: str,
    prev_reports: list[tuple[int, Report]],
    prev_failure: str | None,
    *,
    guarded_paths: list[str] = [],
    test_patterns: list[str] = [],
) -> str:
    parts = [_role_prompt(task, step, report_path, guarded_paths, test_patterns), step_doc]
    if prev_reports:
        lines = ["# 이전 step 보고"]
        for n, r in prev_reports:
            lines += [
                f"## step {n}",
                f"summary: {r.summary}",
                "decisions:",
                _bullets(r.decisions),
                "notes_for_next:",
                _bullets(r.notes_for_next),
            ]
        parts.append("\n".join(lines))
    if prev_failure is not None:
        parts.append("# 직전 시도 실패\n\n" + prev_failure)
    return "\n\n".join(parts) + "\n"
