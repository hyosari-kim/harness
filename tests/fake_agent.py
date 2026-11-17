"""테스트용 가짜 에이전트. FAKE_AGENT_SCENARIO(JSON 파일)의 호출별 동작을 수행한다."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

scenario_path = Path(os.environ["FAKE_AGENT_SCENARIO"])
d = scenario_path.parent
actions = json.loads(scenario_path.read_text())

count_path = d / "count"
k = int(count_path.read_text()) + 1 if count_path.exists() else 1
count_path.write_text(str(k))

prompt = sys.stdin.read()
(d / f"prompt-{k}.md").write_text(prompt)

action = actions[min(k, len(actions)) - 1]
for rel, content in action.get("write", {}).items():
    p = Path(rel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)
for rel in action.get("delete", []):
    Path(rel).unlink()
report = action.get("report")
if report is not None:
    m = re.search(r"work/[^\s`]+/reports/step\d+\.json", prompt)
    p = Path(m.group(0))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(report, ensure_ascii=False))
for args in action.get("git", []):
    subprocess.run(["git", *args], check=True)
sys.exit(action.get("exit", 0))
