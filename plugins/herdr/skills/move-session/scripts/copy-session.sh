#!/bin/sh
# copy-session.sh <source folder> <target folder> <session id>
# Copies a Claude Code session (<id>.jsonl and <id>/) from the source folder's project dir to the target folder's,
# in the account of $CLAUDE_CONFIG_DIR (default ~/.claude), so `claude --resume <id>` finds it from the target folder.
# Copies, never moves or overwrites: the source session stays resumable where it was.
src=$1 dst=$2 id=$3
[ -n "$src" ] && [ -n "$dst" ] && [ -n "$id" ] || { echo "uso: copy-session.sh <pasta de origem> <pasta de destino> <session id>" >&2; exit 1; }
case "$id" in
  *[!A-Za-z0-9-]*) echo "move-session: session id inválido: $id" >&2; exit 1 ;;
esac
[ -d "$dst" ] || { echo "move-session: pasta de destino não existe: $dst" >&2; exit 1; }
cfg=${CLAUDE_CONFIG_DIR:-$HOME/.claude}
# Project dir name: the absolute folder path with every non-alphanumeric character replaced by "-".
slug() { (cd "$1" 2>/dev/null && pwd -P || printf '%s' "$1") | sed 's/[^A-Za-z0-9]/-/g'; }
from="$cfg/projects/$(slug "$src")" to="$cfg/projects/$(slug "$dst")"
[ -f "$from/$id.jsonl" ] || { echo "move-session: sessão não encontrada: $from/$id.jsonl" >&2; exit 1; }
[ -e "$to/$id.jsonl" ] && { echo "move-session: já existe no destino: $to/$id.jsonl" >&2; exit 1; }
mkdir -p "$to" || exit 1
cp -p "$from/$id.jsonl" "$to/" || exit 1
if [ -d "$from/$id" ]; then cp -Rp "$from/$id" "$to/" || exit 1; fi
echo "$from/$id -> $to/$id"
