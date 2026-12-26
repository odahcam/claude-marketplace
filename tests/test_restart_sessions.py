#!/usr/bin/env python3
"""restart_sessions.py on real terminals (tmux), with stand-ins for hc and claude in tests/fakes.
Run: python3 tests/test_restart_sessions.py"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "plugins/herdr/skills/restart-sessions/scripts/restart_sessions.py"
spec = importlib.util.spec_from_file_location("restart_sessions", SCRIPT)
sys.dont_write_bytecode = True
rs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rs)


@unittest.skipUnless(shutil.which("tmux"), "needs tmux")
class OnTerminals(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="rs-"))
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.home, self.work = self.dir / "home", self.dir / "it's a folder"
        (self.home / ".claude").mkdir(parents=True)
        self.work.mkdir()
        self.env = dict(HOME=str(self.home), PATH=f"{HERE}/fakes:/usr/local/bin:/usr/bin:/bin", LANG="C.UTF-8", TERM="xterm-256color",
                        FAKE_TMUX=self.dir.name, FAKE_DIR=str(self.dir), RESTART_SESSIONS_PAUSE="0.05",
                        RESTART_SESSIONS_STATE=str(self.dir / "state"))
        self.play()
        self.installed("2.1.353")
        subprocess.run(["tmux", "-L", self.dir.name, "-f", "/dev/null", "new-session", "-d", "-s", "t0", "sleep", "999"], env=self.env, check=True)
        self.addCleanup(subprocess.run, ["tmux", "-L", self.dir.name, "kill-server"], env=self.env)

    def play(self, **how):
        (self.dir / "play.json").write_text(json.dumps(how))

    def installed(self, v):
        (self.dir / "installed").write_text(v)

    def hc(self, *a):
        return subprocess.run(["hc", *a], env=self.env, capture_output=True, text=True, check=True).stdout

    def open(self, cmd="claude -n um 'first message'", root=("bash", "--norc", "-i"), **how):
        """A session of the old version, in a shell or as the terminal's own program."""
        self.play(**how)
        before = len(self.notes())
        t = json.loads(self.hc("run", "--cwd", str(self.work), "--", *root))["address"]
        if root[0] == "bash":
            time.sleep(0.3)
            self.hc("send", t, cmd)
        self.until(lambda: len(self.notes()) > before)
        time.sleep(0.2)
        return t

    def notes(self):
        out = []
        for f in self.home.glob(".claude*/sessions/*.json"):
            try:
                out.append(json.loads(f.read_text()))
            except ValueError:
                pass
        return out

    def until(self, fn):
        for _ in range(100):
            if fn():
                return
            time.sleep(0.05)
        self.fail("timed out")

    def start(self, *a, **env):
        return subprocess.Popen([sys.executable, str(SCRIPT), "--idle", "0", "--every", "0.2", *a], env={**self.env, **env},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def run_it(self, *a, **env):
        p = self.start(*a, **env)
        out = p.communicate(timeout=60)[0]
        return p.returncode, out

    def said(self, kind, key):
        return [d[key] for f in self.home.glob(".claude*/projects/*/*.jsonl") for d in map(json.loads, f.read_text().splitlines())
                if d["type"] == kind and key in d]

    def opened(self):
        return [json.loads(l) for l in (self.dir / "opened").read_text().splitlines()]

    def same_as_before(self, pids):
        self.assertEqual(sorted(n["pid"] for n in self.notes()), sorted(pids))

    def update(self, *a, **how):
        """The new version is out, and it is run."""
        self.installed("2.1.355")
        self.play(**how)
        return self.run_it("--run", *a)

    # --- what it is for

    def test_updates_keeping_conversation_name_and_entry(self):
        t = self.open("claude -n 'um dois' --effort high --settings x.json 'first message'")
        entry = self.said("bridge-session", "bridgeSessionId")
        code, out = self.update()
        self.assertIn(f"{t} | um dois | updated | 2.1.353 -> 2.1.355; same claude.ai entry", out)
        self.assertEqual(code, 0)
        a, b = self.opened()
        self.assertEqual((a["id"], a["cwd"]), (b["id"], b["cwd"]))
        self.assertEqual(b["args"], ["--resume", a["id"], "--settings", "x.json", "--effort", "high"])
        self.assertEqual(set(self.said("bridge-session", "bridgeSessionId")), set(entry))
        self.assertEqual(self.said("chose", "what"), [])  # nothing was picked in the Remote Control panel
        self.assertTrue(json.loads((self.dir / "state/last.json").read_text())["finished"])

    def test_nothing_to_do_on_the_installed_version(self):
        self.open()
        pids = [n["pid"] for n in self.notes()]
        code, out = self.run_it("--run")
        self.assertEqual((code, out), (0, ""))
        self.same_as_before(pids)

    def test_only_lists_by_default(self):
        self.open()
        pids = [n["pid"] for n in self.notes()]
        self.installed("2.1.355")
        self.assertIn("outdated | 2.1.353, installed 2.1.355; free", self.run_it()[1])
        self.same_as_before(pids)

    def test_reload_restarts_the_installed_version_too(self):
        self.open()
        self.assertIn("2.1.353 -> 2.1.353; same", self.run_it("--run", "--reload")[1])

    def test_terminal_that_ran_the_session_itself(self):
        self.open(root=("env", "claude", "-n", "raiz", "first message"))
        code, out = self.update()
        self.assertIn("now in t2; same claude.ai entry", out)
        self.assertEqual((code, len(self.notes())), (0, 1))

    def test_each_account_keeps_its_own(self):
        other = self.home / ".claude-other"
        self.open(f"CLAUDE_CONFIG_DIR={other} claude -n outra x")
        self.open("claude -n padrao x")
        # The shell may carry another account by now.
        self.assertNotIn("outra", self.update("--account", str(self.home / ".claude"))[1])
        self.assertIn("updated", self.run_it("--run", "--account", str(other))[1])
        self.assertEqual({(o["config"], o["id"]) for o in self.opened()[:2]}, {(o["config"], o["id"]) for o in self.opened()[2:]})

    def test_outside_a_terminal_it_asks_which_account(self):
        self.open("claude -n padrao x")
        self.assertIn("padrao", self.run_it()[1])  # one account: nothing to ask
        self.open(f"CLAUDE_CONFIG_DIR={self.home}/.claude-other claude -n outra x")
        self.installed("2.1.355")
        pids = [n["pid"] for n in self.notes()]
        code, out = self.run_it("--run")
        self.assertIn("which account?", out)
        self.assertEqual(code, 1)
        self.same_as_before(pids)

    # --- sessions that can't be quit now

    def test_busy_sessions_are_left_alone(self):
        for how in ({"status": "busy"}, {"status": "shell"}, {"status": "waiting"}, {"footer": " · 1 monitor · ↓ to manage"},
                    {"footer": " · esc to interrupt"}):
            with self.subTest(how):
                self.installed("2.1.353")
                t = self.open(**how)
                pids = [n["pid"] for n in self.notes()]
                self.installed("2.1.355")
                code, out = self.run_it("--run", t)
                self.assertIn(f"{t} | um | skipped |", out)
                self.assertEqual(code, 1)
                self.same_as_before(pids)
                self.assertNotIn("/exit", self.hc("read", t))

    def test_background_work_found_only_by_exit_is_not_stopped(self):
        self.open(exit="bg")
        pids = [n["pid"] for n in self.notes()]
        self.installed("2.1.355")
        self.assertIn("skipped | background work", self.run_it("--run")[1])
        self.same_as_before(pids)
        self.assertEqual(self.said("chose", "what"), [])

    def test_wait_comes_back_when_the_draft_is_gone_and_types_once(self):
        t = self.open()
        self.hc("keys", t, *"meu", "space", *"texto")
        self.installed("2.1.355")
        p = self.start("--run", "--wait")
        time.sleep(2)
        self.assertIn("❯ meu texto", self.hc("read", t))
        self.hc("keys", t, "ctrl+u")
        out = p.communicate(timeout=60)[0]
        self.assertIn("waiting | draft in the prompt", out)
        self.assertEqual(out.count("waiting"), 1)
        self.assertIn("updated", out)

    def test_wait_gives_up_after_the_hours_it_was_given(self):
        self.open(status="busy")
        code, out = self.update("--wait", "--hours", "0.0003")
        self.assertIn("skipped | not free in 0.0003 h: working", out)
        self.assertEqual(code, 1)

    def test_a_suggestion_is_not_a_draft(self):
        self.open(ghost="run the tests")
        self.assertIn("updated", self.update()[1])

    def test_refuses_before_exit_what_it_could_not_open_again(self):
        for cmd, why in (("claude -n um --add-dir /tmp x", "--add-dir"), ("claude -n um --new-option x", "--new-option")):
            with self.subTest(why):
                self.installed("2.1.353")
                t = self.open(cmd)
                pids = [n["pid"] for n in self.notes()]
                self.installed("2.1.355")
                self.assertIn(why, self.run_it("--run", "--wait", t)[1])  # it doesn't wait for what won't change
                self.same_as_before(pids)

    # --- what goes wrong, and stops the rest

    def two(self):
        self.open("claude -n um x")
        self.open("claude -n dois x")

    def stopped(self, out, code):
        self.assertEqual(code, 1)
        self.assertEqual((out.count("FAILED"), out.count("not-started")), (1, 1), out)

    def test_another_entry_stops_the_rest(self):
        self.two()
        code, out = self.update(rc="new")
        self.stopped(out, code)
        self.assertIn("ANOTHER claude.ai entry", out)

    def test_remote_control_that_does_not_come_back_stops_the_rest(self):
        self.two()
        code, out = self.update(rc="off")
        self.stopped(out, code)
        self.assertIn("Remote Control didn't come back", out)

    def test_remote_control_that_was_off_stays_off(self):
        self.open(rc="off", rc_first=False)
        code, out = self.update(rc="off")
        self.assertIn("had no claude.ai entry", out)
        self.assertEqual(code, 0)

    def test_failed_resume_says_how_to_open_it(self):
        self.two()
        code, out = self.update(resume="fail")
        self.stopped(out, code)
        self.assertRegex(out, r"CLOSED: .* To open it: cd '.*' && env -u CLAUDE_CONFIG_DIR \S+/claude --resume ")

    def test_session_that_does_not_end_stops_the_rest(self):
        self.open("claude -n um x", exit="hang")
        self.open("claude -n dois x", exit="hang")
        code, out = self.update()
        self.stopped(out, code)
        self.assertEqual(len(self.notes()), 2)

    def hc_fails_once(self, words, **how):
        t = self.open(**how)
        self.installed("2.1.355")
        (self.dir / "hiccup").write_text(words)
        out = self.run_it("--run", "--wait", t)[1]
        self.assertFalse((self.dir / "hiccup").exists())
        self.assertIn(f"{t} | um | updated | 2.1.353 -> 2.1.355; same claude.ai entry", out)

    def test_hc_failing_once_typing(self):
        self.hc_fails_once("keys x", ghost="run the tests")

    def test_hc_failing_once_submitting(self):
        self.hc_fails_once("keys enter")

    def test_hc_failing_once_closing_the_panel(self):
        self.hc_fails_once("keys esc")

    def test_hc_failing_once_reading(self):
        self.hc_fails_once("read")

    def test_a_probed_draft_stays_as_it_was(self):
        t = self.open()
        self.hc("keys", t, *"meu", "space", *"texto")
        self.installed("2.1.355")
        (self.dir / "hiccup").write_text("keys x")
        self.assertIn("skipped", self.run_it("--run", t)[1])
        self.assertIn("❯ meu texto\n", self.hc("read", t).split("auto mode on")[-2])

    def test_expired_login_is_seen_before_any_exit(self):
        for auth in ({"loggedIn": False}, {"loggedIn": True, "loginExpiresAt": 1000}, {"loggedIn": True, "loginExpiresAt": "2020-01-01T00:00:00Z"}):
            with self.subTest(auth):
                self.installed("2.1.353")
                t = self.open()
                pids = [n["pid"] for n in self.notes()]
                self.installed("2.1.355")
                self.play(auth=auth)
                self.assertIn("needs-login", self.run_it("--run", t)[1])
                self.same_as_before(pids)

    def test_resume_question_gets_the_whole_conversation(self):
        self.open()
        self.assertIn("updated", self.update(dialog=True)[1])
        self.assertEqual(self.said("chose", "what"), ["Resume full session as-is"])

    # --- the session that asks

    def test_the_session_that_asks_goes_last_and_is_told(self):
        t = self.open("claude -n pede x")
        self.open("claude -n outra x")
        self.installed("2.1.355")
        self.play()
        code, out = self.run_it("--run", "--wait", CLAUDECODE="1", HC_TERMINAL_ID=t)
        self.assertEqual(code, 0, out)
        self.until(lambda: self.said("user", "said"))
        self.assertIn("restart-sessions ended: 2 updated.", self.said("user", "said")[0])
        self.assertEqual([o["id"] for o in self.opened()[2:]], [self.opened()[1]["id"], self.opened()[0]["id"]])

    def test_only_one_runs_at_a_time(self):
        self.open(status="busy")
        self.installed("2.1.355")
        p = self.start("--run", "--wait")
        self.until(lambda: (self.dir / "state/lock").exists())
        time.sleep(0.3)
        self.assertIn("already running", self.run_it("--run")[1])
        p.kill()
        p.communicate()
        self.assertNotIn("already running", self.run_it("--run")[1])  # a lock left behind doesn't hold


class Pieces(unittest.TestCase):
    """What only Windows runs, and the options."""

    def test_windows_words(self):
        for line, words in ((r'"C:\Users\a b\claude.exe" --resume 1', [r"C:\Users\a b\claude.exe", "--resume", "1"]),
                            (r'claude -n "a \"b\" c" "x\\" y\z', ["claude", "-n", 'a "b" c', "x\\", r"y\z"]),
                            ('claude ""  x', ["claude", "", "x"])):
            self.assertEqual(rs.windows_words(line), words)

    def test_powershell_line(self):
        line = rs.line_for("powershell", r"C:\it's here", Path("C:/c-other"), ["C:\\claude.exe", "--resume", "1"])
        self.assertEqual(line, "Set-Location -LiteralPath 'C:\\it''s here'; $env:CLAUDE_CONFIG_DIR='C:/c-other'; & 'C:\\claude.exe' '--resume' '1'")
        self.assertIn("Remove-Item Env:CLAUDE_CONFIG_DIR", rs.line_for("powershell", "C:\\", rs.default_account(), ["c"]))
        with self.assertRaises(rs.Never):
            rs.line_for("powershell", "C:\\", rs.default_account(), ["c", '{"a":1}'])

    def test_options(self):
        for args, kept in ((["--resume", "id", "--model", "opus", "-n", "a b", "hello"], []),
                           (["-r", "--settings=x", "--allowed-tools", "a", "b", "--chrome", "-c"], ["--settings", "x", "--allowed-tools", "a", "b", "--chrome"]),
                           (["--permission-mode", "auto"], []),
                           (["--permission-mode", "bypassPermissions"], ["--permission-mode", "bypassPermissions"]),
                           (["--remote-control", "name", "hi"], ["--remote-control"]),
                           (["--agent", "agents:red-team", "--effort", "high", "--resume", "id", "t68: hi"], ["--agent", "agents:red-team"])):
            self.assertEqual(rs.kept(args), kept)

    def test_shells(self):
        for argv, shell in ((["/bin/zsh", "-l"], "posix"), (["-zsh"], "posix"), (["zsh", "-lc", "claude"], None), (["env", "claude"], None),
                            ([r"C:\x\pwsh.exe", "-NoExit", "-Command", "$x"], "powershell"), (["pwsh.exe", "-Command", "claude"], None),
                            ([r"C:\x\hangar-resume.exe", "id"], None), ([], None)):
            self.assertEqual(rs.shell_of(argv), shell)

    def test_reads_long_transcripts_from_the_end(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d, "x.jsonl")
            rows = [dict(type="bridge-session", bridgeSessionId="cse_old"), dict(type="bridge-session", bridgeSessionId="cse_new"),
                    dict(type="assistant", effort="high"), dict(type="assistant", effort="low", isSidechain=True),
                    dict(type="user", text='"type":"bridge-session" "assistant" ç' * 9)]
            f.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
            for chunk in (7, 64, 4096):
                self.assertEqual([l for l in rs.backwards(f, chunk) if l], [l.encode() for l in reversed(f.read_text(encoding="utf-8").splitlines())])
            self.assertEqual(rs.from_transcript(f), ("new", "high"))


if __name__ == "__main__":
    unittest.main()
