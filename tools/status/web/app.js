// KOA Kit progress page. Every value from the server is shown as text (never as HTML).
"use strict";
const KEY = new URLSearchParams(location.search).get("key") || "";
const view = document.getElementById("view");
const search = document.getElementById("search");
const REFRESH_MS = 5000;
let timer = null;
let lastRoute = "";

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "href") el.setAttribute("href", v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const kid of kids.flat(Infinity)) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

// Each answer is kept; a refresh that brings nothing new leaves the page as it is (the server also answers 304).
const seen = new Map();
const lastCI = new Map();  // the last CI answer per task, so a redraw keeps the CI shapes while CI reloads
let changed = false;
async function api(path) {
  const res = await fetch("api/" + path + (KEY ? (path.includes("?") ? "&" : "?") + "key=" + encodeURIComponent(KEY) : ""));
  const text = await res.text();
  const body = JSON.parse(text || "{}");
  if (!res.ok) throw new Error(body.error || res.statusText);
  const isNew = seen.get(path) !== text;
  if (isNew) { seen.set(path, text); changed = true; }
  Object.defineProperty(body, "_new", { value: isNew });
  return body;
}

const TONE = { PASS: "good", FAIL: "bad", NOT_RUN: "idle", STALE: "warn", success: "good", failure: "bad",
  cancelled: "idle", skipped: "idle", done: "good", failed: "bad", running: "warn", in_progress: "warn", queued: "warn",
  waiting: "warn", pending: "warn" };
const chip = (text, tone) => h("span", { class: "chip " + (tone || TONE[text] || "idle") }, text);
const when = (s) => {  // times with a zone (GitHub's "Z", the logs' "+07:00") are shown in this device's time
  if (/(Z|[+-]\d\d:\d\d)$/.test(s || "")) {
    const d = new Date(s);
    if (!Number.isNaN(d.getTime())) {
      const p = (n) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
    }
  }
  return (s || "").replace("T", " ").slice(0, 16);
};
const q = () => search.value.trim().toLowerCase();
const matches = (...parts) => !q() || parts.join(" ").toLowerCase().includes(q());
const empty = (text) => h("div", { class: "empty" }, text);
const link = (href, text) => h("a", { href }, text);
const num = (n) => Number(n).toLocaleString();
const reasonTone = (status) => ["blocked", "review_fail"].includes(status) ? "bad" : "warn";
const verdictChip = (s) => s && s.verdict ? chip(s.verdict, s.verdict === "PASS" ? "good" : "bad") : null;
// the result is red only when the run failed, tests failed or a step failed; a word in the prose does not count
const resultBad = (a, s) => a.status === "failed" || s.tests_failed > 0 || s.failed_steps > 0;
const answerText = (a, s) => s.verdict ? s.reasons || "" : a.output;
const SENTENCE = new Set(["state", "agent_start", "agent_end", "gates_start", "gates_end"]);
const stepText = (e) => SENTENCE.has(e.kind) ? e.text : `${e.kind}: ${e.text}`;

// ---------- views ----------

async function boardView() {
  const b = await api("board");
  document.getElementById("n-open").textContent = b.open.length || "";
  const running = Object.values(b.columns).flatMap((c) => c.tasks).reduce((n, t) => n + t.running.length, 0) + b.adhoc_running;
  document.getElementById("n-run").textContent = running || "";
  const done = (b.columns.done || { tasks: [] }).tasks.length;
  const kpi = (n, label, hot) => h("div", { class: "kpi" + (hot ? " hot" : "") }, h("b", {}, n), h("span", {}, label));
  const kpis = h("div", { class: "kpis" },
    kpi(b.open.length, "waiting for the approver", b.open.length > 0),
    kpi(running, "agents running"),
    kpi(done, "tasks done"),
    kpi(b.total_usd.toFixed(2), "USD spent"));
  const cols = Object.entries(b.columns).map(([key, col]) => {
    const cards = col.tasks.filter((t) => matches(t.id, t.title, t.reason, t.label)).map((t) =>
      h("a", { class: "card", href: "#/task/" + t.id },
        h("div", { class: "top" }, h("b", {}, t.id), chip(t.label, t.tone)),
        h("div", { class: "t" }, t.title || "(no title)"),
        h("div", { class: "meta" },
          t.running.length ? [h("span", { class: "dot" }), t.running.join(", ") + " running"] : null,
          Object.entries(t.gates).map(([g, r]) => h("span", { class: "g " + (TONE[r] || "idle"), title: g + " " + r }, g.slice(3))),
          t.rounds ? h("span", {}, `round ${t.rounds}/${t.max_rounds}`) : null,
          t.usd ? h("span", {}, `${t.usd.toFixed(2)} USD`) : null),
        t.waits ? h("div", { class: "waits" }, t.waits) : null,
        t.reason ? h("div", { class: "reason " + reasonTone(t.status) }, t.reason) : null));
    return h("div", { class: "col " + key }, h("h2", {}, h("i", {}), h("span", {}, col.title), h("em", {}, cards.length)),
      cards.length ? cards : empty("None"));
  });
  const u = b.queue || {};
  const lines = [u.limit_until ? `The usage limit of the Claude account is reached. Work goes on at ${when(u.limit_until)}.` : null,
    u.running ? `The queue works on ${u.running} since ${when(u.updated)}.` : u.note ? `The queue ended ${when(u.updated)}: ${u.note}.` : null].filter(Boolean);
  return [kpis, lines.length ? h("p", { class: "queue" + (u.limit_until ? " warn" : "") }, lines.join(" ")) : null, h("div", { class: "board" }, cols)];
}

async function taskView(id) {
  const t = await api("task/" + id);
  const r = t.row || {};
  document.getElementById("title").textContent = `${id} ${r.title || ""}`;
  const running = t.agents.filter((a) => a.status === "running");
  const last = t.history.filter((e) => e.at).at(-1) || t.history.at(-1);  // steps without a time (a review file) sort last
  const now = h("div", { class: "panel" }, h("h2", {}, "Now"),
    h("dl", {},
      h("dt", {}, "Status"), h("dd", {}, r.status ? chip(r.label || r.status, r.tone || (r.status === "merged" ? "good" : /block|fail/.test(r.status) ? "bad" : "warn")) : "-"),
      h("dt", {}, "Running"), h("dd", {}, running.length ? running.map((a) => [h("span", { class: "dot" }), " ", link(`#/task/${id}/agent/${a.file}`, a.agent), " "]) : "nothing"),
      h("dt", {}, "Last step"), h("dd", {}, last ? `${when(last.at)} ${stepText(last)}` : "-"),
      h("dt", {}, "Rounds"), h("dd", {}, r.rounds ? `${r.rounds}/${r.max_rounds}` : "-"),
      h("dt", {}, "Review"), h("dd", {}, r.review || "-"),
      h("dt", {}, "Cost"), h("dd", {}, r.usd !== undefined ? `${r.usd.toFixed(2)} USD, ${num(r.tokens)} tokens` : "-")),
    r.reason ? h("div", { class: "reason " + reasonTone(r.status) }, r.reason) : null,
    t.waiting.length ? h("div", {}, "Waiting for the approver: ", t.waiting.map((o) => o.join(" · ")).join("; ")) : null);
  const hist = t.history.filter((e) => matches(e.kind, e.text)).map((e) => h("li", {},
    h("span", { class: "when" }, when(e.at) || "-"), h("span", { class: "kind" }, e.kind),
    e.log ? link(`#/task/${id}/gate/${e.log}`, e.text) : h("span", {}, e.text)));
  const agents = t.agents.filter((a) => matches(a.agent, a.what, a.status)).reverse().map((a) => h("li", {},
    h("span", { class: "when" }, when(a.started)), chip(a.status), link(`#/task/${id}/agent/${a.file}`, a.agent),
    h("span", { class: "muted" }, a.what)));
  const cat = await api("gates").catch(() => ({ gates: [], ci: { jobs: [] } }));
  const gates = t.gate_runs.slice().reverse().map((g) => h("li", {},
    h("span", { class: "when" }, g.stamp), g.log ? link(`#/task/${id}/gate/${g.log}`, "open") : h("span", { class: "muted" }, "no log"),
    allGates(cat, g.results.filter((x) => x.gate !== "GT-SCOPE"), {})));
  const st = r.status || "";
  const scope = t.gate_runs.flatMap((g) => g.results).filter((x) => x.gate === "GT-SCOPE").at(-1);
  const orch = [["GT-IN", ["approved", "doing", "review", "waiting_human", "merged", "blocked", "review_fail"].includes(st) ? "PASS" : "", st === "draft" ? "the brief is a draft" : ""],
    ["GT-SCOPE", scope ? scope.result : "", scope ? scope.note : "after the coder"],
    ["GT-REVIEW", ["PASS", "FAIL", "STALE"].includes(r.review) ? r.review : "", r.review && r.review !== "NOT_RUN" ? `review ${r.review}` : "after the gates pass"],
    ["GT-HUMAN", st === "merged" ? "PASS" : st === "waiting_human" ? "waiting" : "", st === "waiting_human" ? "waiting for the approver" : "before the merge, when required"]]
    .filter(([g]) => cat.gates.some((x) => x.name === g));
  const wf = await api("workflow/task/" + id).catch(() => ({ exists: false }));
  const ci = h("ul", { class: "rows" }, h("li", { class: "muted" }, "Loading GitHub Actions…"));
  const flow = taskFlowBox(t, wf, "Workflow");
  api("ci/" + id).then((c) => {
    ci.replaceChildren(...ciRows(c));
    flow.update(c);
  }).catch((e) => ci.replaceChildren(h("li", { class: "muted" }, e.message)));
  return [flow, now, h("div", { class: "grid2" },
    h("div", { class: "panel" }, h("h2", {}, "History"), h("ul", { class: "rows" }, hist.length ? hist : empty("No steps recorded yet"))),
    h("div", {},
      h("div", { class: "panel" }, h("h2", {}, "Agents"), h("ul", { class: "rows" }, agents.length ? agents : empty("No agent output recorded yet"))),
      h("div", { class: "panel" }, h("h2", {}, "Gates on this machine"), h("p", {}, link("#/gates", "What each gate runs ›")),
        h("ul", { class: "rows" }, gates.length ? gates : empty("No gate runs yet")),
        h("h3", {}, "Orchestrator gates"), h("div", { class: "gate-all" }, orch.map(([g, res, note]) => gchip(g, res, note)))),
      h("div", { class: "panel" }, h("h2", {}, "GitHub Actions"), ci)))];
}

