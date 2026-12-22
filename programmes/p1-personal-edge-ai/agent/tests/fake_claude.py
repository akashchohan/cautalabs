#!/usr/bin/env python3
"""Stands in for Claude Code in tests: same message format, no internet, no cost."""

import json
import os
import sys
import time


def say(**event):
    print(json.dumps(event), flush=True)


for count, line in enumerate(sys.stdin, start=1):
    text = json.loads(line)["message"]["content"]
    if text == "crash":
        sys.exit(1)
    if text == "slow":
        time.sleep(3)
    answer = " ".join(os.environ) if text == "environment" else f"answer {count} to: {text}"
    failed = text == "error"
    say(type="system", subtype="init", model="fake")
    delta = {"type": "text_delta", "text": answer}
    say(type="stream_event", event={"type": "content_block_delta", "delta": delta})
    usage = {"input_tokens": 1, "cache_read_input_tokens": 110, "output_tokens": 5}
    say(type="result", is_error=failed, result="limit reached" if failed else answer, usage=usage)
