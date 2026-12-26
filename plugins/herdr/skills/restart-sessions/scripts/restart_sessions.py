#!/usr/bin/env python3
"""List the Claude Code sessions open in this computer's hc terminals, or move them to the installed version.

Each session is quit with /exit and resumed by id in the same terminal, which keeps its conversation and its
claude.ai entry. Remote Control is never disconnected: that archives the entry, and the next connection makes another.
"""
import argparse
import datetime
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path

WINDOWS = os.name == "nt"
PAUSE = float(os.environ.get("RESTART_SESSIONS_PAUSE", "1"))  # tests set it near 0
STATE = Path(os.environ.get("RESTART_SESSIONS_STATE") or Path.home() / ".local/state/restart-sessions")
RULE = re.compile(r"^─{3,}")
RUNNING = re.compile(r"\d+ (shell|monitor|agent|task|teammate|workflow)s?\b")
# What a Claude Code session leaves in the environment of what it starts: with it, a claude counts as its child.
SESSION_ENV = ("CLAUDECODE", "CLAUDE_PID", "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ID",
               "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_BRIDGE_SESSION_ID",
               "CLAUDE_CODE_BRIDGE_MCP_CARRIER", "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN")
# With a terminal's identity, hc wraps what it sends in <hc from=...>, which a shell can't run.
HC_IDENTITY = ("HC_TERMINAL_ID", "HC_SCOPE", "HC_TERMINAL_SOCKET")

# How the options a session was opened with are treated when it is opened again. One that isn't here stops the restart
# before anything is touched.
KEEP_SWITCH = {"--chrome", "--no-chrome", "--ide", "--verbose", "--brief", "--strict-mcp-config", "--restricted",
               "--disable-slash-commands", "--safe-mode", "--bare", "--ax-screen-reader", "--remote-control",
               "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions",
               "--exclude-dynamic-system-prompt-sections"}
KEEP_VALUE = {"--agent", "--agents", "--settings", "--autocompact", "--fallback-model", "--append-system-prompt",
              "--append-system-prompt-file", "--system-prompt", "--system-prompt-file", "--system-prompt-snapshot",
              "--setting-sources", "--plugin-dir", "--plugin-url", "--debug-file",
              "--remote-control-session-name-prefix"}
KEEP_LIST = {"--allowedTools", "--allowed-tools", "--disallowedTools", "--disallowed-tools",
             "--mcp-config", "--tools", "--betas"}
# Restored by --resume (model, permission mode, name) or replaced by it.
DROP_SWITCH = {"-c", "--continue", "--fork-session"}
DROP_VALUE = {"-n", "--name", "--model", "--effort", "--permission-mode", "--session-id"}
DROP_OPTIONAL = {"-r", "--resume", "--from-pr", "-w", "--worktree"}


class Skip(Exception):
    """The session was left as it was, and may be free later."""


class Never(Skip):
    """The session was left as it was, and waiting won't change that."""


class Stop(Exception):
    """Something is wrong enough to leave the remaining sessions alone."""


# --- the programs it calls -------------------------------------------------------------------------------------------

def program(name):
    """hc, herdr-app and claude install themselves in ~/.local/bin, which a terminal's PATH may lack."""
    here = Path.home() / ".local/bin" / (name + ".exe" if WINDOWS else name)
    return shutil.which(name) or (str(here) if here.exists() else name)


def call(argv, env=None, timeout=60):
    try:
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RuntimeError(f"{Path(argv[0]).name}: {e}")


def hc(*args, as_me=False):
    env = dict(os.environ)
    for k in () if as_me else HC_IDENTITY:
        env.pop(k, None)
    p = call([program("hc"), *args], env)
    if p.returncode:
        raise RuntimeError(f"hc {args[0]}: {(p.stderr or p.stdout).strip()[:200]}")
    return p.stdout


def claude(account, *args):
    env = {k: v for k, v in os.environ.items() if k not in SESSION_ENV and k != "CLAUDE_CONFIG_DIR"}
    if account != default_account():
        env["CLAUDE_CONFIG_DIR"] = str(account)
    return call([program("claude"), *args], env)


def pause(n=1):
    time.sleep(n * PAUSE)


