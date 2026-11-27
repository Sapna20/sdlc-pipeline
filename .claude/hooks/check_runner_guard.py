#!/usr/bin/env python3
"""PreToolUse hook (Bash): keep huge build/test logs out of the context window.

Build and test commands can print thousands of lines. If they went straight into the
model's context they would push out instructions and waste tokens. A hook cannot rewrite
a command's output after it runs, so this hook blocks noisy commands up front and tells
the agent to run them through run_check.py, which prints a short head + errors + tail
and saves the full log to a file.
"""
import json
import re
import sys

NOISY = re.compile(
    r"(^|[;&|]\s*)(\./mvnw|mvn|\./gradlew|gradle|npm\s+(test|run\s+(build|test))|"
    r"npx\s+(jest|vitest)|yarn\s+(test|build)|pytest)\b"
)
WRAPPER = "run_check.py"


def main():
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if event.get("tool_name") != "Bash":
        return 0
    cmd = (event.get("tool_input") or {}).get("command", "")
    if NOISY.search(cmd) and WRAPPER not in cmd:
        print(
            "Blocked by check_runner_guard: build/test output can be thousands of lines. "
            f'Run it through the wrapper instead:\n  python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/run_check.py" -- {cmd}',
            file=sys.stderr,
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
