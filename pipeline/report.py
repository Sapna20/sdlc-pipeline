#!/usr/bin/env python3
"""Build .pipeline/run-summary.md from the logs: per-stage cost/tokens/time, gate failures,
security blocks, tool calls and human interventions for one run.

  python3 pipeline/report.py --project ../task-tracker [--run-id <id>]
"""
import argparse
import json
from collections import Counter
from pathlib import Path


def _jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _num(v):
    return v if isinstance(v, (int, float)) else 0


def write_summary(project, run_id=None):
    project = Path(project)
    pdir = project / ".pipeline"
    log = _jsonl(pdir / "run-log.jsonl")
    if run_id is None:
        starts = [e for e in log if e.get("event") == "run_start"]
        run_id = starts[-1]["run_id"] if starts else None
    run = [e for e in log if e.get("run_id") == run_id]
    stages = [e for e in run if e.get("event") == "stage"]
    end = next((e for e in run if e.get("event") == "run_end"), {})
    tools = [e for e in _jsonl(pdir / "logs" / "tool-calls.jsonl") if e.get("run_id") == run_id]
    security = _jsonl(pdir / "logs" / "security.jsonl")
    interventions = [e for e in _jsonl(pdir / "interventions.jsonl") if e.get("run_id") in (run_id, None)]

    lines = [f"# Pipeline run {run_id}", "",
             f"- Project: **{project.name}**",
             f"- Result: **{end.get('decision', 'in progress')}** ({end.get('status', '')})", "",
             "## Stages", "",
             "| Stage | Attempt | Model | Gate | Cost (USD) | Input tok | Output tok | Cache read tok | Turns | Time (s) |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for e in stages:
        gate = "PASS" if e.get("gate_passed") else f"FAIL ({e.get('gate_kind')})"
        cost = f"{e['cost_usd']:.4f}" if isinstance(e.get("cost_usd"), (int, float)) else "n/a"
        lines.append(f"| {e['stage']} | {e['attempt']} | {e.get('model')} | {gate} | {cost} | "
                     f"{e.get('input_tokens') or 'n/a'} | {e.get('output_tokens') or 'n/a'} | "
                     f"{e.get('cache_read_tokens') or 'n/a'} | {e.get('num_turns') or 'n/a'} | {e.get('duration_s')} |")
    total_cost = sum(_num(e.get("cost_usd")) for e in stages)
    total_time = sum(_num(e.get("duration_s")) for e in stages)
    by_stage = Counter()
    for e in stages:
        by_stage[e["stage"]] += _num(e.get("cost_usd"))
    lines += ["", f"**Totals:** {len(stages)} stage attempts · ${total_cost:.4f} · {total_time / 60:.1f} min of agent time", ""]
    if total_cost:
        lines += ["Cost share by stage: " + ", ".join(f"{s} {100 * c / total_cost:.0f}%" for s, c in by_stage.most_common()), ""]

    failures = [e for e in stages if not e.get("gate_passed")]
    lines += ["## Gate failures (what the gates caught)", ""]
    lines += [f"- {e['stage']} attempt {e['attempt']} ({e.get('gate_kind')}): {'; '.join(e.get('gate_reasons', [])[:3])}"
              for e in failures] or ["- None"]

    lines += ["", "## Tool calls by stage", ""]
    counts = Counter((t["stage"], t["tool"]) for t in tools)
    lines += [f"- {s}: " + ", ".join(f"{tool} ×{n}" for (st, tool), n in sorted(counts.items()) if st == s)
              for s in sorted({t["stage"] for t in tools})] or ["- No tool-call log (hooks not active, or a dry run)"]

    lines += ["", "## Security blocks (security_guard hook)", ""]
    lines += [f"- [{e.get('stage')}] {e.get('tool')}: {e.get('reason')}" for e in security[-20:]] or ["- None"]

    lines += ["", "## Human interventions", ""]
    lines += [f"- [{e.get('stage')}] {e.get('kind')} ({e.get('minutes') or '?'} min, caused by {e.get('caused_by')}): {e.get('note')}"
              for e in interventions] or ["- None logged. If you stepped in, log it with pipeline/intervene.py."]

    out = pdir / "run-summary.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--run-id")
    a = ap.parse_args()
    print(write_summary(a.project, a.run_id))
