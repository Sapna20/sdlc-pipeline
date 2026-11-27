#!/usr/bin/env python3
"""Orchestrator: requirement.md -> spec -> plan -> build -> test -> review -> release decision.

  python3 pipeline/run.py --project ../task-tracker
  python3 pipeline/run.py --project ../task-tracker --from build      # resume at a stage
  python3 pipeline/run.py --project <dir> --claude-bin "python3 tests/fake_claude.py" --yes   # dry run

How it works
- The script, not the model, decides the order of stages (a deterministic harness).
- Each stage is one isolated headless Claude Code session (`claude -p`) with its own model,
  tool allowlist and role prompt (from .claude/agents/<agent>.md), so no stage inherits
  another stage's context. Stages hand over work only through files in .pipeline/.
- After every stage a deterministic gate (gates.py) checks the output. On failure the stage
  is retried with the gate's reasons as feedback, or the work is routed back to the
  developer (failing tests, blocking review findings). Each stage gets at most
  max_attempts_per_stage tries; then the run stops and asks for a human.
- Every attempt's cost, tokens, turns, duration and gate result go to .pipeline/run-log.jsonl.
"""
import argparse
import json
import os
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
import gates  # noqa: E402
from claude_runner import run_claude  # noqa: E402
from report import write_summary  # noqa: E402

STAGES = ["spec", "plan", "build", "test", "review"]
MANAGED = ["agents", "skills", "hooks", "settings.json"]


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_frontmatter(path):
    """Minimal YAML-frontmatter reader for agent files (key: value and '- item' lists)."""
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return {}, text
    _, fm, body = text.split("---", 2)
    meta, key = {}, None
    for line in fm.strip().splitlines():
        if line.strip().startswith("- ") and key:
            meta.setdefault(key, []).append(line.strip()[2:].strip())
        elif ":" in line:
            key, val = line.split(":", 1)
            key, val = key.strip(), val.strip()
            meta[key] = val if val else []
    return meta, body.strip()


def sync_config(project):
    """Install the pipeline's agents, skills, hooks and settings into the target project,
    so the hooks run with $CLAUDE_PROJECT_DIR pointing at the project."""
    dest = project / ".claude"
    dest.mkdir(exist_ok=True)
    for name in MANAGED:
        src, dst = ROOT / ".claude" / name, dest / name
        if dst.is_dir():
            shutil.rmtree(dst)
        elif dst.exists():
            dst.unlink()
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, dst)
    (dest / "MANAGED_BY_SDLC_PIPELINE.txt").write_text(
        "agents/, skills/, hooks/ and settings.json are copied from sdlc-pipeline on every run.\n"
        "Edit them in the sdlc-pipeline repo, not here.\n", encoding="utf-8")


