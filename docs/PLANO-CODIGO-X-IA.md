# Plano: código conta, IA interpreta (3.26.0)

Pedido do dono (30/11/2026): auditar o app e o card, passar para código tudo o que for contável e deixar a LLM
só com a interpretação. Executado sem pedir confirmação a cada passo, por decisão do dono.

## Auditoria: chamadas à IA no app

| Chamada | Quando | Veredito |
|---|---|---|
| Resposta da história, continuar, correção | todo turno | IA (interpretação) |
| Segunda chamada (tracker) | turno com indício | IA, mas só o que o código não sabe (já em `signals`, `codetrack`, `levels`) |
| Finais | a cada 5 turnos | código filtra (turno, ficha, afinidade, palavras); IA só diz se aconteceu, com citação |
| Resumo, epílogo, rascunhos, Muse, preencher personagem, tradução, correção de texto | sob demanda | IA (texto) |
| Ler ficha escrita no chat (`sheetchat`) | uma vez | IA; não roda quando a ficha vem da tela New game |
| Aquecimento do motor, embeddings | técnico | fica |

## Auditoria: o que o prompt pedia à IA e o código sabe

1. Magia das 7 cores enviada inteira, mesmo sem vínculo → o código escolhe pela ficha.
2. Progressão dos testes e vida pós-vínculo sempre no prompt → só a parte da fase atual.
3. Regras repetidas 3 ou 4 vezes (não falar pelo jogador, pares de dragões, uniformes, sobrevivência, voz da Noxara).
4. "Peça um teste com CD" em um card sem dados → o card pode desligar.
5. `/status`, `/guide`, `/spellbook`: a IA inventava → respondidos pelo app, sem IA.
6. "MAG sobe para C ao criar o vínculo" → o app aplica o piso.
7. Campo do vínculo perguntado a cada menção → só enquanto não há vínculo e há indício.
8. Data, dia da semana e onde cada instrutor está → calendário do app.

Fica com a IA: narrar, dar voz aos personagens, humor do retrato, cor da Noxara (mérito é julgamento), qual
aspirante se aproxima na escada, missões do quadro (criação), tamanho da mudança de atributo.

## Mudanças no app (genéricas, guiadas pelos dados do card)

- [x] A. Blocos `[if CAMPO: palavra] … [end]` valem também no lorebook e nas instruções do card.
- [x] B. Comando com `answer`: o app responde sem IA (`{sheet}`, `{relationships}`, `{date}`, `{commands}`, `{levels}`).
- [x] C. `field_rules`: campo que muda uma vez (perguntado só com indício) e pisos de atributo depois disso.
- [x] D. `features.dice = false`: sem as regras de teste e dado no prompt.
- [x] E. Auditoria do código (nomes soltos, efeitos colaterais dos testes) e correções.

## Mudanças no card Draconarium (dados, não código)

- [x] F. Magia e Noxara condicionais pela cor; progressão por fase; regras repetidas removidas.
- [x] G. `/status`, `/guide`, `/spellbook` respondidos pelo app; vínculo com piso de MAG e Bond.
- [x] H. Calendário ligado; dados desligados. (Agenda dos instrutores: não feita, ver Limites.)

## Pronto quando

Testes passam; no modelo real o prompt fixo e o "World info" ficam menores (linhas `Prompt budget`), os comandos
respondem na hora e o card continua jogável. Resultado medido no fim deste arquivo.

## Resultado medido (30/11/2026, Stheno 8B, RX 580, cópia dos saves)

| | antes | depois (sem vínculo) | depois (com vínculo) |
|---|---|---|---|
| Parte fixa do prompt (tokens, estimativa do app) | 4.224 | 3.537 | 2.818 |
| Parte do turno | 1.144 | 1.078 | 809 |
| `/status`, `/guide`, `/spellbook` | ~49 s, com dados inventados | na hora | na hora |

Juiz dos finais no modelo real: 4 de 4 casos certos (antes das travas: 2 de 4, com falso positivo).
A segunda chamada ainda levou 9 a 12 s nos turnos medidos.

## Ficou com a IA, de propósito

Narrar e dar voz; humor do retrato; cor da Noxara (mérito); qual aspirante se aproxima; missões do quadro; tamanho
da mudança de um atributo; a decisão final de um final (com citação obrigatória).

## Limites conhecidos

- O 8B ainda erra detalhes (trocou roupa de personagem numa resposta medida).
- A agenda dos instrutores não entrou: o card não diz o dia de cada um, e inventar mudaria a história.
- Comandos, finais, guias e capa ainda não são editáveis na tela do card.
- A auditoria do código foi sobre o uso da IA e uma varredura estática; não é uma revisão linha a linha do app.
