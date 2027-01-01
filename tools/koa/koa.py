#!/usr/bin/env python3
"""KOA knowledge layer of KOA Kit.

The Kit carries the knowledge logic of KOA (Knowledge Orchestration & Assurance) 0.7.0 in a small, offline form:
source intake with hashes (KOA module K01), stable IDs (K02), a candidate -> approved lifecycle with stale detection
when a source changes (K03), extraction of candidates from sources (K04) and traceability from requirements to tasks
(gate G03). The knowledge is also written as a Markdown pack in the KOA knowledge standard shared with
KOA-M365-Agent (koa_pack.py, tools/koa/standard/). See docs/koa.md.

  python tools/koa/koa.py extract [--target .] [--code] [--lang en]    # Claude (read-only) -> .cpk/start/knowledge.raw.json
  python tools/koa/koa.py write   [--target .] [--raw FILE]            # check quotes, write kb/knowledge.json + kb/*.md
  python tools/koa/koa.py check   [--target .] [--strict] [--update]   # gate GT-KB: stale sources, coverage by tasks
  python tools/koa/koa.py approve REQ-001 CON-002 --by "<name>" [--force]
  python tools/koa/koa.py link    CON-002 --up REQ-001                  # trace link (the pack's trace_up)
  python tools/koa/koa.py export-md [--project NAME]                    # kb/10_KOA_Standard_Knowledge/ (Markdown)
  python tools/koa/koa.py list    [--type requirement] [--status candidate]

Documents are first converted to Markdown in kb/sources/ by tools/kb/build_kb.py (hash per file in manifest.json).

KOA principles the script enforces:
- Provenance before claim: every item points to a source file, a place in it and a quote; the quote must be found
  in the file. An item without a quote that can be found is "unsourced" and goes to OPEN.md, not into kb/ as a fact.
- Candidates only: what Claude extracts is a candidate. Only a person makes it "approved" (koa.py approve).
- Copy on write: a new extraction never overwrites an approved item. A changed statement becomes a new candidate
  that "supersedes" the old one; the old stays approved until the new one is approved.
- Fail closed: if a source file changed after an item was recorded, the item is "stale"; an approved item that is
  stale fails gate GT-KB until someone re-approves it or extracts again.
- Nothing is dropped silently: items not seen in the latest extraction stay, marked seen_in_last_extract=false.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cpk"))
import ai  # noqa: E402

SCHEMA = HERE / "knowledge_schema.json"
PROMPT = HERE / "extract_prompt.md"
KNOWLEDGE = "kb/knowledge.json"
RAW = ".cpk/start/knowledge.raw.json"
KOA_VERSION = "0.7.0"  # KOA version whose logic this file follows (KOA-M365-Agent uses the same number)
PREFIX = {"requirement": "REQ", "constraint": "CON", "decision": "DEC", "glossary": "TERM", "risk": "RISK",
          "assumption": "ASM", "module": "MOD", "interface": "API"}
SECRET = re.compile(r"(^|/)(\.env[^/]*|.*\.(pem|key|p12|pfx)|id_rsa[^/]*|\.git)(/|$)", re.I)
SKIP_CODE_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", ".cpk", "target", "vendor"}


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def file_sha(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(s: str) -> str:
    """Text for quote matching: lower case, Markdown marks and repeated spaces removed."""
    s = re.sub(r"[*_`#>|\\]", " ", s.lower())
    s = re.sub(r"[\u2018\u2019]", "'", s)
    s = re.sub(r"[\u201c\u201d]", '"', s)
    return re.sub(r"\s+", " ", s).strip()


def norm_title(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.lower(), flags=re.UNICODE).strip()


def clean(s, limit: int) -> str:
    s = "" if s is None else str(s)
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", s)
    s = re.sub(r"<!--|-->|```", " ", s)
    return s.strip()[:limit]


# ---------- reading the knowledge file ----------

def load(target: pathlib.Path) -> dict:
    p = target / KNOWLEDGE
    if not p.exists():
        return {"koa_version": KOA_VERSION, "updated": "", "summary": "", "items": [], "conflicts": [], "questions": []}
    return json.loads(p.read_text(encoding="utf-8"))


def save(target: pathlib.Path, data: dict) -> None:
    p = target / KNOWLEDGE
    p.parent.mkdir(parents=True, exist_ok=True)
    data["updated"] = now()
    p.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def brief(data: dict, limit: int = 120) -> dict:
    """Short form of the knowledge for other prompts (stack choice, plan)."""
    keep = [i for i in data.get("items", []) if i["status"] in ("candidate", "approved")]
    return {"summary": data.get("summary", ""),
            "items": [{"id": i["id"], "type": i["type"], "title": i["title"], "statement": i["statement"],
                       "priority": i.get("priority", "unknown"), "status": i["status"]} for i in keep[:limit]],
            "open_questions": [q["question"] for q in data.get("questions", [])][:12]}


# ---------- asking Claude ----------

def source_list(target: pathlib.Path) -> list[dict]:
    m = target / "kb/sources/manifest.json"
    if not m.exists():
        return []
    man = json.loads(m.read_text(encoding="utf-8"))
    return [{"file": f"kb/sources/{v['out']}", "original": k, "title": v.get("title", ""), "words": v.get("words", 0)}
            for k, v in sorted(man.items()) if v.get("status") == "ok"]


def extract(target: pathlib.Path, code_scan: dict | None, lang: str, budget: float = 3.0) -> dict:
    """Ask Claude (read-only) for knowledge candidates. Returns the raw answer; validate() checks it."""
    old = load(target)
    payload = {"lang": lang, "sources": source_list(target), "code": code_scan,
               "existing": [{"id": i["id"], "type": i["type"], "title": i["title"], "status": i["status"]}
                            for i in old.get("items", [])][:200]}
    if not payload["sources"] and not code_scan:
        return {"summary": "", "items": [], "conflicts": [], "questions": []}
    prompt = ai.load_prompt(PROMPT)
    return scrub(ai.claude_json(target, prompt, SCHEMA, payload, max_turns=80, budget_usd=budget))


def scrub(raw: dict) -> dict:
    """Drop every source that points at a secret file (.env, keys...) before the answer is cached on disk, so a quote
    copied from such a file is never stored. The item itself stays and becomes unsourced when validated."""
    for group in ("items", "conflicts"):
        for it in raw.get(group) or []:
            it["sources"] = [s for s in it.get("sources") or []
                             if not SECRET.search(str(s.get("file", "")).replace("\\", "/").removeprefix("./"))]
    return raw


# ---------- checking Claude's answer ----------

class Sources:
    """Reads and caches the files items point to, and decides which files may be cited."""

    def __init__(self, target: pathlib.Path, allow_code: bool):
        self.target, self.allow_code, self.cache = target.resolve(), allow_code, {}

    def path(self, rel: str) -> pathlib.Path | None:
        rel = rel.strip().replace("\\", "/")
        while rel.startswith("./"):
            rel = rel[2:]
        if not rel or rel.startswith("/") or ".." in rel.split("/") or SECRET.search(rel):
            return None
        if not rel.startswith("kb/sources/") and not self.allow_code:
            return None
        if rel.startswith(("kb/", ".claude/", ".cpk/")) and not rel.startswith("kb/sources/"):
            return None
        if any(part in SKIP_CODE_DIRS for part in rel.split("/")):
            return None
        p = (self.target / rel).resolve()
        if self.target not in p.parents or not p.is_file():
            return None
        return p

    def text(self, p: pathlib.Path) -> str:
        if p not in self.cache:
            try:
                self.cache[p] = norm(p.read_text(encoding="utf-8", errors="replace")[:3_000_000])
            except OSError:
                self.cache[p] = ""
        return self.cache[p]

    def check(self, src: dict) -> dict | None:
        """Source record with located=True/False, or None when the file may not be cited at all."""
        rel = clean(src.get("file"), 200).replace("\\", "/")
        p = self.path(rel)
        if not p:
            return None
        quote = clean(src.get("quote"), 300)
        q = norm(quote)
        located = len(q) >= 8 and q in self.text(p)
        return {"file": p.relative_to(self.target).as_posix(), "sha256": file_sha(p), "loc": clean(src.get("loc"), 120),
                "quote": quote, "located": located}


def validate(raw: dict, target: pathlib.Path, allow_code: bool) -> tuple[dict, list[str]]:
    """Clean Claude's answer. Returns ({"summary", "items", "conflicts", "questions"}, warnings).
    Items keep their sources; an item is "candidate" when at least one quote was found, else "unsourced"."""
    srcs = Sources(target, allow_code)
    warn: list[str] = []
    items = []
    for it in (raw.get("items") or [])[:150]:
        typ = it.get("type")
        if typ not in PREFIX:
            warn.append(f"dropped item with unknown type {typ!r}")
            continue
        title, stmt = clean(it.get("title"), 120), clean(it.get("statement"), 600)
        if not title or not stmt:
            warn.append("dropped item without title or statement")
            continue
        checked, rejected = [], 0
        for s in (it.get("sources") or [])[:5]:
            c = srcs.check(s)
            if c:
                checked.append(c)
            else:
                rejected += 1
        if rejected:
            warn.append(f"{title[:60]!r}: {rejected} source(s) dropped (file missing, outside kb/sources"
                        f"{'' if allow_code else ' (no code in this project)'}, or not allowed)")
        located = any(c["located"] for c in checked)
        if checked and not located:
            warn.append(f"{title[:60]!r}: quote not found in the cited file, marked unsourced")
        prio = it.get("priority") if typ == "requirement" and it.get("priority") in ("must", "should", "could") else "unknown"
        items.append({"type": typ, "title": title, "statement": stmt, "priority": prio,
                      "confidence": "inferred" if it.get("confidence") == "inferred" else "stated",
                      "status": "candidate" if located else "unsourced", "sources": checked})
    conflicts = []
    for c in (raw.get("conflicts") or [])[:30]:
        checked = [x for x in (srcs.check(s) for s in (c.get("sources") or [])[:5]) if x]
        conflicts.append({"title": clean(c.get("title"), 120), "statement": clean(c.get("statement"), 600),
                          "sources": checked})
    questions = [{"question": clean(q.get("question"), 300), "why": clean(q.get("why"), 300),
                  "suggested": clean(q.get("suggested"), 300)} for q in (raw.get("questions") or [])[:20]
                 if clean(q.get("question"), 300)]
    return {"summary": clean(raw.get("summary"), 800), "items": items, "conflicts": conflicts,
            "questions": questions}, warn


def summary_text(k: dict, warn: list[str]) -> str:
    by = {}
    for i in k["items"]:
        by.setdefault(i["type"], [0, 0])
        by[i["type"]][0 if i["status"] == "candidate" else 1] += 1
    L = ["Knowledge from the sources:"]
    if k["summary"]:
        L.append(f"  Summary: {k['summary']}")
    for t, (ok, bad) in sorted(by.items()):
        L.append(f"  {t}: {ok} with a source" + (f", {bad} unsourced (go to OPEN.md)" if bad else ""))
    if k["conflicts"]:
        L.append(f"  Conflicts between sources: {len(k['conflicts'])} (go to OPEN.md)")
    if k["questions"]:
        L.append(f"  Questions: {len(k['questions'])} (go to OPEN.md)")
    for w in warn[:15]:
        L.append(f"  Dropped or marked: {w}")
    if len(warn) > 15:
        L.append(f"  ... and {len(warn) - 15} more")
    return "\n".join(L)


# ---------- merging into kb/knowledge.json ----------

def merge(old: dict, new: dict) -> dict:
    """Merge a validated extraction into the stored knowledge without losing approved work (copy on write)."""
    t = now()
    items = [dict(i) for i in old.get("items", [])]
    for i in items:
        i["seen_in_last_extract"] = False
    by_key = {(i["type"], norm_title(i["title"])): i for i in items if i["status"] != "superseded"}
    counters: dict[str, int] = {}
    for i in items:
        m = re.fullmatch(r"([A-Z]+)-(\d+)", i["id"])
        if m:
            counters[m.group(1)] = max(counters.get(m.group(1), 0), int(m.group(2)))

    def next_id(typ: str) -> str:
        p = PREFIX[typ]
        counters[p] = counters.get(p, 0) + 1
        return f"{p}-{counters[p]:03d}"

    for n in new["items"]:
        cur = by_key.get((n["type"], norm_title(n["title"])))
        if cur and cur["status"] == "approved":
            cur["seen_in_last_extract"] = True
            if norm(cur["statement"]) == norm(n["statement"]):
                cur["sources"] = n["sources"] or cur["sources"]  # refresh hashes and quotes
                continue
            rec = {**n, "id": next_id(n["type"]), "supersedes": cur["id"], "extracted_at": t, "seen_in_last_extract": True,
                   "trace_up": list(cur.get("trace_up", []))}
            items.append(rec)
            continue
        if cur:
            cur.update({k: v for k, v in n.items()}, extracted_at=t, seen_in_last_extract=True)
            cur.pop("stale_reason", None)
            continue
        rec = {**n, "id": next_id(n["type"]), "extracted_at": t, "seen_in_last_extract": True}
        items.append(rec)
        by_key[(n["type"], norm_title(n["title"]))] = rec
    for c in new["conflicts"]:
        c.setdefault("id", "KC-" + hashlib.sha1(norm(c["title"] + c["statement"]).encode(), usedforsecurity=False).hexdigest()[:6])
    for q in new["questions"]:
        q.setdefault("id", "KQ-" + hashlib.sha1(norm(q["question"]).encode(), usedforsecurity=False).hexdigest()[:6])
    return {"koa_version": KOA_VERSION, "updated": t, "summary": new["summary"] or old.get("summary", ""),
            "items": items, "conflicts": new["conflicts"], "questions": new["questions"]}


# ---------- rendering kb/*.md and OPEN.md ----------

def link(src: dict) -> str:
    f = src["file"]
    href = f[3:] if f.startswith("kb/") else "../" + f
    return f"[{pathlib.PurePosixPath(f).name}]({href.replace(' ', '%20')})" + (f" {src['loc']}" if src.get("loc") else "")


def cell(s: str) -> str:
    return s.replace("|", "/").replace("\n", " ")


GENERATED = ("<!-- Generated by tools/koa/koa.py from kb/knowledge.json on {date}. Do not edit by hand: fix the source\n"
             "     document and extract again, or approve items with `python tools/koa/koa.py approve <ID> --by <name>`. -->\n")


def table(items: list[dict], cols: list[str]) -> str:
    head = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n"
    rows = []
    for i in items:
        srcs = "; ".join(link(s) for s in i["sources"] if s.get("located")) or "no source found"
        st = i["status"] + (" (inferred)" if i.get("confidence") == "inferred" else "")
        vals = {"ID": i["id"], "Item": f"**{cell(i['title'])}**: {cell(i['statement'])}", "Priority": i.get("priority", ""),
                "Status": st, "Sources": srcs, "Term": f"**{cell(i['title'])}**", "Meaning": cell(i["statement"])}
        rows.append("| " + " | ".join(vals[c] for c in cols) + " |")
    return head + "\n".join(rows) + "\n" if rows else "_None found in the sources._\n"


def render(target: pathlib.Path, data: dict) -> dict[str, str]:
    date = now()[:10]
    live = [i for i in data["items"] if i["status"] in ("candidate", "approved", "stale")]
    by = lambda *ts: [i for i in live if i["type"] in ts]  # noqa: E731
    files = {}
    files["kb/requirements.md"] = (
        "# Requirements\n\n" + GENERATED.format(date=date) + "\nStatus: candidate = extracted by Claude with a quote "
        "found in the source; approved = confirmed by a person; stale = the source changed since.\n\n"
        + table(by("requirement"), ["ID", "Item", "Priority", "Status", "Sources"]))
    files["kb/constraints.md"] = (
        "# Constraints, assumptions and risks\n\n" + GENERATED.format(date=date)
        + "\n## Constraints\n\n" + table(by("constraint"), ["ID", "Item", "Status", "Sources"])
        + "\n## Assumptions\n\n" + table(by("assumption"), ["ID", "Item", "Status", "Sources"])
        + "\n## Risks\n\n" + table(by("risk"), ["ID", "Item", "Status", "Sources"]))
    files["kb/glossary.md"] = ("# Glossary\n\n" + GENERATED.format(date=date) + "\n"
                               + table(by("glossary"), ["ID", "Term", "Meaning", "Sources"]))
    files["kb/decisions-in-sources.md"] = (
        "# Decisions stated in the sources\n\n" + GENERATED.format(date=date)
        + "\nThese are decisions the documents say were made. Project decisions made by the approver go in DECISIONS.md.\n\n"
        + table(by("decision"), ["ID", "Item", "Status", "Sources"]))
    if by("module", "interface"):
        files["kb/code-map.md"] = (
            "# Code map\n\n" + GENERATED.format(date=date) + "\n## Modules\n\n" + table(by("module"), ["ID", "Item", "Status", "Sources"])
            + "\n## Interfaces\n\n" + table(by("interface"), ["ID", "Item", "Status", "Sources"]))
    uns = [i for i in data["items"] if i["status"] == "unsourced"]
    conf = "\n".join(f"- **{cell(c['title'])}** ({c['id']}): {cell(c['statement'])} " +
                     "; ".join(link(s) for s in c["sources"]) for c in data["conflicts"]) or "_None._"
    qs = "\n".join(f"- {cell(q['question'])} ({q['id']})" + (f" Suggested: {cell(q['suggested'])}" if q.get("suggested") else "")
                   for q in data["questions"]) or "_None._"
    un = "\n".join(f"- {cell(i['title'])} ({i['id']}): {cell(i['statement'])}" for i in uns) or "_None._"
    counts = {}
    for i in data["items"]:
        counts[i["status"]] = counts.get(i["status"], 0) + 1
    files["kb/summary.md"] = (
        "# Knowledge summary\n\n" + GENERATED.format(date=date) + "\n" + (data.get("summary") or "_No summary yet._")
        + "\n\nItems by status: " + (", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or "none")
        + ".\n\nFiles: [requirements](requirements.md), [constraints](constraints.md), [glossary](glossary.md), "
        "[decisions in sources](decisions-in-sources.md)" + (", [code map](code-map.md)" if "kb/code-map.md" in files else "")
        + ", [source index](INDEX.md).\n\n## Conflicts between sources\n\n" + conf
        + "\n\n## Open questions\n\n" + qs + "\n\n## Unsourced (no quote found; not used as facts)\n\n" + un + "\n")
    return files


def open_rows(data: dict, existing: str) -> list[str]:
    """Rows for OPEN.md: conflicts, questions and unsourced items not already listed (matched by id)."""
    d = now()[:10]
    rows = []
    for c in data["conflicts"]:
        if c["id"] not in existing:
            rows.append(f"| {c['id']} | {d} | Sources disagree: {cell(c['title'])}. {cell(c['statement'])} | "
                        "Decide which source wins; record in DECISIONS.md | open |")
    for q in data["questions"]:
        if q["id"] not in existing:
            rows.append(f"| {q['id']} | {d} | {cell(q['question'])} | {cell(q.get('suggested') or '')} | open |")
    for i in data["items"]:
        if i["status"] == "unsourced" and i["id"] not in existing:
            rows.append(f"| {i['id']} | {d} | No source found for: {cell(i['title'])}. {cell(i['statement'])} | "
                        "Point to a source document or drop it | open |")
    return rows


def write(target: pathlib.Path, validated: dict) -> dict:
    data = merge(load(target), validated)
    save(target, data)
    for rel, text in render(target, data).items():
        (target / rel).write_text(text, encoding="utf-8")
    op = target / "OPEN.md"
    if op.exists():
        text = op.read_text(encoding="utf-8")
        rows = open_rows(data, text)
        if rows:
            op.write_text(text.rstrip("\n") + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return data


# ---------- gate GT-KB ----------

def task_refs(target: pathlib.Path) -> set[str]:
    refs = set()
    for p in (target / "tasks").glob("T*.md") if (target / "tasks").exists() else []:
        refs |= set(re.findall(r"\b(?:REQ|CON)-\d{3,}\b", p.read_text(encoding="utf-8", errors="replace")))
    return refs


def project_info(target: pathlib.Path) -> tuple[str, str]:
    """Project name and approver from .claude/roles.yaml (JSON with # comments), with safe defaults."""
    p = target / ".claude/roles.yaml"
    try:
        text = "\n".join(line for line in p.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#"))
        roles = json.loads(text)
        return str(roles.get("project", {}).get("name") or target.name), str(roles.get("humans", {}).get("approver") or "approver")
    except (OSError, ValueError, AttributeError):
        return target.name, "approver"


def link_items(target: pathlib.Path, iid: str, ups: list[str]) -> int:
    data = load(target)
    idx = {i["id"]: i for i in data["items"]}
    if iid not in idx or any(u not in idx for u in ups):
        print(f"not found: {', '.join(x for x in [iid, *ups] if x not in idx)}")
        return 1
    cur = idx[iid].setdefault("trace_up", [])
    cur += [u for u in ups if u not in cur]
    save(target, data)
    print(f"{iid} trace_up: {', '.join(cur)}")
    return 0


def export_md(target: pathlib.Path, project: str | None = None) -> int:
    import koa_pack  # noqa: PLC0415
    name, approver = project_info(target)
    pack = koa_pack.export(target, load(target), target / koa_pack.PACK, project or name, approver)
    failed = [f"{c} {m}" for c, ms in pack.errors.items() if c != "KC-12" for m in ms]
    print(f"Wrote {koa_pack.PACK}/ ({len(pack.items)} items); {len(failed)} problem(s)")
    for f in failed[:20]:
        print(f"  {f}")
    return 1 if failed else 0


def check(target: pathlib.Path, strict: bool = False, update: bool = False) -> int:
    p = target / KNOWLEDGE
    if not p.exists():
        print("GT-KB: no kb/knowledge.json yet (nothing to check)")
        return 0
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        items = data["items"]
    except (json.JSONDecodeError, KeyError) as e:
        print(f"GT-KB FAIL: kb/knowledge.json cannot be read: {e}")
        return 1
    fails, notes = [], []
    for i in items:
        if i["status"] in ("superseded", "unsourced"):
            continue
        for s in i.get("sources", []):
            f = target / s["file"]
            reason = "source file is gone" if not f.is_file() else ("source changed" if file_sha(f) != s.get("sha256") else "")
            if reason:
                if i["status"] == "approved":
                    fails.append(f"{i['id']} is approved but its {reason}: {s['file']}")
                else:
                    notes.append(f"{i['id']}: {reason} ({s['file']})")
                if update and i["status"] != "stale":
                    i["stale_reason"], i["status_before_stale"], i["status"] = reason, i["status"], "stale"
                break
    refs = task_refs(target)
    must = [i for i in items if i["type"] == "requirement" and i.get("priority") == "must"
            and i["status"] in ("candidate", "approved")]
    uncovered = [i["id"] for i in must if i["id"] not in refs]
    if uncovered:
        msg = f"must-requirements with no task yet: {', '.join(uncovered[:20])}"
        (fails if strict and any(i["status"] == "approved" for i in must if i["id"] in uncovered) else notes).append(msg)
    unsourced = [i["id"] for i in items if i["status"] == "unsourced"]
    if unsourced:
        notes.append(f"unsourced items (not facts until someone gives a source): {', '.join(unsourced[:20])}")
    import koa_pack  # noqa: PLC0415
    name, approver = project_info(target)
    pf, pn = koa_pack.check_pack(target, data, name, approver)
    fails += pf
    notes += pn
    if update:
        save(target, data)
    for n in notes:
        print(f"GT-KB note: {n}")
    for f in fails:
        print(f"GT-KB FAIL: {f}")
    print(f"GT-KB {'FAIL' if fails else 'PASS'}: {len(items)} items, {len(fails)} blocking, {len(notes)} notes")
    return 1 if fails else 0


def approve(target: pathlib.Path, ids: list[str], by: str, force: bool) -> int:
    data = load(target)
    idx = {i["id"]: i for i in data["items"]}
    bad = 0
    for x in ids:
        i = idx.get(x)
        if not i:
            print(f"{x}: not found")
            bad = 1
            continue
        if i["status"] in ("unsourced", "stale") and not force:
            print(f"{x}: status {i['status']}; give it a source and extract again, or approve with --force "
                  "(recorded as approved without a checked source)")
            bad = 1
            continue
        missing = []
        for src in i.get("sources", []):  # re-approval after a source changed: the quote must still be there
            f = target / src["file"]
            if f.is_file() and norm(src.get("quote", "")) in norm(f.read_text(encoding="utf-8", errors="replace")):
                src["sha256"] = file_sha(f)
            else:
                missing.append(src["file"])
        if missing and not force:
            print(f"{x}: its quote is no longer in {', '.join(missing)}; extract again, or approve with --force")
            bad = 1
            continue
        if force and (missing or i["status"] in ("unsourced", "stale")):
            i["approved_without_checked_source"] = True
        i.update(status="approved", approved_by=by, approved_at=now())
        i.pop("stale_reason", None)
        if i.get("supersedes") in idx:
            idx[i["supersedes"]]["status"] = "superseded"
            idx[i["supersedes"]]["superseded_by"] = x
        print(f"{x}: approved by {by}")
    save(target, data)
    for rel, text in render(target, data).items():
        (target / rel).write_text(text, encoding="utf-8")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description="KOA knowledge layer of KOA Kit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract", help="ask Claude (read-only) for knowledge candidates from kb/sources (and code)")
    e.add_argument("--target", default=".")
    e.add_argument("--code", action="store_true", help="the project has source code: include it")
    e.add_argument("--lang", default="en")
    e.add_argument("--budget", type=float, default=3.0, help="USD cap for this Claude call")
    w = sub.add_parser("write", help="check the extraction and write kb/knowledge.json, kb/*.md, OPEN.md rows")
    w.add_argument("--target", default=".")
    w.add_argument("--raw", default=RAW)
    w.add_argument("--code", action="store_true", help="allow code files as sources")
    c = sub.add_parser("check", help="gate GT-KB: stale or missing sources, must-requirements without a task")
    c.add_argument("--target", default=".")
    c.add_argument("--strict", action="store_true", help="also fail when an approved must-requirement has no task")
    c.add_argument("--update", action="store_true", help="mark stale items in kb/knowledge.json")
    a = sub.add_parser("approve", help="a person confirms items")
    a.add_argument("ids", nargs="+")
    a.add_argument("--by", required=True)
    a.add_argument("--force", action="store_true")
    a.add_argument("--target", default=".")
    lk = sub.add_parser("link", help="record where an item comes from (trace_up in the Markdown pack)")
    lk.add_argument("id")
    lk.add_argument("--up", nargs="+", required=True)
    lk.add_argument("--target", default=".")
    xm = sub.add_parser("export-md", help="write kb/knowledge.json as a KOA Markdown knowledge pack")
    xm.add_argument("--target", default=".")
    xm.add_argument("--project")
    ls = sub.add_parser("list")
    ls.add_argument("--target", default=".")
    ls.add_argument("--type")
    ls.add_argument("--status")
    o = ap.parse_args()
    target = pathlib.Path(o.target).resolve()
    if o.cmd == "extract":
        scan = None
        if o.code:
            import propose  # noqa: PLC0415
            scan = propose.scan(target)
        raw = extract(target, scan, o.lang, o.budget)
        out = target / RAW
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        k, warn = validate(raw, target, o.code)
        print(summary_text(k, warn))
        print(f"Saved {out.relative_to(target)}. Write it to kb/: python tools/koa/koa.py write")
        return 0
    if o.cmd == "write":
        raw = json.loads((target / o.raw).read_text(encoding="utf-8"))
        k, warn = validate(raw, target, o.code)
        print(summary_text(k, warn))
        data = write(target, k)
        print(f"Wrote {KNOWLEDGE} ({len(data['items'])} items) and kb/*.md")
        if (target / "kb/10_KOA_Standard_Knowledge").is_dir():
            export_md(target)
        return 0
    if o.cmd == "check":
        return check(target, o.strict, o.update)
    if o.cmd == "approve":
        rc = approve(target, o.ids, o.by, o.force)
        if (target / "kb/10_KOA_Standard_Knowledge").is_dir():
            export_md(target)
        return rc
    if o.cmd == "link":
        rc = link_items(target, o.id, o.up)
        if rc == 0 and (target / "kb/10_KOA_Standard_Knowledge").is_dir():
            export_md(target)
        return rc
    if o.cmd == "export-md":
        return export_md(target, o.project)
    data = load(target)
    for i in data["items"]:
        if (not o.type or i["type"] == o.type) and (not o.status or i["status"] == o.status):
            print(f"{i['id']:9} {i['status']:10} {i['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
