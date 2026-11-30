# Calíope: a fazer

Lista juntada em 30/11/2026 (versão 3.15.0). Uma tarefa por conversa; marque o que for feito.
Atualizada em 30/11/2026 (versão 3.22.2): o que está desmarcado é o que depende de você.

## Situação das etapas M

M1 a M9 foram construídas (3.1.0 a 3.9.0). O que sobra está abaixo.

### Por que o desenho do M7 não está no `main`
Ele foi gravado só no ramo `claude/angry-gould-a0c2f7` (commit `075b9cd`), que nunca foi juntado ao `main`. O código
do M7 entrou, o documento não, e `backend/app/scene.py` aponta para `docs/M7-DESIGN.md`, que não existe no `main`.
No mesmo ramo há outro commit fora do `main`: "README: bring up to 3.5.0" (`b360be7`).

### Por que o M6 parece não concluído
As três peças foram construídas (3.3.0 a 3.5.0). A segunda frase do topo de `M6-DESIGN.md` ("Piece 3 is designed and
approved, not built") ficou velha; os títulos das seções no mesmo arquivo dizem "built". Mas há partes do desenho
que não agem no jogo.

## Lista

### Arrumar documentos (rápido)
- [x] Trazer `docs/M7-DESIGN.md` para o `main`, com o status "construído"; ver se o commit do README ainda serve.
      Feito (3.15.1). O commit do README (`b360be7`) não serve mais: só levava o README à 3.5.0.
- [x] Corrigir o topo de `docs/M6-DESIGN.md`. Feito (3.15.2).

### M6: o que o desenho prevê e o jogo não usa
- [x] Passos pequeno / médio / grande de cada atributo: guardados no cartão, nenhum código os usa. A ideia era a IA
      Feito (3.16.0): marque **Muda no jogo** no atributo; a IA diz só o tamanho, o app soma.
  dizer só o tamanho e o código somar. Precisa de desenho: a peça 3 deixou "regras novas de EXP" de fora.
- [x] "O que o nível libera" (*unlocks*) de cada nível: guardado, nunca usado no jogo.
      Feito (3.17.0): vai para a IA quando a mensagem fala do atributo, e aparece ao subir de nível.
- [x] Fora de luta, o código ainda não decide se uma ação dá certo (por exemplo, lançar uma magia acima do seu
      Feito (3.18.0): tentar algo acima do seu patamar falha (estilos Challenging e Dice). Só patamares; outras ações seguem com a IA.
  círculo). Só as lutas são resolvidas. Precisa de desenho.

### Deixado de fora na 3.15.0
- [x] **Medir primeiro:** quantas vezes a segunda chamada à IA roda e o que ela realmente muda (com a Calíope
      Feito (3.19.0): 11 de 12 turnos rodaram, 3 mudaram algo, cerca de 10 s por turno. Ver docs/MEDICOES.md.
  fechada, numa cópia de `backend/data/backups`).
- [x] Missões, lugares novos e dano ou gasto **sem número** ainda dependem da IA. Etiquetas escritas pelo Aedo
      Medido (3.20.0): o modelo acertou 4 de 16 etiquetas e pôs 8 fora de hora. Fica com a IA; nada mudou no jogo.
  precisam ser medidas antes: um modelo 8B esquece etiquetas.
- [x] Encolher a parte fixa do prompt (arsenal e lembretes só quando importam). No último registro: fixa 4.290
      Feito (3.21.0): parte fixa cerca de 430 tokens menor depois dos primeiros turnos; história média de 4,1 para 5,6 mensagens. Ver docs/MEDICOES.md.
  tokens, variável 2.081, história recente só 771 (5 mensagens). Medir antes e depois.

### Para você fazer (jogando ou no editor de cartões)
- [ ] Jogar alguns turnos e conferir as linhas embaixo das respostas (leituras por código da 3.15.0).
      Continua com você. Num teste de 12 turnos no modelo real apareceram linhas de lugar e de posto; numa
      primeira rodada interrompida apareceu "Gold -30 → 0" no turno do registro (veio da segunda chamada, a conferir).
- [ ] Conferir a linha "Na cena" (M7).
      Continua com você (é na tela). Nos turnos medidos o bloco "In the scene" foi enviado ao modelo.
- [x] Testar os estilos de combate Challenging e Dice com o modelo real, de preferência numa cópia do jogo.
      Testado no modelo real, numa cópia (3.22.0): ver docs/MEDICOES.md. Falta você jogar uma luta até um acerto.
- [ ] No cartão: lugares, agendas e objetivos dos personagens (M7); regras de zero, textos dos níveis e área de
      Continua com você. Conferido no cartão salvo (só leitura): 0 lugares; 40 personagens, nenhum com agenda ou
      objetivo; nenhuma regra de zero; nenhum atributo com texto de nível, "o que libera", descrição ou "Muda no
      jogo"; área de combate vazia (o app usa um palpite). Só Body e Mana têm valor presumido por patamar.
      Sem textos de nível, o que a 3.16.0 e a 3.17.0 fazem fica desligado neste cartão até você preencher.
  combate (M6). Pelo desenho faltavam no Lumencia; o cartão salvo não foi conferido para esta lista.
- [ ] Decidir: o título do Canto continua feito pelo código ou volta a ser escrito pela IA?
      Continua com você; nada mudou (segue como está). Sugestão: deixar pelo código, que é instantâneo e não inventa.

## Decidido deixar com a IA (não é pendência)
Narrar, `/pergunta` ao Aedo, epílogo, descrição da imagem da cena, Musa, gerar cartão, preencher personagem,
tradução e correção.
