"""Deterministic quality gates. Each gate checks one stage's output and returns a GateResult.

Gates never trust an agent's own claims: the build and test gates re-run the commands,
the test gate reads the real JUnit XML, and every gate checks the output file was written
during this stage (not left over from an earlier run).
"""
import glob
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

sys.dont_write_bytecode = True
HOOKS_DIR = Path(__file__).resolve().parents[1] / ".claude" / "hooks"
sys.path.insert(0, str(HOOKS_DIR))
import run_check  # noqa: E402
from patterns import find_secret_values  # noqa: E402

PLACEHOLDER = re.compile(r"(?i)\b(TBD|TODO|FIXME)\b|\?\?\?|lorem ipsum")
AC_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?AC-(\d+)(?:\*\*)?\s*[:.\-–]", re.M)
TASK_LINE = re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?T-(\d+)(?:\*\*)?\s*[:.\-–]", re.M)
AC_REF = re.compile(r"\bAC-(\d+)\b")
AC_TEST_NAME = re.compile(r"(?i)^ac(\d+)_")
SKIP_DIRS = {".git", ".pipeline", ".claude", "target", "build", "node_modules", ".idea", ".gradle", "out"}
SEVERITIES = {"Critical", "High", "Medium", "Low"}
BLOCKING = {"Critical", "High"}


@dataclass
class GateResult:
    stage: str
    passed: bool
    reasons: list = field(default_factory=list)
    kind: str = ""          # why it failed: routes the retry (see run.py)
    details: dict = field(default_factory=dict)

    def feedback(self):
        lines = [f"The {self.stage} gate FAILED ({self.kind}). Fix every item:"]
        lines += [f"- {r}" for r in self.reasons]
        if self.details.get("check_output"):
            lines += ["", "Command output (truncated):", "```", self.details["check_output"][-4000:], "```"]
        return "\n".join(lines)


def _fresh(path, since):
    return path.exists() and (since is None or path.stat().st_mtime >= since - 1)


def section(text, title):
    m = re.search(rf"^##\s+{re.escape(title)}\s*$(.*?)(?=^##\s|\Z)", text, re.M | re.S | re.I)
    return m.group(1) if m else None


def blocks(text, line_re):
    """Split text into {number: block_text} at lines matching line_re."""
    marks = [(int(m.group(1)), m.start()) for m in line_re.finditer(text)]
    out = {}
    for i, (num, start) in enumerate(marks):
        end = marks[i + 1][1] if i + 1 < len(marks) else len(text)
        out.setdefault(num, "")
        out[num] += text[start:end]
    return out, [n for n, _ in marks]


def spec_acs(project):
    spec = Path(project) / ".pipeline" / "spec.md"
    if not spec.exists():
        return []
    body = section(spec.read_text(encoding="utf-8"), "Acceptance criteria") or ""
    return sorted(set(int(n) for n in AC_LINE.findall(body)))


# ---------------------------------------------------------------- spec / plan

def gate_spec(project, pcfg=None, since=None):
    path = Path(project) / ".pipeline" / "spec.md"
    if not _fresh(path, since):
        return GateResult("spec", False, ["spec.md was not written in this stage"], "missing_output")
    text = path.read_text(encoding="utf-8")
    reasons = []
    for title in ("Goal", "Users", "Acceptance criteria", "Out of scope", "Assumptions"):
        if section(text, title) is None:
            reasons.append(f"missing section '## {title}'")
    acs_text = section(text, "Acceptance criteria") or ""
    ac_blocks, order = blocks(acs_text, AC_LINE)
    if not order:
        reasons.append("no acceptance criteria (expected lines like '- **AC-1**: ...')")
    else:
        if len(order) != len(set(order)):
            reasons.append(f"duplicate AC numbers: {order}")
        if sorted(set(order)) != list(range(1, max(order) + 1)):
            reasons.append(f"AC numbers must be AC-1..AC-{max(order)} with no gaps, found {sorted(set(order))}")
        for n, b in ac_blocks.items():
            missing = [w for w in ("Given", "When", "Then") if not re.search(rf"(?i)\b{w}\b", b)]
            if missing:
                reasons.append(f"AC-{n} is missing {', '.join(missing)}")
    for m in PLACEHOLDER.finditer(text):
        reasons.append(f"placeholder text '{m.group(0)}' is not allowed")
        break
    return GateResult("spec", not reasons, reasons, "" if not reasons else "invalid_spec",
                      {"acs": sorted(set(order))})


