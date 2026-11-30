# Auditoria linha por linha (3.27.0 → 3.28.0, 30/11/2026)

## O que foi lido
- **Servidor** (`backend/app`, `launcher.py`, `desktop.py`, `window.py`, `run.py`): lido por inteiro.
- **Interface** (`frontend/src`): chat, telas de começo, editor de card, `App.jsx` e utilitários lidos; as janelas
  menores (ajustes, modelos, Muse, jukebox, livros de regras, calendário) revisadas pelo comportamento (chamadas,
  confirmações, erros), não cada linha de marcação.
- Não lidos: `build_exe.py`, `splash.py`, os testes e a pasta `tools`.

## Achados corrigidos
| Onde | Problema |
|---|---|
| Comandos `[OOC]` do card | Caíam em "responda em 1 a 4 frases, sem inventar": o quadro de missões saía capado. |
| Reenviar ou regenerar `/status` e afins | Ia para a IA em vez de o app responder; comando redigitado no reenvio não era reconhecido. |
| Narração | A IA escrevia falas e gestos do personagem do jogador; o trecho agora é cortado. |
| Reiniciar um jogo | Perdia a ficha preenchida na tela New game. |
| Editar a ficha no jogo | Apagava o registro de que o atributo já subiu naquele dia. |
| 🔍 Find systems e quadro de missões do app | Liam só a frase de vitrine e o lorebook, não os textos do card. |
| Traduzir card | Os finais nunca aconteciam na cópia (palavras-chave em inglês); a marca `[OOC:` podia ser traduzida. |
| Exportar a história | Um comando saía como o texto longo, não o que foi digitado. |
| Epílogo | Lia também comandos e perguntas fora da história. |
| Atualização de card embutido | Apagaria comandos, finais, capa e regras que você tivesse acrescentado. |
| `.caliope` (já na 3.27.0) | Não levava a capa nem as imagens dos finais. |
| Salvar card (já na 3.27.0) | Esquecia a pasta de imagens do card. |
| Id de card inexistente em "Stats" | Erro 500 em vez de "não encontrado". |
| Testes | Escreviam um erro falso na tela de carregamento (corrigido na 3.26.0). |

## Achados anotados, não mudados
- O envio das imagens para o R2 leva só os retratos, não a capa nem os finais.
- Apagar um card deixa a pasta `data/cardpics/<id>` (jogos antigos ainda podem usá-la).
- "⟳ atualizar jogo pelo card" mantém a ficha-modelo antiga do jogo mesmo que o card tenha mudado.
- No editor, um comando novo sem nome é descartado ao salvar, sem aviso.
- `field_rules` e `features.dice` só se editam no arquivo do card.
- Pequenas janelas sem tratamento de erro em ações raras (renomear imagem do Map, apagar conversa da Muse).

## Limites do modelo de 8B
O corte de "falar pelo jogador" pega o padrão visto (parágrafo começando pelo nome, seguido de fala). Outras formas
podem passar. Roupa e aparência agora vão em linha curta que nunca é cortada, o que reduz a invenção, sem zerar.
