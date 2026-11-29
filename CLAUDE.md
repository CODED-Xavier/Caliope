# Calíope (rpg-chat): contexto para o Claude Code
@AGENTS.md

## Objetivo atual: Calíope 2.0, roleplay primeiro
O dono não programa; `Play.bat` deve continuar de um clique. Alvo: RP local, rápido e coerente em RX 580 8 GB, Stheno 8B Q4, janela 8192, llama.cpp Vulkan. O modo RPG de mesa (D&D 5e) sai; as mecânicas de card de RP ficam.
Plano por fases: `docs/PLANO-CALIOPE-2.md`. Leia SÓ a seção da fase atual (`grep -n "^## FASE" docs/PLANO-CALIOPE-2.md`).

## Fatos medidos (28/11/2026, engine.log)
- Leitura de prompt: 65 a 107 tokens/s. Prompt frio de 7.959 tokens = 96,7 s.
- Parte fixa 6.255 tokens (card_description 3.088); variável ~1.620 (lore ativado 785). O histórico chegou a 1 mensagem, e o Aedo alucinou.
- Cada turno relê 1.500 a 2.000 tokens (24 a 30 s) + tracker ~1.350 tokens (~13 s).
- Medir sempre pelas linhas `Prompt budget` (caliope.log) e `prompt eval time` (engine.log), nunca por estimativa.

## Regras de trabalho (economizar tokens)
- Uma tarefa por sessão; `/clear` entre tarefas. Antes de editar, diga em até 8 linhas o que vai ler e mudar; pare para eu revisar.
- Não leia `README.md` inteiro (80 KB), `backend/data/compendium|models|window`, `frontend/dist`, `node_modules`. Para o README use `grep -n` e `sed -n`.
- Testes antes e depois: `cd backend; python -m unittest discover -s tests -t .`
- Mudanças pequenas. Commit, push e tag só quando eu pedir (antes, rode os testes; se falharem, não faça nada). Nunca `git add .` nem adicione `backend/data`, `.venv`, `frontend/dist`, `node_modules` ou `.caliope`. Tag só ao fim da fase.
- `docs/superpowers/` (6 planos e specs de 22/11/2026, ~57 KB: motor de aventura, 5e, companheiros, compêndio, character engine) são antigos: não siga. Só na Fase 4 consulte o que for preciso, para saber o que cada recurso de mesa tocou; leia um arquivo por vez. O plano em vigor é `docs/PLANO-CALIOPE-2.md`.
- `docs/Decisoes.md` registra decisões de design e o que NÃO fazer: consulte antes de propor mudança de comportamento (não leia à toa).
- Nada específico de um card no código (nada de nome de card em `if`): tudo guiado pelos dados do card.

## Compact instructions
Ao compactar, preserve: fase e tarefa atuais, arquivos tocados, comandos de teste e resultados, decisões do dono.