function ciRows(c) {
  if (c.note) return [h("li", { class: "muted" }, c.note)];
  const rows = c.runs.filter((r) => matches(r.name, r.branch, r.conclusion, r.event)).map((r) => h("li", {},
    h("span", { class: "when" }, when(r.at)), chip(r.conclusion || r.status), link(`#/ci/run/${r.id}`, r.name),
    h("span", { class: "muted" }, `${r.branch} · ${r.sha}`)));
  return rows.length ? rows : [empty("No runs")];
}

const VERB = { Read: "Read", Edit: "Edited", MultiEdit: "Edited", NotebookEdit: "Edited", Write: "Wrote", Bash: "Ran",
  Grep: "Searched", Glob: "Listed", WebFetch: "Opened", WebSearch: "Searched the web", Task: "Asked an agent",
  Agent: "Asked an agent", TodoWrite: "Updated its to-do list" };
const dur = (s) => s === null || s === undefined ? "-" : s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${s % 60}s`
  : `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;

async function agentView(id, file) {
  const a = await api(`agent/${id}/${file}`);
  const s = a.summary || { steps: [], files: [], gates: {}, errors: [] };
  document.getElementById("title").textContent = `${id} · ${a.agent}`;
  const running = a.status === "running";
  const gateList = Object.entries(s.gates);
  const gatesBad = gateList.filter(([, r]) => r === "FAIL").length;
  const stat = (n, label, tone) => h("div", { class: "stat " + (tone || "") }, h("b", {}, n), h("span", {}, label));
  const head = h("div", { class: "panel sum" },
    h("div", { class: "sum-top" }, chip(a.status), verdictChip(s), h("b", {}, a.agent),
      h("span", { class: "muted" }, a.source === "orchestrator" ? "run by the orchestrator" : "sub-agent in a Claude Code session")),
    h("p", { class: "result" + (resultBad(a, s) ? " bad" : "") },
      running ? "Still running. This page updates by itself." : (s.result || "No answer recorded.")),
    h("p", { class: "asked" }, h("span", { class: "muted" }, "Asked: "), (a.task || "").split("\n").find((l) => l.trim()) || "-"),
    h("div", { class: "stats" },
      stat(s.file_count, s.file_count === 1 ? "file changed" : "files changed"),
      stat(s.command_count, s.command_count === 1 ? "command run" : "commands run"),
      stat(s.tests_failed ? `${s.tests_passed} / ${s.tests_failed}` : s.tests_passed, s.tests_failed ? "tests passed / failed" : "tests passed",
        s.tests_failed ? "bad" : s.tests_passed ? "good" : ""),
      stat(gateList.length ? `${gateList.length - gatesBad}/${gateList.length}` : "-", "gates passed", gatesBad ? "bad" : gateList.length ? "good" : ""),
      stat(s.error_count, s.error_count === 1 ? "error" : "errors", s.error_count ? "bad" : "")),
    h("dl", { class: "facts" },
      h("dt", {}, "Started"), h("dd", {}, when(a.started) || "-"),
      h("dt", {}, "Took"), h("dd", {}, running ? "running" : dur(s.seconds)),
      h("dt", {}, "Tokens"), h("dd", {}, s.tokens ? num(s.tokens) : "-"),
      h("dt", {}, "Cost"), h("dd", {}, s.cost_usd ? `${Number(s.cost_usd).toFixed(2)} USD` : "-")));
  const steps = s.steps.filter((x) => matches(x.tool, x.target, x.note || ""));
  const timeline = h("div", { class: "panel" },
    h("h2", {}, "What it did", h("span", { class: "muted small" },
      s.steps_from === "transcript" ? ` · ${s.steps.length} steps` : " · from its answer")),
    steps.length ? h("ol", { class: "steps" }, steps.map((x) => h("li", { class: x.ok === false ? "fail" : "" },
      h("span", { class: "verb" }, VERB[x.tool] || x.tool), h("code", {}, x.target || ""),
      x.ok === false ? h("span", { class: "why" }, x.note ? `failed: ${x.note}` : "failed") : null)))
      : empty(running ? "Steps show when the agent finishes." : "No steps recorded."));
  const extra = [];
  if (s.errors.length) extra.push(h("div", { class: "panel" }, h("h2", {}, "Lines that mention an error"),
    h("ul", { class: "rows" }, s.errors.map((e) => h("li", {}, e)))));
  if (s.files.length) extra.push(h("div", { class: "panel" }, h("h2", {}, "Files changed"),
    h("ul", { class: "rows" }, s.files.map((f) => h("li", {}, h("code", {}, f))))));
  const raw = (label, text, open) => h("details", { class: "raw", open: open ? "" : null }, h("summary", {}, label), pre(text));
  const cmds = s.steps.filter((x) => x.tool === "Bash");
  if (cmds.length) extra.push(h("div", { class: "panel" }, h("h2", {}, "Commands"),
    h("ul", { class: "rows" }, cmds.map((x) => h("li", {}, chip(x.ok === false ? "failed" : "done"), h("code", {}, x.target),
      x.note ? h("span", { class: "bad small" }, x.note) : null)))));
  return [head, h("div", { class: "grid2" }, timeline, h("div", {}, extra)),
    raw("Full answer", answerText(a, s) || (running ? "Still running…" : "(no output)"), !!q()),
    raw("Full request", a.task || "", false)];
}

// Long text shows a page at a time: the next page loads when the end comes into view, or with the button.
const PAGE = 300;
function pre(text) {
  const lines = String(text || "").split("\n");
  const shown = q() ? lines.filter((l) => l.toLowerCase().includes(q())) : lines;
  if (!shown.length || (shown.length === 1 && !shown[0])) return h("pre", {}, q() ? "No line matches the search." : "");
  const box = h("pre", {}, shown.slice(0, PAGE).join("\n"));
  if (shown.length <= PAGE) return box;
  let n = PAGE;
  const more = h("button", { class: "more" }, "");
  const label = () => { more.textContent = `Show ${Math.min(PAGE, shown.length - n)} more of ${shown.length - n} lines`; };
  const next = () => {
    box.append("\n" + shown.slice(n, n + PAGE).join("\n"));
    n += PAGE;
    if (n >= shown.length) { more.remove(); if (io) io.disconnect(); } else label();
  };
  more.addEventListener("click", next);
  label();
  const io = "IntersectionObserver" in window ? new IntersectionObserver((es) => es.some((e) => e.isIntersecting) && next()) : null;
  if (io) setTimeout(() => io.observe(more), 300);
  return h("div", { class: "paged" }, box, more);
}