def until(fn, tries, gap=1):
    for _ in range(tries):
        r = fn()
        if r:
            return r
        pause(gap)
    return None


# --- processes and accounts ------------------------------------------------------------------------------------------

def processes():
    """pid -> (parent pid, command line)."""
    if WINDOWS:
        ask = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
               "Select-Object ProcessId,ParentProcessId,CommandLine,Name | ConvertTo-Json -Compress")
        out = call(["powershell", "-NoProfile", "-Command", ask]).stdout
        return {p["ProcessId"]: (p["ParentProcessId"], p["CommandLine"] or p["Name"] or "") for p in json.loads(out)}
    out = {}
    for l in call(["ps", "-axww", "-o", "pid=,ppid=,stat=,command="]).stdout.splitlines():
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\S+)\s?(.*)", l)
        if m and not m[3].startswith("Z"):  # ended, and only waiting for its parent to notice
            out[int(m[1])] = (int(m[2]), m[4])
    return out


def ancestors(pid, procs):
    seen = set()
    while pid in procs and pid not in seen:
        seen.add(pid)
        yield pid
        pid = procs[pid][0]


def default_account():
    return Path.home() / ".claude"


def accounts(which):
    if which == "all":
        return [Path(d) for d in sorted(glob.glob(str(Path.home() / ".claude*"))) if Path(d, "sessions").is_dir()]
    return [Path(which or os.environ.get("CLAUDE_CONFIG_DIR") or default_account()).expanduser().absolute()]


def number(version):
    m = re.search(r"\d+(\.\d+)+", version or "")
    return tuple(int(n) for n in m[0].split(".")) if m else ()


def installed(account):
    v = call([program("claude"), "--version"]).stdout.split(" ")[0].strip()
    if not number(v):
        raise Stop("claude --version gave no version")
    return v


def login_problem(account):
    """What only a person can solve before this account's sessions come back connected, or None."""
    p = claude(account, "auth", "status", "--json")
    try:
        s = json.loads(p.stdout)
    except ValueError:
        return None  # a version that doesn't say: the first session restarted tells
    if s.get("loggedIn") is False:
        return "not signed in"
    ends = s.get("loginExpiresAt")
    if isinstance(ends, str):
        try:
            ends = datetime.datetime.fromisoformat(ends.replace("Z", "+00:00")).timestamp()
        except ValueError:
            ends = None
    if isinstance(ends, (int, float)):
        ends = ends / 1000 if ends > 1e11 else ends
        if ends < time.time() + 600:
            return "sign-in expired"
    return None


# --- the open sessions -----------------------------------------------------------------------------------------------

class Session:
    def __init__(self, note, account, term):
        self.id, self.pid, self.cwd = note["sessionId"], note["pid"], note.get("cwd") or ""
        self.account, self.term = account, term
        self.version, self.status = note.get("version") or "", note.get("status")
        self.waiting_for = note.get("waitingFor")
        self.since = (note.get("statusUpdatedAt") or note.get("updatedAt") or 0) / 1000
        self.name = note.get("name") or ""
        self.named = self.name and note.get("nameSource") not in (None, "derived")
        self.t = term["address"] if term else None

    @property
    def label(self):
        return f"{self.name or self.id[:8]}"


def terminals():
    out = {}
    for x in json.loads(hc("ls", "--json"))["terminals"]:
        if "/" in x["address"] or x.get("state") != "live":  # machine/t7 is another computer's
            continue
        t = look(x["address"])
        if t:
            out[t["pid"]] = t
    return out


def sessions(dirs):
    """Every running interactive session of these accounts, from the notes Claude Code keeps of them."""
    procs, terms = processes(), terminals()
    out = {}
    for d in dirs:
        for f in glob.glob(str(d / "sessions" / "*.json")):
            try:
                note = json.loads(Path(f).read_text(encoding="utf-8"))
                pid = note["pid"]
                note["sessionId"]
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if note.get("kind", "interactive") != "interactive" or "claude" not in procs.get(pid, (0, ""))[1].lower():
                continue
            term = next((terms[p] for p in ancestors(pid, procs) if p in terms), None)
            out[note["sessionId"]] = Session(note, d, term)
    return out


