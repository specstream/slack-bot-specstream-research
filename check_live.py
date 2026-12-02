"""Run the bot's dataset replies against the live API, and check the search route answers. Spends nothing.

    python check_live.py

The dataset commands are free and need no key, so they run for real here. Search and read need a key; with none,
SpecStream answers 402 and runs nothing.
"""
import json
import os
import urllib.error
import urllib.request

import research

os.environ.pop("SPECSTREAM_API_KEY", None)
for command in ("list federal grants health", "list /data/grants"):
    reply = research.answer(command)
    first = reply["blocks"][0]["text"]["text"]
    print(f"/specstream {command}: {len(reply['blocks'])} blocks")
    print("   " + first.splitlines()[0][:110])

request = urllib.request.Request("https://api.specstream.ai/v1/web-search", data=json.dumps({"q": "capital of France"}).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "specstream-slack-bot/1.0"})
try:
    urllib.request.urlopen(request, timeout=60)
    raise SystemExit("expected 402 without a key")
except urllib.error.HTTPError as error:
    with error:
        assert error.code == 402 and json.load(error).get("x402Version"), error.code
print("/specstream <question>: the search route answers 402 without a key. Set SPECSTREAM_API_KEY to search.")
