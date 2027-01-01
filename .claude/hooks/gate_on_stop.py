#!/usr/bin/env python3
"""Stop/SubagentStop hook: an agent may not stop while the gates still fail.

Runs gates/run_gates.sh. On failure prints JSON {"decision": "block", "reason": ...}
so the agent reads the log and keeps fixing. stop_hook_active = true means the agent was already blocked
once and is fixing; at most 3 repair rounds, counted in state/attempts.txt.
Files in evidence/ are no change: the gates write their logs there. In a task of the orchestrator (CPK_REQUIRE) only the
gates the task requires run here; the orchestrator runs them all afterwards.
"""
import json
import os
import pathlib
import subprocess
import sys

MAX_ROUNDS = 3
root = pathlib.Path(__file__).resolve().parents[2]
counter = root / "state" / "attempts.txt"

data = json.load(sys.stdin)
if not data.get("stop_hook_active"):
    counter.write_text("0")

# Run the gates only when there are uncommitted changes.
changed = subprocess.run(["git", "status", "--porcelain", "--", ".", ":(exclude)evidence"], cwd=root,
                         capture_output=True, text=True).stdout.strip()
if not changed:
    sys.exit(0)

required = "".join(os.environ.get("CPK_REQUIRE", "").split())
r = subprocess.run(["bash", "gates/run_gates.sh", "--quick"] + (["--only", f"{required},GT-GUARD"] if required else []),
                   cwd=root, capture_output=True, text=True)
if r.returncode == 0:
    counter.write_text("0")
    sys.exit(0)

n = int(counter.read_text() or 0) + 1 if counter.exists() else 1
counter.write_text(str(n))
if n > MAX_ROUNDS:
    # Out of rounds: let it stop, but ask for an OPEN.md entry for the approver.
    print(json.dumps({"systemMessage": f"Gates failed {MAX_ROUNDS} times. Write the failure in OPEN.md and stop."}))
    sys.exit(0)

log_tail = (r.stdout + r.stderr)[-3000:]
print(json.dumps({
    "decision": "block",
    "reason": f"Gates failed (round {n}/{MAX_ROUNDS}). Fix exactly what the log below says, then run again.\n{log_tail}",
}))
