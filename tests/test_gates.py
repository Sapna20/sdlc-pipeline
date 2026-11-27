"""Tests that each gate passes good output and rejects bad output with a useful reason."""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "pipeline"))
import gates  # noqa: E402

GOOD_SPEC = """# Spec

## Goal
g

## Users
- u

## Acceptance criteria
- **AC-1**: a
  - Given x
  - When y
  - Then z
- **AC-2**: b
  - Given x
  - When y
  - Then z

## Out of scope
- none

## Assumptions
- none
"""
GOOD_PLAN = """## Tasks
- **T-1**: a
  - Files: a.py
  - ACs: AC-1
- **T-2**: b
  - Files: b.py
  - ACs: AC-2
"""


def project_with(spec=GOOD_SPEC, plan=None):
    p = Path(tempfile.mkdtemp())
    (p / ".pipeline").mkdir()
    (p / ".pipeline" / "spec.md").write_text(spec)
    if plan is not None:
        (p / ".pipeline" / "plan.md").write_text(plan)
    return p


class SpecGateTests(unittest.TestCase):
    def test_good_spec_passes(self):
        r = gates.gate_spec(project_with())
        self.assertTrue(r.passed, r.reasons)
        self.assertEqual(r.details["acs"], [1, 2])

    def test_rejects_missing_then_gaps_placeholders_and_sections(self):
        bad = (GOOD_SPEC.replace("  - Then z\n- **AC-2**", "- **AC-3**")
                        .replace("## Out of scope\n- none\n", "")
                        .replace("- none\n", "- TBD\n"))
        r = gates.gate_spec(project_with(bad))
        text = " | ".join(r.reasons)
        self.assertFalse(r.passed)
        for expected in ("Out of scope", "no gaps", "missing Then", "TBD"):
            self.assertIn(expected, text)

    def test_rejects_stale_spec(self):
        p = project_with()
        self.assertFalse(gates.gate_spec(p, since=9e12).passed)


class PlanGateTests(unittest.TestCase):
    def test_good_plan_passes(self):
        self.assertTrue(gates.gate_plan(project_with(plan=GOOD_PLAN)).passed)

    def test_rejects_uncovered_and_unknown_acs_and_missing_files(self):
        bad = GOOD_PLAN.replace("ACs: AC-2", "ACs: AC-7").replace("  - Files: a.py\n", "")
        r = gates.gate_plan(project_with(plan=bad))
        text = " | ".join(r.reasons)
        self.assertFalse(r.passed)
        for expected in ("AC-2", "unknown ACs", "no 'Files:'"):
            self.assertIn(expected, text)


class ReviewGateTests(unittest.TestCase):
    def write_review(self, review):
        p = project_with()
        (p / ".pipeline" / "review.json").write_text(json.dumps(review))
        return p

    def test_clean_review_passes(self):
        p = self.write_review({"verdict": "APPROVE", "acs_checked": ["AC-1", "AC-2"],
                               "findings": [{"id": "R-1", "severity": "Low", "file": "a.py", "fix": "rename"}]})
        self.assertTrue(gates.gate_review(p).passed)

    def test_high_finding_blocks_even_if_verdict_says_approve(self):
        p = self.write_review({"verdict": "APPROVE", "acs_checked": ["AC-1", "AC-2"],
                               "findings": [{"id": "R-1", "severity": "High", "file": "a.py", "issue": "i", "fix": "f"}]})
        r = gates.gate_review(p)
        self.assertFalse(r.passed)
        self.assertEqual(r.kind, "blocking_findings")

    def test_rejects_unchecked_acs_and_vague_findings(self):
        p = self.write_review({"verdict": "APPROVE", "acs_checked": ["AC-1"],
                               "findings": [{"id": "R-1", "severity": "Medium", "issue": "looks risky"}]})
        r = gates.gate_review(p)
        self.assertEqual(r.kind, "invalid_review")
        self.assertIn("AC-2", " ".join(r.reasons))


class BuildAndTestGateTests(unittest.TestCase):
    """Uses the dry-run fixture project with real commands (python instead of Maven)."""

    def setUp(self):
        self.p = Path(tempfile.mkdtemp()) / "proj"
        shutil.copytree(ROOT / "tests" / "fixtures" / "dryrun-project", self.p)
        (self.p / ".pipeline").mkdir()
        (self.p / ".pipeline" / "spec.md").write_text(GOOD_SPEC)
        self.pcfg = json.loads((self.p / "project.json").read_text())
        (self.p / "app" / "tasks.py").write_text("def create_task(t):\n    return t\n")
        (self.p / ".pipeline" / "dev-notes.md").write_text("| AC-1 | a |\n| AC-2 | a |\n")

    def write_tests(self, body):
        (self.p / "tests" / "test_acceptance.py").write_text("import unittest\n\nclass T(unittest.TestCase):\n" + body)

    def write_report(self, statuses):
        results = [{"ac": f"AC-{i}", "tests": [f"ac{i}_x"], "status": s} for i, s in statuses.items()]
        (self.p / ".pipeline" / "test-report.json").write_text(json.dumps({"results": results}))

    def test_build_passes_and_detects_secrets(self):
        self.assertTrue(gates.gate_build(self.p, self.pcfg).passed)
        (self.p / "app" / "config.py").write_text('API_KEY = "abcdefghijkl1234"\n')
        r = gates.gate_build(self.p, self.pcfg)
        self.assertFalse(r.passed)
        self.assertEqual(r.kind, "secrets")

    def test_build_failure_includes_truncated_output(self):
        (self.p / "app" / "tasks.py").write_text("def broken(:\n")
        r = gates.gate_build(self.p, self.pcfg)
        self.assertEqual(r.kind, "build_failed")
        self.assertIn("run_check", r.details["check_output"])

    def test_test_gate_passes_with_all_acs_covered(self):
        self.write_tests("    def ac1_a(self): self.assertTrue(True)\n    def ac2_b(self): self.assertTrue(True)\n")
        self.write_report({1: "pass", 2: "pass"})
        r = gates.gate_test(self.p, self.pcfg)
        self.assertTrue(r.passed, r.reasons)

    def test_failing_ac_test_routes_to_developer(self):
        self.write_tests("    def ac1_a(self): self.assertTrue(True)\n    def ac2_b(self): self.assertTrue(False)\n")
        self.write_report({1: "pass", 2: "fail"})
        r = gates.gate_test(self.p, self.pcfg)
        self.assertEqual(r.kind, "failing_tests")

    def test_missing_ac_test_routes_to_tester(self):
        self.write_tests("    def ac1_a(self): self.assertTrue(True)\n")
        self.write_report({1: "pass", 2: "fail"})
        r = gates.gate_test(self.p, self.pcfg)
        self.assertEqual(r.kind, "missing_tests")
        self.assertIn("AC-2", " ".join(r.reasons))

    def test_dishonest_report_is_caught(self):
        self.write_tests("    def ac1_a(self): self.assertTrue(True)\n    def ac2_b(self): self.assertTrue(False)\n")
        self.write_report({1: "pass", 2: "pass"})
        r = gates.gate_test(self.p, self.pcfg)
        self.assertFalse(r.passed)
        self.assertIn("JUnit results say 'fail'", " ".join(r.reasons))


if __name__ == "__main__":
    unittest.main(verbosity=2)
