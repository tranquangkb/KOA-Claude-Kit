#!/usr/bin/env python3
"""Hide secrets in text before it is stored in a live log or shown on the progress page.

A pattern list, not a guarantee: it catches the common key and token formats and `name = value` pairs whose name says
secret. Logs stay on this machine (.cpk/live/, ignored by git) either way. Python standard library only.
"""
from __future__ import annotations

import re

MASK = "[REDACTED]"
PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                       # AWS access key id
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),                      # GitHub tokens
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}\b"),
    re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}\b"),                  # Anthropic, OpenAI style keys
    re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}\b"),                   # Slack
    re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b"),                           # Google API key
    re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b"),  # JWT
    re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=-]{16,}"),
    re.compile(r"(?i)\b[a-z][a-z0-9+.-]*://[^\s:/@]+:[^\s@/]+@"),      # user:password@ in URLs
]
NAMED = re.compile(
    r"(?i)(\b[\w.-]*(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key|client[_-]?secret|"
    r"connection[_-]?string)[\w.-]*\b[\"']?\s*[:=]\s*)([\"']?)([^\s\"',;]{4,})(\2)")


def redact(text: str) -> str:
    if not text:
        return text
    for p in PATTERNS:
        text = p.sub(MASK, text)
    return NAMED.sub(lambda m: f"{m.group(1)}{m.group(2)}{MASK}{m.group(4)}", text)


if __name__ == "__main__":
    import sys
    sys.stdout.write(redact(sys.stdin.read()))
