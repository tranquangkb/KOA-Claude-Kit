#!/usr/bin/env python3
"""Write kb/knowledge.json as a KOA Markdown knowledge pack (the standard shared with KOA-M365-Agent).

  python tools/koa/koa.py export-md [--target .] [--project NAME]     # writes kb/10_KOA_Standard_Knowledge/
  python tools/koa/koa.py check                                       # GT-KB also checks the pack when it exists

kb/knowledge.json stays the Kit's working store; the pack is its Markdown form, written by this script, so the Kit
and the Copilot agent read and check knowledge the same way (tools/koa/standard/KOA_KNOWLEDGE_STANDARD.md,
tools/koa/check_knowledge.py). Mapping:

  Kit item (kb/knowledge.json)   pack
  requirement REQ-nnn            02_Knowledge/REQ-nnn_*.md
  constraint  CON-nnn            02_Knowledge/RUL-nnn_*.md (a rule; link it to a requirement with koa.py link)
  decision    DEC-nnn            04_Decisions_Risks_Gaps/DEC-nnn_*.md
  interface   API-nnn            02_Knowledge/API-nnn_*.md
  module      MOD-nnn            02_Knowledge/CMP-nnn_*.md
  glossary    TERM-nnn           a row of 02_Knowledge/GLOSSARY.md
  risk RISK-nnn, assumption ASM-nnn   rows RSK-nnn, ASM-nnn of 04_Decisions_Risks_Gaps/RAID_REGISTER.md
  unsourced items, conflicts (KC-...), questions (KQ-...)   rows of GAP_REGISTER.md
  candidate, approved, stale, superseded   CANDIDATE, APPROVED, STALE, SUPERSEDED

Files this script writes carry `generated_by: koa.py export-md` and are replaced on each export. Files people add to
the pack (documents, the workflow and its log, lessons, gate results, the review report) are never touched; a missing
register is created empty once.
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_knowledge as ck  # noqa: E402

PACK = "kb/10_KOA_Standard_Knowledge"
MARK = "koa.py export-md"
# Kit type -> (pack type, prefix, folder)
ITEM_TYPES = {"requirement": ("requirement", "REQ", "02_Knowledge"), "constraint": ("rule", "RUL", "02_Knowledge"),
              "decision": ("decision", "DEC", "04_Decisions_Risks_Gaps"), "interface": ("api", "API", "02_Knowledge"),
              "module": ("component", "CMP", "02_Knowledge")}
KIT_PREFIX = {"CON": "RUL", "MOD": "CMP", "RISK": "RSK", "TERM": "GLO"}
STATUS = {"candidate": "CANDIDATE", "approved": "APPROVED", "stale": "STALE", "superseded": "SUPERSEDED"}
NOT_STATED = "Not stated in the sources."


def pack_id(kit_id: str) -> str:
    m = re.fullmatch(r"([A-Z]+)-(\d+)", kit_id)
    return f"{KIT_PREFIX.get(m.group(1), m.group(1))}-{m.group(2)}" if m else kit_id


def slug(title: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return s[:40].rstrip("-") or "item"


def yval(v) -> str:
    """A front matter value in the subset check_knowledge.py reads without PyYAML."""
    if isinstance(v, list):
        return "[" + ", ".join(yval(x) for x in v) + "]"
    s = str(v)
    return json.dumps(s, ensure_ascii=False) if (not s or re.search(r"[:#\[\]{},\"'&*!|>%@`]|^\s|\s$", s)) else s


def front(fields: dict) -> str:
    lines = ["---"]
    for k, v in fields.items():
        if k == "quotes":
            if not v:
                lines.append("quotes: []")
                continue
            lines.append("quotes:")
            for q in v:
                lines.append(f"  - source: {q['source']}")
                lines.append(f"    text: {json.dumps(q['text'], ensure_ascii=False)}")
            continue
        lines.append(f"{k}: {yval(v)}")
    return "\n".join(lines) + "\n---\n"


def cell(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).replace("|", "/").strip() or "-"


def table(cols: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    return "\n".join(out + ["| " + " | ".join(cell(c) for c in r) + " |" for r in rows]) + "\n"


def day(stamp: str, fallback: str) -> str:
    return (stamp or fallback or "1970-01-01")[:10]


class Export:
    def __init__(self, target: pathlib.Path, data: dict, project: str, approver: str):
        self.target, self.data, self.project, self.owner = target, data, project, "approver"
        self.approver = approver
        self.today = day(data.get("updated", ""), "")
        self.files: dict[str, str] = {}      # pack-relative path -> text (generated)
        self.sources: dict[str, dict] = {}   # kb source file -> {id, sha256}
        self.gaps: list[list[str]] = []

    def src_id(self, s: dict) -> str:
        f = s["file"]
        if f not in self.sources:
            self.sources[f] = {"id": f"SRC-{len(self.sources) + 1:03d}", "sha256": s.get("sha256", "")}
        return self.sources[f]["id"]

    def base(self, pid: str, kind: str, title: str, status: str, updated: str, extra: dict) -> dict:
        return {"id": pid, "type": kind, "title": title, "project": self.project, "status": status,
                "version": "1.0.0" if status == "APPROVED" else "0.1.0", "owner": self.owner, "updated": updated,
                "generated_by": MARK, **extra}

    def items(self) -> None:
        by_id = {i["id"]: i for i in self.data.get("items", [])}
        for i in sorted(self.data.get("items", []), key=lambda x: x["id"]):
            if i["status"] == "unsourced":
                self.gaps.append([f"No source found for {i['type']} \"{i['title']}\"", "cannot be used as a fact",
                                  self.owner, "OPEN"])
                continue
            if i["type"] not in ITEM_TYPES:
                continue
            kind, prefix, folder = ITEM_TYPES[i["type"]]
            pid, status = pack_id(i["id"]), STATUS.get(i["status"], "CANDIDATE")
            located = [s for s in i.get("sources", []) if s.get("located")]
            srcs = sorted({self.src_id(s) for s in located})
            quotes = [{"source": self.src_id(s), "text": s["quote"][:300]} for s in located if s.get("quote")]
            ups = [pack_id(u) for u in i.get("trace_up", []) if u in by_id]
            opens = []
            if ck.TYPES[kind][4] and not ups:
                opens.append(f"trace_up missing: link it with koa.py link {i['id']} <id it comes from>")
            extra = {"kit_id": i["id"], "sources": srcs, "quotes": quotes, "trace_up": ups}
            if status == "APPROVED":
                extra |= {"approved_by": i.get("approved_by", self.approver), "approved_on": day(i.get("approved_at", ""), self.today)}
            if i.get("supersedes"):
                extra["supersedes"] = [pack_id(i["supersedes"])]
            if status == "SUPERSEDED" and i.get("superseded_by"):
                extra["superseded_by"] = [pack_id(i["superseded_by"])]
            extra["open_items"] = opens
            fm = self.base(pid, kind, i["title"], status, day(i.get("approved_at") or i.get("extracted_at", ""),
                                                                    self.today), extra)
            self.files[f"{folder}/{pid}_{slug(i['title'])}.md"] = front(fm) + self.body(pid, kind, i, opens)

    def body(self, pid: str, kind: str, i: dict, opens: list[str]) -> str:
        stmt = i["statement"].strip()
        prio = f"\n\nPriority: {i['priority']}." if i.get("priority") not in (None, "", "unknown") else ""
        sections = {
            "requirement": {"Statement": stmt + prio, "Rationale": NOT_STATED, "Acceptance criteria": NOT_STATED},
            "rule": {"Purpose": "A constraint stated in the sources.", "Scope": "The whole project.", "Rule": stmt,
                     "Exceptions": NOT_STATED},
            "decision": {"Context": NOT_STATED, "Options": NOT_STATED, "Decision": stmt, "Consequences": NOT_STATED},
            "api": {"Purpose": stmt, "Endpoint": NOT_STATED, "Request": NOT_STATED, "Response": NOT_STATED,
                    "Errors": NOT_STATED},
            "component": {"Purpose": stmt, "Location": NOT_STATED, "Interfaces": NOT_STATED},
        }[kind]
        sections["Open items"] = "\n".join(f"- {o}" for o in opens) or "None."
        text = f"# {pid} {i['title']}\n\nExported from `kb/knowledge.json` ({i['id']}); change it there, not here.\n"
        return text + "".join(f"\n## {h}\n\n{v}\n" for h, v in sections.items())

    def registers(self) -> None:
        items = self.data.get("items", [])
        terms = [i for i in items if i["type"] == "glossary" and i["status"] not in ("unsourced", "superseded")]
        if terms:
            fm = self.base("GLO-001", "glossary", "Glossary", "CANDIDATE", self.today, {
                "sources": sorted({self.src_id(s) for i in terms for s in i.get("sources", []) if s.get("located")}),
                "open_items": []})
            rows = [[i["title"], i["statement"], ", ".join(f"[[{self.src_id(s)}]]" for s in i.get("sources", [])
                                                           if s.get("located")) or "-"] for i in terms]
            self.files["02_Knowledge/GLOSSARY.md"] = front(fm) + "# GLO-001 Glossary\n\n## Terms\n\n" + table(
                ["Term", "Meaning", "Source"], rows)
        raid = [[pack_id(i["id"]), "Risk" if i["type"] == "risk" else "Assumption", i["statement"], "Not rated",
                 self.owner, "OPEN" if i["status"] != "approved" else "ACCEPTED"]
                for i in items if i["type"] in ("risk", "assumption") and i["status"] not in ("unsourced", "superseded")]
        self.register("04_Decisions_Risks_Gaps/RAID_REGISTER.md", "REG-RAID-REGISTER",
                      "Risks, assumptions, issues, dependencies", ck.REGISTERS["RAID_REGISTER.md"][2], raid)
        for c in self.data.get("conflicts", []):
            self.gaps.append([f"Sources disagree ({c.get('id', '')}): {c.get('title', '')}", "needs a decision",
                              self.owner, "OPEN"])
        for q in self.data.get("questions", []):
            self.gaps.append([f"Open question ({q.get('id', '')}): {q.get('question', '')}", "-", self.owner, "OPEN"])
        self.register("04_Decisions_Risks_Gaps/GAP_REGISTER.md", "REG-GAP-REGISTER", "Gaps and unknowns",
                      ck.REGISTERS["GAP_REGISTER.md"][2],
                      [[f"GAP-{n:03d}", *g] for n, g in enumerate(self.gaps, 1)])
        man = {}
        mp = self.target / "kb/sources/manifest.json"
        if mp.exists():
            man = {f"kb/sources/{v['out']}": v for v in json.loads(mp.read_text(encoding="utf-8")).values()}
        rows = [[s["id"], man.get(f, {}).get("title") or pathlib.Path(f).name, f, s["sha256"] or "id:unknown", "READ",
                 day(man.get(f, {}).get("converted_at", ""), self.today)]
                for f, s in sorted(self.sources.items(), key=lambda x: x[1]["id"])]
        self.register("01_Source_Evidence/SOURCE_REGISTER.md", "REG-SOURCE-REGISTER", "Source register",
                      ck.REGISTERS["SOURCE_REGISTER.md"][2], rows)
        summary = self.data.get("summary", "") or NOT_STATED
        fm = self.base("PRJ-001", "profile", self.project, "CANDIDATE", self.today, {"open_items": []})
        self.files["00_Project_Profile/PROJECT_PROFILE.md"] = front(fm) + (
            f"# PRJ-001 {self.project}\n\n## Summary\n\n{summary}\n\n## Scope\n\n{NOT_STATED}\n\n"
            f"## Lifecycle phases\n\n{NOT_STATED}\n\n## Stakeholders\n\nApprover: {self.approver}.\n\n"
            f"## Constraints\n\nSee the rules (RUL) in 02_Knowledge.\n\n## Open items\n\nNone.\n")

    def register(self, rel: str, rid: str, title: str, cols: list[str], rows: list[list[str]]) -> None:
        fm = {"id": rid, "type": "register", "title": title, "project": self.project, "status": "CANDIDATE",
              "version": "0.1.0", "owner": self.owner, "updated": self.today, "generated_by": MARK}
        self.files[rel] = (front(fm) + f"# {title}\n\nGenerated by `tools/koa/koa.py export-md` from `kb/`; "
                           "do not edit.\n\n" + table(cols, rows))

    def empty_registers(self) -> dict[str, str]:
        """Registers people fill in; created once when missing."""
        out = {}
        for name, (folder, _, cols) in ck.REGISTERS.items():
            rel = f"{folder}/{name}"
            if rel in self.files or name in ck.OPTIONAL:
                continue
            fm = {"id": "REG-" + name[:-3].replace("_", "-"), "type": "register", "title": name[:-3].replace("_", " ").title(),
                  "project": self.project, "status": "CANDIDATE", "version": "0.1.0", "owner": self.owner,
                  "updated": self.today}
            if name == "REVIEW_REPORT.md":
                body = "# Review report\n\n## Subject\n\nNone yet.\n\n## Reviewer\n\nNone yet.\n\n## Findings\n\nNone.\n\n## Conclusion\n\nNone yet.\n"
            else:
                body = f"# {fm['title']}\n\n" + table(cols, [])
            out[rel] = front(fm) + body
        fm = {"id": "REG-INDEX", "type": "register", "title": "Pack index", "project": self.project,
              "status": "CANDIDATE", "version": "0.1.0", "owner": self.owner, "updated": self.today}
        out[ck.INDEX] = front(fm) + f"# {self.project} knowledge pack\n\n" + table(ck.INDEX_COLUMNS, [])
        return out


def export(target: pathlib.Path, data: dict, out: pathlib.Path, project: str, approver: str) -> ck.Pack:
    e = Export(target, data, project, approver)
    e.items()
    e.registers()
    for s in ck.SECTIONS:
        (out / s).mkdir(parents=True, exist_ok=True)
    for p in out.rglob("*.md"):  # remove what an earlier export wrote and this one does not
        fm, _ = ck.front_matter(p.read_text(encoding="utf-8"))
        if fm and fm.get("generated_by") == MARK and p.relative_to(out).as_posix() not in e.files:
            p.unlink()
    for rel, text in e.empty_registers().items():
        if not (out / rel).exists():
            (out / rel).write_text(text, encoding="utf-8")
    for rel, text in e.files.items():
        (out / rel).write_text(text, encoding="utf-8")
    return ck.run(out, write=True, sources_root=str(target))


def check_pack(target: pathlib.Path, data: dict, project: str, approver: str) -> tuple[list[str], list[str]]:
    """GT-KB part for the pack: (fails, notes). The pack must be current (as export-md would write it) and pass the
    checks of the standard."""
    pack = target / PACK
    if not pack.is_dir():
        return [], [f"no Markdown knowledge pack yet; write one with: python tools/koa/koa.py export-md "
                    f"(it goes to {PACK}/)"]
    import tempfile  # noqa: PLC0415
    with tempfile.TemporaryDirectory() as tmp:
        fresh = pathlib.Path(tmp) / "pack"
        shutil.copytree(pack, fresh)
        result = export(target, data, fresh, project, approver)
        stale = sorted(p.relative_to(fresh).as_posix() for p in fresh.rglob("*") if p.is_file()
                       and (not (pack / p.relative_to(fresh)).is_file()
                            or (pack / p.relative_to(fresh)).read_bytes() != p.read_bytes()))
        gone = sorted(p.relative_to(pack).as_posix() for p in pack.rglob("*") if p.is_file()
                      and not (fresh / p.relative_to(pack)).exists())
    fails = [f"pack {PACK} is not current ({', '.join((stale + gone)[:5])}); run: python tools/koa/koa.py export-md"] \
        if stale or gone else []
    for code, msgs in result.errors.items():
        if code != "KC-12" and msgs:
            fails += [f"{code} {m}" for m in msgs[:5]]
    return fails, [f"pack: {n}" for n in result.notes]
