# Plano de reestruturação: Calíope 2.0 (RP primeiro)

Uso: leia só a seção da fase atual. Uma tarefa por sessão. Cada tarefa termina com testes verdes e uma medida.

## 0. Decisões e suposições
**Decididas pelo dono:** foco em RP; modo RPG de mesa (D&D) sai; modelo Stheno 8B Q4 local, janela 8192; `Play.bat` de um clique; Calíope 2.0 como reestruturação, não só remendo.
**Suposições (o dono confirma quando a tarefa chegar):**
1. Mecânicas de card de RP ficam (EXP de lutas narradas, recursos como Mana, Arsenal, loja/quadro/ranking/romance dos cards que as usam) e passam a ser guiadas só pelos dados do card.
2. Fichas de outros sistemas (Pathfinder, V5…) podem ficar como modelos simples de Status.
3. O card original nunca é alterado; o app guarda uma versão "compilada" ao lado.
**Pendentes:** o que mais cortar de D&D (ver Fase 4); aceitar que a descrição do card seja reescrita pelo Muse com revisão do dono; teto de espera aceitável por turno.

## 1. Diagnóstico medido
| # | Achado | Onde |
|---|---|---|
| D1 | Parte fixa sem teto: o limite de 55% só encurta abertura, Cantos e resumo; card (system, description, personality, scenario, world), lore sempre ativo, skills, lembretes e house rules entram inteiros | `prompts.py`: `build()`, `_card_sections`, `_stable_sections` |
| D2 | O histórico enche toda a sobra (janela − reserva − fixo − variável); quando a conta dá negativo, só a última mensagem vai. Foi o que causou a alucinação | `prompts.py`: `build()` |
| D3 | A janela do histórico desliza de 6 em 6 mensagens; a cada deslize o histórico inteiro é relido (turno de 5.237 tokens, 76 s) | `WINDOW_STEP`, `build()` |
| D4 | O bloco variável não tem teto e é lido duas vezes por turno: no aquecimento (com "…", sem memórias) e no turno real | `engine.py`: `warm()`, `_story_prompt` |
| D5 | Tracker: ~1.350 tokens por turno (≈600 de instruções fixas + a troca); o slot 1 também atende outros ajudantes e o cache quase não é reaproveitado | `engine.py`: `_analyze` |
| D6 | VRAM no limite (7,1 GB dedicados + 1,0 GB compartilhados): modelo ~5 GB + 2 slots de 8192 | `runtime.py` |
| D7 | Texto do card repete e mistura personagens numa descrição só: o modelo de 8B confunde parentescos | card + `_card_sections` |

Já tratado: a estimativa de tokens é calibrada com o servidor (`_calibrate`); o tracker já usa saída restrita por JSON schema.
Remendo entregue (28/11): relatório `Prompt budget` + piso de histórico de 1.800 tokens + teto de 5% para o lore ativado + corte do fim da descrição (máx. 35%). Não resolve a velocidade.

## 2. Metas mensuráveis
| Métrica | Hoje | Meta |
|---|---|---|
| Prompt frio, jogo novo | 7.959 tokens, 96,7 s | ≈ 5.700 tokens (~70 s) com o card compacto + `prompts.py` novo; com prefixo restaurado do disco ≤ 5 s |
| Tokens novos lidos por turno | 1.500 a 2.000 | ≤ 600 |
| Tracker | ~1.350 tokens, ~13 s, todo turno | ≤ 400 tokens, só com gatilho ou a cada N turnos |
| Histórico enviado | 1 mensagem | ≥ 1.800 tokens sempre |
| Primeira letra em turno normal | ~25 a 30 s | ≤ 8 s |
| Teste canônico de parentesco | falha | ≥ 9 de 10 |
Como medir: `Select-String -Path ...\engine.log -Pattern "prompt eval time|eval time"` e `Select-String -Path ...\caliope.log -Pattern "Prompt budget"`.

