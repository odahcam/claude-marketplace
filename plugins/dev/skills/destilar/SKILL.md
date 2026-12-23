---
name: destilar
description: Revisa um trabalho assentado (commits, review, correções do usuário) e propõe mudanças em hooks, lint, CI, skills, CLAUDE.md e memória para que o aprendizado da sessão vire estrutura que a próxima sessão segue. Só propõe; não edita nada antes do usuário aprovar cada item. Use em /destilar, "destila", "extrai os aprendizados", "vale atualizar alguma skill?", ou no fim de uma sessão que assentou padrão novo.
---

# Destilar skills

Aprendizado que fica só na conversa morre com ela. Esta skill transforma o que a sessão assentou em mudanças propostas nos lugares que a próxima sessão lê ou executa, e aplica só o que o usuário aprovar.

## Quando
A pedido, com o trabalho assentado: commits feitos, review fechada, uma correção do usuário mostrou que falta ou está errada uma regra, ou a sessão bateu em becos e achou o caminho que generaliza. Nunca no meio da implementação: destile do que foi entregue, não do que ainda se mexe. Conversa trivial ou já coberta por uma skill que foi seguida certo não tem o que destilar.

## Entradas
1. **Branch:** `git log <base>..HEAD` e os diffs. Padrão aplicado em mais de um lugar aparece no diff; o porquê, na mensagem.
2. **Conversa:** leia pelo transcript, não pela memória do contexto, que pode ter sido compactada. Ele fica em `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects/<projeto>/<session-id>.jsonl`, onde `<projeto>` é o caminho absoluto do diretório de trabalho com tudo que não é letra ou número trocado por `-`; os subagents ficam em `<session-id>/subagents/agent-<id>.jsonl`. Use só a pasta deste projeto: glob em `projects/*/` lê conversas privadas de outros projetos. Sem o session id, pegue o `.jsonl` mais recente da pasta (`ls -t`) e confirme com `grep -l` pelo primeiro pedido do usuário. Procure correções e objeções do usuário, passo refeito, ferramenta que falhou, pergunta que levou várias buscas, skill que deveria ter disparado e não disparou.
3. **Fila de propostas:** se o projeto mantém uma (pasta `growth/`, arquivo de notas), leia e junte duplicatas.
4. **O que já existe:** `description` de cada skill (do projeto e dos plugins instalados), `CLAUDE.md`/`AGENTS.md` do projeto, `~/.claude/CLAUDE.md`, a memória do projeto (`MEMORY.md`) e o que já barra erro mecanicamente (hooks, lint, scripts, CI). Item já coberto não entra.

## O que é candidato
Uma regra positiva: "quando X, faça Y". Se não cabe nessa forma, não é candidato. Passa em pelo menos um teste:
- **Recorrência:** aplicado em mais de um lugar nesta sessão.
- **Não óbvio:** uma sessão nova faria diferente sem ser avisada.
- **Pegadinha de ferramenta:** CLI, lib ou serviço se comporta de um jeito que a doc não diz.
- **Convenção:** o usuário decidiu como se faz aqui.

Fora: correção pontual, regra de negócio de uma feature, gosto, caminho tentado e abandonado, padrão visto uma vez ("pode repetir" não é recorrência).

**Atrito é sintoma, não pedido de ferramenta.** Antes de propor algo que automatiza um passo feito à mão, pergunte se ele só existiu porque alguém saiu do caminho simples. Se saiu, a proposta é a regra que leva de volta ao caminho simples, não um comando novo para aguentar o desvio. Toda proposta diz qual é o caminho mais simples e por que ele não serve; sem isso, ela não vai ao usuário. Vira processo só o que funciona e é bom, nunca a gambiarra que deixa mais trabalho quando havia um jeito fácil. Exemplo: tirar do quadro, à mão, branches de teste que uma release já continha não pede um comando de tirar; pede a regra de que a development se monta da main só com o que se quer testar.

