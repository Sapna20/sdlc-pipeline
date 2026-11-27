"""End-to-end dry runs of the orchestrator with a fake Claude, one per scenario.

Proves the harness logic: stage order, gates, retries with feedback, routing failures back
to the developer, the attempt limit, the release gate and the run log / summary.
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "pipeline"))
import run  # noqa: E402

FAKE = f'"{sys.executable}" "{ROOT / "tests" / "fake_claude.py"}"'


def dry_run(scenario):
    project = Path(tempfile.mkdtemp()) / "proj"
    shutil.copytree(ROOT / "tests" / "fixtures" / "dryrun-project", project)
    os.environ["FAKE_SCENARIO"] = scenario
    code = run.main(["--project", str(project), "--claude-bin", FAKE, "--yes"])
    decision = json.loads((project / ".pipeline" / "decision.json").read_text())
    log = [json.loads(l) for l in (project / ".pipeline" / "run-log.jsonl").read_text().splitlines()]
    stages = [(e["stage"], e["attempt"], e["gate_passed"]) for e in log if e.get("event") == "stage"]
    return code, decision, stages, project


class DryRunTests(unittest.TestCase):
    def test_happy_path_ships(self):
        code, decision, stages, project = dry_run("happy")
        self.assertEqual((code, decision["decision"]), (0, "SHIP"))
        self.assertEqual([s[0] for s in stages], ["spec", "plan", "build", "test", "review"])
        self.assertTrue((project / ".claude" / "hooks" / "security_guard.py").exists(), "config synced")
        summary = (project / ".pipeline" / "run-summary.md").read_text()
        self.assertIn("Totals:", summary)
        self.assertIn("$0.0615", summary)

    def test_spec_gate_failure_is_retried_with_feedback(self):
        code, decision, stages, _ = dry_run("spec_retry")
        self.assertEqual(decision["decision"], "SHIP")
        self.assertEqual(stages[:2], [("spec", 1, False), ("spec", 2, True)])

    def test_failing_test_routes_back_to_developer(self):
        code, decision, stages, _ = dry_run("bug_then_fix")
        self.assertEqual(decision["decision"], "SHIP")
        names = [(s, a) for s, a, _ in stages]
        self.assertEqual(names, [("spec", 1), ("plan", 1), ("build", 1), ("test", 1),
                                 ("build", 2), ("test", 2), ("review", 1)])

    def test_blocking_review_routes_back_through_build_and_test(self):
        code, decision, stages, _ = dry_run("review_blocks")
        self.assertEqual(decision["decision"], "SHIP")
        self.assertEqual([s for s, _, _ in stages][-4:], ["review", "build", "test", "review"])

    def test_agent_process_failure_stops_immediately_without_retries(self):
        project = Path(tempfile.mkdtemp()) / "proj"
        shutil.copytree(ROOT / "tests" / "fixtures" / "dryrun-project", project)
        code = run.main(["--project", str(project), "--claude-bin", "definitely-not-a-real-claude-binary", "--yes"])
        decision = json.loads((project / ".pipeline" / "decision.json").read_text())
        self.assertEqual((code, decision["decision"]), (1, "BLOCK"))
        self.assertEqual(decision["attempts"]["spec"], 1)
        self.assertIn("agent process failed", decision["status"])

    def test_attempt_limit_stops_and_blocks(self):
        code, decision, stages, _ = dry_run("broken_build")
        self.assertEqual((code, decision["decision"]), (1, "BLOCK"))
        self.assertEqual([(s, a) for s, a, _ in stages if s == "build"], [("build", 1), ("build", 2), ("build", 3)])
        self.assertIn("a human must step in", decision["status"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