## FASE 1: Orçamento de prompt e velocidade
Arquivos: `prompts.py`, `engine.py`, `runtime.py`, `config.py`, `signals.py`, `tests/`.
- **1.1 Fixar o remendo.** Conferir `HISTORY_FLOOR`, `VOLATILE_ALLOWANCE`, `fit_lore`, `shed_for_history` em `prompts.py`. Escrever testes: o piso do histórico é respeitado; o corte é idêntico entre turnos (cache estável); sem corte quando há espaço. Medida: linhas `Prompt budget` num jogo real.
- **1.2 Ler o bloco variável uma vez só.** Hoje o aquecimento monta um prompt diferente do turno real. Aquecer só até a última resposta do Aedo, sem a mensagem fictícia; investigar o endpoint `/completion` com o template já aplicado para o prefixo bater exatamente. Medida: tokens lidos no turno real, no `engine.log`.
- **1.3 Parâmetros do llama-server** (ler `runtime.py` primeiro). Testar, um por vez e com o mesmo prompt: o comando de hoje é `-ngl auto -c (janela×2) -np 2 --cache-reuse 256`, então o `--cache-reuse` já está ligado: investigar por que ainda houve uma releitura de 5.237 tokens; faltam para testar `-fa` e cache de KV em q8 (reduz VRAM; pode ajudar ou não no Vulkan da RX 580), tamanhos `-b`/`-ub`, 1 slot vs 2, e salvar/restaurar o prefixo do card em disco (`--slot-save-path` + API de slots; ~128 KB por token de KV em fp16). Manter só o que a medida justificar.
- **1.4 Tracker enxuto.** Instruções ≤ 400 tokens com o trecho constante primeiro e o variável por último; rodar só quando `signals.py` detectar gatilho (nome novo, movimento, presente, violência, promessa) ou a cada N turnos; não competir com o slot da história. Medida: tokens e segundos do tracker.
- **1.5 Janela do histórico.** Trocar "encher tudo" por alvo (≈ 2.000 a 2.500 tokens) e rever `WINDOW_STEP` junto com `--cache-reuse`. Medida: turnos com releitura grande no `engine.log` (meta: nenhum acima de 1.000).
Critério de saída: metas de latência e de histórico da tabela atingidas num jogo de 30 turnos.

## FASE 2: Card compilado e lore por gatilho
- **2.1 Compilador de card.** Entrada: o card original. Saída (guardada ao lado, nunca sobrescreve): descrição ≤ 1.200 tokens (premissa, tom, regras do mundo) + cada personagem, lugar e facção como entrada de lore com palavras-chave, para entrar só quando citada. Nenhum modelo escreve o texto (decisão do dono, 29/11/2026, para não inventar): o código corta a descrição original em blocos e os copia palavra por palavra; o dono marca os que ficam sempre, ajusta palavras-chave ou cola a própria descrição curta; o código avisa se alguma frase se perdeu.
- **2.2 O prompt usa o compilado quando existe**, com um interruptor para voltar ao original.
- **2.3 Verificação de canon.** O dono lista 10 fatos do card; o teste confere que cada um continua alcançável pelo prompt (fixo ou lore ativado).
- **2.4 Cenas fixas por ramo e por beat** (exemplo real: rota "Light route: Enrolment Day" do Lumencia, 6 cenas de ~270 a ~560 tokens, ~2.300 no total). Hoje a cena inteira vai ao prompt com todas as alternativas e o modelo escolhe. Em vez disso: (a) o código escolhe o ramo pela ficha (departamento → só o professor daquele departamento; "Koga" só se o jogador for de Koga; vizinho de assento por departamento; UMA abordagem no pátio escolhida por regra, não por sorteio do modelo); (b) a cena é dividida em beats curtos (≤ 120 tokens) e só o beat atual entra; (c) o que já está na descrição ou no lore do personagem sai da cena. Condições simples e seguras, sem `eval` (campo da ficha = valor). Medida: tokens do bloco "Planned scene" no relatório de orçamento.
Critério de saída: descrição ≤ 1.900 tokens (feito à mão: `card/description_compacta.txt`), teste `card/TESTE-CANON.md` ≥ 9/10; meta seguinte: parte fixa ≤ 3.500 tokens com o compilador.

## FASE 3: Coerência (anti-alucinação)
- **3.1 Tabela de relações (canon)** em dados, extraída do card: parentescos, laços e "sem relação". Só as relações de quem está em cena vão ao prompt (≤ 150 tokens). Regra padrão: **todo parentesco que não está na tabela é falso** (caso real: o Aedo ligou a diretora Emily a Serena Caldwin como irmãs, sem base; sem histórico o modelo preenche lacunas, e as cenas não dizem quem senta ao lado de um jogador Dual-Path). Pares com sobrenome igual e sem parentesco ficam explícitos. Escolhas "A ou B" dos textos de cena (vizinho de assento etc.) são decididas pelo código.
- **3.2 Validador pós-resposta, em código:** achar termos de parentesco ligando dois nomes sem respaldo na tabela; regenerar uma vez com nota de correção ou sinalizar ao dono.
- **3.3 Guarda de fala:** cortar linhas em que o Aedo escreve falas ou ações do jogador; conferir que quem fala está na lista da cena.
- **3.4 Parâmetros de amostragem** (temperatura, min_p, penalidades): testar valores mais baixos, porque valores altos aumentam as invenções.
- **3.5 Teste canônico:** 10 situações com resposta conhecida (parentescos, nomes, quem sabe o quê), rodadas no modelo real pelo dono.
Critério de saída: ≥ 9 de 10.

