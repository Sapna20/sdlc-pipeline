#!/usr/bin/env python3
"""Log a manual intervention: every time a human had to step in, however small.

  python3 pipeline/intervene.py --project ../task-tracker --stage build --kind fix \
      --minutes 15 --caused-by pipeline --note "Developer used javax.validation; I pointed it to jakarta"

kind:       setup | fix | config | rerun | approval-edit | other
caused-by:  pipeline (the pipeline got it wrong) | me (my own setup or mistake) | tool (Claude Code / environment)

The run summary and the evaluation use this log. An honest log with small and self-inflicted
interventions is more credible than a clean one.
"""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--project", required=True)
ap.add_argument("--stage", required=True, choices=["setup", "spec", "plan", "build", "test", "review", "release"])
ap.add_argument("--kind", required=True, choices=["setup", "fix", "config", "rerun", "approval-edit", "other"])
ap.add_argument("--minutes", type=int, required=True)
ap.add_argument("--caused-by", required=True, choices=["pipeline", "me", "tool"])
ap.add_argument("--note", required=True)
a = ap.parse_args()

pdir = Path(a.project) / ".pipeline"
pdir.mkdir(exist_ok=True)
runs = [json.loads(l) for l in (pdir / "run-log.jsonl").read_text().splitlines()] if (pdir / "run-log.jsonl").exists() else []
run_id = next((e["run_id"] for e in reversed(runs) if e.get("event") == "run_start"), None)
entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "run_id": run_id, "stage": a.stage,
         "kind": a.kind, "minutes": a.minutes, "caused_by": a.caused_by, "note": a.note}
with open(pdir / "interventions.jsonl", "a", encoding="utf-8") as f:
    f.write(json.dumps(entry) + "\n")
print(f"logged intervention for run {run_id}: {a.stage}/{a.kind}, {a.minutes} min")