# --- the screen ------------------------------------------------------------------------------------------------------

def look(t):
    """The terminal as hc sees it now; None once it is gone or finished."""
    try:
        x = json.loads(hc("get", t, "--json"))
    except RuntimeError:
        return None
    return x if x.get("state") == "live" and x.get("pid") else None


def lines(t):
    return [l.rstrip() for l in hc("read", t).splitlines()]


def flat(ls):
    """Narrow panes wrap messages: compare on one line."""
    return re.sub(r"\s+", " ", " ".join(ls))


def split(ls):
    """(above the prompt, prompt text or None, footer). None: a menu or dialog is open."""
    rules = [i for i, l in enumerate(ls) if RULE.match(l)]
    if len(rules) < 2:
        return ls, None, []
    a, b = rules[-2:]
    box = ls[a + 1:b]
    # hc read brings what scrolled by too: a dialog, or the shell, may be under an older prompt.
    under = [l for l in ls[b + 1:] if l]
    if not box or not box[0].startswith("❯") or len(under) > 12 or any(l.startswith("▔▔▔") for l in under):
        return ls, None, []
    return ls[:a], "\n".join([box[0][1:], *box[1:]]).strip(), ls[b + 1:]


def prompt(t):
    return split(lines(t))[1]


def keys(t, *k):
    hc("keys", t, *k)


def clear(t):
    keys(t, "ctrl+u")
    pause()


def command_typed(t, cmd):
    keys(t, *cmd)
    if not until(lambda: prompt(t) == cmd, 5):
        clear(t)
        raise Skip(f"{cmd} did not land in the prompt")


DRAFTS = {}
PROBED = {}  # what was in the prompt when has_draft typed its key


def has_draft(t):
    """A suggested prompt looks like a draft in `hc read`, but vanishes when a key is typed. One already known to be a
    draft gets no more keys."""
    was = prompt(t)
    if not was or DRAFTS.get(t) == was:
        return bool(was)
    PROBED[t] = was
    keys(t, "x")
    pause()
    text = prompt(t)
    keys(t, "backspace")
    pause()
    del PROBED[t]
    if text != "x":
        DRAFTS[t] = was
    return text != "x"


def tidy(t):
    """After hc failed half way: takes back what this script left typed or open, and nothing of the person's."""
    try:
        if prompt(t) is None and "Disconnect this" in flat(lines(t)[-20:]):
            keys(t, "esc")
            pause()
        text, was = prompt(t), PROBED.pop(t, None)
        if text == "x" or text and text.startswith("/") and ("/remote-control".startswith(text) or text == "/exit"):
            clear(t)
        elif was and text == was + "x":
            keys(t, "backspace")
    except RuntimeError:
        pass


def busy(s, idle):
    """Why the session can't be quit now, or None."""
    if s.status not in (None, "idle"):
        return s.waiting_for or {"busy": "working", "shell": "background work"}.get(s.status, s.status)
    state = (s.term.get("status") or {}).get("state")
    if state in ("working", "blocked"):
        return state
    _, text, footer = split(lines(s.t))
    if text is None:
        return "menu or dialog open"
    f = flat(footer)
    if "esc to interrupt" in f:
        return "working"
    m = RUNNING.search(f)
    if m:
        return f"{m[0]} running"
    if s.since and time.time() - s.since < idle:
        return "used just now"
    return None


# --- what the session is and how it was opened -----------------------------------------------------------------------

def slug(folder):
    return re.sub(r"[^A-Za-z0-9]", "-", folder)


def transcript(s):
    found = glob.glob(str(s.account / "projects" / "*" / f"{s.id}.jsonl"))
    found = [Path(f) for f in found if os.path.getsize(f)]
    if not found:
        raise Never("its conversation isn't saved, so it could not be resumed")
    return max(found, key=lambda f: f.stat().st_mtime)


def backwards(path, chunk=4 << 20):
    """The file's lines from the last one: transcripts reach hundreds of MB."""
    with open(path, "rb") as f:
        end, tail = f.seek(0, 2), b""
        while end:
            begin = max(0, end - chunk)
            f.seek(begin)
            first, *rest = (f.read(end - begin) + tail).split(b"\n")
            yield from reversed(rest)
            end, tail = begin, first  # the block may start in the middle of a line
        yield tail


