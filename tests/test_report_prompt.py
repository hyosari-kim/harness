import json
from importlib.resources import files

import pytest

from harness.prompt import build_prompt
from harness.report import Report, ReportError, read_report


def write(p, obj):
    p.write_text(json.dumps(obj))
    return p


def test_valid_minimal_report(tmp_path):
    r = read_report(write(tmp_path / "r.json", {"summary": "did it"}))
    assert r.decisions == [] and r.blocked is None


def test_valid_full_report(tmp_path):
    r = read_report(write(tmp_path / "r.json", {
        "summary": "s", "decisions": ["a"], "notes_for_next": ["b"],
        "blocked": None,
        "plan_invalid": {"reason": "r", "what_plan_missed": "m"}}))
    assert r.notes_for_next == ["b"] and r.plan_invalid["what_plan_missed"] == "m"


@pytest.mark.parametrize("obj,field", [
    ({"summary": ""}, "summary"),
    ({"summary": 3}, "summary"),
    ({"summary": "s", "decisions": "x"}, "decisions"),
    ({"summary": "s", "notes_for_next": [1]}, "notes_for_next"),
    ({"summary": "s", "blocked": {}}, "blocked"),
    ({"summary": "s", "plan_invalid": {"reason": "r"}}, "plan_invalid"),
    ({"summary": "s", "blocked": {"reason": "a"},
      "plan_invalid": {"reason": "r", "what_plan_missed": "m"}}, "blocked"),
])
def test_invalid_reports(tmp_path, obj, field):
    with pytest.raises(ReportError, match=field):
        read_report(write(tmp_path / "r.json", obj))


def test_missing_or_not_json(tmp_path):
    with pytest.raises(ReportError):
        read_report(tmp_path / "none.json")
    (tmp_path / "bad.json").write_text("{")
    with pytest.raises(ReportError):
        read_report(tmp_path / "bad.json")


def test_non_utf8_is_report_error(tmp_path):
    (tmp_path / "x.json").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(ReportError):
        read_report(tmp_path / "x.json")


def test_prompt_order_and_substitution():
    prev = [(1, Report("made model", ["use uuid"], ["watch nulls"], None, None))]
    p = build_prompt("demo", 2, "# STEP DOC", "work/demo/reports/step2.json", prev, "FAILED: x")
    assert "work/demo/reports/step2.json" in p and "{report_path}" not in p
    assert p.index("# STEP DOC") < p.index("made model") < p.index("FAILED: x")
    assert "use uuid" in p and "watch nulls" in p
    assert "step 2" in p and "{step}" not in p and "{task}" not in p


def test_prompt_without_retry_has_no_failure_section():
    assert "FAILED" not in build_prompt("demo", 1, "doc", "r.json", [], None)


def test_template_is_package_data():
    assert (files("harness") / "templates/role_prompt.md").read_text(encoding="utf-8")


def test_report_path_is_directory_is_report_error(tmp_path):
    (tmp_path / "r.json").mkdir()
    with pytest.raises(ReportError):
        read_report(tmp_path / "r.json")


def test_prompt_lists_guarded_paths_and_test_patterns():
    p = build_prompt("demo", 1, "doc", "work/demo/reports/step1.json", [], None,
                     guarded_paths=["tests/guarded/**", "**/conftest.py"], test_patterns=["tests/**"])
    assert "- `tests/guarded/**`" in p and "- `**/conftest.py`" in p and "- `tests/**`" in p
    assert "{guarded_paths}" not in p and "{test_patterns}" not in p
    assert ".harness/workflow.md" in p and "work/demo/" in p


def test_prompt_without_paths_has_no_placeholders():
    p = build_prompt("demo", 1, "doc", "r.json", [], None)
    assert "{guarded_paths}" not in p and "{test_patterns}" not in p
