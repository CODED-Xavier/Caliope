# Calíope: medições no modelo real

Stheno 8B Q4, janela 8192, RX 580, numa cópia dos dados (`backend/tools/measure.py`).

## A segunda chamada à IA (30/11/2026, versão 3.18.0)

`measure.py second --card "Lumencia Academy RPG" --turns 12`: 12 turnos novos, com *Track by code* ligado,
temperatura 0. É um jogo de teste curto, não um jogo seu: serve de ordem de grandeza.

| Pergunta | Resposta |
|---|---|
| Em quantos turnos ela rodou | 11 de 12 |
| Em quantos mudou alguma coisa na tela | 3 de 11 |
| Tempo gasto nela | 112 s no total, cerca de 10 s por turno (turno inteiro: 59 s em média) |

| O que foi perguntado | O que veio |
|---|---|
| Lugar (4 vezes) | 2 mudanças: uma boa ("Lumencia Academy Grand Hall") e uma ruim, dois lugares colados ("Grand Hall; … Magic School") |
| Valores da ficha (`status_changes`) | 1 mudança, "Rank: Initiate", que a história não deu. O resto repetia o que já estava ou "unknown" |
| Ficha do cartão (`system_changes`) | nenhuma mudança real em 8 perguntas (deltas 0 e um texto quebrado) |
| Missões, lugares novos, dano | não são perguntados no Lumencia: ele usa o rastreio **lite**, que não toca nisso |

**Leitura:** neste teste a chamada custou muito e entregou uma única mudança útil. Cortá-la quase inteira é uma
decisão sua (não foi feita aqui): o que se perderia é o lugar escrito em texto livre e os raros valores de ficha
que a história muda sem número. Cadastrar os lugares no cartão já tira a pergunta de lugar.

## Etiquetas escritas pelo Aedo (30/11/2026)

`measure.py tags --card "Lumencia Academy RPG" --turns 2`: dez situações, duas vezes cada, com o pedido de etiqueta no
fim das notas do turno (o melhor lugar para o modelo lembrar), temperatura 0,8.

| O que pedia etiqueta | Veio certa |
|---|---|
| Missão | 2 de 4 |
| Lugar novo | 2 de 4 |
| Ferimento | 0 de 4 |
| Gasto de energia | 0 de 4 |
| **Total** | **4 de 16**, mais 8 etiquetas fora de hora |

Em duas respostas o modelo copiou o próprio pedido ("[[quest: short title | new]]"), o que o código leria como
missão, ferimento e gasto de verdade.

**Decisão:** não usar etiquetas para isso. Missões, lugares novos e dano ou gasto sem número continuam com a IA (a
segunda chamada, no rastreio completo). No Lumencia, que usa o rastreio lite, missões e dano nem são perguntados.

## Parte fixa do prompt, antes e depois (30/11/2026, versão 3.21.0)

`measure.py turns --card "Lumencia Academy RPG" --turns 8 --reply medium`, temperatura 0. Mudou: as regras de técnicas
(240 tokens) e o lembrete de EXP do cartão (cerca de 120) agora só vão quando há luta ou poder em cena.

| Linhas `Prompt budget` | Antes (3.20.0) | Depois |
|---|---|---|
| Parte fixa, nos primeiros turnos | 4.030 a 4.052 (exemplos do cartão **cortados** por falta de espaço) | 4.477 a 4.503 (exemplos de volta, 493) |
| Parte fixa, depois que os exemplos saem | 4.234 a 4.401 | 3.801 a 3.968 (cerca de 430 a menos) |
| Mensagens de história, média das linhas | 4,1 | 5,6 |
| Mensagens de história, máximo | 7 | 11 |
| Linhas com mensagens cortadas da história ("2 trimmed") | 2 | nenhuma |

Ressalvas: no segundo turno a história ficou menor (363 contra 542 tokens) porque os exemplos do cartão voltaram a
caber; as respostas mudam quando o prompt muda, então o tempo por turno (79 s contra 65 s em média) **não** prova
ganho de velocidade. Os 8 turnos não tiveram luta: num turno de luta ou magia os cerca de 360 tokens voltam, na parte
que muda a cada turno.

## Estilos Challenging e Dice (30/11/2026, versão 3.22.0)

`measure.py fight --card "Lumencia Academy RPG" --foe "Lilia" --reply short`: seis ataques em cada estilo, um jogador
iniciante (Body D, Sword Beginner) contra Lilia (Sword Expert), nível "Far above".

| | Challenging | Dice |
|---|---|---|
| Veredito do app | 6 bloqueados; a abertura subiu 0 → 2 → 4 de 5 só com truque e técnica | 6 bloqueados |
| Ataque comum | não soma abertura (certo para "Far above") | chance 0 (certo) |
| Truque ou técnica | soma 2 | chance 25%: saíram 68 e 28, as duas erraram |
| O modelo respeitou o bloqueio | sim, nas respostas lidas (aparo ou esquiva, sem ferir) | sim, nas respostas lidas |

Não apareceu nenhum acerto nesta amostra, então o texto de um golpe que entra não foi visto no modelo real.
Observado: no primeiro turno de um jogo novo a cena planejada de abertura é narrada e o ataque fica de lado; "going all
out" num ataque que não conta não gera cansaço (é o desenho); o modelo ainda escreve `[[show: …]]` e falas em formatos
estranhos de vez em quando.
