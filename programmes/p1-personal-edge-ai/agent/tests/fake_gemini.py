#!/usr/bin/env python3
"""Stands in for Google's Antigravity program in tests."""

import json
import os
import sys

if "CAUTA_TOKEN" in os.environ:
    sys.exit("Cauta's token must never reach another program")
if sys.argv[1] == "mcp":
    sys.exit(0)
if sys.argv[1:] == ["login", "--status"]:
    sys.exit(0)
said = sys.argv[-1].removeprefix("--print=").rpartition("The user now says:\n")[2]
model = sys.argv[sys.argv.index("--model") + 1]
resumed = sys.argv[sys.argv.index("--conversation") + 1] if "--conversation" in sys.argv else ""
answer = f"{model}, resumed {resumed}, heard: {said}"
step = {"step_type": "agent_response", "state": "ACTIVE", "text_delta": answer}
print(json.dumps({"event": "step_update", "step_update": step}), flush=True)
usage = {"input_tokens": 100, "output_tokens": 7}
result = {"conversation_id": "g1", "status": "SUCCESS", "response": answer, "usage": usage}
print(json.dumps({"event": "result", "result": result}), flush=True)
