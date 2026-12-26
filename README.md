# claude-marketplace

Marketplace de plugins/skills do Claude Code.

## Instalar

```
/plugin marketplace add odahcam/claude-marketplace
/plugin install herdr@odahcam
/plugin install agents@odahcam
/plugin install dev@odahcam
```

## Plugins

| Plugin | O que faz |
|---|---|
| `herdr` | `hc` (terminais e agentes) e `herdr-app` (a janela): cada skill carrega o manual do próprio binário (`--skill`). `move-session` copia uma sessão do Claude Code para o projeto de outra pasta e a reabre lá pelo herdr, num pane novo ou no pane de outra sessão. `restart-sessions` leva as sessões abertas para a versão instalada do Claude Code, sem ninguém no computador: sai de cada uma quando está livre, retoma no mesmo terminal e confere se continua a mesma sessão no claude.ai. |
| `agents` | Agents e as skills que os lançam como agents de fato, cada um numa sessão própria no herdr, na conta do Claude que o invoca. Hoje: `red-team` (revisor de segurança de design e código, somente leitura). As skills lançam pelo `hc` com `plugins/agents/scripts/launch.sh`; nada é instalado no herdr. |
| `dev` | Fluxo de desenvolvimento: `destilar` (no fim de um trabalho, propõe transformar o que a sessão aprendeu em hooks, lint, CI, skills, `CLAUDE.md` ou memória; aplica só o que for aprovado), `documentar` (no fim de uma investigação, propõe registrar na documentação do repo o que foi descoberto, questionado e descartado, com o dado que sustenta cada coisa; nunca em memória), `export-session` (exporta uma sessão — transcrição, subagentes, tool-results, memória — para outra conta/diretório de configuração na mesma máquina e devolve o comando para retomar), `import-session` (retoma o trabalho de outra sessão — outra conta, diretório de configuração ou máquina — a partir da memória, tasklist, transcrição e commits, e traz a memória para a conta atual) e `tasklist` (checklist durável por sessão em `.claude/tasklist/TODO-<session_id>.md`, reinjetado por um hook SessionStart). |

## Licença

MIT, ver [LICENSE](LICENSE).
