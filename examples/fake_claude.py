#!/usr/bin/env python3
"""A stand-in for `claude` that replays the answers in an example's claude-answers/ folder.

The Kit's scripts call `claude -p ... --json-schema <schema>`; this script picks the answer file named after the
schema's title (koa-knowledge.json, cpk-proposal.json, project-setup.json, cpk-plan.json) from $FAKE_DIR and prints it the way
`claude -p --output-format json` does. Nothing is sent anywhere. Used by examples/replay.sh.
"""
import json
import os
import pathlib
import sys

args = sys.argv[1:]
if "--version" in args:
    print("2.1.300 (Claude Code, example replay)")
    sys.exit(0)
title = json.loads(args[args.index("--json-schema") + 1]).get("title", "")
sys.stdin.read()
answer = pathlib.Path(os.environ["FAKE_DIR"]) / f"{title}.json"
print(json.dumps({"subtype": "success", "is_error": False, "result": "", "total_cost_usd": 0.0,
                  "structured_output": json.loads(answer.read_text(encoding="utf-8"))}))