const SEV = { CRITICAL: "bad", HIGH: "bad", ERROR: "bad", MEDIUM: "warn", WARNING: "warn", WARN: "warn", LOW: "idle", INFO: "idle" };

async function gateView(id, file) {
  const [g, cat] = await Promise.all([api(`gate/${id}/${file}`), api("gates")]);
  document.getElementById("title").textContent = `${id} · gates ${g.stamp}`;
  const bad = g.results.filter((r) => r.result === "FAIL");
  const stat = (n, label, tone) => h("div", { class: "stat " + (tone || "") }, h("b", {}, n), h("span", {}, label));
  const findings = g.checks.reduce((n, c) => n + c.findings.length, 0);
  const head = h("div", { class: "panel sum" },
    h("div", { class: "sum-top" }, chip(bad.length ? "failed" : "done"), h("b", {}, `Gate run ${g.stamp}`)),
    h("p", { class: "result" + (bad.length ? " bad" : "") },
      bad.length ? `${bad.map((r) => r.gate).join(", ")} failed` : `All ${g.results.length} gates passed or were skipped`),
    allGates(cat, g.results, {}),
    h("div", { class: "stats" }, stat(g.results.length, "gates"), stat(g.checks.length, "commands"),
      stat(bad.length, "failed", bad.length ? "bad" : "good"), stat(findings, "findings", findings ? "warn" : ""),
      stat(dur(g.checks.reduce((n, c) => n + (c.seconds || 0), 0)), "time")));
  const checks = g.checks.filter((c) => matches(c.gate, c.tool, c.command, ...c.findings.map((f) => f.file + f.message)))
    .map((c) => h("details", { class: "panel check" + (c.result === "FAIL" ? " failed" : ""), open: c.result === "FAIL" || null },
      h("summary", {}, chip(c.result || "?", TONE[c.result]), h("b", {}, c.gate.slice(3)), h("span", {}, c.tool),
        h("span", { class: "muted" }, [c.exit !== null ? `exit ${c.exit}` : null, c.seconds !== null ? dur(c.seconds) : null,
          ...Object.entries(c.counts).map(([k, v]) => `${v} ${k}`)].filter(Boolean).join(" · "))),
      h("dl", { class: "facts" },
        h("dt", {}, "Command"), h("dd", { class: "wide" }, h("code", {}, c.command)),
        h("dt", {}, "Tool"), h("dd", {}, c.tool + (c.version ? ` ${c.version}` : " (version not in the log)")),
        h("dt", {}, "Exit code"), h("dd", {}, c.exit !== null ? String(c.exit) : "-"),
        h("dt", {}, "Time"), h("dd", {}, c.seconds !== null ? dur(c.seconds) : "-")),
      c.note ? h("p", { class: "muted" }, c.note) : null,
      c.findings.length ? h("table", { class: "findings" },
        h("thead", {}, h("tr", {}, h("th", {}, "Where"), h("th", {}, "Rule"), h("th", {}, "Severity"), h("th", {}, "Message"))),
        h("tbody", {}, c.findings.map((f) => h("tr", {}, h("td", {}, h("code", {}, `${f.file}:${f.line}`)), h("td", {}, f.rule || "-"),
          h("td", {}, f.severity ? chip(f.severity, SEV[f.severity]) : "-"), h("td", {}, f.message))))) : null));
  // commands of the project's gates that this log does not have (gate not run, or an older gates file)
  const ran = new Set(g.checks.map((c) => c.gate));
  const notRun = cat.gates.filter((x) => x.by === "run_gates.sh" && !ran.has(x.name)).map((x) => h("details", { class: "panel check" },
    h("summary", {}, chip("not run", "idle"), h("b", {}, x.name.slice(3)), h("span", {}, [...new Set(x.commands.flatMap((c) => c.programs))].join(", ")),
      h("span", { class: "muted" }, (g.results.find((r) => r.gate === x.name) || {}).note || (x.mode === "full" ? "full run only" : "not in this run"))),
    h("ul", { class: "rows" }, x.commands.map((c) => h("li", {}, h("span", { class: "kind" }, c.stack), h("code", {}, c.command))))));
  return [head, checks.length ? checks : h("div", { class: "panel" }, empty("No command sections in this log.")), notRun,
    h("details", { class: "raw", open: q() ? "" : null }, h("summary", {}, g.cut ? "Full log (the end only)" : "Full log"), pre(g.text))];
}

async function ciRunView(runId) {
  const r = await api(`ci/run/${runId}`);
  document.getElementById("title").textContent = `CI run ${runId}`;
  const state = r.conclusion || r.status;
  const bad = r.jobs.filter((j) => j.conclusion === "failure");
  const head = h("div", { class: "panel sum" },
    h("div", { class: "sum-top" }, chip(state), h("b", {}, r.workflow || "CI"), h("span", { class: "muted" }, `attempt ${r.attempt}`)),
    h("p", { class: "result" + (bad.length ? " bad" : "") }, r.title || `${r.branch} · ${r.sha}`),
    h("dl", { class: "facts" },
      h("dt", {}, "Trigger"), h("dd", {}, r.event || "-"), h("dt", {}, "Branch"), h("dd", {}, r.branch || "-"),
      h("dt", {}, "Commit"), h("dd", {}, h("code", {}, r.sha || "-")), h("dt", {}, "Started"), h("dd", {}, when(r.at)),
      h("dt", {}, "Took"), h("dd", {}, r.seconds !== null && r.seconds !== undefined ? dur(r.seconds) : "-"),
      h("dt", {}, "Jobs"), h("dd", {}, `${r.jobs.length}, ${bad.length} failed`)));
  const decl = (r.workflow_file && r.workflow_file.jobs) || [];
  const arts = new Set(r.artifacts.map((a) => a.name));
  const missing = decl.filter((d) => !r.jobs.some((j) => j.declared === d.id)).map((d) => h("div", { class: "panel check" },
    h("div", { class: "sum-top" }, chip(r.status !== "completed" ? "waiting" : "not run", r.status !== "completed" ? "warn" : "idle"), h("b", {}, ciJobs(d)),
      h("span", { class: "muted" }, r.status !== "completed" ? `waits for ${d.needs.join(", ") || "a runner"}`
        : /stacks != '\[\]'/.test(d.if) ? "skipped: no stack changed" : d.if ? `skipped: ${d.if}` : "not in this run")),
    d.gates.length ? allGates({ gates: d.gates.map((x) => ({ name: x, by: "run_gates.sh" })) }, [], {}) : null));
  const jobs = r.jobs.slice().sort((a, b) => decl.findIndex((d) => d.id === a.declared) - decl.findIndex((d) => d.id === b.declared))
    .filter((j) => matches(j.name, j.conclusion, ...j.steps.map((x) => x.name))).map((j) => h("details",
    { class: "panel check" + (j.conclusion === "failure" ? " failed" : ""), open: j.conclusion === "failure" || null },
    h("summary", {}, chip(j.conclusion || j.status), h("b", {}, j.name),
      h("span", { class: "muted" }, [j.seconds !== null ? dur(j.seconds) : null, j.runner].filter(Boolean).join(" · "))),
    ((d) => d && j.conclusion === "skipped" ? h("p", { class: "muted" }, /stacks != '\[\]'/.test(d.if) ? "Skipped: no stack changed, so no stack gates ran." : `Skipped: ${d.if || "its condition was false"}.`)
      : d ? h("div", {},
      d.gates.length ? allGates({ gates: d.gates.map((x) => ({ name: x, by: "run_gates.sh" })) },
        j.status !== "completed" ? d.gates.map((x) => ({ gate: x, result: "running", note: "the log comes when the job ends" })) : j.gates, {}) : null,
      d.artifact && j.status === "completed" ? h("p", { class: "muted" }, "Artifact ", h("code", {}, j.name.match(/\((.+)\)/) ? d.artifact.replace(/<\w+>/, j.name.match(/\((.+)\)/)[1]) : d.artifact),
        arts.has(j.name.match(/\((.+)\)/) ? d.artifact.replace(/<\w+>/, j.name.match(/\((.+)\)/)[1]) : d.artifact) ? " uploaded" : " not in this run") : null,
      j.status === "completed" && d.gates.length && !j.gates.length ? h("p", { class: "muted" }, "No gate result in this job's log (cancelled or stopped before the gates).") : null)
      : null)(decl.find((d) => d.id === j.declared)),
    h("ol", { class: "steps" }, j.steps.map((x) => h("li", { class: x.conclusion === "failure" ? "fail" : x.conclusion === "skipped" ? "skip" : "" },
      h("span", { class: "verb" }, x.conclusion || "-"), h("span", {}, x.name),
      h("span", { class: "muted small" }, x.seconds !== null && x.seconds !== undefined ? dur(x.seconds) : "")))),
    j.annotations.length ? [h("h3", {}, "Annotations"), h("ul", { class: "rows" }, j.annotations.map((a) => h("li", {},
      chip(a.level, a.level === "failure" ? "bad" : a.level === "warning" ? "warn" : "idle"),
      a.file ? h("code", {}, `${a.file}${a.line ? ":" + a.line : ""}`) : null, h("span", {}, a.title ? `${a.title}: ${a.message}` : a.message))))] : null,
    j.conclusion === "skipped" ? null : h("p", {}, link(`#/ci/job/${j.id}`, "Open the job's log"))));
  const artsP = r.artifacts.length ? h("div", { class: "panel" }, h("h2", {}, "Artifacts"), h("ul", { class: "rows" },
    r.artifacts.map((a) => h("li", {}, h("code", {}, a.name), h("span", { class: "muted" }, `${Math.max(1, Math.round(a.bytes / 1024))} KB${a.expired ? " · expired" : ""}`))))) : null;
  return [head, jobs, missing, artsP];
}

