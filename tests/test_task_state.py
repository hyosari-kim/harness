import pytest

from harness.state import DONE, PENDING, STOPPED, StepState, load_state, save_state
from harness.task import TaskError, TaskFiles, list_steps, open_items, step_title


def test_list_steps_numeric_order_and_filter(tmp_path):
    f = TaskFiles(tmp_path, "demo"); f.steps_dir.mkdir(parents=True)
    for name in ["step10.md", "step2.md", "step1.md", "notes.md", "step3.txt"]:
        (f.steps_dir / name).write_text("x")
    assert list_steps(f) == [1, 2, 10]
    (f.steps_dir / "step1.md").write_text("intro\n# 결제 모델\n", encoding="utf-8")
    assert step_title(f, 1) == "결제 모델" and step_title(f, 2) == ""


def test_task_files_paths(tmp_path):
    f = TaskFiles(tmp_path, "demo")
    assert f.dir == tmp_path / "work" / "demo"
    assert f.report_relpath(2) == "work/demo/reports/step2.json"
    assert f.report_path(2) == tmp_path / "work" / "demo" / "reports" / "step2.json"
    assert f.step_doc(2).name == "step2.md"


@pytest.mark.parametrize("body,expected", [
    ("", []), ("없음\n", []), ("- 없음\n", []), ("<!-- 비워 둘 것 -->\n", []),
    ("- 재시도 정책 미정\n", ["- 재시도 정책 미정"]),
])
def test_open_items(body, expected):
    text = f"# 설계\n## 경계\n내용\n## 미결 사항\n{body}## 다른 섹션\n- 이건 아님\n"
    assert open_items(text) == expected


def test_open_items_missing_section():
    with pytest.raises(TaskError, match="미결 사항"):
        open_items("# 설계\n## 목표\n")


def test_next_step_and_reset_from(tmp_path):
    p = tmp_path / "state.json"
    s = load_state(p, [1, 2, 3])
    s.steps[1] = StepState(DONE, commit="aaa"); s.steps[2] = StepState(DONE, commit=None)
    s.steps[3] = StepState(STOPPED, "failed", "boom")
    assert s.next_step() == 3
    save_state(p, s)
    s2 = load_state(p, [1, 2, 3])
    assert s2.steps[3].reason == "failed"
    assert s2.reset_from(1) == ["aaa"]
    assert all(st.status == PENDING for st in s2.steps.values()) and s2.final.status == PENDING


def test_reset_from_newest_first(tmp_path):
    s = load_state(tmp_path / "s.json", [1, 2, 3])
    for n, c in [(1, "a"), (2, "b"), (3, "c")]:
        s.steps[n] = StepState(DONE, commit=c)
    assert s.reset_from(2) == ["c", "b"]
    assert s.steps[1].status == DONE


def test_load_state_syncs_with_step_files(tmp_path):
    p = tmp_path / "state.json"
    s = load_state(p, [1, 2]); s.steps[1] = StepState(DONE, commit="aaa"); save_state(p, s)
    s2 = load_state(p, [1, 3])
    assert set(s2.steps) == {1, 3} and s2.steps[1].commit == "aaa" and s2.steps[3].status == PENDING


def test_load_state_corrupt(tmp_path):
    p = tmp_path / "state.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(TaskError, match="state.json"):
        load_state(p, [1])
