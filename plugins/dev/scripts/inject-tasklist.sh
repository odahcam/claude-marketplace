#!/usr/bin/env bash
#
# SessionStart hook (matchers: startup | resume | compact).
#
# Reinjeta o tasklist da SESSÃO ATUAL no contexto da janela nova. É PUSH-only:
# o hook NÃO lê o contexto/todo-list do modelo (um command hook não tem acesso
# a isso); só empurra o conteúdo do arquivo pro contexto via stdout.
#
# Escopo por sessão: o arquivo é <raiz>/.claude/tasklist/TODO-<session_id>.md,
# mantido em sync pela skill /tasklist. Skill e hook derivam o session_id da MESMA
# fonte (env CLAUDE_CODE_SESSION_ID), então computam o mesmo caminho por construção.
# Só `compact`/`resume` (mesmo session_id) reidratam; sessão nova = trabalho novo.
#
# Em SessionStart, exit 0 + stdout => texto adicionado ao contexto do modelo.

set -euo pipefail

# stdin traz o JSON do evento (usado só como fallback pro session_id).
input="$(cat 2>/dev/null || true)"

root="${CLAUDE_PROJECT_DIR:-$PWD}"

# session_id: preferir o env (herdado do processo pai); fallback pro stdin.
sid="${CLAUDE_CODE_SESSION_ID:-}"
if [ -z "${sid}" ] && [ -n "${input}" ]; then
  if command -v jq >/dev/null 2>&1; then
    sid="$(printf '%s' "${input}" | jq -r '.session_id // empty' 2>/dev/null || true)"
  else
    # jq ausente: extração portátil do campo session_id do JSON flat do evento.
    sid="$(printf '%s' "${input}" | sed -n 's/.*"session_id"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)"
  fi
fi
[ -n "${sid}" ] || exit 0

# Rejeita session_id com qualquer caractere que afete o path (separadores, `..`).
# Não sanitiza — sanitizar pode colidir ids distintos. O id real do Claude Code é
# UUID e passa por este filtro; qualquer coisa fora dele é input malformado/hostil.
case "${sid}" in
  *[!A-Za-z0-9_-]*) exit 0 ;;
esac

dir="${root}/.claude/tasklist"

# Prune best-effort: tasklists de sessões antigas (+30d sem modificação).
# Restrito ao prefixo TODO-* para não tocar em nada que outra feature deixe no dir.
if [ -d "${dir}" ]; then
  find "${dir}" -maxdepth 1 -type f -name 'TODO-*.md' -mtime +30 -delete 2>/dev/null || true
fi

todo="${dir}/TODO-${sid}.md"
[ -f "${todo}" ] && [ -s "${todo}" ] || exit 0

cat <<'HDR'
[tasklist] Restaurado de .claude/tasklist/TODO-<session_id>.md — checklist durável
desta sessão, fonte da verdade que sobrevive ao compact/resume. Reconstrua sua todo list
in-context a partir dele, retome do primeiro item aberto e mantenha o arquivo em sync
conforme concluir os passos (marque `- [x]`).
---
HDR

# Válvula defensiva: o arquivo é injetado no contexto a cada resume/compact.
# Se estiver anormalmente grande (blob colado, corrupção), trunca para não
# estourar o contexto — o checklist real cabe de sobra no limite.
max_bytes=16384
size="$(wc -c < "${todo}" | tr -d ' ')"
if [ "${size}" -gt "${max_bytes}" ]; then
  head -c "${max_bytes}" "${todo}"
  printf '\n\n[tasklist] (truncado em %s bytes — arquivo acima do limite de injeção)\n' "${max_bytes}"
else
  cat "${todo}"
fi
