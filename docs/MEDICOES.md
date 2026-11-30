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
