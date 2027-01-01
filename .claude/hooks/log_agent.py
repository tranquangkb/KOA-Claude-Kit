#!/usr/bin/env python3
"""PreToolUse / PostToolUse hook for the Task (Agent) tool: records each sub-agent run for the progress page.

PreToolUse writes a "running" record with the sub-agent's type and its task; PostToolUse adds its output and, when
Claude Code names the sub-agent's transcript, the list of its tool calls (file read, edited, command run, failed or not). Records go
to .cpk/live/<task>/agents/ in the main checkout (ignored by git), after secrets are hidden (tools/status/redact.py).
The hook calls no model, so it costs no tokens, and it never blocks: any problem ends with exit 0.
"""
import json
import pathlib
import sys

try:
    data = json.load(sys.stdin)
    if data.get("tool_name") not in ("Task", "Agent"):
        sys.exit(0)
    root = pathlib.Path(data.get("cwd") or ".")
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "tools" / "status"))
    import live  # noqa: E402

    main = live.repo_root(root)
    task = live.task_id(root)
    inp = data.get("tool_input") or {}
    agent = inp.get("subagent_type") or "sub-agent"
    run_id = str(data.get("tool_use_id") or data.get("session_id") or "run")
    asked = f"{inp.get('description', '')}\n\n{inp.get('prompt', '')}".strip()
    if data.get("hook_event_name") == "PreToolUse":
        live.agent_run(main, task, agent, run_id=run_id, status="running", task_text=asked, source="claude-code")
        live.event(main, task, "agent_start", agent=agent, what=inp.get("description", ""))
    else:
        resp = data.get("tool_response")
        if isinstance(resp, dict):
            parts = resp.get("content") or resp.get("result") or resp
            if isinstance(parts, list):
                text = "\n".join(p.get("text", "") for p in parts if isinstance(p, dict))
            else:
                text = parts if isinstance(parts, str) else json.dumps(parts, ensure_ascii=False)
        else:
            text = str(resp or "")
        extra = {}
        if isinstance(resp, dict):  # numbers Claude Code reports for the run, when it reports them
            for k, name in (("totalTokens", "tokens"), ("totalDurationMs", "duration_ms"),
                            ("totalToolUseCount", "tool_calls")):
                if isinstance(resp.get(k), (int, float)):
                    extra[name] = resp[k]
            found = live.find_transcript(data, str(resp.get("agentId") or ""))
            if found:
                steps, usage = live.transcript_steps(found)
                extra["steps"] = steps
                if "tokens" not in extra and sum(usage.values()):
                    extra["tokens"] = sum(usage.values())
        live.agent_run(main, task, agent, run_id=run_id, status="done", task_text=asked, output=text,
                       source="claude-code", extra=extra)
        live.event(main, task, "agent_end", agent=agent, what=inp.get("description", ""))
except Exception:  # noqa: BLE001  (logging must never stop the session)
    pass
sys.exit(0)