def from_transcript(path):
    """(claude.ai entry, effort level) as the session last had them; None for what it doesn't say."""
    entry = effort = None
    asked = 0
    for l in backwards(path):
        if not entry and b'"bridge-session"' in l or effort is None and asked < 50 and b'"assistant"' in l:
            try:
                d = json.loads(l)
            except ValueError:
                continue
            if d.get("type") == "bridge-session":
                entry = entry or bare(d.get("bridgeSessionId"))
            elif d.get("type") == "assistant" and not d.get("isSidechain"):
                asked += 1
                effort = d.get("effort")
        if entry and (effort or asked >= 50):
            break
    return entry, effort


def bare(entry):
    """cse_X in the transcript is session_X in the address."""
    return entry.rpartition("_")[2] if entry else None


def folder(s, path):
    """The folder the session belongs to. Its shell may have moved, so it has to match where the conversation is kept."""
    seen = [s.cwd]
    with open(path, encoding="utf-8", errors="replace") as f:
        for _, l in zip(range(200), f):
            m = re.search(r'"cwd"\s*:\s*("(?:[^"\\]|\\.)*")', l)
            if m:
                seen.append(json.loads(m[1]))
    for c in seen:
        if c and slug(c)[:200] == path.parent.name[:200] and os.path.isdir(c):
            return c
    raise Never("could not tell which folder it belongs to")


