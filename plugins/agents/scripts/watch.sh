#!/bin/sh
# watch.sh [-x <dir>]... <repo>...
# Waits until the head commit or a file changes in any worktree of the given repos and then stays unchanged for 3
# minutes, and prints each worktree's branch, last commit and status. Also ends after 24 h without a change.
# -x leaves a directory (relative to the worktree root, like "test") out of what counts as a change.
# Run it in the background and run it again after each review: it does not outlive the session that started it.
ex=
while [ "$1" = "-x" ]; do
  case "$2" in
    ""|*[!ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._/-]*) echo "watch: diretório inválido: $2" >&2; exit 1 ;;
  esac
  ex="$ex :(exclude)$2"
  shift 2
done
[ $# -gt 0 ] || { echo "uso: watch.sh [-x <dir>]... <repo>..." >&2; exit 1; }
for r in "$@"; do
  git -C "$r" rev-parse --git-dir >/dev/null 2>&1 || { echo "watch: $r não é um repositório git" >&2; exit 1; }
done

worktrees() { for r in "$@"; do git -C "$r" worktree list --porcelain | sed -n 's/^worktree //p'; done; }
# Head commit, status, tracked changes and the content of untracked files of every worktree, as one hash.
snap() {
  worktrees "$@" | while IFS= read -r w; do
    echo "== $w"
    git -C "$w" rev-parse HEAD
    git -C "$w" status --porcelain -- . $ex
    git -C "$w" diff HEAD -- . $ex
    git -C "$w" ls-files -o --exclude-standard -- . $ex | git -C "$w" hash-object --stdin-paths
  done 2>/dev/null | git hash-object --stdin
}

poll=${WATCH_POLL_SECONDS:-20} settle=${WATCH_SETTLE_SECONDS:-180} limit=${WATCH_LIMIT_SECONDS:-86400}
base=$(snap "$@")
end=$(( $(date +%s) + limit ))
while [ "$(date +%s)" -lt "$end" ]; do
  sleep "$poll"
  cur=$(snap "$@")
  [ "$cur" = "$base" ] && continue
  while :; do
    sleep "$settle"
    nxt=$(snap "$@")
    [ "$nxt" = "$cur" ] && break
    cur=$nxt
  done
  # Changed and changed back: nothing to review.
  [ "$cur" = "$base" ] || break
done
worktrees "$@" | while IFS= read -r w; do
  echo "== $w $(git -C "$w" branch --show-current) $(git -C "$w" log --oneline -1)"
  git -C "$w" status --porcelain -- . $ex | head -30
done
