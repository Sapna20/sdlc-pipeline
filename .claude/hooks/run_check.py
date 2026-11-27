#!/usr/bin/env python3
"""Run a build/test command and print a context-friendly summary of its output.

  python3 .claude/hooks/run_check.py -- mvn -q test

- Short output (<= MAX_LINES) is printed unchanged.
- Long output keeps the first HEAD lines, error-looking lines from the middle, and the
  last TAIL lines, with explicit [TRUNCATED] markers so the reader knows lines are missing.
- The full output is always saved under .pipeline/logs/ and its path is printed.
- The command's exit code is returned unchanged.

Also importable: the pipeline gates call run() to get the same summary.
"""
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

MAX_LINES, HEAD, TAIL, MAX_IMPORTANT = 120, 40, 40, 30
IMPORTANT = re.compile(r"(?i)(error|fail|exception|caused by|assert|expected|BUILD (SUCCESS|FAILURE)|Tests run:)")


def summarize(text):
    lines = text.splitlines()
    if len(lines) <= MAX_LINES:
        return text, False
    middle = range(HEAD, len(lines) - TAIL)
    important = [i for i in middle if IMPORTANT.search(lines[i])][:MAX_IMPORTANT]
    out = lines[:HEAD]
    last = HEAD - 1
    for i in important:
        if i > last + 1:
            out.append(f"...[TRUNCATED lines {last + 2}-{i}]...")
        out.append(f"{i + 1}: {lines[i]}")
        last = i
    tail_start = len(lines) - TAIL
    if tail_start > last + 1:
        out.append(f"...[TRUNCATED lines {last + 2}-{tail_start}]...")
    out += lines[tail_start:]
    return "\n".join(out), True


def run(cmd, cwd=None, timeout=1800):
    """Run cmd (list or string). Returns (exit_code, summary_text, full_log_path)."""
    cwd = Path(cwd or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
    logs = cwd / ".pipeline" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log_path = logs / f"check-{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}.log"
    try:
        proc = subprocess.run(cmd, cwd=cwd, shell=isinstance(cmd, str), capture_output=True,
                              text=True, timeout=timeout)
        code, output = proc.returncode, (proc.stdout or "") + (proc.stderr or "")
    except subprocess.TimeoutExpired as exc:
        code, output = 124, f"{exc.stdout or ''}{exc.stderr or ''}\n[run_check] TIMEOUT after {timeout}s"
    except FileNotFoundError as exc:
        code, output = 127, f"[run_check] command not found: {exc}"
    log_path.write_text(output, encoding="utf-8")
    summary, truncated = summarize(output)
    header = (f"[run_check] exit={code} lines={len(output.splitlines())} "
              f"{'TRUNCATED ' if truncated else ''}full log: {log_path}")
    return code, f"{header}\n{summary}", log_path


def main(argv):
    if "--" not in argv:
        print("usage: run_check.py -- <command> [args...]", file=sys.stderr)
        return 2
    cmd = argv[argv.index("--") + 1:]
    code, summary, _ = run(cmd)
    print(summary)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
