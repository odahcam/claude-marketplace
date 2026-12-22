#!/usr/bin/env python3
"""restart_sessions.py against a fake `hc` that plays one Claude Code session. Run: python3 tests/test_restart_sessions.py"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "plugins/herdr/skills/restart-sessions/scripts/restart_sessions.py"

FAKE = r'''#!%s
import json, os, sys
p = os.environ["FAKE_STATE"]
s = json.load(open(p))
cmd, args = sys.argv[1], sys.argv[2:]
W = "\u2500" * 43
def out(*l): s["log"] += l
if cmd == "ls":
    print(json.dumps({"terminals": [{"address": "t1", "agent": "claude-code", "state": "live"},
                                    {"address": "t9", "agent": "claude-code", "state": "live"}]}))
elif cmd == "get":
    if s.get("busy_reads", 0) > 0:
        s["busy_reads"] -= 1; st = "working"
    else: st = "idle"
    print(json.dumps({"status": {"state": st}}))
elif cmd == "read":
    if s["menu"] is not None:
        items = ["Disconnect this session", "Show QR code", "Continue"]
        l = s["log"] + ["  Remote Control"] + [("  \u276f " if i == s["menu"] else "    ") + x for i, x in enumerate(items)]
    else:
        l = list(s["log"])
        if s["prompt"] == "/remote-control":
            if s["rc"]: l += ["  \u276f \u2026ote-control  Disconnect", "                  Remote Control"]
            else: l += ["  \u276f /remote-control  Connect this", "                     session"]
        l += [W, "\u276f " + (s["prompt"] or s["ghost"]), W, "  repo", "  auto mode on" + s["footer"]]
    print("\n".join(l))
elif cmd == "keys":
    for k in args[1:]:
        s["keys"].append(k)
        if s["menu"] is not None:
            if k == "up": s["menu"] = max(0, s["menu"] - 1)
            elif k == "esc": s["menu"] = None
            elif k == "enter":
                if s["menu"] == 0: s["rc"] = False; out("  Remote Control disconnected.")
                s["menu"] = None
        elif k == "enter":
            c, s["prompt"] = s["prompt"], ""
            out("\u276f " + c)
            if c == "/remote-control":
                if s["rc"]: s["menu"] = 2
                else: s["rc"] = s["login"]
            elif c == "/restart":
                if s["old"]: out("Unknown command: /restart")
                elif s["rc"]: out("  Can't restart while Remote", "  Control is connected.")
                else: out("  Successfully updated from", "  2.1.353 to version 2.1.355"); s["rc"] = s["auto"]
        elif k == "ctrl+u": s["prompt"] = ""
        elif k == "backspace": s["prompt"] = s["prompt"][:-1]
        else: s["prompt"] += k
json.dump(s, open(p, "w"))
''' % sys.executable


@unittest.skipIf(os.name == "nt", "the fake hc is a shebang script")
class RestartSessions(unittest.TestCase):
    def play(self, *args, **state):
        s = dict(log=["earlier"], prompt="", ghost="", footer="", menu=None, rc=True, auto=True, login=True,
                 old=False, keys=[], **{})
        s.update(state)
        with tempfile.TemporaryDirectory() as d:
            hc, st = Path(d, "hc"), Path(d, "state.json")
            hc.write_text(FAKE, encoding="utf-8")
            hc.chmod(hc.stat().st_mode | stat.S_IXUSR)
            st.write_text(json.dumps(s))
            env = dict(os.environ, PATH=f"{d}:{os.environ['PATH']}", FAKE_STATE=str(st), HC_TERMINAL_ID="t9",
                       RESTART_SESSIONS_PAUSE="0.01")
            r = subprocess.run([sys.executable, str(SCRIPT), "--every", "0.05", *args], env=env, capture_output=True,
                               text=True, timeout=60)
            return r, json.loads(st.read_text())

    def test_updates_and_reconnects_in_a_narrow_pane(self):
        r, s = self.play("--run", "t1")
        self.assertIn("t1 | updated | 2.1.353 -> 2.1.355; Remote Control on", r.stdout)
        self.assertEqual((r.returncode, s["rc"], s["prompt"]), (0, True, ""))

    def test_reconnects_by_hand_without_startup_setting(self):
        r, s = self.play("--run", "t1", auto=False)
        self.assertIn("Remote Control on", r.stdout)
        self.assertTrue(s["rc"])

    def test_reports_when_it_does_not_reconnect(self):
        r, _ = self.play("--run", "t1", auto=False, login=False)
        self.assertIn("t1 | rc-off |", r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_leaves_remote_control_off_if_it_was_off(self):
        r, s = self.play("--run", "t1", rc=False, auto=False)
        self.assertIn("t1 | updated |", r.stdout)
        self.assertFalse(s["rc"])

    def test_old_version_gets_remote_control_back(self):
        r, s = self.play("--run", "t1", old=True)
        self.assertIn("t1 | too-old |", r.stdout)
        self.assertTrue(s["rc"])

    def test_busy_sessions_get_no_keys(self):
        for state in ({"busy_reads": 9}, {"footer": " · 1 shell, 1 monitor"}, {"footer": " · esc to interrupt"}, {"menu": 2}):
            with self.subTest(state):
                r, s = self.play("--run", "t1", **state)
                self.assertIn("t1 | skipped |", r.stdout)
                self.assertEqual(s["keys"], [])

    def test_wait_goes_on_once_free(self):
        r, _ = self.play("--run", "--wait", "t1", busy_reads=3)
        self.assertIn("t1 | waiting | working", r.stdout)
        self.assertIn("t1 | updated |", r.stdout)

    def test_draft_is_kept_and_suggestion_is_not_a_draft(self):
        r, s = self.play("--run", "t1", prompt="my draft")
        self.assertIn("t1 | skipped | draft in the prompt", r.stdout)
        self.assertEqual(s["prompt"], "my draft")
        r, _ = self.play("--run", "t1", ghost="run the tests")
        self.assertIn("t1 | updated |", r.stdout)

    def test_never_touches_its_own_terminal_and_only_lists_by_default(self):
        r, s = self.play("--run", "t9")
        self.assertIn("own session, left out", r.stdout)
        self.assertEqual(s["keys"], [])
        r, s = self.play()
        self.assertIn("t1 | no update shown | free", r.stdout)
        self.assertEqual(s["keys"], [])


if __name__ == "__main__":
    unittest.main()
