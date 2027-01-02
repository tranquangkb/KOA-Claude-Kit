// BPMN-style workflow diagrams for the progress page, drawn as inline SVG from the log data (no library, no model).
// Notation: thin circle = start, thick circle = end, rounded box = task, diamond = gateway (passed or not),
// arrows = sequence flow. Each shape is coloured by its state: done, running, failed or not started yet.
"use strict";
const FLOW = (() => {
  const NS = "http://www.w3.org/2000/svg";
  const COL = 160, LANE = 88, HEAD = 112, TW = 136, TH = 54, GW = 22, R = 16;
  const s = (tag, attrs, ...kids) => {
    const el = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v !== null && v !== undefined) el.setAttribute(k, v);
    for (const k of kids.flat(Infinity)) if (k !== null && k !== undefined) el.append(k instanceof Node ? k : document.createTextNode(String(k)));
    return el;
  };
  // two lines at most, broken between words
  const wrap2 = (t, n) => {
    const words = String(t || "").split(/\s+/);
    const lines = [""];
    for (const w of words) {
      const cur = lines[lines.length - 1];
      if ((cur + " " + w).trim().length <= n || !cur) lines[lines.length - 1] = (cur + " " + w).trim();
      else lines.push(w);
    }
    return lines.length > 2 ? [lines[0], cut(lines.slice(1).join(" "), n)] : lines.map((l) => cut(l, n));
  };
  const cut = (t, n) => { t = String(t || ""); return t.length > n ? t.slice(0, n - 1) + "…" : t; };
  // how many characters fit a width: about 7.6px per bold character and 6.6px per character of the small line
  const BOLD_PX = 7.6, SMALL_PX = 6.6;
  const fits = (width, px) => Math.max(4, Math.floor(width / px));
  const laneName = (i) => i % 2 ? "lane-name alt" : "lane-name";
  const GATE_CMD = /(pytest|test|gate|ruff|lint|eslint|mypy|tsc|build|check)/i;

  // ---------- models ----------

  function task(t, ci) {
    const r = t.row || {};
    const lanes = ["Orchestrator", "Agents", "Gates and CI", "Reviewer", "Approver"];
    const items = [];
    for (const a of t.agents) {
      const rev = /review/i.test(a.agent);
      items.push({ at: a.started, lane: rev ? 3 : 1, kind: "task", label: a.agent, sub: a.what,
        state: a.status === "running" ? "running" : /fail|error/.test(a.status) ? "failed" : "done",
        link: `#/task/${t.id}/agent/${a.file}`, gate: rev ? "Review passed?" : null });
    }
    for (const g of t.gate_runs) {
      const bad = g.results.some((x) => x.result === "FAIL");
      const at = /^\d{8}-\d{6}$/.test(g.stamp) ? `${g.stamp.slice(0, 4)}-${g.stamp.slice(4, 6)}-${g.stamp.slice(6, 8)}T${g.stamp.slice(9, 11)}:${g.stamp.slice(11, 13)}:${g.stamp.slice(13, 15)}` : g.stamp;
      items.push({ at, lane: 2, kind: "task", label: "Gates", sub: bad ? `failed: ${g.results.filter((x) => x.result === "FAIL").map((x) => x.gate.slice(3)).join(", ")}` : `${g.results.length} gates, none failed`,
        state: bad ? "failed" : "done", link: g.log ? `#/task/${t.id}/gate/${g.log}` : null, gate: "Gates passed?" });
    }
    for (const c of (ci && ci.runs) || []) {
      const st = c.status !== "completed" ? "running" : c.conclusion === "success" ? "done" : c.conclusion === "failure" ? "failed" : "todo";
      items.push({ at: c.at, lane: 2, kind: "task", label: c.name && c.name !== "CI" ? `CI: ${c.name}` : "CI run", sub: c.sha,
        state: st, link: `#/ci/run/${c.id}`, gate: st === "running" ? null : "CI passed?" });
    }
    const review = t.history.find((e) => e.kind === "review");
    if (review && !items.some((i) => i.lane === 3)) {
      items.push({ at: "9999", lane: 3, kind: "task", label: "Review", sub: review.text, gate: "Review passed?",
        state: /^PASS/.test(review.text) ? "done" : /^FAIL/.test(review.text) ? "failed" : "done" });
    }
    const ms = (x) => { const v = Date.parse(x); return Number.isNaN(v) ? Infinity : v; };  // review files have no time: last
    items.sort((a, b) => ms(a.at) - ms(b.at));

    const status = r.status || "draft";
    const started = items.length || !["draft", "approved"].includes(status);
    const nodes = [{ lane: 0, kind: "start", label: "Start", state: started ? "done" : "todo" }];
    const edges = [];
    const add = (n, label) => { edges.push({ from: nodes.length - 1, to: nodes.length, label }); nodes.push(n); };
    if (started) add({ lane: 0, kind: "task", label: "Set up", sub: "worktree and branch", state: "done" });
    let pending = "";
    for (const it of items) {
      add({ ...it }, pending);
      pending = "";
      if (it.gate && it.state !== "running") {
        add({ lane: it.lane, kind: "gateway", label: it.gate, state: it.state === "failed" ? "failed" : "done" });
        pending = it.state === "failed" ? "no, repair" : "yes";
      }
    }
    const has = (lane) => nodes.some((n) => n.lane === lane && n.kind === "task");
    const end = (label, state) => add({ lane: 0, kind: "end", label, state, sub: r.reason || "" }, pending.startsWith("no") ? "no" : pending);
    if (status === "blocked") end("Blocked", "failed");
    else if (status === "review_fail") end("Review failed", "failed");
    else if (status === "dropped") end("Dropped", "todo");
    else {
      // the rest of the usual path, not started yet (or the merge, when it happened)
      if (!has(1)) { add({ lane: 1, kind: "task", label: "coder", sub: "writes the change", state: "todo" }, pending); pending = ""; }
      if (!nodes.some((n) => n.label === "Gates passed?")) {
        add({ lane: 2, kind: "task", label: "Gates", sub: "build, guard, measure", state: "todo" }, pending);
        add({ lane: 2, kind: "gateway", label: "Gates passed?", state: "todo" }); pending = "yes";
      }
      if (!has(3)) {
        add({ lane: 3, kind: "task", label: "Review", sub: "reviewer reads the change", state: "todo" }, pending);
        add({ lane: 3, kind: "gateway", label: "Review passed?", state: "todo" }); pending = "yes";
      }
      const merged = status === "merged";
      add({ lane: 4, kind: "task", label: merged ? "Merged" : "Approve and merge", sub: merged ? "into main" : "the approver",
        state: merged ? "done" : status === "waiting_human" ? "running" : "todo" }, pending);
      add({ lane: 0, kind: "end", label: "Done", state: merged ? "done" : "todo" });
    }
    return { lanes, nodes, edges };
  }

  function agent(a, VERB) {
    const sm = a.summary || { steps: [] };
    const lanes = ["Reads", "Changes", "Commands"];
    const lane = (tool) => /^(Edit|MultiEdit|Write|NotebookEdit)$/.test(tool) ? 1 : /^(Bash)$/.test(tool) ? 2 : 0;
    const nodes = [{ lane: 0, kind: "start", label: "Asked", state: "done", title: a.task || "" }];
    const edges = [];
    let pending = "";
    const add = (n, label) => { edges.push({ from: nodes.length - 1, to: nodes.length, label }); nodes.push(n); };
    // Reads and edits in a row that all went well are one shape ("Read 3 files"), so the diagram stays short.
    const groups = [];
    for (const st of sm.steps || []) {
      const last = groups.at(-1);
      if (last && lane(st.tool) < 2 && last.tool === st.tool && st.ok !== false && last.ok !== false) last.items.push(st.target);
      else groups.push({ ...st, items: [st.target] });
    }
    for (const st of groups) {
      const verb = (VERB && VERB[st.tool]) || st.tool;
      const l = lane(st.tool);
      const many = st.items.length > 1;
      add({ lane: l, kind: "task", label: many ? `${verb} ${st.items.length} ${l === 1 || /Read/.test(st.tool) ? "files" : "times"}` : verb,
        sub: many ? st.items.map((x) => String(x).split("/").pop()).join(", ") : st.target,
        title: [...st.items, st.note].filter(Boolean).join("\n"), state: st.ok === false ? "failed" : "done" }, pending);
      pending = "";
      if (l === 2 && GATE_CMD.test(st.target || "")) {
        add({ lane: 2, kind: "gateway", label: st.ok === false ? "Failed" : "Passed", state: st.ok === false ? "failed" : "done",
          title: [st.target, st.note].filter(Boolean).join("\n") });
        pending = st.ok === false ? "no, fix" : "yes";
      }
    }
    const running = a.status === "running";
    const failed = /fail|error/.test(a.status || "");
    if (running) add({ lane: 0, kind: "task", label: "Working", sub: "updates by itself", state: "running" }, pending);
    add({ lane: 0, kind: "end", label: running ? "Answer" : failed ? "Failed" : "Answered",
      state: running ? "todo" : failed ? "failed" : "done", sub: sm.result,
      title: running ? "" : String(a.output || sm.result || "").split("\n").slice(0, 14).join("\n") }, running ? "" : pending);
    return { lanes, nodes, edges };
  }

  // ---------- drawing ----------

  // Scroll position (left, top) and "whole diagram" choice of each diagram (by page), kept while the page refreshes
  // itself; cleared when a page is opened.
  const pos = {};
  const fit = {};

  function draw(model, caption, key) {
    const { lanes, nodes, edges } = model;
    const W = HEAD + nodes.length * COL + 20, H = lanes.length * LANE;
    const cx = (i) => HEAD + i * COL + COL / 2, cy = (n) => n.lane * LANE + LANE / 2;
    const half = (n) => n.kind === "task" ? TW / 2 : n.kind === "gateway" ? GW : R;
    const svg = s("svg", { class: "bpmn", viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": caption },
      s("defs", {}, s("marker", { id: "arr", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" },
        s("path", { d: "M0 0L10 5L0 10z", class: "arrow" }))));
    lanes.forEach((name, i) => {
      svg.append(s("rect", { x: 0, y: i * LANE, width: W, height: LANE, class: i % 2 ? "lane alt" : "lane" }),
        s("text", { x: 12, y: i * LANE + LANE / 2 + 4, class: laneName(i) }, name));
    });
    svg.append(s("line", { x1: HEAD - 8, y1: 0, x2: HEAD - 8, y2: H, class: "lane-line" }));
    for (const e of edges) {
      const a = nodes[e.from], b = nodes[e.to];
      const x1 = cx(e.from) + half(a), y1 = cy(a), x2 = cx(e.to) - half(b), y2 = cy(b);
      const mx = x1 + (x2 - x1) / 2;
      const d = y1 === y2 ? `M${x1} ${y1}H${x2}` : `M${x1} ${y1}H${mx}V${y2}H${x2}`;
      const bad = /^no/.test(e.label || "");
      svg.append(s("path", { d, class: "flow" + (bad ? " no" : "") + (b.state === "todo" ? " todo" : ""), "marker-end": "url(#arr)" }));
      // same lane: the label sits above the shapes; lane change: beside the vertical part of the arrow
      if (e.label) svg.append(s("text", y1 === y2 ? { x: x1 + 4, y: y1 - 32, class: "flow-label" + (bad ? " no" : "") }
        : { x: mx + 5, y: Math.min(y1, y2) + Math.abs(y2 - y1) / 2 + 4, class: "flow-label" + (bad ? " no" : "") }, e.label));
    }
    nodes.forEach((n, i) => {
      const x = cx(i), y = cy(n);
      const cls = `node ${n.kind} ${n.state}`;
      let shape;
      if (n.kind === "task") {
        shape = s("g", { class: cls },
          s("rect", { x: x - TW / 2, y: y - TH / 2, width: TW, height: TH, rx: 10 }),
          s("text", { x: x - TW / 2 + 10, y: y - 5, class: "t1" }, cut(n.label, fits(TW - 20, BOLD_PX))),
          s("text", { x: x - TW / 2 + 10, y: y + 13, class: "t2" }, cut(n.sub, fits(TW - 20, SMALL_PX))));
      } else if (n.kind === "gateway") {
        shape = s("g", { class: cls },
          s("path", { d: `M${x} ${y - GW}L${x + GW} ${y}L${x} ${y + GW}L${x - GW} ${y}z` }),
          s("text", { x, y: y + 5, class: "mark", "text-anchor": "middle" }, n.state === "failed" ? "✕" : n.state === "todo" ? "?" : "✓"),
          s("text", { x, y: y + GW + 15, class: "t2", "text-anchor": "middle" }, cut(n.label, 20)));
      } else {
        shape = s("g", { class: cls },
          s("circle", { cx: x, cy: y, r: R }),
          s("text", { x, y: y + R + 15, class: "t2", "text-anchor": "middle" }, cut(n.label, 20)));
      }
      shape.prepend(s("title", {}, [n.label, n.title || n.sub, n.state === "todo" ? "not started" : n.state].filter(Boolean).join("\n")));
      // a tap opens a short view over the page (FLOW.open, set by app.js); without it the link opens the full page
      const el = s("a", { href: n.link || "#", class: "node-link", tabindex: 0 }, shape);
      el.addEventListener("click", (ev) => {
        if (FLOW.open) { ev.preventDefault(); FLOW.open(n); } else if (!n.link) ev.preventDefault();
      });
      svg.append(el);
    });
    // open the diagram where the work is now: the running shape, else the last one that happened
    let focus = nodes.findIndex((n) => n.state === "running");
    if (focus < 0) focus = nodes.map((n) => n.state !== "todo").lastIndexOf(true);
    focus = Math.max(focus, 0);
    return frame(svg, W, caption, key, { x: cx(focus), y: cy(nodes[focus]) });
  }

  // ---------- a BPMN file drawn from its own diagram (shapes and edges), with the live state laid over it ----------

  // The frame of a diagram: the scroll area, the buttons, the legend. focus is the centre of the step to show.
  function frame(svg, W, caption, key, focus, extra) {
    const wrap = h("div", { class: "flowwrap" }, svg);
    const names = [...svg.querySelectorAll(".lane-name")];
    let whole = !!(key && fit[key]);
    const scale = () => svg.getBoundingClientRect().width / W || 1;
    const target = () => ({ left: Math.max(0, focus.x * scale() - wrap.clientWidth / 2),
      top: Math.max(0, focus.y * scale() - wrap.clientHeight / 2) });
    // the lane names stay at the left edge while the diagram scrolls sideways
    const pinNames = () => names.forEach((t) => t.setAttribute("transform", `translate(${wrap.scrollLeft / scale()} 0)`));
    const remember = () => { if (key) pos[key] = { left: wrap.scrollLeft, top: wrap.scrollTop }; };
    wrap.addEventListener("scroll", () => { remember(); pinNames(); }, { passive: true });
    wrap._place = () => {  // first open: the step running now; later: where the person left it (see settle)
      if (!wrap.clientWidth) return;
      const p = key && key in pos ? pos[key] : target();
      wrap.scrollLeft = p.left;
      wrap.scrollTop = p.top;
      remember();
      pinNames();
    };
    const now = h("button", { class: "now-btn", title: "Scroll to the step running now",
      onclick: () => wrap.scrollTo({ ...target(), behavior: "smooth" }) }, "Current step");
    const all = h("button", { class: "now-btn", onclick: () => {
      whole = !whole;
      if (key) fit[key] = whole;
      showSize();
      wrap.scrollTo(target());
      pinNames();
    } });
    const showSize = () => {  // the whole drawing fits the frame's width, or it has its actual size
      svg.style.width = whole ? "100%" : "";
      svg.style.height = whole ? "auto" : "";
      all.textContent = whole ? "Actual size" : "Whole diagram";
      all.title = whole ? "Show the drawing at its actual size" : "Fit the whole drawing into the frame";
      all.setAttribute("aria-pressed", String(whole));
    };
    showSize();
    const legend = ["done", "running", "failed", "todo"].map((k) => [h("i", { class: "lg " + k }), k === "todo" ? "not started" : k]);
    return h("div", { class: "panel flowpanel" }, h("div", { class: "flowhead" }, h("h2", {}, caption), h("div", { class: "flowbtns" }, now, all)),
      wrap, h("div", { class: "legend muted" }, legend, h("span", {}, "Tap a shape to see what went in and came out.")), extra || null);
  }

  // opts: { plane: sub-process id or "", states: {id: state}, marks: Set of ids with a problem, onNode(n), onData(d) }
  function bpmnSvg(model, opts) {
    const plane = opts.plane || "";
    const states = opts.states || {};
    const marks = opts.marks || new Set();
    const nodes = Object.values(model.nodes).filter((n) => n.parent === plane && n.bounds);
    const flows = Object.values(model.flows).filter((f) => f.parent === plane && f.points.length);
    // a data object belongs to the diagram plane it is drawn on: the main one, or the plane of a sub-process
    const data = Object.values(model.data).filter((d) => d.bounds && (plane ? model.plane[d.id] === plane : !(model.plane[d.id] in model.nodes)));
    const assoc = model.assoc.filter((a) => nodes.some((n) => n.id === a.from) && a.points.length);
    const lanes = plane ? [] : model.lanes.filter((l) => l.bounds);
    const boxes = [...nodes.map((n) => n.bounds), ...data.map((d) => d.bounds), ...lanes.map((l) => l.bounds)];
    const x0 = Math.min(...boxes.map((b) => b.x)) - 20, y0 = Math.min(...boxes.map((b) => b.y)) - 20;
    const W = Math.max(...boxes.map((b) => b.x + b.width)) - x0 + 20, H = Math.max(...boxes.map((b) => b.y + b.height)) - y0 + 40;
    const svg = s("svg", { class: "bpmn", viewBox: `${x0} ${y0} ${W} ${H}`, width: W, height: H, role: "img" },
      s("defs", {}, s("marker", { id: "arr2", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 7, markerHeight: 7, orient: "auto-start-reverse" },
        s("path", { d: "M0 0L10 5L0 10z", class: "arrow" }))));
    lanes.forEach((l, i) => {
      const b = l.bounds;
      svg.append(s("rect", { x: b.x, y: b.y, width: b.width, height: b.height, class: i % 2 ? "lane alt" : "lane" }),
        s("text", { x: b.x + 8, y: b.y + 18, class: laneName(i) }, l.name));
    });
    for (const f of flows) {
      const d = "M" + f.points.map((p) => `${p[0]} ${p[1]}`).join("L");
      const no = /fail|reject|repair|\bno\b/i.test(f.name || "");
      svg.append(s("path", { d, class: "flow" + (no ? " no" : ""), "marker-end": "url(#arr2)" }));
      if (f.name) {
        const [a, b] = [f.points[0], f.points[1] || f.points[0]];
        const c = f.points[2];
        // a short drop out of a gateway would put the label on the gateway's own name: label the turn instead
        const short = a[0] === b[0] && Math.abs(b[1] - a[1]) < 60 && c && c[1] === b[1];
        svg.append(s("text", short ? { x: c[0] < b[0] ? b[0] - 48 : b[0] + 48, y: b[1] + 15, class: "flow-label" + (no ? " no" : ""),
          "text-anchor": c[0] < b[0] ? "end" : "start" }
          : { x: (a[0] + b[0]) / 2 + 4, y: (a[1] + b[1]) / 2 - 6, class: "flow-label" + (no ? " no" : "") }, cut(f.name, 18)));
      }
    }
    for (const a of assoc) svg.append(s("path", { d: "M" + a.points.map((p) => `${p[0]} ${p[1]}`).join("L"), class: "assoc" }));
    let focusX = x0, focusY = y0;
    for (const n of nodes) {
      const b = n.bounds, cx = b.x + b.width / 2, cy = b.y + b.height / 2;
      const st = states[n.id] || opts.base || "todo";
      if (st === "running" || (st !== "todo" && st !== "plain" && focusX < cx)) { focusX = cx; focusY = cy; }
      const cls = `node ${n.tag === "subProcess" ? "task sub" : n.tag.includes("Gateway") ? "gateway" : n.tag.includes("Event") ? (n.tag === "endEvent" ? "end" : "start") : "task"} ${st}${marks.has(n.id) ? " marked" : ""}`;
      let g;
      if (n.tag.includes("Gateway")) {
        g = s("g", { class: cls }, s("path", { d: `M${cx} ${b.y}L${b.x + b.width} ${cy}L${cx} ${b.y + b.height}L${b.x} ${cy}z` }),
          s("text", { x: cx, y: cy + 5, class: "mark", "text-anchor": "middle" }, n.tag === "parallelGateway" ? "+" : st === "failed" ? "✕" : st === "done" ? "✓" : "×"),
          s("text", { x: cx, y: b.y + b.height + 14, class: "t2", "text-anchor": "middle" }, cut(n.name, 22)));
      } else if (n.tag.includes("Event")) {
        g = s("g", { class: cls }, s("circle", { cx, cy, r: b.width / 2 }),
          s("text", { x: cx, y: b.y + b.height + 14, class: "t2", "text-anchor": "middle" }, cut(n.name, 22)));
      } else {
        const tag = n.prefix ? `${n.prefix}:${n.ref}` : "";
        const inner = b.width - 16;
        g = s("g", { class: cls }, s("rect", { x: b.x, y: b.y, width: b.width, height: b.height, rx: 10 }),
          tag ? s("text", { x: b.x + 8, y: b.y + 18, class: "t2" }, cut(tag, fits(n.approval ? inner - 22 : inner, SMALL_PX))) : null,
          wrap2(n.label || n.name, fits(inner, BOLD_PX)).map((line, i) => s("text", { x: b.x + 8, y: b.y + (tag ? 38 : 30) + i * 16, class: "t1" }, line)),
          n.tag === "subProcess" ? [s("rect", { x: cx - 7, y: b.y + b.height - 16, width: 14, height: 14, class: "plus" }),
            s("path", { d: `M${cx - 4} ${b.y + b.height - 9}H${cx + 4}M${cx} ${b.y + b.height - 13}V${b.y + b.height - 5}`, class: "plus-mark" })] : null,
          n.approval ? s("g", { class: "who" }, s("title", {}, "a person's step"),  // BPMN user task: a small person
            s("circle", { cx: b.x + b.width - 13, cy: b.y + 10, r: 3.2 }),
            s("path", { d: `M${b.x + b.width - 19} ${b.y + 20}c0-4 3-6 6-6s6 2 6 6z` })) : null);
      }
      g.prepend(s("title", {}, [n.name, st === "todo" ? "not started" : st === "plain" ? "" : st].filter(Boolean).join("\n")));
      const a = s("a", { href: "#", class: "node-link", tabindex: 0 }, g);
      a.addEventListener("click", (ev) => { ev.preventDefault(); if (opts.onNode) opts.onNode(n); });
      svg.append(a);
    }
    for (const d of data) {
      const b = d.bounds, st = states[d.id] || "plain";
      const fold = 10;
      const g = s("g", { class: `node data ${st}${marks.has(d.id) ? " marked" : ""}` },
        s("path", { d: `M${b.x} ${b.y}H${b.x + b.width - fold}L${b.x + b.width} ${b.y + fold}V${b.y + b.height}H${b.x}z` }),
        s("text", { x: b.x + b.width / 2, y: b.y + b.height + 14, class: "t2", "text-anchor": "middle" }, cut(d.name, 26)));
      g.prepend(s("title", {}, d.name));
      const a = s("a", { href: "#", class: "node-link", tabindex: 0 }, g);
      a.addEventListener("click", (ev) => { ev.preventDefault(); if (opts.onData) opts.onData(d); });
      svg.append(a);
    }
    return { svg, W, focusX: focusX - x0, focusY: focusY - y0 };
  }

  function bpmn(model, opts, caption, key, extra) {
    const { svg, W, focusX, focusY } = bpmnSvg(model, opts);
    return frame(svg, W, caption, key, { x: focusX, y: focusY }, extra);
  }

  // called right after the diagram is in the page, before the browser paints
  const settle = (root) => { for (const w of root.querySelectorAll(".flowwrap")) if (w._place) w._place(); };

  return { task, agent, draw, settle, bpmn, bpmnSvg, open: null,
    reset: () => { for (const k of Object.keys(pos)) delete pos[k]; for (const k of Object.keys(fit)) delete fit[k]; } };
})();
