#!/usr/bin/env python3
"""Stands in for Claude Code in tests: same message format, no internet, no cost."""

import json
import os
import re
import select
import sys
from datetime import datetime, timedelta


def say(**event):
    print(json.dumps(event), flush=True)


if sys.argv[1:] == ["auth", "status"]:
    say(loggedIn=True, subscriptionType="test", loginExpiresAt=None, email="private@example.com")
    sys.exit()

if "--no-session-persistence" in sys.argv:  # the memory keeper
    job = sys.stdin.read()
    soon = (datetime.now() + timedelta(days=1)).isoformat(timespec="minutes")
    facts = [{"section": "People", "fact": "My sister is called Mina."}] if "Mina" in job else []
    say(result="Here: " + json.dumps({"add": facts, "remove": [], "now": "Planning a trip.", "title": "Sister", "summary": "About Mina.", "remind": [{"text": "You wanted to call Mina.", "when": "2099-01-01T10:00"}, {"text": "You wanted to call Mina!", "when": soon}]}))
    sys.exit()

effort = sys.argv[sys.argv.index("--effort") + 1]
model = sys.argv[sys.argv.index("--model") + 1]
resumed = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else None
if resumed == "gone":
    say(type="result", is_error=True, errors=["No conversation found with session ID: gone"])
    sys.exit(1)

count = 0
for line in sys.stdin:
    message = json.loads(line)
    if message["type"] == "control_request":
        if message["request"]["subtype"] == "get_context_usage":
            parts = [{"tokens": 9, "kind": "used"}, {"tokens": 1, "kind": "free"}]
            say(type="control_response", response={"response": {"categories": parts}})
        model = message["request"].get("model", model)
        effort = message["request"].get("settings", {}).get("effortLevel", effort)
        continue
    content = message["message"]["content"]
    if isinstance(content, str):  # /compact
        if "--disable-slash-commands" in sys.argv:  # as the real one does
            say(type="result", result="/compact isn't available in this environment.")
            continue
        say(type="system", subtype="compact_boundary")
        say(type="result", result="")
        continue
    whole = content[-1]["text"]
    text = re.sub(r"\(It is [^)]*\) (\(quick start\) )?(\(Talk plainly[^)]*\) )?", "", whole.rpartition("The user now says:\n")[2])
    count += 1
    kinds = "+".join(part["type"] for part in content)
    if text == "crash":
        sys.exit(1)
    if text == "slow" and select.select([sys.stdin], [], [], 3)[0]:  # something arrived: it is an interruption
        assert json.loads(sys.stdin.readline())["request"]["subtype"] == "interrupt"
        say(type="result", subtype="error_during_execution", is_error=True, result="")
        continue
    answer = " ".join(os.environ) if text == "environment" else f"answer {count} to: {text}"
    if text == "what were you told":
        answer = whole
    if "whole reply is exactly [ignore]" in text and "Tom" in text:
        answer = "[ignore]"
    if text == "options":
        answer = f"{model} {effort}, " + (f"resumed {resumed}" if resumed else "new")
    if len(content) > 1:
        answer = f"got {kinds}"
    failed = text == "error"
    say(type="system", subtype="init", model="fake", session_id="s1")
    delta = {"type": "text_delta", "text": answer}
    say(type="stream_event", event={"type": "content_block_delta", "delta": delta})
    usage = {"input_tokens": 1, "cache_read_input_tokens": 110, "output_tokens": 5}
    say(type="result", is_error=failed, result="limit reached" if failed else answer, usage=usage)