Achado que não é regra (o que uma investigação descobriu, a hipótese descartada e o motivo, o dado medido, o histórico que teria mudado o caminho) não é candidato daqui e não vai para memória: quando a sessão deixou achados assim, sugira rodar a skill `documentar`, que os leva para a documentação do repo.

**Proveniência:** o item registra só o que saiu do chat ou do código. Convenção conta só se o usuário disse ou concordou. Não proponha nome de classe, campo, padrão ou design que ainda não foi decidido. Na dúvida sobre o que o usuário quis, pergunte antes de propor.

## Destino
O mais barato que **obriga** a regra vence prosa que pede para lembrar. Em ordem:
1. **Barreira mecânica:** hook do Claude Code no `settings.json`, lint, script de validação, pre-commit ou job de CI.
2. **Skill dona da área:** seção na skill do projeto ou do plugin que já cobre aquilo. Se a skill existe e só não disparou quando devia, o item é ajustar a `description` dela, não o corpo.
3. **Skill nova:** só para área substancial sem dona; justifique por que não cabe numa existente.
4. **`CLAUDE.md` do projeto:** como toda sessão deste projeto trabalha.
5. **Global:** `~/.claude/CLAUDE.md` (como o usuário trabalha em qualquer projeto) ou skill no marketplace de plugins do usuário (ex.: `odahcam/claude-marketplace`) quando serve fora deste projeto. No marketplace, toda mudança sobe a versão do plugin em `plugins/<plugin>/.claude-plugin/plugin.json` e em `.claude-plugin/marketplace.json`, com commit `<plugin> <versão>: <o quê>`.
6. **Memória do projeto:** último recurso, só para fato de contexto que não é regra. Regra gravada em memória não vem sendo seguida.

Prefira editar arquivo existente a criar um novo.

## Passos
1. Junte as entradas.
2. Proponha a lista no formato de saída abaixo. Dois ou três itens é o normal, cinco é muito, zero é resultado válido.
3. Espere o usuário aprovar, rejeitar ou ajustar cada item. Nada é editado antes.
4. Aplique só o aprovado, com Read + Edit:
   - Siga a voz e a estrutura do arquivo editado.
   - Exemplo concreto em vez de descrição abstrata.
   - Dê o motivo quando não for óbvio, como restrição e não como história: "ancore o grep com `^`, porque corpo de commit cita outros tickets", não "a contagem veio alta e corrigimos o grep".
   - Presente, sobre como as coisas funcionam. Sem "antes era", "não mais", datas.
   - Não copie a doc oficial de uma dependência; aponte o link.
   - Se o escopo da skill cresceu, atualize a `description` e mantenha-a enxuta: cada frase disputa atenção no casamento de skills.
   - Edição de uma linha (bullet, frase apertada, fato corrigido) vai direto. Seção nova, mais de ~10 linhas, skill nova ou ajuste de `description` passam pela skill `skill-creator` (draft, teste, iteração), sem inventar o formato na hora.
   - Rode `claude plugin validate <dir>` em cada diretório de plugin ou de skills tocado antes de dar por pronto.
5. Limpe da fila as entradas processadas e faça commit dos caminhos nomeados. A mensagem lista cada item como aplicado, rejeitado (com o motivo do usuário) ou adiado.

## Saída
Teto de ~15 linhas. Uma linha por item, sem prosa de justificativa:
```
6 commits + sessão. 2 candidatos:
1. Ler config por readConfigSection, nunca a tabela crua → skill data-access, "Lendo configuração" · recorrência (3 lugares) + não óbvio · caminho simples: ler a tabela, que quebra no cache · a1b2c3d, d4e5f6a
2. CI falha em migration sem down → script de validação + job de CI (substitui linha do CLAUDE.md) · convenção, verificável · caminho simples: revisar à mão, que já deixou passar duas · discussão do rollback
Aprova, rejeita ou ajusta cada um?
```
Depois de aplicar, uma linha por item: aplicado (`<arquivo>`, o que mudou), rejeitado (motivo do usuário) ou adiado.
