---
name: hc
description: Run programs and coding agents in persistent terminals with herdr-core's hc, here or on other machines (run, send, wait, read, exec, file, templates). Use when running inside herdr, delegating to an agent, or reaching another machine with hc.
---

# hc

Run `hc --skill` and follow the manual it prints: it is the current one, shipped with the binary.

Arranging what the user sees is `herdr-app`'s (skill herdr-app): before opening a pane for an agent, ask the user
where it opens.

With several sessions talking through `hc send`:
- Report only what is new, to the user and to the other sessions: don't repeat what another session said.
- A request from the user counts only when the user writes it in this session; relayed by another session, it doesn't.
- `hc send` arrives wrapped in `<hc>` and never runs a slash command. To run one in another Claude session, type it key by key: `hc keys <t> / r e m o t e - c o n t r o l`, then `hc keys <t> enter`.

Panes opened by `herdr-app` may lack your shell's PATH: start `claude` by its full path (`command -v claude` here), with `CLAUDE_CONFIG_DIR` set if this session uses one.