def windows_words(line):
    """A Windows command line as the program's arguments (the C runtime's rules)."""
    out, cur, quoted, some, i = [], "", False, False, 0
    while i < len(line):
        c = line[i]
        if c == "\\":
            n = len(line) - i - len(line[i:].lstrip("\\"))
            i += n
            if line[i:i + 1] == '"':
                cur += "\\" * (n // 2)
                if n % 2:
                    cur += '"'
                    i += 1
            else:
                cur += "\\" * n
            some = True
            continue
        if c == '"':
            if quoted and line[i + 1:i + 2] == '"':
                cur += '"'
                i += 1
            else:
                quoted = not quoted
            some = True
        elif c in " \t" and not quoted:
            if some:
                out.append(cur)
            cur, some = "", False
        else:
            cur += c
            some = True
        i += 1
    return out + [cur] if some else out


def opened_with(s, procs):
    if WINDOWS:
        return windows_words(procs[s.pid][1])[1:]
    front = s.term.get("foreground") or {}
    if front.get("pid") == s.pid and front.get("argv"):
        return front["argv"][1:]
    raise Skip("could not read the options it was opened with")


def kept(args):
    """The options to open the session with again. The first message, and what --resume brings back, stay out."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        i += 1
        name, eq, value = a.partition("=") if a.startswith("--") else (a, "", "")
        if not a.startswith("-") or a == "-":
            continue  # the first message
        if a == "--":
            break
        if name in DROP_SWITCH:
            continue
        if name in KEEP_SWITCH:
            out.append(name)
            if name == "--remote-control" and not eq and i < len(args) and not args[i].startswith("-"):
                i += 1  # its name, which comes back with the session
            continue
        if name in KEEP_LIST:
            out.append(a)
            while not eq and i < len(args) and not args[i].startswith("-"):
                out.append(args[i])
                i += 1
            continue
        if name in DROP_OPTIONAL:
            if not eq and i < len(args) and not args[i].startswith("-"):
                i += 1
            continue
        if name == "--add-dir":
            raise Never("opened with --add-dir: opening it asks a person to trust that folder")
        if name not in KEEP_VALUE and name not in DROP_VALUE:
            raise Never(f"opened with {name}, which this script doesn't know")
        if not eq:
            if i == len(args):
                raise Never(f"could not read the value of {name}")
            value = args[i]
            i += 1
        if name in KEEP_VALUE:
            out += [name, value]
        elif name == "--permission-mode" and value == "bypassPermissions":
            out += [name, value]  # the one mode --resume doesn't restore
    return out


# --- opening it again ------------------------------------------------------------------------------------------------

def shell_of(argv):
    """The shell a terminal runs, when it is still there after the program in it ends; else None."""
    name = re.split(r"[\\/]", argv[0])[-1].lower() if argv else ""
    name = name[:-4] if name.endswith(".exe") else name
    flags = [a.lower() for a in argv[1:]]
    if name in ("zsh", "bash", "sh", "fish", "-zsh", "-bash"):
        return None if any(re.fullmatch(r"-[a-z]*c", f) for f in flags) else "posix"
    if name in ("pwsh", "powershell"):
        once = any(f in ("-command", "-c", "-file", "-f") for f in flags) and "-noexit" not in flags
        return None if once else "powershell"
    return None


def line_for(shell, cwd, account, argv):
    """The command that opens the session, for a shell. The account is always said: the shell may carry another."""
    own = account != default_account()
    if shell == "posix":
        env = ["env", f"CLAUDE_CONFIG_DIR={account}"] if own else ["env", "-u", "CLAUDE_CONFIG_DIR"]
        return f"cd {shlex.quote(cwd)} && {' '.join(shlex.quote(a) for a in env + argv)}"

    def q(a):
        if '"' in a:
            raise Never("one of its options has a quote, which PowerShell may break")
        return "'" + re.sub("(['‘’‚‛])", r"\1\1", a) + "'"
    env = f"$env:CLAUDE_CONFIG_DIR={q(str(account))}" if own else "Remove-Item Env:CLAUDE_CONFIG_DIR -ErrorAction Ignore"
    return f"Set-Location -LiteralPath {q(cwd)}; {env}; & {' '.join(q(a) for a in argv)}"


def open_in_shell(t, shell, line):
    keys(t, "ctrl+u" if shell == "posix" else "esc")  # what was left typed under the session
    pause()
    hc("send", t, line)


def open_in_new_terminal(s, cwd, argv):
    """For a terminal that ran the session itself and ended with it: a tab in the same herdr space, else a terminal
    with no window."""
    if WINDOWS:
        words = ["pwsh" if shutil.which("pwsh") else "powershell", "-NoLogo", "-NoExit", "-Command",
                 line_for("powershell", cwd, s.account, argv)]
    else:
        own = s.account != default_account()
        words = ["env"] + ([] if own else ["-u", "CLAUDE_CONFIG_DIR"]) + [f"PATH={os.environ.get('PATH', '')}"]
        words += [f"CLAUDE_CONFIG_DIR={s.account}"] if own else []
        words += argv
    space = (s.term.get("labels") or {}).get("herdr.space")
    if space:
        try:
            p = call([program("herdr-app"), "do", "tab.new", "--space", space, "--folder", cwd, "--argv", json.dumps(words)])
            if p.returncode == 0:
                return
        except RuntimeError:
            pass  # no window app
    hc("run", "--bg", "--keep", "--no-parent", "--cwd", cwd, "--", *words)


def answer_resume_dialog(t):
    """Long conversations ask how to resume. Choose the whole conversation. False: it's another dialog."""
    text = flat(lines(t))
    if "Resume this conversation" not in text and "Resume from summary" not in text:
        return False
    option = re.compile(r"^\s*(❯)?\s*(?:\d+\.\s*)?(Resume from summary.*|Resume\b.*|Start a new conversation.*|Don.t ask.*)$")
    for _ in range(8):
        rows = [m for m in map(option.match, lines(t)) if m and "this conversation" not in m[2]]
        at = next((i for i, m in enumerate(rows) if m[1]), None)
        want = next((i for i, m in enumerate(rows) if m[2].startswith("Resume") and "summary" not in m[2]), None)
        if at is None or want is None:
            return False
        if at == want:
            keys(t, "enter")
            pause(2)
            return True
        keys(t, "down" if want > at else "up")
        pause()
    return False


def running(sid):
    return any(sid in c and "claude" in c and "restart_sessions" not in c for _, c in processes().values())


def wait_open(s, old_pid):
    """The session running again: its new note, once it is idle. None when it won't come."""
    answered = 0
    for n in range(60):
        if n > 5 and not running(s.id):
            return None
        try:
            now = sessions([s.account])
            new = now.get(s.id)
            if new and new.pid != old_pid and new.t and new.status in (None, "idle") and prompt(new.t) is not None:
                return new
            # A dialog may come before the session has its id back: look at the claude in the terminal too.
            at = new or next((x for x in now.values() if x.t and x.t == s.t), None)
            if at and at.t and prompt(at.t) is None and answered < 3 and answer_resume_dialog(at.t):
                answered += 1
        except (RuntimeError, ValueError):
            pass  # one look that failed: look again
        pause(2)
    return None


# --- the claude.ai entry ---------------------------------------------------------------------------------------------

def remote_panel(t):
    """The entry's id from the /remote-control panel, only read: it closes with Esc. None: not connected."""
    try:
        command_typed(t, "/remote-control")
    except Skip:
        return None
    pause()
    above = split(lines(t))[0]
    start = max((i for i, l in enumerate(above) if re.match(r"\s+❯ \S*ote-control\s", l)), default=None)
    if start is None or "Disconnect" not in flat(above[start:start + 2]):
        clear(t)  # Enter would connect, and could make a new entry
        return None
    keys(t, "enter")
    m = until(lambda: re.search(r"/code/session_([A-Za-z0-9]{24})", re.sub(r"\s", "", "".join(lines(t)[-20:]))), 8)
    keys(t, "esc")
    until(lambda: prompt(t) is not None, 5)
    clear(t)
    return m[1] if m else None


# --- restarting one --------------------------------------------------------------------------------------------------

def type_quit(s):
    command_typed(s.t, "/exit")
    now = sessions([s.account]).get(s.id)
    if not now or now.pid != s.pid or now.status not in (None, "idle"):
        clear(s.t)
        raise Skip("it started working just now")


def quit_typed(s):
    """Submits /exit and waits for the process to end: the screen may still show the session after it did."""
    try:
        keys(s.t, "enter")
    except RuntimeError:
        pass  # it may have gone in all the same: the process says
    for _ in range(60):
        if s.pid not in processes():
            return
        if look(s.t) and "Background work is running" in flat(lines(s.t)[-20:]):
            keys(s.t, "esc")
            pause()
            clear(s.t)
            raise Skip("background work")
        pause()
    raise Stop("it did not end after /exit")


def reopen(s, shell, cwd, argv, line):
    """In the terminal it was in, when its shell is there; else in another one."""
    if shell and until(lambda: shell_ready(s.t), 20):
        pause()
        open_in_shell(s.t, shell, line)
        new = wait_open(s, s.pid)
        if new or running(s.id):  # two copies of a session spoil its conversation
            return new or fail(f"it opened but is not ready: {flat(lines(s.t)[-8:])[:200]}")
    open_in_new_terminal(s, cwd, argv)
    return wait_open(s, s.pid) or fail("it did not open again")


def shell_ready(t):
    x = look(t)
    return x and (WINDOWS or (x.get("foreground") or {}).get("pid") == x["pid"])


def fail(why):
    raise RuntimeError(why)


def restart(s):
    """(result, detail) of a session that is free. Everything that can refuse it comes before /exit."""
    path = transcript(s)
    cwd = folder(s, path)
    target = installed(s.account)
    options = kept(opened_with(s, processes()))
    entry, effort = from_transcript(path)
    if effort:
        options += ["--effort", effort]
    argv = [program("claude"), "--resume", s.id, *options]
    if not os.path.isabs(argv[0]):
        raise Stop("claude not found")
    shell = shell_of(s.term.get("argv") or [])
    line = line_for(shell or ("powershell" if WINDOWS else "posix"), cwd, s.account, argv)
    if has_draft(s.t):
        raise Skip("draft in the prompt")
    connected = remote_panel(s.t)
    entry = connected or entry

    type_quit(s)
    try:
        quit_typed(s)
        new = reopen(s, shell, cwd, argv, line)
    except (RuntimeError, OSError, ValueError) as e:
        raise Stop(str(e) if running(s.id) else f"CLOSED: {e}. To open it: {line}")

    detail = f"{s.version or '?'} -> {new.version or '?'}"
    if new.t != s.t:
        detail += f"; now in {new.t}"
    if s.named and new.name != s.name:
        detail += f"; its name was {s.name}"
    if number(new.version) and number(new.version) < number(target):
        raise Stop(f"reopened, but still {new.version}")
    if not entry:
        return "updated", detail + "; had no claude.ai entry"
    try:
        now = until(lambda: remote_panel(new.t), 6, 5)  # it connects a few seconds after it opens
    except RuntimeError:
        now = None
    if now is None and not connected:
        return "updated", detail + "; Remote Control was off, and still is"
    if now is None:  # the next ones would lose it too, with nobody there to notice
        why = login_problem(s.account) or "read its screen"
        raise Stop(f"{detail}; open, but Remote Control didn't come back ({why}). Its entry was session_{entry}")
    if now != entry:
        raise Stop(f"{detail}; it got ANOTHER claude.ai entry: session_{now}, before session_{entry}")
    return "updated", detail + "; same claude.ai entry"


# --- the run ---------------------------------------------------------------------------------------------------------

class Report:
    """What happened to each session, on the screen and in a file that outlives the terminal."""

    def __init__(self, run):
        self.rows, self.path = {}, STATE / "last.json" if run else None
        self.started = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        self.told = {}

    def say(self, s, result, detail=""):
        if self.told.get(s.id) == (result, detail):
            return
        self.told[s.id] = (result, detail)
        print(f"{s.t or '-'} | {s.label} | {result} | {detail}", flush=True)
        self.rows[s.id] = dict(session=s.id, name=s.name, terminal=s.t, result=result, detail=detail)
        self.save()

    def save(self, done=False):
        if not self.path:
            return
        body = dict(started=self.started, finished=done, sessions=list(self.rows.values()))
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def summary(self):
        count = {}
        for r in self.rows.values():
            count[r["result"]] = count.get(r["result"], 0) + 1
        return ", ".join(f"{n} {k}" for k, n in sorted(count.items())) or "nothing to do"


def lock():
    """Two scripts typing into the same prompt mix their keys."""
    STATE.mkdir(parents=True, exist_ok=True)
    f = STATE / "lock"
    for _ in range(2):
        try:
            fd = os.open(f, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return f
        except FileExistsError:
            try:
                holder = int(f.read_text() or 0)
            except (OSError, ValueError):
                holder = 0
            if "restart_sessions" in processes().get(holder, (0, ""))[1]:
                sys.exit(f"already running (pid {holder})")
            f.unlink()
    sys.exit("could not take the lock")


def wanted(s, a, target):
    if a.sessions:
        return bool({s.id, s.t, s.name} & set(a.sessions))
    return a.reload or number(s.version) < number(target)


def run(a, dirs, report):
    target = installed(dirs[0])
    found = sessions(dirs)
    unknown = [x for x in a.sessions if not any(x in (s.id, s.t, s.name) for s in found.values())]
    if unknown:
        sys.exit(f"not an open session of this account: {', '.join(unknown)}")
    mine = set(ancestors(os.getpid(), processes()))
    todo = {}
    for s in found.values():
        if not wanted(s, a, target):
            continue
        if not s.t:
            report.say(s, "skipped", "not in an hc terminal")
        elif s.pid in mine:
            report.say(s, "skipped", "this very session: run it from an hc terminal")
        else:
            todo[s.id] = s
    deadline = time.time() + a.hours * 3600
    while todo:
        for sid in sorted(todo, key=lambda i: todo[i].t == a.tell):
            if todo[sid].t == a.tell and len(todo) > 1:
                continue  # whoever asked goes last, to hear about all of them
            try:
                s = sessions(dirs).get(sid)
                gone = not s and todo[sid].pid not in processes()
                why = busy(s, a.idle) if s and s.t else None if gone else "hc doesn't show it"
            except (RuntimeError, ValueError) as e:
                s, gone, why = todo[sid], False, str(e)
            if gone:
                report.say(todo.pop(sid), "skipped", "closed meanwhile")
                continue
            s = s or todo[sid]
            if s.pid != todo[sid].pid and not wanted(s, a, target):
                report.say(todo.pop(sid), "updated", f"{s.version}, restarted by someone else")
                continue
            if not why:
                try:
                    login = login_problem(s.account)
                    if login:
                        report.say(todo.pop(sid), "needs-login", f"{login}: left open as it was")
                        continue
                    report.say(s, *restart(s))
                    del todo[sid]
                    continue
                except Never as e:
                    report.say(todo.pop(sid), "skipped", str(e))
                    continue
                except Skip as e:
                    why = str(e)
                except (RuntimeError, ValueError) as e:  # hc failed before /exit went in: the session is as it was
                    why = str(e)
                    tidy(s.t)
                except Stop as e:
                    report.say(s, "FAILED", str(e))
                    del todo[sid]
                    for x in todo.values():
                        report.say(x, "not-started", "stopped at the failure above")
                    return
            report.say(s, "waiting" if a.wait else "skipped", why)
            if not a.wait:
                del todo[sid]
        if todo and a.wait:
            if time.time() > deadline:
                for x in todo.values():
                    report.say(x, "skipped", f"not free in {a.hours:g} h: {report.told.get(x.id, ('', 'last in line'))[1]}")
                return
            time.sleep(a.every)


def detach(argv, me):
    """From inside a session, go on in a terminal of its own: that session has to be free, and may be one of them."""
    words = [sys.executable, os.path.abspath(__file__), *argv, "--tell", me, "--path", os.environ.get("PATH", "")]
    if not any(x == "--account" or x.startswith("--account=") for x in argv):
        words += ["--account", str(accounts(None)[0])]
    out = hc("run", "--bg", "--no-parent", "--cwd", str(Path.home()), "--", *words)
    print(f"Running in another terminal: {out.strip()}. This session is told when it ends; "
          "finish the turn, so that it is free too.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sessions", nargs="*", help="terminal (t7), session id or name; default: every outdated one")
    ap.add_argument("--run", action="store_true", help="restart them (default: only list)")
    ap.add_argument("--wait", action="store_true", help="come back to the busy ones until they are free")
    ap.add_argument("--hours", type=float, default=12, help="with --wait: give up on the busy ones after this")
    ap.add_argument("--every", type=float, default=30, help="with --wait: seconds between rounds")
    ap.add_argument("--idle", type=float, default=60, help="seconds a session must have been idle")
    ap.add_argument("--reload", action="store_true", help="also those already on the installed version")
    ap.add_argument("--account", help="a Claude config folder, or 'all'; default: this session's")
    ap.add_argument("--tell", help=argparse.SUPPRESS)
    ap.add_argument("--path", help=argparse.SUPPRESS)
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if a.path:
        os.environ["PATH"] = a.path
    if not (a.account or os.environ.get("CLAUDE_CONFIG_DIR") or os.environ.get("HC_TERMINAL_ID")):
        # Claude Desktop, say, which has its own account: nothing tells whose sessions are meant.
        several = [d for d in accounts("all") if d.joinpath("projects").is_dir()]
        if len(several) > 1:
            sys.exit(f"which account? Add --account with one of: {', '.join(map(str, several))}")
    dirs = accounts(a.account)
    me = os.environ.get("HC_TERMINAL_ID")
    if a.run and me and not a.tell and os.environ.get("CLAUDECODE"):
        return detach(sys.argv[1:], me)

    report = Report(a.run)
    if not a.run:
        target = installed(dirs[0])
        for s in sessions(dirs).values():
            if not a.sessions or wanted(s, a, target):
                old = number(s.version) < number(target)
                state = busy(s, a.idle) or (prompt(s.t) and "text in the prompt") or "free" if s.t else "not in an hc terminal"
                report.say(s, "outdated" if old else "current", f"{s.version or '?'}, installed {target}; {state}")
        return 0

    held = lock()
    error = None
    try:
        run(a, dirs, report)
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        print(error, flush=True)
    finally:
        report.save(done=True)
        held.unlink()
    bad = [r for r in report.rows.values() if r["result"] != "updated"]
    if a.tell:
        text = f"restart-sessions ended: {error or report.summary()}. Read {report.path} and report to the person."
        try:
            hc("send", a.tell, text, as_me=True)
        except RuntimeError as e:
            print(e)
    return 1 if error or bad else 0


if __name__ == "__main__":
    sys.exit(main())
