#!/usr/bin/env python3
"""Build kb/sources/ from source documents (PDF, Word, Excel, PowerPoint, HTML, CSV, Markdown, text).

  python tools/kb/build_kb.py --src "D:/OneDrive - Company/Project X/Documents" [--src docs/] \\
         [--source-url-base "https://company.sharepoint.com/sites/ProjectX/Shared Documents"] \\
         [--engine markitdown|docling] [--exclude "*_draft*"] [--prune] [--dry-run] [--root <project>]

This is KOA's source intake (module K01): every document gets a hash, so knowledge built on it can tell when the
source changed.
- Each document becomes one Markdown file in kb/sources/, with a header: source, link, date, SHA-256.
- kb/sources/manifest.json keeps each file's hash: the next run converts only new or changed files.
- kb/INDEX.md: a table of contents for people and Claude.
- A source file that disappeared is only reported; --prune deletes its Markdown copy.
- When --src is the project folder itself, the Kit's own folders (kb/, .claude/, tools/, gates/...) are skipped.

Needs a converter for non-text files (install it in the project's virtual environment; both are MIT-licensed):
  pip install "markitdown[pdf,docx,pptx,xlsx]"   # default, light
  pip install docling                             # heavier, better for tables and scanned PDFs
Markdown, text, CSV and HTML are read directly with nothing installed.

Company or customer documents: check your organisation's rules before copying them into a repo or giving them to an
AI tool.
"""
from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import pathlib
import re
import sys
import urllib.parse

PLAIN = {".md", ".txt", ".csv"}
CONVERT = {".pdf", ".docx", ".pptx", ".xlsx", ".xls", ".html", ".htm"}
SUPPORTED = PLAIN | CONVERT
MAX_MB = 50
# Never read as sources: the Kit's own folders, build output, dependencies, version control.
SKIP_PARTS = {".git", ".claude", ".cpk", ".github", "node_modules", ".venv", "venv", "__pycache__", "dist", "build",
              "target", "vendor", "kb", "tools", "gates", "evidence", "state", "tasks", "templates", "status",
              "agent-memory", ".cpk-runs"}
SKIP_ROOT_FILES = {"CLAUDE.md", "DECISIONS.md", "OPEN.md", "PLAN.md", "CHANGELOG.md", "LICENSE", "LICENSE.md"}


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def slug(rel: str) -> str:
    s = re.sub(r"[^\w.-]+", "-", rel.replace("\\", "/").replace("/", "__"), flags=re.UNICODE).strip("-")
    s = s[:150]
    return s if s.lower().endswith(".md") else s + ".md"


def converter(engine: str):
    if engine == "docling":
        try:
            from docling.document_converter import DocumentConverter
        except ImportError:
            sys.exit("Docling is not installed: pip install docling")
        dc = DocumentConverter()
        return lambda p: dc.convert(str(p)).document.export_to_markdown()
    try:
        from markitdown import MarkItDown
    except ImportError:
        sys.exit('MarkItDown is not installed: pip install "markitdown[pdf,docx,pptx,xlsx]"')
    md = MarkItDown()
    return lambda p: md.convert(str(p)).text_content


def has_converter(engine: str = "markitdown") -> bool:
    import importlib.util
    return importlib.util.find_spec("docling" if engine == "docling" else "markitdown") is not None


def title_of(text: str, fallback: str) -> str:
    """Title: the first # line, else the first short line of text, else the file name."""
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith(("|", "---"))]
    for line in lines:
        if line.startswith("#"):
            t = line.lstrip("#").strip()
            if not re.fullmatch(r"(Sheet|Slide)\s*\d*", t, re.I):
                return t[:120]
    for line in [l for l in lines if not l.startswith("#")][:3]:
        if len(line) <= 100:
            return line
    return fallback


def list_sources(srcs: list[str], root: pathlib.Path, exclude: list[str]) -> tuple[list[tuple[str, pathlib.Path]], list[str]]:
    """[(rel, path)] of supported documents and a list of skipped files with the reason."""
    out, unsupported = [], []
    for src in srcs:
        base = pathlib.Path(src).expanduser()
        base = (base if base.is_absolute() else root / base).resolve()
        if not base.is_dir():
            sys.exit(f"Folder not found: {src}")
        is_root = base == root
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.is_symlink() or p.name.startswith(("~$", ".")):
                continue
            parts = p.relative_to(base).parts
            if any(part in SKIP_PARTS for part in parts[:-1]) or (is_root and len(parts) == 1 and p.name in SKIP_ROOT_FILES):
                continue
            rel = f"{base.name}/{p.relative_to(base).as_posix()}" if not is_root else p.relative_to(base).as_posix()
            if any(fnmatch.fnmatch(p.name, pat) or fnmatch.fnmatch(rel, pat) for pat in exclude):
                continue
            if p.suffix.lower() not in SUPPORTED:
                unsupported.append(rel)
                continue
            if p.stat().st_size > MAX_MB * 1024 * 1024:
                unsupported.append(f"{rel} (over {MAX_MB} MB)")
                continue
            out.append((rel, p))
    return out, unsupported


