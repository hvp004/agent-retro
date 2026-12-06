"""Write three demo Claude Code session logs with problems that recur on purpose:
a Python crash (twice), jq missing (twice), and two corrections.

    python3 make_logs.py logs      # from this folder; rewrites logs/demo-shop/*.jsonl
"""
import json
import os
import sys

out_dir = os.path.join(sys.argv[1], "demo-shop")
os.makedirs(out_dir, exist_ok=True)
CWD = "/home/demo/shop"


class Session:
    def __init__(self, sid, title, day):
        self.sid, self.lines, self.n, self.day, self.t = sid, [], 0, day, 0
        self.lines.append({"type": "ai-title", "aiTitle": title})

    def ts(self):
        self.t += 7
        return f"2026-11-{self.day:02d}T10:{self.t // 60:02d}:{self.t % 60:02d}Z"

    def base(self, kind):
        return {"type": kind, "isSidechain": False, "cwd": CWD, "sessionId": self.sid, "timestamp": self.ts()}

    def prompt(self, text):
        self.lines.append(dict(self.base("user"), turnOrigin="human", message={"role": "user", "content": text}))

    def tool(self, name, inp, result, error=False, out_tokens=180):
        self.n += 1
        tid, mid = f"{self.sid}-t{self.n}", f"{self.sid}-m{self.n}"
        self.lines.append(dict(self.base("assistant"), message={
            "id": mid, "model": "claude-demo", "role": "assistant",
            "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}],
            "usage": {"input_tokens": 20, "cache_creation_input_tokens": 400, "cache_read_input_tokens": 9000,
                      "output_tokens": out_tokens}}))
        self.lines.append(dict(self.base("user"), message={"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": tid, "content": result, "is_error": error}]}))

    def say(self, text):
        self.n += 1
        self.lines.append(dict(self.base("assistant"), message={
            "id": f"{self.sid}-m{self.n}", "model": "claude-demo", "role": "assistant",
            "content": [{"type": "text", "text": text}],
            "usage": {"input_tokens": 20, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 9400,
                      "output_tokens": 120}}))

    def write(self, cost):
        self.lines.append({"type": "cost-state", "totalCostUSD": cost, "totalLinesAdded": 40, "totalLinesRemoved": 6})
        with open(os.path.join(out_dir, self.sid + ".jsonl"), "w", encoding="utf-8", newline="\n") as f:
            for x in self.lines:
                f.write(json.dumps(x) + "\n")


TRACE_JSON = ('Exit code 1\nTraceback (most recent call last):\n  File "/home/demo/shop/export.py", line 12, in <module>\n'
              '    rows = json.load(f)\njson.decoder.JSONDecodeError: Expecting value: line 1 column 1 (char 0)')
TRACE_KEY = ('Exit code 1\nTraceback (most recent call last):\n  File "/home/demo/shop/check_redirect.py", line 8, in <module>\n'
             '    url = cfg["login_redirect"]\nKeyError: \'login_redirect\'')
NO_JQ = "Exit code 127\n/bin/bash: line 1: jq: command not found"

a = Session("a1b2c3d4-0000-4000-8000-000000000001", "Add CSV export to orders page", 24)
a.prompt("Add a CSV export button to the orders page")
a.tool("Read", {"file_path": "/home/demo/shop/orders.py"}, "def list_orders(): ...")
a.tool("Bash", {"command": "python3 export.py"}, TRACE_JSON, error=True, out_tokens=420)
a.tool("Bash", {"command": "cat orders.json | jq '.[0]'"}, NO_JQ, error=True, out_tokens=260)
a.prompt("No, use the csv module from the standard library, not pandas")
a.tool("Edit", {"file_path": "/home/demo/shop/export.py", "old_string": "import pandas", "new_string": "import csv"},
       "The file has been updated.")
a.say("Export now uses the csv module.")
a.write(1.42)

b = Session("a1b2c3d4-0000-4000-8000-000000000002", "Fix login redirect loop", 25)
b.prompt("Users get stuck in a redirect loop after login, fix it")
b.tool("Bash", {"command": "python3 check_redirect.py"}, TRACE_KEY, error=True, out_tokens=380)
b.tool("Bash", {"command": "curl -s localhost:8000/health | jq .status"}, NO_JQ, error=True, out_tokens=240)
b.prompt("No, don't touch the session middleware, the bug is in the redirect URL")
b.tool("Edit", {"file_path": "/home/demo/shop/auth.py", "old_string": "next=/login", "new_string": "next=/"},
       "The file has been updated.")
b.say("Fixed: the redirect pointed back at /login.")
b.write(0.97)

c = Session("a1b2c3d4-0000-4000-8000-000000000003", "Write release notes for 1.4", 26)
c.prompt("Write release notes for version 1.4 from the merged changes")
c.tool("Read", {"file_path": "/home/demo/shop/CHANGELOG.md"}, "## 1.3 ...")
c.tool("Write", {"file_path": "/home/demo/shop/RELEASE-1.4.md", "content": "..."}, "File created successfully")
c.say("Release notes are in RELEASE-1.4.md.")
c.write(0.31)
print("wrote", out_dir)
