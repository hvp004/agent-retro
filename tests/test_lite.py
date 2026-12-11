"""Retro Lite (plugins/retro-lite) is instructions only, stays inside the current conversation, and keeps out the text
the Claude directory's automatic check refuses."""
import json
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
LITE = os.path.join(HERE, "..", "plugins", "retro-lite")
COMMAND = os.path.join(LITE, "commands", "retro.md")
README = os.path.join(LITE, "README.md")
MANIFEST = os.path.join(LITE, ".claude-plugin", "plugin.json")

# names of agent, settings and hook files, install steps, shells, variables and options
REFUSED = re.compile(r"CLAUDE\.md|AGENTS\.md|README|\.claude\b|\.mcp|\.env\b|/plugin |\$\{?[A-Za-z]|&#|\bnpm\b|\bpip\b|\bcurl\b"
                     r"|\bbash\b|powershell|SessionStart|PreToolUse|PostToolUse|(?<!-)--[a-z]", re.I)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class RetroLite(unittest.TestCase):
    def test_only_instructions(self):
        files = [os.path.relpath(os.path.join(d, f), LITE) for d, _, fs in os.walk(LITE) for f in fs]
        self.assertEqual(sorted(files), sorted([os.path.join(".claude-plugin", "plugin.json"),
                                                os.path.join(".claude-plugin", "icon.png"),
                                                os.path.join("commands", "retro.md"), "README.md"]))

    def test_the_command_gets_no_file_or_shell_tools(self):
        text = read(COMMAND)
        # the directory accepts only Read, Grep, Glob and LS there from unverified publishers, and none is needed
        self.assertNotIn("allowed-tools", text)
        self.assertNotIn("!`", text)
        self.assertIn("Don't open, search or change any file", text)
        self.assertIn("Don't save them anywhere", text)

    def test_no_text_the_directory_refuses(self):
        manifest = json.loads(read(MANIFEST))
        for name, text in (("command", read(COMMAND)), ("README", read(README)), ("description", manifest["description"]),
                           ("keywords", " ".join(manifest["keywords"]))):
            self.assertEqual(REFUSED.findall(text), [], name)
        self.assertNotIn("http", read(COMMAND))

    def test_manifest_and_marketplace_agree(self):
        manifest = json.loads(read(MANIFEST))
        market = json.loads(read(os.path.join(HERE, "..", ".claude-plugin", "marketplace.json")))
        entry = [p for p in market["plugins"] if p["name"] == "retro-lite"][0]
        for key in ("version", "description", "keywords"):
            self.assertEqual(entry[key], manifest[key], key)


if __name__ == "__main__":
    unittest.main()