def gate_plan(project, pcfg=None, since=None):
    path = Path(project) / ".pipeline" / "plan.md"
    if not _fresh(path, since):
        return GateResult("plan", False, ["plan.md was not written in this stage"], "missing_output")
    text = path.read_text(encoding="utf-8")
    acs = set(spec_acs(project))
    task_blocks, order = blocks(text, TASK_LINE)
    reasons, covered = [], set()
    if not order:
        reasons.append("no tasks (expected lines like '- **T-1**: ...')")
    for n, b in task_blocks.items():
        if not re.search(r"(?i)\bFiles:", b):
            reasons.append(f"T-{n} has no 'Files:' line")
        if not re.search(r"(?i)\bACs:", b):
            reasons.append(f"T-{n} has no 'ACs:' line")
        refs = set(int(x) for x in AC_REF.findall(b))
        unknown = refs - acs
        if unknown:
            reasons.append(f"T-{n} references unknown ACs: {sorted('AC-%d' % u for u in unknown)}")
        covered |= refs & acs
    uncovered = sorted(acs - covered)
    if uncovered:
        reasons.append(f"ACs not covered by any task: {['AC-%d' % u for u in uncovered]}")
    return GateResult("plan", not reasons, reasons, "" if not reasons else "invalid_plan",
                      {"tasks": len(order), "acs": sorted(acs)})


# ---------------------------------------------------------------- build

def scan_secrets(project):
    hits = []
    for path in Path(project).rglob("*"):
        rel = path.relative_to(project)
        if any(part in SKIP_DIRS for part in rel.parts) or not path.is_file():
            continue
        if path.stat().st_size > 1_000_000 or path.name in (".env.example", ".env.sample"):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for label, preview in find_secret_values(text):
            hits.append(f"{rel.as_posix()}: {label} ({preview})")
    return hits


def gate_build(project, pcfg, since=None):
    project = Path(project)
    reasons, details = [], {}
    code, summary, log = run_check.run(pcfg["build_cmd"], cwd=project, timeout=pcfg.get("build_timeout_s", 1200))
    details["build_exit"], details["build_log"] = code, str(log)
    if code != 0:
        reasons.append(f"build command failed (exit {code}): {pcfg['build_cmd']}")
        details["check_output"] = summary
    secrets = scan_secrets(project)
    if secrets:
        reasons += [f"secret in code: {s}" for s in secrets[:10]]
    notes = project / ".pipeline" / "dev-notes.md"
    if not _fresh(notes, since):
        reasons.append("dev-notes.md was not written in this stage")
    else:
        mapped = set(int(x) for x in AC_REF.findall(notes.read_text(encoding="utf-8")))
        missing = sorted(set(spec_acs(project)) - mapped)
        if missing:
            reasons.append(f"dev-notes.md AC map is missing {['AC-%d' % m for m in missing]}")
    kind = "build_failed" if code != 0 else ("secrets" if secrets else ("incomplete_notes" if reasons else ""))
    return GateResult("build", not reasons, reasons, kind, details)


# ---------------------------------------------------------------- test

def junit_cases(project, pattern, since):
    cases = []
    for f in sorted(glob.glob(str(Path(project) / pattern), recursive=True)):
        if since is not None and Path(f).stat().st_mtime < since - 1:
            continue
        try:
            root = ET.parse(f).getroot()
        except ET.ParseError:
            continue
        for tc in root.iter("testcase"):
            status = "pass"
            if tc.find("failure") is not None or tc.find("error") is not None:
                status = "fail"
            elif tc.find("skipped") is not None:
                status = "skipped"
            cases.append({"name": tc.get("name", ""), "class": tc.get("classname", ""), "status": status})
    return cases


