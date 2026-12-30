#!/usr/bin/env python3
"""Gate GT-CONTEXT: measure what every Claude Code session always loads and compare with the cap in .claude/roles.yaml (token).

Always loaded: CLAUDE.md (root and .claude/), CLAUDE.local.md, .claude/rules/**/*.md files without `paths:`,
and skill descriptions. Tokens are estimated as characters / 4 (rough, enough to see the trend).
Exits 1 above the cap and prints what takes the most.
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path.cwd()


def read_roles() -> dict:
    p = ROOT / ".claude/roles.yaml"
    if not p.exists():
        return {}
    text = p.read_text(encoding="utf-8")
    try:
        import yaml  # type: ignore
        return yaml.safe_load(text) or {}
    except ImportError:
        return json.loads("\n".join(l for l in text.splitlines() if not l.lstrip().startswith("#")))


def main() -> int:
    lim = {"claude_md_lines": 200, "always_loaded_tokens": 3000, **read_roles().get("token", {})}
    parts: list[tuple[str, int]] = []
    bad = []
    for name in ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md"):
        p = ROOT / name
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="replace")
            parts.append((name, len(text) // 4))
            n = len(text.splitlines())
            if n > lim["claude_md_lines"]:
                bad.append(f"{name} has {n} lines, cap {lim['claude_md_lines']}: move one-off instructions to a skill")
    for p in sorted((ROOT / ".claude/rules").glob("**/*.md")):
        text = p.read_text(encoding="utf-8", errors="replace")
        if not re.match(r"^---\s*\n(?:.*\n)*?paths:", text):
            parts.append((p.relative_to(ROOT).as_posix(), len(text) // 4))
    for p in sorted((ROOT / ".claude/skills").glob("*/SKILL.md")):
        m = re.search(r"^description:\s*(.+)$", p.read_text(encoding="utf-8", errors="replace"), re.M)
        if m:
            parts.append((f"{p.parent.name} (skill description)", len(m.group(1)) // 4))
    total = sum(t for _, t in parts)
    print(f"Always loaded per session: about {total} tokens (cap {lim['always_loaded_tokens']})")
    for name, t in sorted(parts, key=lambda x: -x[1])[:8]:
        print(f"  {t:6} {name}")
    if total > lim["always_loaded_tokens"]:
        bad.append(f"always-loaded context {total} tokens is over the cap {lim['always_loaded_tokens']}: add `paths:` to rules for one kind of file, move long guidance to a skill")
    for b in bad:
        print("VƯỢT: " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