def build(root: pathlib.Path, srcs: list[str], url_bases: list[str] | None = None, engine: str = "markitdown",
          exclude: list[str] | None = None, prune: bool = False, dry_run: bool = False) -> dict:
    """Convert new or changed documents into root/kb/sources. Returns counts and lists for the caller."""
    out_dir = root / "kb" / "sources"
    manifest_p, index_p = out_dir / "manifest.json", root / "kb" / "INDEX.md"
    manifest = json.loads(manifest_p.read_text(encoding="utf-8")) if manifest_p.exists() else {}
    url_bases = url_bases or []
    files, unsupported = list_sources(srcs, root, exclude or [])
    bases = [pathlib.Path(s).expanduser() for s in srcs]
    bases = [(b if b.is_absolute() else root / b).resolve() for b in bases]
    seen, todo, skipped = set(), [], 0
    for rel, p in files:
        seen.add(rel)
        h = sha256(p)
        old = manifest.get(rel)
        if old and old.get("sha256") == h and (out_dir / old["out"]).exists() and old.get("status") == "ok":
            skipped += 1
            continue
        src_i = next((i for i, b in enumerate(bases) if b in p.parents), 0)
        url_base = url_bases[src_i] if src_i < len(url_bases) else ""
        url = (urllib.parse.quote(url_base.rstrip("/"), safe=":/%") + "/"
               + urllib.parse.quote(p.relative_to(bases[src_i]).as_posix())) if url_base else (old or {}).get("source_url", "")
        todo.append((rel, p, h, url))
    gone = sorted(set(manifest) - seen)
    print(f"New or changed: {len(todo)} · unchanged: {skipped} · not supported: {len(unsupported)} · sources gone: {len(gone)}")
    result = {"converted": [], "unchanged": skipped, "unsupported": unsupported, "gone": gone, "errors": []}
    if dry_run:
        for rel, *_ in todo:
            print(f"  would convert  {rel}")
        return result
    convert = converter(engine) if any(p.suffix.lower() in CONVERT for _, p, _, _ in todo) else None
    out_dir.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    for rel, p, h, url in todo:
        out = slug(rel)
        try:
            text = p.read_text(encoding="utf-8", errors="replace") if p.suffix.lower() in PLAIN else convert(p)
            status = "ok" if text.strip() else "empty"
        except Exception as e:  # one bad file does not stop the run
            text, status = "", f"error: {type(e).__name__}: {str(e)[:200]}"
        header = (f"---\nsource: \"{rel}\"\nsource_url: \"{url}\"\nsha256: {h}\n"
                  f"converted_at: {now}\nengine: {engine if p.suffix.lower() in CONVERT else 'plain'}\n---\n\n")
        (out_dir / out).write_text(header + text, encoding="utf-8")
        manifest[rel] = {"sha256": h, "out": out, "source_url": url, "converted_at": now, "status": status,
                         "title": title_of(text, p.stem), "words": len(text.split())}
        result["converted"].append(rel)
        print(f"  {status:5}  {rel}")
    for rel in gone:
        if prune:
            (out_dir / manifest[rel]["out"]).unlink(missing_ok=True)
            del manifest[rel]
            print(f"  removed {rel} (source gone)")
        else:
            print(f"  gone    {rel} (Markdown copy kept; add --prune to delete it)")
    manifest_p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    rows = "\n".join(
        f"| {m['title'].replace('|', '/')} | [{m['out']}](sources/{urllib.parse.quote(m['out'])}) | "
        f"{('[link](' + m['source_url'] + ')') if m.get('source_url') else rel.replace('|', '/')} | "
        f"{m['converted_at'][:10]} | {m['words']} | {m['status']} |"
        for rel, m in sorted(manifest.items()))
    index_p.write_text(
        "# kb index\n\n<!-- Generated by tools/kb/build_kb.py. Do not edit; knowledge built from these sources is in "
        "kb/summary.md and kb/*.md. -->\n\n"
        f"Updated {now[:16].replace('T', ' ')} · {len(manifest)} source documents\n\n"
        "| Title | Markdown copy | Source | Converted | Words | Status |\n|---|---|---|---|---|---|\n"
        + rows + "\n", encoding="utf-8")
    bad = [r for r, m in manifest.items() if m["status"] != "ok"]
    result["errors"] = bad
    if unsupported:
        print("Not supported (skipped): " + ", ".join(unsupported[:10]) + (" ..." if len(unsupported) > 10 else ""))
    if bad:
        print(f"Check {len(bad)} file(s) with errors or no text (scanned PDF: try --engine docling): " + ", ".join(bad[:5]))
    print(f"Wrote {index_p.relative_to(root)} and {manifest_p.relative_to(root)}")
    return result


def main():
    ap = argparse.ArgumentParser(description="Build kb/sources from source documents")
    ap.add_argument("--src", action="append", required=True, help="folder of source documents, repeatable")
    ap.add_argument("--source-url-base", action="append", default=[],
                    help="SharePoint link of each --src folder, in the same order")
    ap.add_argument("--engine", choices=["markitdown", "docling"], default="markitdown")
    ap.add_argument("--exclude", action="append", default=[], help="file name pattern to skip, e.g. *_draft*")
    ap.add_argument("--prune", action="store_true", help="delete Markdown copies of sources that are gone")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parents[2]), help="project folder (default: this repo)")
    o = ap.parse_args()
    build(pathlib.Path(o.root).resolve(), o.src, o.source_url_base, o.engine, o.exclude, o.prune, o.dry_run)


if __name__ == "__main__":
    main()
