---
name: red-team
description: Lança o agent red-team (revisor de segurança de design e código) como agent de fato, numa sessão própria no herdr, na conta do Claude que o invoca. Use quando pedirem para subir, chamar ou pôr o red-team num sistema ou numa mudança.
---

# Lançar o red-team

Uma sessão própria do agent `agents:red-team`, não um subagent.

1. A tarefa: o sistema, os repos, os interlocutores (endereços `hc`, como `t2`, incluindo o seu, `$HC_TERMINAL_ID`) e o
   que revisar. O que faltar, pergunte ao usuário.
2. Grave a tarefa num arquivo novo, com a ferramenta de escrita de arquivo (nunca por shell: echo, heredoc ou aspas
   expandiriam o texto), num diretório temporário seu. O script lê e apaga o arquivo.
3. `hc run --bg --outlive-parent --name red-team --cwd <repo> -- sh "${CLAUDE_PLUGIN_ROOT}/scripts/launch.sh" "${CLAUDE_CONFIG_DIR:-$HOME/.claude}" red-team "<arquivo da tarefa>" --effort high`.
   O script põe o agent na conta do Claude que o invoca, e a tarefa é a primeira mensagem da sessão;
   `--outlive-parent` a mantém quando a sessão que a lançou acaba.
4. Para mostrar a sessão: pergunte ao usuário onde o pane abre, depois herdr-app (skill herdr-app).
