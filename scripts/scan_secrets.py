#!/usr/bin/env python3
"""Lightweight secret scan for CI and local pre-push checks.

Scans tracked files (git ls-files) or, outside a git checkout, walks the
tree skipping VCS/build/runtime directories. Findings print file:line and
the pattern name only — never the matched value. Exit 1 on any finding.

This is a tripwire, not a guarantee: rotate any credential that was ever
committed, even if this scan is clean afterwards.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SELF = Path(__file__).resolve()

PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github-token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("openai-style-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    (
        "generic-assignment",
        re.compile(
            r"(?i)\b(?:api[_-]?key|secret|token|password|passwd)\b\s*[:=]\s*['\"]([^'\"]{8,})['\"]"
        ),
    ),
)

PLACEHOLDER_MARKERS = (
    "example",
    "placeholder",
    "your-",
    "your_",
    "xxx",
    "changeme",
    "change-me",
    "test",
    "demo",
    "sample",
    "redacted",
    "${",
    "os.environ",
    "getenv",
    "wc_...",
    "...",
)

SKIP_DIRS = {".git", "__pycache__", "node_modules", "target", "runs", ".venv", "dist"}
SKIP_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".zip", ".gz", ".db", ".pyc", ".woff", ".woff2"}


def candidate_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z"],
            capture_output=True,
            timeout=30,
            check=True,
        ).stdout
        names = [n.decode("utf-8", "replace") for n in out.split(b"\0") if n]
        if names:
            return [root / name for name in names]
    except Exception:
        pass
    files = []
    for path in root.rglob("*"):
        if path.is_file() and not any(part in SKIP_DIRS for part in path.parts):
            files.append(path)
    return files


def scan(root: Path = ROOT) -> list[str]:
    findings: list[str] = []
    for path in candidate_files(root):
        if path.resolve() == SELF or path.suffix.lower() in SKIP_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="strict")
        except (OSError, UnicodeDecodeError):
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            for name, pattern in PATTERNS:
                match = pattern.search(line)
                if not match:
                    continue
                if name == "generic-assignment":
                    value = match.group(1).lower()
                    if any(marker in value for marker in PLACEHOLDER_MARKERS):
                        continue
                try:
                    shown = path.relative_to(root)
                except ValueError:
                    shown = path
                findings.append(f"{shown}:{lineno}: possible secret ({name})")
    return findings


def main() -> int:
    root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT
    findings = scan(root)
    if findings:
        print("secret scan FAILED:")
        for finding in findings:
            print(f"  {finding}")
        print("Remove the secret, rotate it at the provider, and re-run.")
        return 1
    print("secret scan clean")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
