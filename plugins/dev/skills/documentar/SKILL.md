---
name: documentar
description: Transforma o que uma sessão descobriu, questionou e respondeu em documentação no repo (caso de diagnóstico, registro de investigação, base de conhecimento), incluindo os caminhos descartados e o motivo, para a próxima sessão seguir e analisar os mesmos passos. Só propõe; não edita nada antes do usuário aprovar cada item. Use em /documentar, "documenta isso", "registra o que descobrimos", no fim de uma investigação, diagnóstico ou depuração longa, e quando a destilar encontrar achado que não é regra. Regra de como trabalhar é da destilar; nada daqui vai para memória.
---

# Documentar

A `destilar` cuida de regra: "quando X, faça Y". Esta skill cuida do resto que uma investigação
produz: o que foi observado, o que se supôs, o que cada teste respondeu e o que foi descartado. Isso
não é regra, e gravado em memória se perde: memória guarda veredito sem evidência, fica na conta e
não no repo. Documentado no repo, o próximo trabalho parte de onde este parou e a base cresce a cada
caso.

## Quando
A pedido, ou sugerida pela `destilar` quando a sessão foi investigação (diagnóstico, depuração,
pesquisa, decisão com alternativas) e deixou achados. Com o trabalho assentado, não no meio dele.

## Entradas
1. **Conversa:** leia pelo transcript, inteiro, incluindo subagents; resumo e contexto compactado
   perdem justamente as negações e os dados. O caminho do transcript está na `destilar`, "Entradas".
2. **Onde o repo já documenta:** pasta de casos, `docs/`, ADRs, README, e o que o `CLAUDE.md` do
   projeto diz sobre isso. Se o repo tem formato e validador, siga-os.
3. **Memória do projeto:** achado que só existe lá é candidato a virar documento.

## O que é item
Cada um destes, quando saiu da sessão:
- **Sintoma ou pergunta**, como foi percebido e em que condição.
- **Hipótese ou alternativa**, com o motivo de ter sido levantada, o teste que a separou, o dado
  medido e o status. Descartada entra igual à confirmada, com o que sustenta o descarte: o número,
  ou quem verificou, como e o que a verificação cobriu.
- **Conclusão**, com a correção e como foi confirmada.
- **Fato do ambiente ou do histórico** que teria mudado o caminho se estivesse escrito (o que foi
  trocado, desmontado, migrado, quando).
- **O que teria encurtado** o trabalho.

Fora: regra de como trabalhar (vai para a `destilar`), narração do processo sem dado, e conclusão
que a sessão não sustentou.

**Proveniência:** o documento registra só o que foi dito, medido ou está no código. Dado que falta
se pergunta ao usuário antes de escrever; não se completa por inferência. Afirmação do usuário entra
como dele, com data; leitura nossa que ele contestou não entra como fato.

## Destino
1. **Base que o repo já tem** para esse tipo de registro: acrescente o caso ou atualize o existente.
2. **Repo sem lugar para isso:** proponha onde a base vive e o formato, com a consequência de cada
   opção, e espere a escolha. Prefira formato que um script valide a prosa livre.
3. **Nunca memória.** Memória que duplica o que foi documentado se propõe apagar.

## Passos
1. Junte as entradas.
2. Proponha a lista: uma linha por item, com o arquivo de destino e de onde saiu (data ou trecho da
   conversa). Junte as perguntas que só o usuário responde.
3. Espere o usuário aprovar, rejeitar ou ajustar cada item. Nada é editado antes.
4. Aplique só o aprovado, com Read + Edit, na voz e no formato do arquivo. Rode o validador do repo,
   se houver.
5. Commit dos caminhos nomeados.
