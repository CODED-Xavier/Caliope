# M7: diretor de cena (design)

Status: construído (3.6.0 presença e atitude; 3.7.0 agenda e objetivo). Aprovado pelo dono em 30/11/2026; caminho:
jeitos 2 e 3 juntos. O texto abaixo é o desenho como foi aprovado: "como funciona hoje" é de antes da construção.

## Para quê
Hoje o modelo adivinha quem está na cena e como cada um trata o jogador. Com o M7 o código decide isso e o modelo só
dá voz. É também a base do M9 (prompt menor).

## Como funciona hoje (conferido no código, Nov 30)
- O app não guarda quem está presente. `engine.scene_names` só olha os nomes na última troca, para buscar memórias.
- O bloco de relacionamentos manda todos os personagens já conhecidos, presentes ou não.
- Personagens fora do prompt fixo (`in_prompt` desligado) só chegam ao modelo pelo lorebook. No card principal são os
  40, com 19 entradas de lorebook: parte do elenco não tem voz nenhuma no prompt.
- Esse card não tem lugares cadastrados, nem horários, nem objetivos de personagem.
- O lugar do jogador muda **depois** da resposta (`_move_world`).

## Não queremos
- Nada de um card específico no código: tudo vem dos dados do card.
- A IA não decide quem entra, quem sai nem o relacionamento.
- Nenhuma chamada extra ao modelo durante o turno.
- Não mexer na parte fixa do prompt (o motor teria de reler milhares de tokens).

## Caminhos considerados
| Caminho | Ganha | Perde |
|---|---|---|
| 1. Só o dono, por botões | nunca erra | clique a cada mudança |
| 2. Código deduz da história, dono corrige | funciona em qualquer card sem preencher nada | erra às vezes em texto livre |
| 3. Agenda do card | o mundo se mexe sozinho | precisa preencher lugares e horários |

**Escolhido pelo dono: 2 e 3 ao mesmo tempo.** A história manda; a agenda traz quem deveria estar ali.

## Quem está na cena

### Ordem de força (a de cima ganha)
1. **Você**: pôs ou tirou na barra. Quem você tirou não volta até o lugar mudar ou o tempo pular.
2. **A história**: o que a sua mensagem e a resposta mostram.
3. **A agenda**: o que o card diz para este lugar, dia e hora.

### Entra
- Você fala com a pessoa (cumprimenta, pergunta, chama pelo nome ao falar).
- Na resposta ela age ou fala ("Lyra sorri", "Lyra: …").
- Só ser citada ("penso na Lyra", "onde está a Lyra?") **não** coloca ninguém na cena.
- A agenda, só em três momentos: você chega a um lugar, o tempo pula, ou muda o período do dia. No máximo uma pessoa
  nova pela agenda por turno.

### Sai
- A história diz que saiu ou se despediu.
- Você muda de lugar: saem todos, menos quem você leva ("vou à biblioteca com a Lyra").
- O tempo pula: saem todos.
- Muda o período do dia: sai quem só estava pela agenda e com quem você ainda não interagiu.

Frases negadas não contam. Vale em inglês e português. Na dúvida, o código não muda nada.

### Quem responde agora
Quem você chamou; senão, quem falou por último. Os outros podem reagir.

### Na tela
Uma linha acima da caixa de mensagem:

```
Na cena:  [ Lyra ✕ ]  [ Carne ✕ ]  [ + ]
```

Toda mudança automática aparece ali na hora. Fica salva junto com o estado do jogo, e desfazer, voltar e reenviar têm
de restaurá-la.

### Casos de borda
- Jogo novo: a mensagem de abertura passa pela regra da história. Jogo antigo: vale a última resposta.
- Os nomes são reconhecidos como em `canon.people_in` (nome ou parte que não seja título nem repetida).
- Personagem escondido ("Hide from scene") nunca entra. O **+** lista os demais.
- Mensagens ao Aedo, fora da história, não mudam a lista.
- Card sem lugares cadastrados: "mudar de lugar" não esvazia a cena; só a história, o pulo de tempo e você.
- Detalhes vão primeiro para quem responde, depois para quem agiu mais recentemente.
- Desfazer: hoje só turnos que mudam o estado antes da mensagem guardam uma cópia. Quando a lista mudar (antes ou
  depois da resposta), a mensagem do jogador precisa guardar essa cópia.