def log_line(project, entry):
    with open(project / ".pipeline" / "run-log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def build_prompts(stage, attempt, feedback, scfg, pcfg):
    common = (ROOT / "pipeline" / "prompts" / "_common.md").read_text(encoding="utf-8")
    task = (ROOT / "pipeline" / "prompts" / f"{stage}.md").read_text(encoding="utf-8")
    task = (task.replace("{{attempt}}", str(attempt))
                .replace("{{build_cmd}}", pcfg.get("build_cmd", ""))
                .replace("{{test_cmd}}", pcfg.get("test_cmd", ""))
                .replace("{{feedback}}", f"## Feedback from the previous attempt\n{feedback}" if feedback else ""))
    system, model = common, scfg.get("model", "sonnet")
    if scfg.get("agent"):
        meta, body = read_frontmatter(ROOT / ".claude" / "agents" / f"{scfg['agent']}.md")
        model = scfg.get("model") or meta.get("model", model)
        system = f"{body}\n\n{common}"
        skills = meta.get("skills") or []
        if skills:
            task += f"\n\nUse these skills: {', '.join(skills)}."
    return task, system, model


def human_checkpoint(project, stage, run_id, auto_yes):
    if auto_yes or not sys.stdin.isatty():
        log_line(project, {"ts": now(), "run_id": run_id, "event": "checkpoint", "stage": stage, "result": "auto-approved"})
        return True
    print(f"\n=== HUMAN CHECKPOINT: review .pipeline/{stage}.md ===")
    ans = input("[Enter] approve · [e] I edited it, re-check · [s] stop: ").strip().lower()
    if ans == "s":
        log_line(project, {"ts": now(), "run_id": run_id, "event": "checkpoint", "stage": stage, "result": "stopped"})
        return False
    if ans == "e":
        with open(project / ".pipeline" / "interventions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now(), "run_id": run_id, "stage": stage, "kind": "approval-edit",
                                "minutes": None, "caused_by": "pipeline",
                                "note": f"Human edited {stage} output at checkpoint"}) + "\n")
        result = gates.GATES[stage](project, None)
        if not result.passed:
            print("Your edit fails the gate:\n" + result.feedback())
            return human_checkpoint(project, stage, run_id, auto_yes)
    log_line(project, {"ts": now(), "run_id": run_id, "event": "checkpoint", "stage": stage, "result": "approved"})
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the agentic SDLC pipeline on a project folder")
    ap.add_argument("--project", required=True, help="folder containing requirement.md and project.json")
    ap.add_argument("--from", dest="start", choices=STAGES, default="spec")
    ap.add_argument("--claude-bin", default="claude")
    ap.add_argument("--yes", action="store_true", help="auto-approve human checkpoints")
    args = ap.parse_args(argv)

    cfg = json.loads((ROOT / "pipeline" / "config.json").read_text(encoding="utf-8"))
    project = Path(args.project).resolve()
    for required in ("requirement.md", "project.json"):
        if not (project / required).exists():
            print(f"error: {project / required} not found", file=sys.stderr)
            return 2
    pcfg = json.loads((project / "project.json").read_text(encoding="utf-8"))
    (project / ".pipeline" / "logs").mkdir(parents=True, exist_ok=True)
    sync_config(project)

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
    log_line(project, {"ts": now(), "run_id": run_id, "event": "run_start", "from": args.start,
                       "project": pcfg.get("name"), "claude_bin": args.claude_bin})
    print(f"Run {run_id} on {project.name}, starting at '{args.start}'")

    attempts = {s: 0 for s in STAGES}
    feedback = {}
    i = STAGES.index(args.start)
    status = "completed"
    while i < len(STAGES):
        stage = STAGES[i]
        if attempts[stage] >= cfg["max_attempts_per_stage"]:
            status = f"stopped: '{stage}' failed {attempts[stage]} times; a human must step in"
            break
        attempts[stage] += 1
        scfg = cfg["stages"][stage]
        prompt, system, model = build_prompts(stage, attempts[stage], feedback.pop(stage, ""), scfg, pcfg)
        env = dict(os.environ, PIPELINE_STAGE=stage, PIPELINE_ATTEMPT=str(attempts[stage]), PIPELINE_RUN_ID=run_id)
        print(f"\n▶ {stage} (attempt {attempts[stage]}, model {model}) ...", flush=True)

        stage_start = time.time()
        metrics = run_claude(args.claude_bin, prompt, system, model, scfg["tools"], project, env,
                             scfg["timeout_s"], cfg["permission_mode"])
        if metrics["exit_code"] != 0 and not metrics.get("session_id"):
            # The agent process itself failed (not installed, not logged in, bad path, usage limit...).
            # Retrying won't help and would waste attempts, so stop and show the error.
            log_line(project, {"ts": now(), "run_id": run_id, "event": "stage", "stage": stage,
                               "attempt": attempts[stage], "model": model, **metrics,
                               "gate_passed": False, "gate_kind": "agent_process_error",
                               "gate_reasons": [metrics["stderr_tail"].strip()[-300:]]})
            print(f"  agent process failed (exit {metrics['exit_code']}):\n    {metrics['stderr_tail'].strip()[-500:]}")
            status = f"stopped: agent process failed in '{stage}' (exit {metrics['exit_code']}); check the claude command, login and usage limits"
            break
        result = gates.GATES[stage](project, pcfg, since=stage_start)
        log_line(project, {"ts": now(), "run_id": run_id, "event": "stage", "stage": stage,
                           "attempt": attempts[stage], "agent": scfg.get("agent"), "model": model,
                           **{k: v for k, v in metrics.items() if k != "result_preview"},
                           "gate_passed": result.passed, "gate_kind": result.kind,
                           "gate_reasons": result.reasons[:20]})
        cost = f"${metrics['cost_usd']:.4f}" if isinstance(metrics.get("cost_usd"), (int, float)) else "n/a"
        print(f"  agent: exit {metrics['exit_code']}, {metrics.get('num_turns')} turns, {metrics['duration_s']}s, cost {cost}")
        print(f"  gate:  {'PASS' if result.passed else 'FAIL (' + result.kind + ')'}")
        for r in result.reasons[:8]:
            print(f"         - {r}")

        if result.passed:
            if stage in cfg.get("human_checkpoints", []) and not human_checkpoint(project, stage, run_id, args.yes):
                status = f"stopped by human at '{stage}' checkpoint"
                break
            i += 1
            continue

        # Route the failure: code problems go back to the developer, everything else retries the stage.
        if (stage == "test" and result.kind == "failing_tests") or (stage == "review" and result.kind == "blocking_findings"):
            feedback["build"] = result.feedback()
            feedback["test"] = "The developer changed the code after the last test/review. Re-run all acceptance tests and rewrite test-report.json."
            if stage == "review":
                feedback["review"] = "Previous review findings were sent to the developer. Re-review the changed code."
            i = STAGES.index("build")
        else:
            feedback[stage] = result.feedback()

    decision = None
    if status == "completed":
        print("\n▶ release gate (re-verifies build, tests and review on the final code) ...")
        decision = gates.release_gate(project, pcfg)
    else:
        decision = {"decision": "BLOCK", "checks": {}, "blockers": [status]}
    decision.update({"run_id": run_id, "status": status, "attempts": attempts, "ts": now()})
    (project / ".pipeline" / "decision.json").write_text(json.dumps(decision, indent=2) + "\n", encoding="utf-8")
    log_line(project, {"ts": now(), "run_id": run_id, "event": "run_end", "status": status, "decision": decision["decision"]})
    summary_path = write_summary(project, run_id)

    print(f"\n=== {decision['decision']} === ({status})")
    for b in decision.get("blockers", [])[:10]:
        print(f"  - {b}")
    print(f"Summary: {summary_path}")
    return 0 if decision["decision"] == "SHIP" else 1


if __name__ == "__main__":
    sys.exit(main())
