#!/usr/bin/env python3
"""A stand-in for `claude -p` used to test the orchestrator without calling a model.

It reads PIPELINE_STAGE and writes the files a real agent would write for the dry-run
fixture project, then prints a JSON result shaped like Claude Code's headless output.
FAKE_SCENARIO selects behaviour:
  happy             everything passes first time
  spec_retry        first spec contains 'TBD' -> spec gate fails -> retry succeeds
  bug_then_fix      first build accepts empty titles -> AC-2 test fails -> routed back to build
  review_blocks     first review has a High finding -> build -> test -> review again
  broken_build      build never compiles -> pipeline stops after max attempts
"""
import json
import os
import sys
from pathlib import Path

stage = os.environ.get("PIPELINE_STAGE", "")
scenario = os.environ.get("FAKE_SCENARIO", "happy")
root = Path.cwd()
pdir = root / ".pipeline"
state_file = pdir / "fake_state.json"
state = json.loads(state_file.read_text()) if state_file.exists() else {}
state[stage] = state.get(stage, 0) + 1
n = state[stage]
state_file.write_text(json.dumps(state))

SPEC = """# Spec: Task list

## Goal
A small task list library.

## Users
- Developers who need to store tasks in memory.

## Acceptance criteria
- **AC-1**: Create a task
  - Given an empty task list
  - When create_task("Buy milk") is called
  - Then a task with id 1 and title "Buy milk" is returned
- **AC-2**: Reject an empty title
  - Given an empty task list
  - When create_task("") is called
  - Then a ValueError is raised
- **AC-3**: Unknown task returns nothing
  - Given an empty task list
  - When get_task(99) is called
  - Then None is returned

## Out of scope
- Persistence

## Non-functional
- None beyond the stack defaults

## Assumptions
- {assumption}
"""

PLAN = """# Plan: Task list

## Tasks
- **T-1**: Task model and create
  - Files: app/tasks.py
  - ACs: AC-1, AC-2
  - Done when: create_task works and validates
- **T-2**: Lookup
  - Files: app/tasks.py
  - ACs: AC-3
  - Done when: get_task returns None for unknown ids
"""

CODE_OK = '''_tasks = {}

def create_task(title):
    if not title or not title.strip():
        raise ValueError("title is required")
    task_id = len(_tasks) + 1
    _tasks[task_id] = {"id": task_id, "title": title}
    return _tasks[task_id]

def get_task(task_id):
    return _tasks.get(task_id)

def reset():
    _tasks.clear()
'''
CODE_BUG = CODE_OK.replace('    if not title or not title.strip():\n        raise ValueError("title is required")\n', "")
CODE_BROKEN = "def create_task(title)\n    return None\n"

TESTS = '''import unittest
from app import tasks

class TaskAcceptance(unittest.TestCase):
    def setUp(self):
        tasks.reset()

    def ac1_creates_task(self):
        self.assertEqual(tasks.create_task("Buy milk"), {"id": 1, "title": "Buy milk"})

    def ac2_rejects_empty_title(self):
        with self.assertRaises(ValueError):
            tasks.create_task("")

    def ac3_unknown_task_returns_none(self):
        self.assertIsNone(tasks.get_task(99))
'''


def run_tests_and_report():
    import subprocess
    subprocess.run([sys.executable, "run_tests.py"], cwd=root, capture_output=True)
    import xml.etree.ElementTree as ET
    results = []
    tree = ET.parse(root / "reports" / "TEST-acceptance.xml").getroot()
    for i in (1, 2, 3):
        tc = [t for t in tree.iter("testcase") if t.get("name").startswith(f"ac{i}_")]
        ok = tc and all(t.find("failure") is None and t.find("error") is None for t in tc)
        results.append({"ac": f"AC-{i}", "tests": [t.get("name") for t in tc], "status": "pass" if ok else "fail"})
    (pdir / "test-report.json").write_text(json.dumps({"command": "python3 run_tests.py", "results": results}, indent=2))


if stage == "spec":
    assumption = "TBD" if scenario == "spec_retry" and n == 1 else "Ids start at 1"
    (pdir / "spec.md").write_text(SPEC.replace("{assumption}", assumption))
elif stage == "plan":
    (pdir / "plan.md").write_text(PLAN)
elif stage == "build":
    code = CODE_OK
    if scenario == "broken_build":
        code = CODE_BROKEN
    elif scenario == "bug_then_fix" and n == 1:
        code = CODE_BUG
    (root / "app" / "tasks.py").write_text(code)
    (pdir / "dev-notes.md").write_text("# Dev notes\n\n| AC | Files |\n|---|---|\n| AC-1 | app/tasks.py |\n"
                                        "| AC-2 | app/tasks.py |\n| AC-3 | app/tasks.py |\n")
elif stage == "test":
    (root / "tests" / "test_acceptance.py").write_text(TESTS)
    run_tests_and_report()
elif stage == "review":
    findings = []
    if scenario == "review_blocks" and n == 1:
        findings = [{"id": "R-1", "severity": "High", "file": "app/tasks.py", "line": 4,
                     "issue": "Whitespace-only titles are accepted (AC-2).", "fix": "Strip the title before checking."}]
    (pdir / "review.json").write_text(json.dumps({
        "verdict": "CHANGES_REQUESTED" if findings else "APPROVE",
        "acs_checked": ["AC-1", "AC-2", "AC-3"], "findings": findings}, indent=2))

print(json.dumps({
    "type": "result", "subtype": "success", "is_error": False, "result": f"fake {stage} attempt {n} done",
    "total_cost_usd": 0.0123, "duration_ms": 1500, "num_turns": 4, "session_id": f"fake-{stage}-{n}",
    "usage": {"input_tokens": 1200, "output_tokens": 300, "cache_read_input_tokens": 5000,
              "cache_creation_input_tokens": 800},
}))
