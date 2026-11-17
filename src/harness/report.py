import json
from dataclasses import dataclass
from pathlib import Path


class ReportError(Exception):
    pass


@dataclass
class Report:
    summary: str
    decisions: list[str]
    notes_for_next: list[str]
    blocked: dict | None
    plan_invalid: dict | None


def _nonempty_str(v) -> bool:
    return isinstance(v, str) and v != ""


def _str_list(obj: dict, field: str) -> list[str]:
    v = obj.get(field, [])
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        raise ReportError(f"{field}: must be a list of strings")
    return v


def read_report(path: Path) -> Report:
    try:
        obj = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReportError(f"report not found: {path}")
    except OSError as e:
        raise ReportError(f"report cannot be read: {e}")
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ReportError(f"report is not valid JSON: {e}")
    if not isinstance(obj, dict):
        raise ReportError("report must be a JSON object")
    if not _nonempty_str(obj.get("summary")):
        raise ReportError("summary: must be a non-empty string")
    decisions = _str_list(obj, "decisions")
    notes = _str_list(obj, "notes_for_next")
    blocked = obj.get("blocked")
    if blocked is not None and not (
        isinstance(blocked, dict) and _nonempty_str(blocked.get("reason"))
    ):
        raise ReportError('blocked: must be {"reason": non-empty string} or null')
    plan_invalid = obj.get("plan_invalid")
    if plan_invalid is not None and not (
        isinstance(plan_invalid, dict)
        and isinstance(plan_invalid.get("reason"), str)
        and isinstance(plan_invalid.get("what_plan_missed"), str)
    ):
        raise ReportError("plan_invalid: must be {reason, what_plan_missed} strings or null")
    if blocked is not None and plan_invalid is not None:
        raise ReportError("blocked and plan_invalid cannot both be set")
    return Report(obj["summary"], decisions, notes, blocked, plan_invalid)
