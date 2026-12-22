#!/usr/bin/env python3
"""List Claude Code sessions in hc terminals, or restart them into the installed version."""
import argparse
import json
import os
import re
import subprocess
import sys
import threading
import time

PAUSE = float(os.environ.get("RESTART_SESSIONS_PAUSE", "1"))  # tests set it near 0
RULE = re.compile(r"^─{3,}")
UPDATED = re.compile(r"Successfully updated from ([\d.]+) to version ([\d.]+)")


def hc(*args):
    p = subprocess.run(["hc", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise RuntimeError(f"hc {args[0]}: {(p.stderr or p.stdout).strip()[:200]}")
    return p.stdout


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
    if not box or not box[0].startswith("❯"):
        return ls, None, []
    return ls[:a], "\n".join([box[0][1:], *box[1:]]).strip(), ls[b + 1:]


def pause(n=1):
    time.sleep(n * PAUSE)


def keys(t, *k):
    hc("keys", t, *k)


def type_text(t, s):
    keys(t, *["space" if c == " " else c for c in s])


def until(fn, tries, gap=1):
    for _ in range(tries):
        r = fn()
        if r:
            return r
        pause(gap)
    return None


def busy(t):
    """Why the session can't be touched now, or None."""
    state = (json.loads(hc("get", t)).get("status") or {}).get("state")
    if state not in ("idle", "done"):
        return state or "unknown state"
    _, prompt, footer = split(lines(t))
    if prompt is None:
        return "menu or dialog open"
    f = flat(footer)
    if "esc to interrupt" in f:
        return "working"
    m = re.search(r"\d+ (shell|monitor|agent|task|teammate)s?\b", f)
    return f"{m.group(0)} running" if m else None


def pending(t):
    return "Update installed" in flat(lines(t)[-12:])


def has_draft(t):
    """A suggested prompt looks like a draft in `hc read`, but vanishes when a key is typed."""
    if not split(lines(t))[1]:
        return False
    keys(t, "x")
    pause()
    text = split(lines(t))[1]
    keys(t, "backspace")
    pause()
    return text != "x"


def command_typed(t, cmd):
    type_text(t, cmd)
    if until(lambda: split(lines(t))[1] == cmd, 5):
        return
    raise RuntimeError(f"{cmd} did not land in the prompt")


def rc_connected(t):
    """Types /remote-control and reads its description in the menu. Leaves it typed."""
    command_typed(t, "/remote-control")
    pause()
    above = split(lines(t))[0]
    start = max((i for i, l in enumerate(above) if re.match(r"\s+❯ \S*ote-control\s", l)), default=None)
    return start is not None and "Disconnect" in flat(above[start:start + 2])


def clear(t):
    keys(t, "ctrl+u")
    pause()


def rc_disconnect(t):
    keys(t, "enter")
    if not until(lambda: "Disconnect this" in flat(lines(t)[-16:]), 8):
        raise RuntimeError("Remote Control menu did not open")
    for _ in range(4):
        if any(re.match(r"\s*❯ Disconnect this", l) for l in lines(t)[-16:]):
            break
        keys(t, "up")
        pause()
    else:
        keys(t, "esc")
        raise RuntimeError("could not select Disconnect")
    keys(t, "enter")
    if not until(lambda: split(lines(t))[1] is not None, 8):  # may already show a suggested prompt
        raise RuntimeError("Remote Control menu did not close")


def rc_ensure(t):
    """After a restart it reconnects alone if remoteControlAtStartup is on; that can take a few seconds."""
    for _ in range(3):
        on = rc_connected(t)
        if on:
            clear(t)
            return True
        clear(t)
        pause(3)
    if rc_connected(t):
        clear(t)
        return True
    keys(t, "enter")
    pause(6)
    on = rc_connected(t)
    clear(t)
    return on


def after_restart(t):
    out = split(lines(t))[0]
    last = max((i for i, l in enumerate(out) if l.startswith("❯ /restart")), default=None)
    text = flat(out[last:] if last is not None else out[-6:])
    m = UPDATED.search(text)
    if m:
        return "updated", f"{m.group(1)} -> {m.group(2)}"
    if "Unknown command: /restart" in text:
        return "too-old", "no /restart in this version"
    if "Can't restart" in text:
        return "failed", "/restart refused"
    return None


def restart(t):
    if has_draft(t):
        return "skipped", "draft in the prompt"
    was_on = rc_connected(t)
    if was_on:
        rc_disconnect(t)
    else:
        clear(t)
    try:
        command_typed(t, "/restart")
        keys(t, "enter")
        pause(3)
        result, detail = until(lambda: after_restart(t), 30, 2) or ("failed", "no answer to /restart")
    except RuntimeError as e:
        result, detail = "failed", str(e)
    if was_on:
        try:
            on = rc_ensure(t)
        except RuntimeError:
            on = False
        if not on:
            return ("rc-off" if result == "updated" else result), f"{detail}; Remote Control is off"
        detail += "; Remote Control on"
    return result, detail


def work(t, wait, every, say):
    try:
        told = None
        while True:
            why = busy(t)
            if not why:
                break
            if not wait:
                return say(t, "skipped", why)
            if told is None:
                say(t, "waiting", why)
                told = why
            time.sleep(every)
        say(t, *restart(t))
    except Exception as e:  # one session must not stop the others
        say(t, "failed", str(e))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("terminals", nargs="*", help="t7 or machine/t7; default: every one with an update pending")
    ap.add_argument("--run", action="store_true", help="restart them (default: only list)")
    ap.add_argument("--wait", action="store_true", help="wait, without a deadline, for busy sessions")
    ap.add_argument("--machine", help="only this machine; '' is the local one")
    ap.add_argument("--every", type=float, default=20, help="seconds between checks with --wait")
    a = ap.parse_args()
    if a.run and not a.terminals and a.machine is None:
        ap.error("--run needs terminals or --machine")
    sys.stdout.reconfigure(encoding="utf-8")

    found = [x["address"] for x in json.loads(hc("ls", "--json"))["terminals"]
             if x.get("agent") == "claude-code" and x.get("state") == "live"]
    if a.machine is not None:
        found = [t for t in found if (t.rpartition("/")[0]) == a.machine]
    unknown = [t for t in a.terminals if t not in found]
    if unknown:
        sys.exit(f"not a live Claude session: {', '.join(unknown)}")
    me = os.environ.get("HC_TERMINAL_ID")
    targets = [t for t in (a.terminals or found) if t != me]

    lock = threading.Lock()
    results = {}

    def say(t, result, detail=""):
        with lock:
            results[t] = result
            print(f"{t} | {result} | {detail}", flush=True)

    def show(t):
        try:
            say(t, "update pending" if pending(t) else "no update shown", busy(t) or "free")
        except Exception as e:
            say(t, "failed", str(e))

    def one(t):
        try:
            if not a.terminals and not pending(t):
                return
        except Exception as e:
            return say(t, "failed", str(e))
        work(t, a.wait, a.every, say)

    ts = [threading.Thread(target=one if a.run else show, args=(t,)) for t in targets]
    for th in ts:
        th.start()
    for th in ts:
        th.join()
    if me in (a.terminals or found):
        print(f"{me} | own session, left out")
    sys.exit(1 if a.run and any(r != "updated" for r in results.values()) else 0)


if __name__ == "__main__":
    main()
