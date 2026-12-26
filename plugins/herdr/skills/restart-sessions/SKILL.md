---
name: restart-sessions
description: Move open Claude Code sessions to the installed version, or reload them, keeping the conversation and the same session on claude.ai, with nobody at the computer - quits each one when it is free and resumes it in the same terminal. Use when asked to "restart the sessions", "atualiza as sessões", "reinicia as sessões", when sessions show "Update installed · Restart to update", when new rules or plugins only reach a session after a restart, or when /restart says "Can't restart while Remote Control is connected".
---

# restart-sessions

Quitting with `/exit` and opening with `claude --resume <id>` brings a session back to the same entry on claude.ai.
Disconnecting Remote Control, which `/restart` asks for, archives that entry, and the next connection makes another
with the same name: never do it to restart a session.

```sh
S="${CLAUDE_SKILL_DIR}/scripts/restart_sessions.py"   # python3, or python on Windows
python3 "$S"                    # only lists: version, free or why not
python3 "$S" --run --wait       # every outdated one, coming back to the busy ones
python3 "$S" --run t4y "name"   # only these, by terminal, name or session id
python3 "$S" --run --wait --reload   # also those already on the installed version
```

- It works on this computer's hc terminals and on this session's account (`--account <folder>` or `all` for others).
  Another computer runs it itself. It never installs a version.
- Run from a session, it goes on in a terminal of its own and leaves that session for last. Finish the turn: a message
  comes when it ends. Then read the report it names and tell the person.
- Run from outside an hc terminal (Claude Desktop), it needs `--account <folder>` when the computer has more than one,
  and stays in the foreground: with `--wait`, put it in the background.
- A session is quit only when idle for a minute, with an empty prompt and no dialog, background shell, monitor or agent.
  `--wait` comes back to the others for up to 12 h (`--hours`). Never quit a busy one by hand to finish sooner.
- One at a time. After each, it checks the version and that claude.ai has the same entry, and stops at the first that
  goes wrong, leaving the rest open and untouched.

Results that need something:

- `needs-login`: that account's sign-in ended, and only the person can sign in (`/login`). Nothing was quit.
- `FAILED`: read the terminal with `hc read <t>`. `CLOSED` comes with the command that opens the session: run it in a
  terminal, then run the script again for the ones `not-started`.
- `skipped`: the reason is beside it. A session outside hc (Claude Desktop) updates with its app.
