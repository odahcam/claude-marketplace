---
name: move-session
description: Move a Claude Code session to another folder on this machine and reopen it there through herdr, in a new pane or in the pane of an existing session. Use when asked to "open this session in another folder", "migrate the session to <folder>", before renaming or moving the folder a session runs in, or to reopen another herdr session in a new folder.
---

# move-session

Claude Code finds a session by folder: `<config>/projects/<slug>/<id>.jsonl` and `<id>/`, where `<config>` is
`${CLAUDE_CONFIG_DIR:-~/.claude}` and `<slug>` is the absolute folder path with every non-alphanumeric character
replaced by `-`. Reopening elsewhere means copying the session to the target folder's slug and resuming there.

1. Source folder: the one whose slug holds `<id>.jsonl` (`ls -d <config>/projects/*/<id>.jsonl`), never the `cwd` or
   `foreground.cwd` of `hc get`: a `cd` in the session's Bash persists, and they show where its shell went, not where
   the session lives. A session already in a folder that won't change doesn't need to move.
   Target folder: one that the work ahead won't rename or move (to rename the session's own folder, its parent).
2. Copy: `sh "${CLAUDE_PLUGIN_ROOT}/skills/move-session/scripts/copy-session.sh" <source folder> <target folder> <id>`.
   It copies, never moves: the source stays resumable. Run it with the session's account in `CLAUDE_CONFIG_DIR`.
3. Reopen. `hc` doesn't pass your environment, so put the account and the absolute `claude` path in the command.
   - **This session, in a new pane:** ask the user where it opens (skill herdr-app), then
     `herdr-app do terminal.open --place right --folder <target> --argv '["env","CLAUDE_CONFIG_DIR=<config>","PATH=<your $PATH>","<claude path>","--resume","<id>","<what to do next>"]'`.
     Without `PATH`, the program starts without a login shell and `hc`, `herdr-app` and `claude` are not found.
     The last argument is the first message of the reopened session: what it does next, with absolute paths.
     Stop working here after it opens; the new session ends this one (below).
   - **Another session, in its own pane** (`<t>`):
     1. End its Claude: `hc keys <t> ctrl+c` twice, in two calls. `hc get <t>` shows the shell in `foreground`.
     2. Type the command through the clipboard: `hc send` wraps text from an agent in `<hc from=…>` tags (the
        shell fails to parse it; Claude gets `/exit` as a plain message), and `hc keys` has no `_` or `&`.
        Save `pbpaste`, `pbcopy` the command (`cd <target>; CLAUDE_CONFIG_DIR=<config> claude --resume <id>`),
        `herdr-app do agent.focus --terminal <t>`, `herdr-app do terminal.paste`, restore the clipboard, focus your
        own terminal back, `hc keys <t> enter`.
     3. A new folder brings Claude's trust dialog; `hc read <t>` shows it. Answer it as the user decided.
4. End the source session: `hc keys <t> ctrl+c` twice, then `hc keep <t> --off` and `hc kill <t>` to close its
   terminal.
5. Check: `hc get <t>` shows `claude --resume <id>` in the target folder and the session idle.
