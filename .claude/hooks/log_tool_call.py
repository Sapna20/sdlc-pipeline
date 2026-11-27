#!/usr/bin/env python3
"""PostToolUse hook: audit trail of every tool call made during a pipeline stage.

Appends one JSON line per call to .pipeline/logs/tool-calls.jsonl with the stage, attempt,
tool and target. Together with the per-stage cost in run-log.jsonl this answers
"what did the agent actually do, and in which stage?". Never blocks (always exits 0).
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path


def main():
    stage = os.environ.get("PIPELINE_STAGE")
    if not stage:
        return 0
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    project = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd())
    logs = project / ".pipeline" / "logs"
    if not logs.is_dir():
        return 0
    ti = event.get("tool_input") or {}
    target = ti.get("command") or ti.get("file_path") or ti.get("path") or ti.get("pattern") or ""
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "run_id": os.environ.get("PIPELINE_RUN_ID"),
        "stage": stage,
        "attempt": os.environ.get("PIPELINE_ATTEMPT"),
        "tool": event.get("tool_name"),
        "target": str(target)[:200],
        "session_id": event.get("session_id"),
    }
    with open(logs / "tool-calls.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
