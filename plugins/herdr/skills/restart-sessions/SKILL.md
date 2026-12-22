---
name: restart-sessions
description: Move open Claude Code sessions to the installed version with /restart, keeping the conversation - disconnect Remote Control, restart, make sure Remote Control is back on - here or on other machines, waiting for busy sessions. Use when asked to "restart the sessions", "atualiza as sessões", "reinicia as sessões pra atualizar", when sessions show "Update installed · Restart to update", or when /restart says "Can't restart while Remote Control is connected".
---

# restart-sessions

`/restart` is refused while Remote Control is connected, so the order is: disconnect, `/restart`, reconnect. The
script does it by key, one terminal per thread, and prints one line per session.

```sh
S="${CLAUDE_SKILL_DIR}/scripts/restart_sessions.py"
python3 "$S"                     # only lists: state, update pending or not
python3 "$S" --run t4y t56       # restarts these
python3 "$S" --run --wait t63    # same, waiting for the busy ones to be free
python3 "$S" --run --machine ''  # every session on this machine with an update pending
```

1. List first. Take only the machines and sessions the user asked for; `--machine <name>` filters (`''` = this one).
2. `--run` without `--wait` skips what isn't free. With `--wait` it has no deadline and may take hours: run it in the
   background.
3. A session is free when it is at an empty prompt with no turn, background shell, monitor or agent of its own.
   A monitor or shell would die with the restart, so never force a busy session, not even after a long wait.
   A draft in the prompt also makes the script leave the session alone.
4. Results that need something else:
   - `too-old`: that version has no `/restart`. End it and reopen it with the same command, folder and
     `CLAUDE_CONFIG_DIR` ("Typing into another session" in the hc skill).
   - `rc-off`: updated, but Remote Control didn't come back. If the screen asks for `/login`, that is the user's.
   - `failed`: read the terminal with `hc read <t>` before trying again.
5. The script never touches the terminal it runs in. Leave your own session for last: the user types
   `/remote-control` > Disconnect and `/restart` in it, or another session runs the script on it.

If another session is already doing this, agree on who does which terminals: two scripts typing into the same prompt
mix their keys.