async function ciJobView(jobId) {
  const j = await api(`ci/job/${jobId}`);
  document.getElementById("title").textContent = `CI job ${jobId}`;
  return [j.cut ? h("div", { class: "muted" }, "Only the end of the log is shown.") : null, pre(j.text)];
}

async function ciView() {
  const c = await api("ci/all");
  return [h("div", { class: "panel" }, h("h2", {}, "GitHub Actions" + (c.repo ? ` · ${c.repo}` : "")), h("ul", { class: "rows" }, ciRows(c)))];
}

async function agentsView() {
  const a = await api("agents");
  const rows = a.agents.filter((x) => matches(x.task, x.agent, x.what, x.status)).map((x) => h("li", {},
    h("span", { class: "when" }, when(x.started)), chip(x.status), link(`#/task/${x.task}/agent/${x.file}`, `${x.task} · ${x.agent}`),
    h("span", { class: "muted" }, x.what)));
  const out = [];
  const top = a.agents.find((x) => x.status === "running") || a.agents[0];
  if (top && /^T\d{3,}$/.test(top.task)) {  // the workflow of the task that is running now (else the newest), diagram first
    const [t, wf] = await Promise.all([api("task/" + top.task), api("workflow/task/" + top.task).catch(() => ({ exists: false }))]);
    const box = taskFlowBox(t, wf, `Workflow of ${top.task} ${t.row && t.row.title ? "· " + t.row.title : ""}`);
    api("ci/" + top.task).then(box.update).catch(() => {});
    out.push(box);
  }
  const list = h("ul", { class: "rows" }, rows.length ? rows.slice(0, 30) : empty("No agent runs recorded yet"));
  let shownRows = 30;
  const more = rows.length > shownRows ? h("button", { class: "more", onclick: () => {
    list.append(...rows.slice(shownRows, shownRows + 30)); shownRows += 30;
    if (shownRows >= rows.length) more.remove(); else more.textContent = `Show more (${rows.length - shownRows} left)`;
  } }, `Show more (${rows.length - 30} left)`) : null;
  out.push(h("div", { class: "panel" }, h("h2", {}, "All agent runs"), list, more));
  return out;
}

async function tableView(key, cols) {
  const b = await api("board");
  const rows = b[key].filter((r) => matches(...r)).map((r) => {
    const task = /^O-(T\d{3,})/.exec(r[0]);
    return h("li", {}, task ? h("a", { href: "#/task/" + task[1] }, r[0]) : h("b", {}, r[0]), r.slice(1, cols).map((c) => h("span", {}, c)));
  });
  return [h("div", { class: "panel" }, h("ul", { class: "rows" }, rows.length ? rows : empty("Nothing here")))];
}

// ---------- popup for a shape in a workflow diagram ----------

const lines = (text, n) => { const l = String(text || "").split("\n"); return l.slice(0, n).join("\n") + (l.length > n ? "\n…" : ""); };
const tail = (text, n) => { const l = String(text || "").trimEnd().split("\n"); return (l.length > n ? "…\n" : "") + l.slice(-n).join("\n"); };
let modalPushed = false;

function closeModal(fromHistory) {
  const m = document.getElementById("modal");
  if (!m) return;
  m.remove();
  document.body.classList.remove("modal-open");
  if (modalPushed && !fromHistory) { modalPushed = false; history.back(); }
  modalPushed = false;
}
window.addEventListener("popstate", () => closeModal(true));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

