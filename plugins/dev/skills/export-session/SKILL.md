---
name: export-session
description: Exporta uma sessão do Claude Code desta conta para outra conta/diretório de configuração na MESMA máquina (ex.: ~/.claude → ~/.claude-odahcam, usada pelo alias `claudahcam`), copiando transcrição, subagentes, tool-results e memória do projeto sem apagar nada, e devolve o comando exato para retomar. Use quando o usuário pedir para "migrar/exportar/levar esta sessão para a outra conta", "continuar isso no claudahcam", "passar a conversa para a conta pessoal", ou trocar de conta no meio de um trabalho.
---

# Exportar sessão para outra conta

Uma sessão vive em `<config>/projects/<slug>/` (`<slug>` = caminho da pasta onde a sessão foi aberta com tudo que não é letra/número trocado por `-`):
`<id>.jsonl` (transcrição), `<id>/` (subagentes, tool-results) e `memory/` (memória do projeto, por conta). Outra conta = outro `<config>`, então nada disso aparece lá sozinho.

## Passos
1. Descubra o destino: pergunte só se não for óbvio. Contas desta máquina: `ls -d ~/.claude*`. Se o usuário abre a outra conta por um alias (ex.: `claudahcam` para `~/.claude-odahcam`), pergunte o nome; não leia o perfil do shell para descobrir. **Não altere o diretório de configuração da sessão atual nem o perfil do usuário.**
2. Rode primeiro em simulação e depois de verdade (Python 3.9+, stdlib). O script fica em `scripts/export_session.py` dentro do diretório base desta skill:
   ```
   python <diretório da skill>/scripts/export_session.py --para ~/.claude-odahcam --cwd "<pasta do projeto>" [--id <session_id>] [--alias claudahcam] --dry-run
   python <diretório da skill>/scripts/export_session.py --para ~/.claude-odahcam --cwd "<pasta do projeto>" [--id <session_id>] [--alias claudahcam]
   ```
   Sem `--id`, exporta a sessão mais recente daquele projeto. Sem `--alias`, o comando impresso define `CLAUDE_CONFIG_DIR` na sintaxe do shell do sistema. Nunca apaga nada; arquivo mais novo no destino não é sobrescrito; o `MEMORY.md` do destino só ganha linhas que faltam.
3. Se o projeto tiver repositório com handoff (ex.: `docs/HANDOFF.md`), atualize-o antes de exportar para a sessão retomada saber o estado.
4. Entregue ao usuário o comando impresso pelo script, por exemplo:
   ```
   cd "/Users/X/Projects/foo"
   claudahcam --resume <session_id>
   ```
   Lembre que a retomada precisa ser aberta na MESMA pasta (o slug depende dela).
