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

async function api(path) {
  const res = await fetch("api/" + path + (KEY ? (path.includes("?") ? "&" : "?") + "key=" + encodeURIComponent(KEY) : ""));
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || res.statusText);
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
          t.rounds ? `round ${t.rounds}/${t.max_rounds}` : null,
          t.usd ? `${t.usd.toFixed(2)} USD` : null),
        t.reason ? h("div", { class: "reason" }, t.reason) : null));
    return h("div", { class: "col " + key }, h("h2", {}, h("i", {}), h("span", {}, col.title), h("em", {}, cards.length)),
      cards.length ? cards : empty("None"));
  });
  return [kpis, h("div", { class: "board" }, cols)];
}

async function taskView(id) {
  const t = await api("task/" + id);
  const r = t.row || {};
  document.getElementById("title").textContent = `${id} ${r.title || ""}`;
  const running = t.agents.filter((a) => a.status === "running");
  const last = t.history.filter((e) => e.at).at(-1) || t.history.at(-1);  // steps without a time (a review file) sort last
  const now = h("div", { class: "panel" }, h("h2", {}, "Now"),
    h("dl", {},
      h("dt", {}, "Status"), h("dd", {}, r.status ? chip(r.status, r.status === "merged" ? "good" : /block|fail/.test(r.status) ? "bad" : "warn") : "-"),
      h("dt", {}, "Running"), h("dd", {}, running.length ? running.map((a) => [h("span", { class: "dot" }), " ", link(`#/task/${id}/agent/${a.file}`, a.agent), " "]) : "nothing"),
      h("dt", {}, "Last step"), h("dd", {}, last ? `${when(last.at)} ${last.kind}: ${last.text}` : "-"),
      h("dt", {}, "Rounds"), h("dd", {}, r.rounds ? `${r.rounds}/${r.max_rounds}` : "-"),
      h("dt", {}, "Review"), h("dd", {}, r.review || "-"),
      h("dt", {}, "Cost"), h("dd", {}, r.usd !== undefined ? `${r.usd.toFixed(2)} USD, ${r.tokens} tokens` : "-")),
    r.reason ? h("div", { class: "reason bad" }, r.reason) : null,
    t.waiting.length ? h("div", {}, "Waiting for the approver: ", t.waiting.map((o) => o.join(" · ")).join("; ")) : null);
  const hist = t.history.filter((e) => matches(e.kind, e.text)).map((e) => h("li", {},
    h("span", { class: "when" }, when(e.at) || "-"), h("span", { class: "kind" }, e.kind),
    e.log ? link(`#/task/${id}/gate/${e.log}`, e.text) : h("span", {}, e.text)));
  const agents = t.agents.filter((a) => matches(a.agent, a.what, a.status)).reverse().map((a) => h("li", {},
    h("span", { class: "when" }, when(a.started)), chip(a.status), link(`#/task/${id}/agent/${a.file}`, a.agent),
    h("span", { class: "muted" }, a.what)));
  const gates = t.gate_runs.slice().reverse().map((g) => h("li", {},
    h("span", { class: "when" }, g.stamp), g.log ? link(`#/task/${id}/gate/${g.log}`, "log") : h("span", { class: "muted" }, "no log"),
    h("span", {}, g.results.map((x) => h("span", { class: "g " + (TONE[x.result] || "idle"), title: x.note }, `${x.gate.slice(3)} ${x.result === "PASS" ? "" : x.result}`)))));
  const ci = h("ul", { class: "rows" }, h("li", { class: "muted" }, "Loading GitHub Actions…"));
  const flow = h("div", {}, FLOW.draw(FLOW.task(t, null), "Workflow", "task:" + id));
  api("ci/" + id).then((c) => {
    ci.replaceChildren(...ciRows(c));
    if (c.runs && c.runs.length) flow.replaceChildren(FLOW.draw(FLOW.task(t, c), "Workflow", "task:" + id));
  }).catch((e) => ci.replaceChildren(h("li", { class: "muted" }, e.message)));
  return [flow, now, h("div", { class: "grid2" },
    h("div", { class: "panel" }, h("h2", {}, "History"), h("ul", { class: "rows" }, hist.length ? hist : empty("No steps recorded yet"))),
    h("div", {},
      h("div", { class: "panel" }, h("h2", {}, "Agents"), h("ul", { class: "rows" }, agents.length ? agents : empty("No agent output recorded yet"))),
      h("div", { class: "panel" }, h("h2", {}, "Gates on this machine"), h("ul", { class: "rows" }, gates.length ? gates : empty("No gate runs yet"))),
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
    h("div", { class: "sum-top" }, chip(a.status), h("b", {}, a.agent),
      h("span", { class: "muted" }, a.source === "orchestrator" ? "run by the orchestrator" : "sub-agent in a Claude Code session")),
    h("p", { class: "result" + (a.status === "failed" || s.errors.length ? " bad" : "") },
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
      h("dt", {}, "Tokens"), h("dd", {}, s.tokens ? Number(s.tokens).toLocaleString() : "-"),
      h("dt", {}, "Cost"), h("dd", {}, s.cost_usd ? `${s.cost_usd} USD` : "-")));
  const steps = s.steps.filter((x) => matches(x.tool, x.target, x.note || ""));
  const timeline = h("div", { class: "panel" },
    h("h2", {}, "What it did", h("span", { class: "muted small" },
      s.steps_from === "transcript" ? ` · ${s.steps.length} steps` : " · from its answer")),
    steps.length ? h("ol", { class: "steps" }, steps.map((x) => h("li", { class: x.ok === false ? "fail" : "" },
      h("span", { class: "verb" }, VERB[x.tool] || x.tool), h("code", {}, x.target || ""),
      x.ok === false ? h("span", { class: "why" }, x.note ? `failed: ${x.note}` : "failed") : null)))
      : empty(running ? "Steps show when the agent finishes." : "No steps recorded."));
  const extra = [];
  if (s.errors.length) extra.push(h("div", { class: "panel" }, h("h2", {}, "Errors in the answer"),
    h("ul", { class: "rows" }, s.errors.map((e) => h("li", { class: "bad" }, e)))));
  if (s.files.length) extra.push(h("div", { class: "panel" }, h("h2", {}, "Files changed"),
    h("ul", { class: "rows" }, s.files.map((f) => h("li", {}, h("code", {}, f))))));
  const raw = (label, text, open) => h("details", { class: "raw", open: open ? "" : null }, h("summary", {}, label), pre(text));
  return [FLOW.draw(FLOW.agent(a, VERB), `Workflow of ${a.agent}`, `agent:${id}/${file}`), head, h("div", { class: "grid2" }, timeline, h("div", {}, extra)),
    raw("Full answer", a.output || (running ? "Still running…" : "(no output)"), !!q()),
    raw("Full request", a.task || "", false)];
}

function pre(text) {
  const lines = text.split("\n");
  const shown = q() ? lines.filter((l) => l.toLowerCase().includes(q())) : lines;
  return h("pre", {}, shown.join("\n") || (q() ? "No line matches the search." : ""));
}

async function gateView(id, file) {
  const g = await api(`gate/${id}/${file}`);
  document.getElementById("title").textContent = `${id} · gates ${file}`;
  return [g.cut ? h("div", { class: "muted" }, "Only the end of the log is shown.") : null, pre(g.text)];
}

async function ciRunView(runId) {
  const r = await api(`ci/run/${runId}`);
  document.getElementById("title").textContent = `CI run ${runId}`;
  return r.jobs.filter((j) => matches(j.name, j.conclusion)).map((j) => h("div", { class: "panel" },
    h("h2", {}, chip(j.conclusion || j.status), " ", link(`#/ci/job/${j.id}`, j.name)),
    h("ul", { class: "rows" }, j.steps.map((s) => h("li", {}, chip(s.conclusion || "-"), h("span", {}, s.name))))));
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
    const t = await api("task/" + top.task);
    const cap = `Workflow of ${top.task} ${t.row && t.row.title ? "· " + t.row.title : ""}`;
    const box = h("div", {}, FLOW.draw(FLOW.task(t, null), cap, "task:" + top.task));
    api("ci/" + top.task).then((c) => { if (c.runs && c.runs.length) box.replaceChildren(FLOW.draw(FLOW.task(t, c), cap, "task:" + top.task)); }).catch(() => {});
    out.push(box);
  }
  out.push(h("div", { class: "panel" }, h("h2", {}, "All agent runs"), h("ul", { class: "rows" }, rows.length ? rows : empty("No agent runs recorded yet"))));
  return out;
}

async function tableView(key, cols) {
  const b = await api("board");
  const rows = b[key].filter((r) => matches(...r)).map((r) => h("li", {}, h("b", {}, r[0]), r.slice(1, cols).map((c) => h("span", {}, c))));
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
  const sec = (label, ...kids) => h("section", {}, h("h3", {}, label), kids);
  let m;
  if (n.link && (m = n.link.match(/^#\/task\/([^/]+)\/agent\/(.+)$/))) {
    const a = await api(`agent/${m[1]}/${m[2]}`);
    const s = a.summary || {};
    const facts = [`${s.file_count || 0} files changed`, `${s.command_count || 0} commands`,
      s.tests_passed || s.tests_failed ? `tests ${s.tests_passed} passed${s.tests_failed ? `, ${s.tests_failed} failed` : ""}` : null,
      `${s.error_count || 0} errors`, s.seconds ? `took ${dur(s.seconds)}` : null].filter(Boolean).join(" · ");
    return [h("div", { class: "m-head" }, chip(a.status), h("b", {}, `${m[1]} · ${a.agent}`)),
      sec("Input", h("pre", { class: "short" }, lines(a.task, 8) || "-")),
      sec("Output", h("p", { class: "m-result" + (a.status === "failed" ? " bad" : "") },
        a.status === "running" ? "Still running." : (s.result || "No answer recorded.")), h("p", { class: "muted" }, facts),
        a.output ? h("pre", { class: "short" }, lines(a.output, 12)) : null)];
  }
  if (n.link && (m = n.link.match(/^#\/task\/([^/]+)\/gate\/(.+)$/))) {
    const g = await api(`gate/${m[1]}/${m[2]}`);
    const res = [...g.text.matchAll(/^(GT-[A-Z0-9]+)\s+(PASS|FAIL|NOT_RUN)/gm)].map((x) => chip(`${x[1].slice(3)} ${x[2]}`, TONE[x[2]]));
    return [h("div", { class: "m-head" }, chip(n.state === "failed" ? "failed" : "done"), h("b", {}, `${m[1]} · gates`)),
      sec("Input", h("p", {}, "The gate script on this commit", n.sub ? ` (${n.sub})` : "")),
      sec("Output", h("div", { class: "chips" }, res), h("pre", { class: "short" }, tail(g.text, 14)))];
  }
  if (n.link && (m = n.link.match(/^#\/ci\/run\/(\d+)$/))) {
    const r = await api(`ci/run/${m[1]}`);
    return [h("div", { class: "m-head" }, chip(n.state === "todo" ? "queued" : n.state), h("b", {}, n.label)),
      sec("Input", h("p", {}, `Commit ${n.sub || "-"}`)),
      sec("Output", h("ul", { class: "rows" }, r.jobs.map((j) => h("li", {}, chip(j.conclusion || j.status), h("span", {}, j.name)))))];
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

// ---------- routing ----------

const ROUTES = [
  [/^board$/, () => ["Board", boardView()]],
  [/^task\/(T\d{3,}|adhoc)$/, (m) => [m[1], taskView(m[1])]],
  [/^task\/(T\d{3,}|adhoc)\/agent\/([\w.-]+\.json)$/, (m) => ["Agent", agentView(m[1], m[2])]],
  [/^task\/(T\d{3,}|adhoc)\/gate\/(\d{8}-\d{6}\.log)$/, (m) => ["Gate log", gateView(m[1], m[2])]],
  [/^ci$/, () => ["CI", ciView()]],
  [/^ci\/run\/(\d+)$/, (m) => ["CI run", ciRunView(m[1])]],
  [/^ci\/job\/(\d+)$/, (m) => ["CI log", ciJobView(m[1])]],
  [/^agents$/, () => ["Agents", agentsView()]],
  [/^approvals$/, () => ["Waiting for the approver", tableView("open", 4)]],
  [/^decisions$/, () => ["Decisions", tableView("decisions", 5)]],
];

function parent(route) {
  const m = route.match(/^(task\/[^/]+)\/.+$/);
  if (m) return "#/" + m[1];
  if (/^ci\/(run|job)\//.test(route)) return "#/ci";
  return "#/board";
}

async function render(soft) {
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
    const nodes = await promise;
    const y = window.scrollY;
    // a refresh keeps what the person was looking at: scroll positions and folded parts
    const keep = [...view.querySelectorAll(".board, pre, details")].map((el) => [el.scrollLeft, el.scrollTop, el.open]);
    view.replaceChildren(...[nodes].flat().filter(Boolean));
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
search.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => render(true), 150); });
document.addEventListener("visibilitychange", () => !document.hidden && refresh());
render(false);
