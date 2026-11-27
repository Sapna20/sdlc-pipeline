#!/usr/bin/env python3
"""PreToolUse hook: deterministic security guard.

Claude Code sends the pending tool call as JSON on stdin. This script blocks it
(exit code 2, reason on stderr, which Claude sees) when it would:
  1. read or write a secrets file (.env, *.pem, id_rsa ...)
  2. write a secret value into any file (API keys, tokens, hard-coded passwords)
  3. run a dangerous shell command (rm -rf, force push, curl | sh, sudo ...)
  4. write outside the files the current pipeline stage is allowed to change
  5. edit the pipeline's own configuration (.claude/) during a pipeline stage

Rules in CLAUDE.md are guidance the model usually follows. This hook is enforcement:
it runs on every matching tool call, whatever the prompt says.
"""
import fnmatch
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from patterns import (DANGEROUS_COMMANDS, SECRET_FILE_ALLOW, SECRET_FILE_GLOBS,  # noqa: E402
                      STAGE_ONLY_BLOCKED_COMMANDS, find_secret_values)

FILE_TOOLS = {"Read", "Write", "Edit", "MultiEdit", "NotebookEdit"}
WRITE_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}

# Which project-relative paths each pipeline stage may write. "*" in fnmatch also matches "/".
STAGE_WRITE_POLICY = {
    "spec": {"allow": [".pipeline/spec.md"]},
    "plan": {"allow": [".pipeline/plan.md"]},
    "build": {"allow": ["*"], "deny": [".pipeline/*"], "except": [".pipeline/dev-notes.md"]},
    "test": {"allow": ["src/test/*", "test/*", "tests/*", ".pipeline/test-report.json"]},
    "review": {"allow": [".pipeline/review.json"]},
}


def project_dir(event):
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or os.getcwd()).resolve()


def log(project, stage, decision, tool, target, reason):
    logs = project / ".pipeline" / "logs"
    if not logs.is_dir():
        return
    entry = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "stage": stage,
             "decision": decision, "tool": tool, "target": str(target)[:200], "reason": reason}
    with open(logs / "security.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def is_secret_file(path):
    name = Path(path).name
    if any(fnmatch.fnmatch(name, a) for a in SECRET_FILE_ALLOW):
        return False
    return any(fnmatch.fnmatch(name, g) for g in SECRET_FILE_GLOBS)


def written_text(tool, tool_input):
    if tool == "Write":
        return tool_input.get("content", "")
    if tool == "Edit":
        return tool_input.get("new_string", "")
    if tool == "MultiEdit":
        return "\n".join(e.get("new_string", "") for e in tool_input.get("edits", []))
    if tool == "NotebookEdit":
        return tool_input.get("new_source", "")
    return ""


def stage_allows_write(stage, rel):
    policy = STAGE_WRITE_POLICY.get(stage)
    if policy is None:
        return True
    match = lambda pats: any(fnmatch.fnmatch(rel, p) for p in pats)  # noqa: E731
    if match(policy.get("except", [])):
        return True
    if match(policy.get("deny", [])):
        return False
    return match(policy["allow"])


def check(event):
    """Return a reason string if the call must be blocked, else None."""
    tool = event.get("tool_name", "")
    ti = event.get("tool_input", {}) or {}
    stage = os.environ.get("PIPELINE_STAGE", "")
    project = project_dir(event)

    if tool == "Bash":
        cmd = ti.get("command", "")
        rules = DANGEROUS_COMMANDS + (STAGE_ONLY_BLOCKED_COMMANDS if stage else [])
        for label, pattern in rules:
            if pattern.search(cmd):
                return f"Blocked by security_guard: {label}. Command: {cmd[:120]}"
        return None

    if tool in ("Grep", "Glob"):
        target = ti.get("path", "") or ti.get("pattern", "")
        if target and is_secret_file(target):
            return f"Blocked by security_guard: searching secrets file '{target}'."
        return None

    if tool not in FILE_TOOLS:
        return None

    raw = ti.get("file_path") or ti.get("notebook_path") or ""
    if not raw:
        return None
    path = Path(raw)
    path = (project / path).resolve() if not path.is_absolute() else path.resolve()

    if is_secret_file(path):
        return f"Blocked by security_guard: '{path.name}' is a secrets file. Use environment variables instead."

    if tool in WRITE_TOOLS:
        hits = find_secret_values(written_text(tool, ti))
        if hits:
            labels = ", ".join(sorted({h[0] for h in hits}))
            return (f"Blocked by security_guard: the content contains a secret ({labels}). "
                    "Read secrets from environment variables; never hard-code them.")
        if stage:
            try:
                rel = path.relative_to(project).as_posix()
            except ValueError:
                return f"Blocked by security_guard: '{path}' is outside the project folder."
            if rel.startswith(".claude/"):
                return "Blocked by security_guard: pipeline stages may not edit the pipeline configuration (.claude/)."
            if not stage_allows_write(stage, rel):
                return (f"Blocked by security_guard: the '{stage}' stage may not write '{rel}'. "
                        f"Allowed: {STAGE_WRITE_POLICY[stage]['allow']}")
    return None


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        print("security_guard: could not parse hook input; blocking to be safe.", file=sys.stderr)
        return 2
    reason = check(event)
    project = project_dir(event)
    stage = os.environ.get("PIPELINE_STAGE", "interactive")
    ti = event.get("tool_input", {}) or {}
    target = ti.get("command") or ti.get("file_path") or ti.get("path") or ""
    if reason:
        log(project, stage, "deny", event.get("tool_name"), target, reason)
        print(reason, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
