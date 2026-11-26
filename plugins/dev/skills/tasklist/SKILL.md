---
name: tasklist
description: Cria e mantém um checklist DURÁVEL escopado por SESSÃO para sessões longas e multi-passo, gravado em .claude/tasklist/TODO-<session_id>.md (fonte da verdade que sobrevive ao compact/resume) e espelhado na todo list in-context. Use quando o usuário pedir para "montar uma tasklist/todo list", ditar os passos de uma tarefa longa, ou quando a sessão for longa o bastante para o risco de perder passos num compact ser real. O hook SessionStart do plugin reinjeta o arquivo no contexto após compact/resume — esta skill é quem ESCREVE e mantém o arquivo em sync. Use $ARGUMENTS como objetivo e/ou lista de passos, se fornecidos.
---

# Tasklist durável

## Contexto (por que assim)

- A todo list in-context é ótima para visibilidade, mas **frágil no compact**: o estado é resumido junto com o resto e pode chegar degradado (item perdido, granularidade achatada). Em sessão longa com passos que não podem sumir, ela não pode ser a única fonte da verdade.
- O que sobrevive de fato é um **arquivo**. Esta skill mantém `.claude/tasklist/TODO-<session_id>.md` como âncora durável; a todo list in-context vira um espelho descartável dele.
- A reidratação é **push, não pull**: o hook `SessionStart` (matchers `startup|resume|compact`) faz `cat` do arquivo pro contexto quando a sessão (re)inicia ou volta de um compact. Um command hook **não consegue ler** a todo list in-context — por isso quem escreve o arquivo é sempre esta skill/o modelo, nunca o hook. Se o arquivo não existir, o hook fica em silêncio.
- **Escopo por sessão**, não por projeto: o arquivo é `<raiz-do-projeto>/.claude/tasklist/TODO-<session_id>.md` (prefixo `TODO-` para não sequestrar o namespace do `session_id` dentro do dir — outra feature pode querer gravar algo por-sessão ali). Isso evita que sessões concorrentes (várias worktrees/agentes no mesmo repo) se sobrescrevam e mistura tarefas de trabalhos diferentes. Skill e hook derivam o `session_id` da **mesma fonte** — a env `CLAUDE_CODE_SESSION_ID` (o hook tem fallback pro `session_id` do stdin) —, então computam o mesmo caminho por construção. Consequência: só `compact`/`resume` (mesmo `session_id`) reidratam; **sessão nova do zero não herda** o tasklist de outra — trabalho novo, tasklist novo.
- Fica fora do working tree do Git via um `.gitignore` local que a própria skill cria (`.claude/tasklist/.gitignore` = `*`), então **não polui PR** — sobrevive a compact e resume da mesma sessão. O hook faz prune best-effort de tasklists com +30 dias sem modificação.

## Passo a passo

### 1. Localizar/criar o arquivo (escopado por sessão)

Raiz do projeto = a raiz da worktree atual (onde está o `.git`). O nome do arquivo é o `session_id` da sessão atual, lido de `CLAUDE_CODE_SESSION_ID`:

```bash
sid="${CLAUDE_CODE_SESSION_ID:?sem CLAUDE_CODE_SESSION_ID no ambiente}"
# Mesmo filtro do hook: rejeita id com caracteres que afetam path (não sanitiza).
case "${sid}" in *[!A-Za-z0-9_-]*) echo "session_id inválido" >&2; exit 1 ;; esac
mkdir -p .claude/tasklist
# self-ignore idempotente: não sobrescreve regras que outra feature tenha posto no dir
grep -qxF '*' .claude/tasklist/.gitignore 2>/dev/null || printf '*\n' >> .claude/tasklist/.gitignore
todo=".claude/tasklist/TODO-${sid}.md"
```

Use sempre `$todo` (esse caminho) como destino. O nome é `TODO-<session_id>.md` — o hook procura exatamente por esse padrão; **não** grave num nome fixo (`TODO.md`) nem sem o prefixo.

### 2. Escrever os passos

Derive os passos de `$ARGUMENTS` (objetivo e/ou lista ditada pelo usuário) ou de um plano já aprovado nesta sessão. Se o usuário ditou passos específicos, registre **exatamente** esses — não invente nem reordene sem pedir.

Formato do arquivo `$todo` (um passo por linha; marque o item em andamento):

```markdown
# Tasklist — <objetivo em uma linha>
<!-- Mantido por /tasklist. Fonte durável da sessão; sobrevive ao compact/resume. Não editar à mão durante a sessão. -->

- [x] passo já concluído
- [ ] passo em andamento  ⟵
- [ ] passo pendente
- [ ] passo pendente
```

### 3. Espelhar na todo list in-context

Registre os mesmos itens na todo list in-context (a que aparece no terminal) para visibilidade em tempo real. As duas devem contar a mesma história.

### 4. Manter em sync durante o trabalho

A cada passo concluído, atualize **os dois**: marque `- [x]` em `$todo` e mova o marcador `⟵` para o próximo item, e atualize a todo list in-context. Ao adicionar/remover/reordenar passos (mudança de escopo), reescreva `$todo` para refletir.

### 5. Após um compact (automático)

O hook `SessionStart` reinjeta o arquivo da sessão no contexto. Quando isso acontecer, reconstrua a todo list in-context a partir do arquivo e retome do primeiro item aberto. Não é preciso reinvocar a skill — só continuar.

## Limites

- **Um tasklist por sessão.** O arquivo é `TODO-<session_id>.md`; dentro da mesma sessão é único (começar uma tarefa nova sobrescreve o anterior — confirme com o usuário se houver itens abertos). Sessões diferentes não se enxergam.
- **A skill não commita nada.** O arquivo é gitignorado por design; se o usuário quiser versioná-lo, é decisão explícita dele.
