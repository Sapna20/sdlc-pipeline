"""Shared security patterns.

Used by the security_guard hook (blocks the action as it happens) and by the
pipeline's build gate (scans the finished code), so both enforce the same rules.
"""
import re

# Files that hold secrets. Reading or writing them is blocked.
SECRET_FILE_GLOBS = [
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.jks",
    "id_rsa*", "id_ed25519*", "credentials*", "*secrets*.json",
]
SECRET_FILE_ALLOW = [".env.example", ".env.sample"]

# Secret values. Writing any of these into a file is blocked.
SECRET_VALUE_PATTERNS = [
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Anthropic API key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI-style API key", re.compile(r"\bsk-[A-Za-z0-9]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Hard-coded credential", re.compile(
        r"(?i)\b\w*(password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token)\w*"
        r"\s*[:=]\s*[\"'][^\"'\s${}]{8,}[\"']")),
]

# Shell commands that are never allowed.
DANGEROUS_COMMANDS = [
    ("recursive delete of root/home/parent", re.compile(r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f?\s+(/|~|\.\.|\$HOME)(\s|/|$)")),
    ("recursive force delete", re.compile(r"\brm\s+-(rf|fr)\b")),
    ("force push", re.compile(r"\bgit\s+push\b.*(--force|-f\b)")),
    ("hard reset", re.compile(r"\bgit\s+reset\s+--hard\b")),
    ("piping a download into a shell", re.compile(r"\b(curl|wget)\b[^|]*\|\s*(sudo\s+)?(sh|bash|zsh|python3?)\b")),
    ("sudo", re.compile(r"(^|[;&|]\s*)sudo\b")),
    ("world-writable permissions", re.compile(r"\bchmod\s+(-R\s+)?777\b")),
    ("dropping a database", re.compile(r"(?i)\bdrop\s+(database|schema)\b")),
    ("dumping environment variables", re.compile(r"(^|[;&|]\s*)(printenv|env)\s*($|[;&|])")),
    ("reading a secrets file", re.compile(r"\b(cat|less|more|head|tail|grep|source|\.)\s+[^;&|]*\.env\b(?!\.example)")),
]

# Commands the pipeline stages may not run (a human commits and pushes).
STAGE_ONLY_BLOCKED_COMMANDS = [
    ("git commit/push during a pipeline stage", re.compile(r"\bgit\s+(commit|push|tag|rebase|merge)\b")),
]


def find_secret_values(text):
    """Return a list of (label, matched_text_preview) for secrets found in text."""
    hits = []
    for label, pattern in SECRET_VALUE_PATTERNS:
        for m in pattern.finditer(text or ""):
            preview = m.group(0)
            hits.append((label, preview[:6] + "…"))
    return hits