def gate_test(project, pcfg, since=None):
    project = Path(project)
    acs = spec_acs(project)
    run_start = time.time()
    code, summary, log = run_check.run(pcfg["test_cmd"], cwd=project, timeout=pcfg.get("test_timeout_s", 1800))
    cases = junit_cases(project, pcfg["test_reports_glob"], run_start)
    details = {"test_exit": code, "test_log": str(log), "tests": len(cases)}
    failing = [c for c in cases if c["status"] == "fail"]
    by_ac = {}
    for c in cases:
        m = AC_TEST_NAME.match(c["name"])
        if m:
            by_ac.setdefault(int(m.group(1)), []).append(c)
    missing = [a for a in acs if a not in by_ac]
    not_passing = [a for a in acs if a in by_ac and not any(c["status"] == "pass" for c in by_ac[a])]
    details.update({"failing": [f"{c['class']}.{c['name']}" for c in failing], "acs_missing_tests": missing,
                    "acs_not_passing": not_passing})

    reasons = []
    if not cases:
        reasons.append(f"no JUnit results found at '{pcfg['test_reports_glob']}' after running '{pcfg['test_cmd']}'")
    if code != 0 or failing:
        reasons.append(f"test command exit {code}; failing tests: {details['failing'][:15]}")
        details["check_output"] = summary
    if missing:
        reasons.append(f"ACs with no test named ac<n>_...: {['AC-%d' % a for a in missing]}")
    if not_passing:
        reasons.append(f"ACs whose tests do not pass: {['AC-%d' % a for a in not_passing]}")

    report_path = project / ".pipeline" / "test-report.json"
    report_issue = None
    if not _fresh(report_path, since):
        report_issue = "test-report.json was not written in this stage"
    else:
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
            reported = {r.get("ac"): r.get("status") for r in report.get("results", [])}
            for a in acs:
                actual = "pass" if a in by_ac and a not in not_passing else "fail"
                claimed = reported.get(f"AC-{a}")
                if claimed is None:
                    report_issue = f"test-report.json has no entry for AC-{a}"
                    break
                if claimed != actual:
                    report_issue = f"test-report.json says AC-{a} is '{claimed}' but JUnit results say '{actual}'"
                    break
        except (json.JSONDecodeError, AttributeError):
            report_issue = "test-report.json is not valid JSON in the expected format"
    if report_issue:
        reasons.append(report_issue)

    if not reasons:
        kind = ""
    elif failing or not_passing or (code != 0 and cases):
        kind = "failing_tests"      # code is wrong → developer
    else:
        kind = "missing_tests"      # tests or report incomplete → tester
    return GateResult("test", not reasons, reasons, kind, details)


# ---------------------------------------------------------------- review

def gate_review(project, pcfg=None, since=None):
    path = Path(project) / ".pipeline" / "review.json"
    if not _fresh(path, since):
        return GateResult("review", False, ["review.json was not written in this stage"], "invalid_review")
    try:
        review = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return GateResult("review", False, ["review.json is not valid JSON"], "invalid_review")
    reasons = []
    findings = review.get("findings", [])
    if not isinstance(findings, list):
        return GateResult("review", False, ["'findings' must be a list"], "invalid_review")
    for f in findings:
        if f.get("severity") not in SEVERITIES:
            reasons.append(f"finding {f.get('id')} has invalid severity '{f.get('severity')}'")
        if not f.get("file") or not f.get("fix"):
            reasons.append(f"finding {f.get('id')} needs a 'file' and a concrete 'fix'")
    checked = set(int(x) for x in AC_REF.findall(" ".join(review.get("acs_checked", []))))
    unchecked = sorted(set(spec_acs(project)) - checked)
    if unchecked:
        reasons.append(f"review did not check {['AC-%d' % a for a in unchecked]}")
    if reasons:
        return GateResult("review", False, reasons, "invalid_review")

    blocking = [f for f in findings if f.get("severity") in BLOCKING]
    if review.get("verdict") == "APPROVE" and blocking:
        reasons.append("verdict is APPROVE but there are Critical/High findings; treating as CHANGES_REQUESTED")
    if blocking:
        reasons += [f"[{f['severity']}] {f.get('file')}:{f.get('line', '?')}: {f.get('issue')} -> Fix: {f.get('fix')}"
                    for f in blocking]
        return GateResult("review", False, reasons, "blocking_findings",
                          {"blocking": len(blocking), "findings": len(findings)})
    return GateResult("review", True, [], "", {"blocking": 0, "findings": len(findings)})


GATES = {"spec": gate_spec, "plan": gate_plan, "build": gate_build, "test": gate_test, "review": gate_review}


def release_gate(project, pcfg):
    """Final SHIP/BLOCK decision. Re-verifies build and tests on the final code instead of
    trusting earlier stage results, and requires a clean review."""
    results = [gate_build(project, pcfg), gate_test(project, pcfg), gate_review(project, pcfg)]
    blockers = [f"{r.stage}: {reason}" for r in results for reason in r.reasons]
    decision = {
        "decision": "SHIP" if not blockers else "BLOCK",
        "checks": {r.stage: "pass" if r.passed else "fail" for r in results},
        "blockers": blockers,
        "acs": spec_acs(project),
        "tests": results[1].details.get("tests"),
        "review_findings": results[2].details.get("findings"),
    }
    return decision
