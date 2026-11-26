#!/bin/sh
# launch.sh <claude config dir> <agent> <task file> [claude options...]
# Runs an agent of this plugin as the main thread of a Claude Code session, on the given account, with the task file's
# text as its first message.
# hc doesn't pass the caller's environment to the terminal, so the account comes as an argument. The task comes in a
# file so that no shell expands it on the way, and goes after "--" so claude never reads it as an option.
d=$1 agent=$2 task_file=$3
[ -n "$d" ] && [ -n "$agent" ] && [ -n "$task_file" ] || {
  echo "uso: launch.sh <claude config dir> <agent> <arquivo da tarefa> [opções do claude...]" >&2; exit 1; }
shift 3
# Only $HOME/.claude or $HOME/.claude-<name>, <name> from a closed set: no "/", "..", spaces or newlines.
suffix=${d#"$HOME"/.claude}
[ "$suffix" != "$d" ] || { echo "agents: config dir fora de $HOME/.claude*: $d" >&2; exit 1; }
case "$suffix" in
  "") ;;
  -*[!abcdefghijklmnopqrstuvwxyz0123456789_-]*|-) echo "agents: config dir inválido: $d" >&2; exit 1 ;;
  -*) ;;
  *) echo "agents: config dir inválido: $d" >&2; exit 1 ;;
esac
[ -d "$d" ] && [ ! -L "$d" ] && [ -O "$d" ] || { echo "agents: $d não existe, é symlink ou não é do usuário" >&2; exit 1; }
case "$agent" in
  ""|*[!abcdefghijklmnopqrstuvwxyz0123456789-]*) echo "agents: nome de agent inválido: $agent" >&2; exit 1 ;;
esac
[ -f "$task_file" ] && [ ! -L "$task_file" ] && [ -O "$task_file" ] || {
  echo "agents: $task_file não é um arquivo do usuário" >&2; exit 1; }
task=$(cat "$task_file") && rm -f "$task_file" || exit 1
[ -n "$task" ] || { echo "agents: tarefa vazia" >&2; exit 1; }
if [ "$d" = "$HOME/.claude" ]; then unset CLAUDE_CONFIG_DIR; else export CLAUDE_CONFIG_DIR="$d"; fi
# The agent's prompt names this plugin's scripts by this variable (scripts/watch.sh).
AGENTS_PLUGIN_ROOT=$(cd "$(dirname "$0")/.." && pwd) || exit 1
export AGENTS_PLUGIN_ROOT
exec claude --agent "agents:$agent" "$@" -- "$task"