## FASE 4: Corte do modo mesa (D&D)
1. Esconder atrás de uma opção e listar dependências (`grep`) antes de apagar. Os specs de `docs/superpowers/` dizem quais arquivos cada recurso de mesa criou: usá-los como mapa de remoção (um por vez). Conferir o que `combat.py`, `checks.py`, `resources.py` e `shop.py` compartilham com cards de RP.
2. Sai: Library 5e, ficha 5e e builder, level-up, Bestiary, importação de aventuras (cenas, mapas, grid, fog), aba Combat e mapas de batalha, companheiros 5e, death saves.
3. Saves antigos têm de abrir: migração do banco com cópia de segurança prévia; dados 5e ficam só leitura ou exportáveis.
4. Um commit por módulo removido; suíte verde a cada um; versão maior ao fim.

## FASE 4F: Front 2.0 (depois das fases 1 a 3; a remoção de telas acompanha a Fase 4)
Arquivos: `frontend/src/` (React sem router nem biblioteca de estado; chamadas só em `api.js`; textos de ajuda em `helpTexts.js`; traduções em `i18n/pt-BR.json`). Base: `docs/FRONT-INVENTARIO.md`.
- **4F.1 Inventário.** O dono marca o `FRONT-INVENTARIO.md` (M = manter, R = remover, D = decidir). O agente roda uma ferramenta de código morto (por exemplo `npx knip`) em `frontend` e mede o tamanho de `dist`. Saída: lista final de remoção. O inventário vem do README, que tem trechos desatualizados: conferir no código.
- **4F.2 Remover UI de mesa**, uma tela por commit, junto com a Fase 4 do backend. A cada commit: build do front verde e entradas órfãs removidas do `pt-BR.json`.
- **4F.3 Nova arquitetura de informação.** Painel do jogo com no máximo ~6 abas (Ficha, Pessoas, Diário, Mundo, Arsenal, Notas) em vez da fileira rolável de hoje; rail enxuta; editor de card em seções recolhíveis (Essencial, Personagens, Mundo, Cenas e rotas, Avançado). Primeiro um desenho em texto aprovado pelo dono, depois código.
- **4F.4 Feedback de espera.** Barra de progresso da leitura do prompt (verificar se o llama-server envia o progresso), velocidade de geração, botão de parar e medidor de tokens por bloco usando o `Prompt budget` que já vai em `debug`.
- **4F.5 Desempenho.** Manter a correção da Auditoria 1 (só a resposta em escrita é redesenhada); testar com um chat de 500 mensagens.
- **4F.6 Traduções.** Escolher entre manter o observador de DOM e migrar para chaves; no mínimo, um teste que falha quando um texto visível não tem linha em `pt-BR.json`.
Critério de saída: telas marcadas R ausentes, `dist` menor que o de hoje (medir antes e depois), build sem avisos, tour atualizado. Trabalho de front consome muitos tokens (arquivos JSX grandes): uma sessão por tela.

## FASE 5: Documentação e lançamento
- `README.md` por tarefa (≈ 25 a 30 KB); histórico para `CHANGELOG.md` em ordem única; `BETA-TESTERS.md` curto (instalar, **atualizar sem perder saves**, primeiro jogo, o que testar em RP, como reportar com a versão do app); `AGENTS.md` com escopo RP e regra "atualize a seção existente, nunca anexe ao fim"; `AUDIT.md` numerado e com a Auditoria 3.
- Lançar o `Caliope.exe` em GitHub Releases; CI no GitHub (Windows, FastAPI instalado) rodando `test_api_smoke.py`.

## Apêndice A: sessões e prompts curtos
Comece cada sessão com `/clear`. Modelo: `Execute a tarefa N.M do docs/PLANO-CALIOPE-2.md (leia só a seção da fase). Diga em até 8 linhas o que vai ler e mudar e espere meu ok.`
Ordem sugerida (1.1 já feita): 2.1 → 2.2 → 2.3 → 2.4 → 3.1 → 3.2 → 3.3 → 3.4 → 3.5 → 1.3 → 1.2 → 1.4 → 1.5 → 4 → 4F → 5.

## Apêndice B: não gastar tokens à toa
- `.claude/settings.json` para o agente não ler pastas pesadas (confira com `/permissions`; logs em `backend/data` continuam liberados):
```json
{ "permissions": { "deny": [
  "Read(./backend/data/compendium/**)", "Read(./backend/data/models/**)", "Read(./backend/data/window/**)",
  "Read(./frontend/dist/**)", "Read(./frontend/node_modules/**)", "Read(./backend/.venv/**)" ] } }
```
- Modelo: Sonnet para quase tudo (`/model`). `/usage` e `/context` mostram o consumo; `/clear` ao trocar de tarefa; `/compact Foque em ...` se a sessão ficar longa.
- Peça arquivos e funções pelo nome; não peça "analise o projeto".