async function nodeBody(n) {
  if (n.body) return n.body();
  const sec = (label, ...kids) => h("section", {}, h("h3", {}, label), kids);
  let m;
  if (n.link && (m = n.link.match(/^#\/task\/([^/]+)\/agent\/(.+)$/))) {
    const a = await api(`agent/${m[1]}/${m[2]}`);
    const s = a.summary || {};
    const facts = [`${s.file_count || 0} files changed`, `${s.command_count || 0} commands`,
      s.tests_passed || s.tests_failed ? `tests ${s.tests_passed} passed${s.tests_failed ? `, ${s.tests_failed} failed` : ""}` : null,
      `${s.error_count || 0} errors`, s.seconds ? `took ${dur(s.seconds)}` : null].filter(Boolean).join(" · ");
    return [h("div", { class: "m-head" }, chip(a.status), verdictChip(s), h("b", {}, `${m[1]} · ${a.agent}`)),
      sec("Input", h("pre", { class: "short" }, lines(a.task, 8) || "-")),
      sec("Output", h("p", { class: "m-result" + (resultBad(a, s) ? " bad" : "") },
        a.status === "running" ? "Still running." : (s.result || "No answer recorded.")), h("p", { class: "muted" }, facts),
        answerText(a, s) ? h("pre", { class: "short" }, lines(answerText(a, s), 12)) : null)];
  }
  if (n.link && (m = n.link.match(/^#\/task\/([^/]+)\/gate\/(.+)$/))) {
    const g = await api(`gate/${m[1]}/${m[2]}`);
    const res = g.results.map((x) => chip(`${x.gate.slice(3)} ${x.result}`, TONE[x.result]));
    return [h("div", { class: "m-head" }, chip(n.state === "failed" ? "failed" : "done"), h("b", {}, `${m[1]} · gates ${g.stamp}`)),
      sec("Input", h("ul", { class: "rows" }, g.checks.map((c) => h("li", {}, h("b", {}, c.gate.slice(3)), h("code", {}, c.tool))))),
      sec("Output", h("div", { class: "chips" }, res), h("ul", { class: "rows" }, g.checks.filter((c) => c.result === "FAIL" || c.findings.length)
        .map((c) => h("li", {}, chip(c.result || "?", TONE[c.result]), h("span", {}, `${c.tool}: exit ${c.exit ?? "-"}, ${c.findings.length} findings`),
          c.findings[0] ? h("code", {}, `${c.findings[0].file}:${c.findings[0].line} ${c.findings[0].message}`) : null))),
        h("pre", { class: "short" }, tail(g.text, 10)))];
  }
  if (n.link && (m = n.link.match(/^#\/ci\/run\/(\d+)$/))) {
    const r = await api(`ci/run/${m[1]}`);
    return [h("div", { class: "m-head" }, chip(r.conclusion || r.status), h("b", {}, `${r.workflow || n.label} · attempt ${r.attempt}`)),
      sec("Input", h("p", {}, `${r.event || "-"} on ${r.branch || "-"} · commit ${r.sha || n.sub || "-"}`)),
      sec("Output", h("ul", { class: "rows" }, r.jobs.map((j) => h("li", {}, chip(j.conclusion || j.status), h("span", {}, j.name),
        h("span", { class: "muted small" }, j.seconds !== null && j.seconds !== undefined ? dur(j.seconds) : ""),
        j.annotations[0] ? h("code", {}, j.annotations[0].message) : null))))];
  }
  // a shape with no page of its own: a step of an agent, a gateway, a step still to come
  return [h("div", { class: "m-head" }, chip(n.state === "todo" ? "not started" : n.state, n.state === "todo" ? "idle" : undefined), h("b", {}, n.label)),
    n.title || n.sub ? h("pre", { class: "short" }, n.title || n.sub) : null,
    n.state === "todo" ? h("p", { class: "muted" }, "This step has not happened yet.") : null];
}

FLOW.open = async (n) => {
  closeModal();
  const box = h("div", { class: "m-body" }, h("p", { class: "muted" }, "Loading…"));
  const modal = h("div", { id: "modal", onclick: (e) => { if (e.target.id === "modal") closeModal(); } },
    h("div", { class: "sheet", role: "dialog", "aria-modal": "true", "aria-label": n.label },
      h("div", { class: "m-bar" },
        n.link ? h("a", { class: "icon expand", href: n.link, title: "Open the full detail", "aria-label": "Open the full detail",
          onclick: () => closeModal(true) },
          h("span", { class: "sr" }, "Open the full detail")) : h("span", {}),
        h("button", { class: "icon", title: "Close", "aria-label": "Close", onclick: () => closeModal() }, "✕")),
      box));
  const ex = modal.querySelector(".expand");
  if (ex) ex.prepend(svgIcon("M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"));
  document.body.append(modal);
  document.body.classList.add("modal-open");
  try { history.pushState({ modal: 1 }, ""); modalPushed = true; } catch { modalPushed = false; }
  try { box.replaceChildren(...[await nodeBody(n)].flat(Infinity).filter(Boolean)); }
  catch (e) { box.replaceChildren(h("p", { class: "bad" }, e.message)); }
};

function svgIcon(d) {
  const NS = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", d);
  svg.append(p);
  return svg;
}

// ---------- the delivery workflow (BPMN): live state on the project's own diagram ----------

const stateOf = (status) => status === "running" || status === "in_progress" || status === "queued" ? "running"
  : /fail|error|cancel|timed_out/.test(status || "") ? "failed" : status ? "done" : "todo";

function overlay(model, t, ci) {
  const st = {};
  const status = (t.row || {}).status || "draft";
  const started = t.agents.length || t.gate_runs.length || !["draft", "approved"].includes(status);
  for (const n of Object.values(model.nodes).filter((x) => !x.parent)) {
    if (n.prefix === "agent") {
      const last = t.agents.filter((a) => a.agent === n.ref).at(-1);
      st[n.id] = last ? stateOf(last.status) : "todo";
    } else if (n.prefix === "gate") {
      const res = t.gate_runs.map((g) => g.results.find((r) => r.gate === n.ref)).filter(Boolean).at(-1);
      st[n.id] = !res ? "todo" : res.result === "FAIL" ? "failed" : res.result === "PASS" ? "done" : "todo";
    } else if (n.prefix === "ci") {
      const last = ((ci && ci.runs) || [])[0];
      st[n.id] = last ? stateOf(last.status !== "completed" ? last.status : last.conclusion) : "todo";
    } else if (n.prefix === "approve") {
      st[n.id] = status === "merged" ? "done" : status === "waiting_human" ? "running" : "todo";
    } else if (n.tag === "startEvent") {
      st[n.id] = started ? "done" : "todo";
    } else if (n.tag === "endEvent") {
      st[n.id] = status === "merged" ? "done" : ["blocked", "review_fail"].includes(status) ? "failed" : "todo";
    }
  }
  // a gateway shows the result of the step before it
  for (const n of Object.values(model.nodes).filter((x) => !x.parent && x.tag.includes("Gateway"))) {
    const before = Object.values(model.flows).find((f) => f.target === n.id && !model.nodes[f.source].tag.includes("Gateway"));
    st[n.id] = before ? (st[before.source] === "running" ? "todo" : st[before.source] || "todo") : "todo";
  }
  return st;
}

// The diagram of a task, for its own page and the Agents page: the project's workflow when the task has one, else the general one.
function taskFlow(t, wf, ci, caption) {
  return wf.exists && wf.model
    ? FLOW.bpmn(wf.model, { states: overlay(wf.model, t, ci), onNode: (n) => openShape(n, wf.model, t, ci) },
      caption, "task:" + t.id,
      h("p", { class: "muted small" }, `Drawing version ${wf.version}${wf.kept ? ", the one this task started with" : ""}`))
    : FLOW.draw(FLOW.task(t, ci), caption, "task:" + t.id);
}

// update(ci) redraws with the CI runs once they are known and new
function taskFlowBox(t, wf, caption) {
  const box = h("div", {}, taskFlow(t, wf, lastCI.get(t.id) || null, caption));
  box.update = (c) => {
    lastCI.set(t.id, c);
    if (c._new && c.runs && c.runs.length) { box.replaceChildren(taskFlow(t, wf, c, caption)); FLOW.settle(box); }
  };
  return box;
}

async function showOutput(box, d, task, stamp, back) {
  box.replaceChildren(h("p", { class: "muted" }, "Loading…"));
  let o;
  try { o = await api(`output/${task}/${stamp || "none"}/${encodeURIComponent(d.name)}`); }
  catch (e) { o = { missing: true, name: d.name, error: e.message }; }
  box.replaceChildren(...[h("button", { class: "more", onclick: back }, "‹ Back to the steps"),
    h("div", { class: "m-head" }, chip(o.missing ? "not produced" : "done", o.missing ? "bad" : "good"), h("code", {}, o.path || d.name)),
    o.artifact ? h("p", {}, `CI artifact ${o.artifact}. `, o.note || "") :
      o.missing ? h("p", { class: "bad" }, o.error || "The step ran but this file is not there: the gate did not write it.") :
        [h("p", { class: "muted" }, `${o.bytes} bytes${o.cut ? ", the start only" : ""}`), pre(o.text)]].flat(Infinity).filter(Boolean));
}

async function subBody(n, model, t, ci) {
  const kids = Object.values(model.nodes).filter((x) => x.parent === n.id && x.prefix === "step");
  const states = {};
  let stamp = "", note = "", jobs = [];
  if (n.prefix === "gate") {
    const last = t.gate_runs.filter((g) => g.results.some((r) => r.gate === n.ref)).at(-1);
    stamp = last ? last.stamp : "";
    const detail = last && last.log ? await api(`gate/${t.id}/${last.log}`) : null;
    for (const k of kids) {
      const c = detail && detail.checks.find((x) => x.gate === n.ref && (x.tool.split(", ").includes(k.ref) || x.command.includes(k.ref)));
      states[k.id] = c ? (c.result === "FAIL" ? "failed" : c.result === "PASS" ? "done" : "todo") : "todo";
      for (const o of k.outputs) states[o] = c ? (c.result === "FAIL" ? "failed" : "done") : "plain";
    }
    note = last ? `Gate run ${last.stamp}` : "This gate has not run for this task yet.";
  } else {
    const run = ((ci && ci.runs) || [])[0];
    const r = run ? await api(`ci/run/${run.id}`).catch(() => null) : null;
    jobs = r ? r.jobs : [];
    for (const k of kids) {
      const j = jobs.find((x) => x.name.toLowerCase().includes(k.ref.toLowerCase()));
      states[k.id] = j ? stateOf(j.status !== "completed" ? j.status : j.conclusion) : "todo";
    }
    note = run ? `CI run ${run.id} on ${run.branch}` : "CI has not run for this task yet.";
  }
  const ran = kids.filter((k) => states[k.id] !== "todo");
  for (const e of Object.values(model.nodes).filter((x) => x.parent === n.id && x.tag.includes("Event"))) {
    states[e.id] = e.tag === "startEvent" ? (ran.length ? "done" : "todo") : (kids.length && ran.length === kids.length ? (kids.some((k) => states[k.id] === "failed") ? "failed" : "done") : "todo");
  }
  const overall = kids.some((k) => states[k.id] === "failed") ? "failed" : kids.some((k) => states[k.id] === "running") ? "running"
    : !ran.length ? "not run" : ran.length === kids.length ? "done" : "partly run";
  const box = h("div", {});
  const steps = () => {
    const { svg } = FLOW.bpmnSvg(model, { plane: n.id, states, onData: (d) => showOutput(box, d, t.id, stamp, steps) });
    box.replaceChildren(h("p", { class: "muted" }, note), h("div", { class: "flowwrap" }, svg),
      h("ul", { class: "rows" }, kids.map((k) => h("li", {}, chip(states[k.id] === "todo" ? "not run" : states[k.id], states[k.id] === "todo" ? "idle" : undefined),
        h("b", {}, `step:${k.ref}`), h("span", {}, k.label),
        k.outputs.map((o) => model.data[o] ? h("button", { class: "chip", onclick: () => showOutput(box, model.data[o], t.id, stamp, steps) },
          model.data[o].name) : null)))));
  };
  steps();
  return [h("div", { class: "m-head" }, chip(overall, overall === "partly run" || overall === "not run" ? "idle" : undefined), h("b", {}, n.name)), box];
}

function openShape(n, model, t, ci) {
  if (n.prefix === "agent") {
    const last = t.agents.filter((a) => a.agent === n.ref).at(-1);
    return FLOW.open(last ? { label: n.name, link: `#/task/${t.id}/agent/${last.file}` }
      : { label: n.name, state: "todo", title: `${n.name}\nThis agent has not run for this task yet.` });
  }
  if (n.tag === "subProcess") {
    const last = n.prefix === "gate" ? t.gate_runs.filter((g) => g.results.some((r) => r.gate === n.ref)).at(-1) : null;
    const run = n.prefix === "ci" ? ((ci && ci.runs) || [])[0] : null;
    return FLOW.open({ label: n.name, link: last && last.log ? `#/task/${t.id}/gate/${last.log}` : run ? `#/ci/run/${run.id}` : null,
      body: () => subBody(n, model, t, ci) });
  }
  const st = overlay(model, t, ci)[n.id] || "todo";
  return FLOW.open({ label: n.name, state: st, title: [n.name, n.lane ? `lane: ${n.lane}` : "",
    n.prefix === "approve" ? `${(t.row || {}).reason || ""}` : ""].filter(Boolean).join("\n") });
}

// What the orchestrator does with a workflow file, in order, and what one run costs going by past runs.
function runsPanel(plan, est) {
  const st = plan.stages || {};
  const who = (a) => `${a.role}${a.label ? ": " + a.label : ""}${a.scope && a.scope.length ? " (files " + a.scope.join(", ") + ")" : ""}`;
  const items = [];
  for (const b of st.build || []) {
    if (b.kind === "agent") items.push(h("li", {}, h("b", {}, "Agent "), who(b)));
    else items.push(h("li", {}, h("b", {}, `${b.branches.length} branches at the same time`), " (each its own worktree and branch, joined before the gates; a conflict stops the task):",
      h("ul", {}, b.branches.map((br, i) => h("li", {}, `Branch ${i + 1}: ` + br.map(who).join(", then "))))));
  }
  if ((st.gates || []).length) items.push(h("li", {}, h("b", {}, "Gates "), st.gates.join(", "), ". A failed gate goes back to ",
    [...new Set(Object.values(st.repair || {}).map((a) => a.role))].join(", ") || "the first agent", ", at most 3 rounds."));
  items.push(h("li", {}, h("b", {}, "Review "), (st.review || []).length ? st.review.map((a) => a.role + (a.when ? ` (only for ${a.when.join(", ")})` : "")).join(", ")
    : "none drawn (the reviewer still runs when the brief requires GT-REVIEW)"));
  if (st.security) items.push(h("li", {}, h("b", {}, "Security review "), `${st.security}, when a sensitive file changed (security_review in roles.yaml; not drawn).`));
  if ((st.not_drawn || []).length) items.push(h("li", {}, h("b", {}, "Will not run "),
    `${st.not_drawn.join(", ")}: a reviewer in roles.yaml that this drawing leaves out.`));
  if ((st.ci || []).length) items.push(h("li", {}, h("b", {}, "CI "), "runs on GitHub when the branch is pushed; the orchestrator does not wait for it."));
  if ((st.approvals || []).length) items.push(h("li", {}, h("b", {}, "Approval "), `${st.approvals.join(", ")}: the task waits before the merge.`));
  const cost = !est ? null : est.runs
    ? `One run starts ${est.sessions} agent sessions (${est.at_once > 1 ? "up to " + est.at_once + " at once" : "one at a time"}). Going by ${est.runs} past runs in state/effort.csv: about ${est.tokens.toLocaleString()} tokens and ${est.usd.toFixed(2)} USD, before repair rounds (each adds a session of the agent that repairs).${est.no_history.length ? " No history yet for " + est.no_history.join(", ") + "." : ""}`
    : `One run starts ${est.sessions} agent sessions (${est.at_once > 1 ? "up to " + est.at_once + " at once" : "one at a time"}). No past runs in state/effort.csv yet to estimate tokens.`;
  return h("div", { class: "panel" }, h("h2", {}, "What the orchestrator runs"), h("ol", { class: "runs" }, items),
    cost ? h("p", { class: "muted" }, cost) : null);
}

// The last AI review of a proposed workflow (tools/delivery/propose.py): findings, new gates, what is left to do by hand.
function reviewPanel(r) {
  const rv = r.review || {};
  const sev = { high: "bad", medium: "warn", low: "idle" };
  const cost = r.cost && (r.cost.tokens || r.cost.usd) ? `This review: ${(r.cost.tokens || 0).toLocaleString()} tokens, ${(r.cost.usd || 0).toFixed(2)} USD.` : "";
  return h("div", { class: "panel" }, h("h2", {}, `Review of version ${r.version}`),
    h("p", { class: "muted" }, [`${r.file} · proposed by ${r.by} · `, when(r.at), r.pr ? [" · ", h("a", { href: r.pr, target: "_blank", rel: "noopener" }, "pull request")]
      : r.branch ? ` · branch ${r.branch}` : " · not proposed"].flat()),
    rv.summary ? h("p", {}, rv.summary) : h("p", { class: "muted" }, r.note || "No AI review was run."),
    (rv.findings || []).length ? h("ul", { class: "rows" }, rv.findings.map((f) => h("li", {},
      h("span", { class: "g " + (sev[f.severity] || "idle") }, f.severity), f.element ? h("code", {}, f.element) : null, h("span", {}, f.text)))) : null,
    (r.gates || []).length ? [h("h3", {}, "New gates in the change"), h("ul", { class: "rows" }, r.gates.map((g) => h("li", {}, h("b", {}, g.name), h("span", {}, g.what),
      g.run.map((x) => h("code", {}, `[${x.stack}] ${x.command}`)))))] : null,
    (r.manual || []).length ? [h("h3", {}, "Left to do by hand"), h("ul", { class: "rows" }, r.manual.map((m) => h("li", {}, m)))] : null,
    cost ? h("p", { class: "muted" }, cost) : null);
}

async function workflowView(name) {
  const w = name ? await api("workflow/template/" + name) : await api("workflow/current");
  document.getElementById("title").textContent = name ? `Template: ${name}` : "Delivery workflow";
  const out = [];
  const result = h("div", {});
  const showCheck = (r, fileName) => {
    const marks = new Set(r.problems.map((p) => p.element).filter(Boolean));
    result.replaceChildren(...[
      h("div", { class: "panel" }, h("h2", {}, r.problems.length ? `${fileName}: ${r.problems.length} problem(s)` : `${fileName}: no problem`),
        r.problems.length ? h("ul", { class: "rows problems" }, r.problems.map((p) => h("li", {}, p.text)))
          : [h("p", {}, `Version ${r.version}. The approver makes it the workflow for new tasks with:`),
            h("code", { class: "cmd" }, `python3 tools/delivery/delivery_flow.py import ${fileName} --by "<your name>"`),
            h("p", { class: "muted" }, "Claude cannot run this: the hook blocks it. Tasks already running keep their version.")]),
      (r.undescribed || []).length ? h("div", { class: "panel" }, h("h2", {}, "New roles to describe"),
        h("ul", { class: "rows" }, r.undescribed.map((x) => h("li", {}, h("b", {}, x.role), h("span", {}, x.steps.join("; ")),
          h("span", { class: "muted" }, x.reads === null ? "used before and after the gates: draw two names" : x.reads ? "after the gates: it only reads" : "before the gates: it writes files")))),
        h("p", {}, "Say what each one does, or type ? there and write a few notes for AI to draft it:"),
        h("code", { class: "cmd" }, `python3 tools/delivery/describe.py ${fileName}`)) : null,
      r.model ? FLOW.bpmn(r.model, { base: "plain", marks, onNode: (n) => FLOW.open({ label: n.name, title: n.name }) }, `Checked: ${fileName}`, "wf:check") : null,
      r.plan ? runsPanel(r.plan, r.estimate) : null].filter(Boolean));  // replaceChildren would print "null"
    FLOW.settle(result);
  };
  const file = h("input", { type: "file", id: "wf-file", accept: ".bpmn,.xml", onchange: async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    result.replaceChildren(h("p", { class: "muted" }, "Checking…"));
    try {
      const res = await fetch("api/workflow/check" + (KEY ? "?key=" + encodeURIComponent(KEY) : ""),
        { method: "POST", headers: { "Content-Type": "application/xml" }, body: await f.text() });
      const body = await res.json();
      if (!res.ok) throw new Error(body.error || res.statusText);
      showCheck(body, f.name);
    } catch (err) { result.replaceChildren(h("div", { class: "panel bad" }, err.message)); }
  } });
  if (!name && !w.exists) {
    out.push(h("div", { class: "panel" }, h("h2", {}, "No delivery workflow yet"),
      h("p", {}, "A person picks a template to start from:"),
      h("code", { class: "cmd" }, 'python3 tools/delivery/delivery_flow.py init --template standard --by "<your name>"')));
  }
  if (!name && w.exists) {
    out.push(h("div", { class: "panel" }, h("h2", {}, w.on ? "In use: new tasks follow this drawing" : "Switched off: new tasks do not use this drawing"),
      h("p", {}, w.on ? "To run new tasks without it (the brief's owner writes, the reviewers check), a person runs:" : "The drawing is kept. To use it again, a person runs:"),
      h("code", { class: "cmd" }, `python3 tools/delivery/delivery_flow.py ${w.on ? "off" : "on"} --by "<your name>"`),
      h("p", { class: "muted" }, "For one task only, write workflow: on or workflow: off at the top of its brief.")));
  }
  if (w.model) {
    const marks = new Set(w.problems.map((p) => p.element).filter(Boolean));
    out.push(FLOW.bpmn(w.model, { base: "plain", marks, onNode: (n) => {
      if (n.tag !== "subProcess") return FLOW.open({ label: n.name, title: [n.name, n.lane ? `lane: ${n.lane}` : ""].filter(Boolean).join("\n") });
      return FLOW.open({ label: n.name, body: () => {
        const kids = Object.values(w.model.nodes).filter((x) => x.parent === n.id && x.prefix === "step");
        const { svg } = FLOW.bpmnSvg(w.model, { plane: n.id, base: "plain" });
        return [h("div", { class: "m-head" }, h("b", {}, n.name)), h("div", { class: "flowwrap" }, svg),
          h("ul", { class: "rows" }, kids.map((k) => h("li", {}, h("b", {}, `step:${k.ref}`), h("span", {}, k.label),
            k.outputs.map((o) => w.model.data[o] ? h("code", {}, w.model.data[o].name) : null))))];
      } });
    } }, name ? `Template ${name} · built from this project's roles and gates` : `Version ${w.version}`, name ? "wf:t:" + name : "wf:current"));
    if (w.problems.length) out.push(h("div", { class: "panel" }, h("h2", {}, `${w.problems.length} problem(s)`),
      h("ul", { class: "rows problems" }, w.problems.map((p) => h("li", {}, p.text)))));
    if (w.plan) out.push(runsPanel(w.plan, w.estimate));
  }
  if (!name && w.review) out.push(reviewPanel(w.review));
  out.push(h("div", { class: "panel" }, h("h2", {}, name ? "Use this template" : "Change the workflow"),
    h("p", {}, "Draw it in bpmn.io or Camunda Modeler, then check the file here. Only the approver can make it the workflow, at a terminal."),
    !name ? [h("p", {}, "To have an agent review the drawing and prepare its new gates and CI in a pull request (one review, the only step that uses tokens):"),
      h("code", { class: "cmd" }, 'python3 tools/delivery/propose.py my.bpmn --by "<your name>"')] : null,
    h("div", { class: "wf-actions" },
      !name && w.exists ? h("a", { class: "btn", href: "workflow.bpmn", download: "WORKFLOW.bpmn" }, "Export the current file") : null,
      name ? h("a", { class: "btn", href: `workflow/template/${name}.bpmn`, download: `${name}.bpmn` }, "Download this template") : null,
      h("label", { class: "btn", for: "wf-file" }, "Check a file…", file)),
    result));
  if (!name) {
    out.push(h("div", { class: "panel" }, h("h2", {}, "Templates"), h("ul", { class: "rows" }, w.templates.map((x) => h("li", {},
      link(`#/workflow/template/${x.name}`, x.name), h("span", { class: "muted" }, x.what))))));
    if (w.approvals.length) out.push(h("div", { class: "panel" }, h("h2", {}, "Versions and approvals"),
      h("ul", { class: "rows" }, w.approvals.slice().reverse().map((r) => h("li", {}, h("span", { class: "when" }, when(r[0])),
        h("code", {}, r[1]), h("b", {}, r[2]), h("span", { class: "muted" }, [r[3], r[4]].filter(Boolean).join(" · ")))))));
  }
  return out;
}

// ---------- routing ----------

// ---------- the gates and CI as the project defines them (gates/run_gates.sh, gates.yaml, ci.yml) ----------

const gchip = (name, result, note) => h("span", { class: "g " + (result ? TONE[result] || "idle" : "idle"), title: note || "" },
  `${name.replace(/^GT-/, "")} ${result === "PASS" ? "✓" : result === "FAIL" ? "✗" : result ? result.replace("_", " ").toLowerCase() : "not run"}`);
const ciJobs = (decl) => decl.id === "stack" && decl.stacks ? `stack (${decl.stacks})` : decl.id;

// One line per gate of the project, in the order the machine runs them: the result of this run or "not run".
function allGates(cat, results, opts) {
  const res = Object.fromEntries(results.map((r) => [r.gate, r]));
  const shown = cat.gates.filter((g) => opts.orchestrator || g.by === "run_gates.sh");
  return h("div", { class: "gate-all" }, shown.map((g) => {
    const r = res[g.name];
    const why = r ? r.note : g.by === "orchestrator" ? "the orchestrator's gate: see the task page"
      : opts.only && !opts.only.includes(g.name) ? "this job does not run it" : g.mode === "full" ? "skipped by --quick, or not in this run" : "not in this run";
    return gchip(g.name, r ? r.result : "", why);
  }), ...results.filter((r) => !cat.gates.some((g) => g.name === r.gate)).map((r) => gchip(r.gate, r.result, r.note)));
}

async function gatesView() {
  const c = await api("gates");
  const cards = c.gates.filter((g) => matches(g.name, g.what, g.when, ...g.commands.map((x) => x.command))).map((g) => h("details",
    { class: "panel check" }, h("summary", {}, h("b", {}, `${g.order}. ${g.name}`), h("span", {}, g.what),
      h("span", { class: "muted small" }, [g.by === "orchestrator" ? "orchestrator" : "machine: " + (g.mode === "every" ? "every run" : g.mode === "full" ? "full run" : "task asks"),
        "CI: " + (g.ci.length ? g.ci.join(", ") : "no")].join(" · "))),
    h("dl", { class: "facts" },
      h("dt", {}, "Runs"), h("dd", {}, g.when),
      h("dt", {}, "In CI"), h("dd", {}, g.ci.length ? g.ci.map((j) => `job ${j}`).join(", ") : g.by === "orchestrator" ? "no (run_task.py only)" : "no (gates.yaml: ci: " + (g.ci_flag || "-") + ")"),
      g.who ? [h("dt", {}, "Who"), h("dd", {}, g.who)] : null,
      h("dt", {}, "KOA"), h("dd", {}, g.koa.length ? g.koa.join("; ") : "-")),
    g.commands.length ? h("table", { class: "findings" }, h("thead", {}, h("tr", {}, h("th", {}, "Stack"), h("th", {}, "Tool"), h("th", {}, "Command"))),
      h("tbody", {}, g.commands.map((x) => h("tr", {}, h("td", {}, x.stack || "-"), h("td", {}, x.programs.join(", ") || "-"), h("td", {}, h("code", {}, x.command))))))
      : h("p", { class: "muted" }, "No command in gates/run_gates.sh: tools/orchestrator/run_task.py checks it."),
    g.approves && g.approves.length ? h("p", {}, "Approves: " + g.approves.join("; ")) : null,
    h("p", {}, "Writes: ", g.outputs.map((o) => h("code", { class: "out" }, o))),
    g.protected.length ? h("details", {}, h("summary", {}, `Protected paths (${g.protected.length})`), h("p", {}, g.protected.map((x) => h("code", { class: "out" }, x)))) : null));
  const w = c.ci;
  const jobs = w.jobs.map((j) => h("li", {}, h("b", {}, ciJobs(j)),
    h("span", { class: "muted" }, [j.needs.length ? "after " + j.needs.join(", ") : "first", j.if ? "if " + j.if : null, j.timeout ? `${j.timeout} min max` : null].filter(Boolean).join(" · ")),
    j.gates.length ? h("span", {}, j.gates.map((g) => h("span", { class: "g idle" }, g.replace(/^GT-/, "")))) : null,
    j.artifact ? h("code", { class: "out" }, "artifact " + j.artifact) : null,
    h("ol", { class: "steps plain" }, j.steps.map((st) => h("li", {}, h("span", {}, st.display.length > 90 ? st.display.slice(0, 90) + "…" : st.display))))));
  return [h("div", { class: "panel" }, h("h2", {}, "Rules"), h("ul", {}, c.rules.map((r) => h("li", {}, r)))),
    h("h2", { class: "sec" }, "Gates, in the order they run"), cards,
    h("div", { class: "panel" }, h("h2", {}, `CI · ${w.name || "no workflow"}`), h("p", { class: "muted" }, w.file),
      h("ul", { class: "rows ci-jobs" }, jobs.length ? jobs : empty("No .github/workflows/ci.yml")))];
}

const ROUTES = [
  [/^board$/, () => ["Board", boardView()]],
  [/^task\/(T\d{3,}|adhoc)$/, (m) => [m[1], taskView(m[1])]],
  [/^task\/(T\d{3,}|adhoc)\/agent\/([\w.-]+\.json)$/, (m) => ["Agent", agentView(m[1], m[2])]],
  [/^task\/(T\d{3,}|adhoc)\/gate\/(\d{8}-\d{6}\.log)$/, (m) => ["Gate log", gateView(m[1], m[2])]],
  [/^ci$/, () => ["CI", ciView()]],
  [/^gates$/, () => ["Gates", gatesView()]],
  [/^ci\/run\/(\d+)$/, (m) => ["CI run", ciRunView(m[1])]],
  [/^ci\/job\/(\d+)$/, (m) => ["CI log", ciJobView(m[1])]],
  [/^agents$/, () => ["Agents", agentsView()]],
  [/^approvals$/, () => ["Waiting for the approver", tableView("open", 5)]],
  [/^workflow$/, () => ["Delivery workflow", workflowView(null)]],
  [/^workflow\/template\/(standard|parallel|review-board|docs-only|bugfix|hotfix)$/, (m) => ["Template", workflowView(m[1])]],
  [/^decisions$/, () => ["Decisions", tableView("decisions", 5)]],
];

function parent(route) {
  const m = route.match(/^(task\/[^/]+)\/.+$/);
  if (m) return "#/" + m[1];
  if (/^ci\/(run|job)\//.test(route)) return "#/ci";
  if (/^workflow\//.test(route)) return "#/workflow";
  return "#/board";
}

async function render(soft, force) {
  const route = location.hash.replace(/^#\/?/, "") || "board";
  if (!soft && route.split("/")[0] !== lastRoute.split("/")[0]) search.value = "";  // a new section starts unfiltered
  lastRoute = route;
  const found = ROUTES.find(([rx]) => rx.test(route));
  const [title, promise] = found ? found[1](route.match(found[0])) : ["Not found", Promise.resolve([empty("No such page.")])];
  document.getElementById("title").textContent = title;
  document.getElementById("back").hidden = route === "board";
  for (const a of document.querySelectorAll("#menu a")) a.classList.toggle("on", route.split("/")[0] === a.dataset.route || (a.dataset.route === "board" && route.startsWith("task")));
  if (!soft) FLOW.reset();  // a page opened anew starts its diagrams at the step running now
  try {
    changed = false;
    const nodes = await promise;
    if (soft && !force && !changed) {  // nothing new: leave the page exactly as it is (no redraw, no jump)
      document.getElementById("live").textContent = "Updated " + new Date().toLocaleTimeString();
      clearTimeout(timer);
      if (!/^ci\/job\//.test(route)) timer = setTimeout(refresh, REFRESH_MS);
      return;
    }
    const y = window.scrollY;
    // a refresh keeps what the person was looking at: scroll positions and folded parts
    const keep = [...view.querySelectorAll(".board, pre, details")].map((el) => [el.scrollLeft, el.scrollTop, el.open]);
    view.replaceChildren(...[nodes].flat(Infinity).filter(Boolean));
    FLOW.settle(view);  // diagrams take their position in the same frame, so nothing flashes
    if (!soft) window.scrollTo(0, 0);  // a new page opens at its top (Back and Forward too: the page is built anew)
    if (soft) {
      window.scrollTo(0, y);
      [...view.querySelectorAll(".board, pre, details")].forEach((el, i) => {
        if (!keep[i]) return;
        [el.scrollLeft, el.scrollTop] = keep[i];
        if (el.tagName === "DETAILS") el.open = keep[i][2];
      });
    }
    document.getElementById("live").textContent = "Updated " + new Date().toLocaleTimeString();
  } catch (e) {
    view.replaceChildren(h("div", { class: "panel bad" }, e.message));
  }
  clearTimeout(timer);
  if (!/^ci\/job\//.test(route)) timer = setTimeout(refresh, REFRESH_MS);
}

// No refresh while the person touches, drags or scrolls the page, and for a few seconds after.
let lastTouch = 0;
for (const ev of ["pointerdown", "touchstart", "touchmove", "wheel", "keydown"]) {
  document.addEventListener(ev, () => { lastTouch = Date.now(); }, { passive: true, capture: true });
}
function refresh() {
  if (document.hidden || Date.now() - lastTouch < 4000) { timer = setTimeout(refresh, 1500); return; }
  render(true);
}

let steps = 0;  // pages opened inside this tab: Back returns to the previous one, else to the parent page
let goingBack = false;
document.getElementById("back").addEventListener("click", () => {
  if (steps > 0) { goingBack = true; history.back(); }
  else location.hash = parent(location.hash.replace(/^#\/?/, ""));
});
window.addEventListener("hashchange", () => {
  if (document.getElementById("modal")) { document.getElementById("modal").remove(); document.body.classList.remove("modal-open"); modalPushed = false; }
  steps = goingBack ? Math.max(0, steps - 1) : steps + 1;
  goingBack = false;
  render(false);
});
// Local settings (menu width, theme). Storage may be missing (a private window, a sandboxed frame): then nothing is kept.
const store = {
  get(k) { try { return localStorage.getItem(k) || ""; } catch { return ""; } },
  set(k, v) { try { localStorage.setItem(k, v); } catch { /* not kept */ } },
};
const phone = matchMedia("(max-width: 700px)");
const shade = h("div", { id: "shade", onclick: () => document.body.classList.remove("open") });
document.body.append(shade);
document.getElementById("collapse").addEventListener("click", () => {
  if (phone.matches) { document.body.classList.toggle("open"); return; }  // phone: open the menu over the page
  document.body.classList.toggle("mini");
  store.set("koa-menu-mini", document.body.classList.contains("mini") ? "1" : "");
});
document.getElementById("menu").addEventListener("click", (e) => { if (e.target.closest("a")) document.body.classList.remove("open"); });
if (store.get("koa-menu-mini")) document.body.classList.add("mini");

// Theme: follows the system until the person picks light or dark with the button; the pick is kept on this device.
const darkSystem = matchMedia("(prefers-color-scheme: dark)");
function applyTheme() {
  document.documentElement.dataset.theme = store.get("koa-theme") || (darkSystem.matches ? "dark" : "light");
}
document.getElementById("theme").addEventListener("click", () => {
  store.set("koa-theme", document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  applyTheme();
});
darkSystem.addEventListener("change", applyTheme);
applyTheme();
let typing = null;
search.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => render(true, true), 150); });
document.addEventListener("visibilitychange", () => !document.hidden && refresh());
render(false);
