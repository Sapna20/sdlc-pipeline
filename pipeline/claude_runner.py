"""Run one headless Claude Code invocation and return its metrics.

Uses `claude -p ... --output-format json`, whose result includes the response text,
cost, token usage, number of turns and duration. Those numbers feed run-log.jsonl.
"""
import json
import shlex
import subprocess
import time


def _last_json_object(text):
    """claude -p --output-format json prints one JSON object; be tolerant of extra lines."""
    text = (text or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for line in reversed(text.splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                return json.loads(line)
            except json.JSONDecodeError:
                continue
    return {}


def run_claude(claude_bin, prompt, system_prompt, model, tools, cwd, env, timeout_s, permission_mode):
    cmd = shlex.split(claude_bin) + [
        "-p", prompt,
        "--output-format", "json",
        "--model", model,
        "--allowedTools", ",".join(tools),
        "--permission-mode", permission_mode,
        "--append-system-prompt", system_prompt,
    ]
    start = time.time()
    try:
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout_s)
        exit_code, stdout, stderr = proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as exc:
        exit_code, stdout, stderr = 124, exc.stdout or "", f"timeout after {timeout_s}s"
    except FileNotFoundError:
        exit_code, stdout, stderr = 127, "", f"claude binary not found: {claude_bin}"
    wall = round(time.time() - start, 1)

    data = _last_json_object(stdout if isinstance(stdout, str) else stdout.decode("utf-8", "replace"))
    usage = data.get("usage") or {}
    return {
        "exit_code": exit_code,
        "is_error": bool(data.get("is_error")) or exit_code != 0,
        "subtype": data.get("subtype"),
        "cost_usd": data.get("total_cost_usd"),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
        "cache_read_tokens": usage.get("cache_read_input_tokens"),
        "cache_creation_tokens": usage.get("cache_creation_input_tokens"),
        "num_turns": data.get("num_turns"),
        "duration_s": round((data.get("duration_ms") or 0) / 1000, 1) or wall,
        "wall_s": wall,
        "session_id": data.get("session_id"),
        "result_preview": (data.get("result") or "")[:500],
        "stderr_tail": (stderr or "")[-500:],
    }