## A agenda no card
Dois campos novos por personagem, ambos opcionais:

| Campo | Conteúdo |
|---|---|
| **Agenda** | linhas "dias + períodos → lugar", escolhidas em listas (dias do calendário do card; amanhecer, manhã, meio-dia, tarde, anoitecer, noite; lugares do card). "A partir do dia N" opcional, para quem só aparece depois de um ponto da história |
| **Objetivo** | uma frase curta: o que a pessoa quer agora |

- A primeira linha que combina vale. Dias ou períodos vazios significam "sempre".
- Sem lugares cadastrados a agenda não funciona, e o editor avisa.
- Card sem calendário: só valem linhas sem dia e sem período.
- Enquanto uma cena planejada do começo do jogo está rodando, a agenda fica desligada.
- A agenda pode trazer alguém que você ainda não conhece; o modelo é avisado de que vocês não se conhecem.
- Os campos ficam nos dados do card (`normalize_scenario` hoje descarta campos desconhecidos: incluir os dois).
  "Atualizar a partida pelo card" os leva para jogos antigos.

## O que o modelo recebe
Um bloco novo na parte que muda a cada turno, no lugar do bloco de relacionamentos:

```
## In the scene (decided by the app)
- Lyra (answers now): friendly, +24: warm; small favours and advice. Last: you defended them. Wants: <objetivo>.
  <perfil curto: descrição, personalidade, jeito de falar>
- Carne: neutral, +0: polite and ordinary; keeps personal matters private.
Do not bring in other named characters unless the story clearly calls for it.
```

- A atitude vem dos níveis que já existem (`reputation.LEVELS`) e do último acontecimento entre vocês.
- Perfil só para quem não está no prompt fixo nem já veio pelo lorebook neste turno.
- Até 3 com detalhes; os demais só pelo nome. Teto do bloco: 300 tokens (estimativa, não medida).
- A busca de memórias passa a usar essa lista.

## Duas etapas (cada uma vale sozinha)
1. **Presença e atitude**: entrar e sair pela história, a linha "Na cena", o bloco novo. Funciona em qualquer card.
   O seu movimento passa a valer **antes** de o prompt ser montado.
2. **Agenda e objetivo**: os campos no editor de cards e o código que os usa.

Depois das duas, se preencher 40 agendas à mão for demais, um botão "Sugerir com a IA" (você confere antes de salvar)
fica para um design próprio.

## Como leva ao M9
Com a lista de presentes, o M9 pode:
- tirar do prompt fixo o elenco e os perfis, que passam a vir só pelo bloco da cena;
- mandar regras só quando a situação pede.

A parte fixa muda uma vez (fica menor) e continua igual de turno para turno.

## Riscos
- **O histórico pode encolher até o M9.** Nas últimas linhas de `Prompt budget` a parte variável já estava em 1.248 a
  2.081 tokens, acima da folga reservada (15% de 8.192, cerca de 1.230). O bloco novo pode custar até 300 a mais.
- Ler texto livre com regras erra. Por isso a linha "Na cena" é visível e corrigível.
- Um modelo de 8B pode trazer alguém que não está na lista; se ela agir na resposta, ela entra na lista.

## Escolhas minhas (mude qualquer uma)
- Duas etapas, nessa ordem.
- Liga/desliga em Configurações ("Diretor de cena"), ligado por padrão.
- Desligado em cards de um personagem só (ele está sempre presente).
- Limites: 3 com detalhes, 300 tokens, uma chegada pela agenda por turno.
- Aqui o M7 não acrescenta aviso para "personagem ausente falando".

## Pronto quando
- Testes antes e depois passam, e há testes para: entrar, sair, só citar, frase negada, mudança de lugar, pulo de
  tempo, correção sua, agenda, desfazer e reenviar.
- Card sem agenda funciona só pela história; desligado, o prompt fica igual ao de hoje.
- Medido no modelo real: linhas `Prompt budget` e `prompt eval time` antes e depois, com o número de mensagens do
  histórico.
- Você jogou alguns turnos e a linha "Na cena" fez sentido.

## Seu trabalho depois (dados do card, não código)
Cadastrar os lugares e, para os personagens que importam, a agenda e o objetivo.
