# Calíope 3.14: nova auditoria e plano "da IA para o código"

Auditoria do `main` na versão 3.14.0 (e6bcba7), em 30/11/2026. A anterior é `CODE-AUDIT-3.0.md`; o que já estava
resolvido lá não se repete aqui.

**Quanta certeza:** *Reproduzido* = rodado num app descartável na memória (seus saves não foram tocados).
*Lido* = visto no código, não rodado.

**Limites:** o app não foi jogado no navegador nem com o modelo real. A interface foi examinada por busca de padrões
e pela parte que conduz os turnos, não tela por tela. Os testes passavam antes das mudanças (636, 14 pulados).

## 1. Achados, do mais grave ao menor

| # | O que acontece | Onde | Certeza |
|---|---|---|---|
| A1 | **Reenviar** (editar e mandar de novo) uma mensagem que usava uma habilidade sua devolve o custo e não cobra de novo: o Mana volta de graça. A técnica `[nomeada]` também deixa de ser guardada. | `engine.py`, `resend` | Reproduzido |
| A2 | Depois de **Desfazer** ou **Regenerar**, o resumo da história pode continuar contando a resposta que foi apagada (a linha que deveria limpar não faz nada). | `engine.py`, `_rollback_message` | Reproduzido |
| A3 | Configurações aceitam números impossíveis (janela 0, rodadas negativas) e o app passa a se comportar mal. | `config.py` | Reproduzido |
| A4 | Renomear um personagem para um nome que já existe dá erro interno, sem explicação. | `conversations.py`, `update_npc` | Reproduzido |
| A5 | O aviso "fulano fala, mas você o escondeu" usa só a primeira palavra do nome: com "The Dean", qualquer "The says" dispara. | `guard.py` | Reproduzido |
| A6 | Um site aberto no navegador pode pedir imagens ao Calíope (`/api/portrait`); com PixAI configurado, isso gasta créditos seus. Precisaria saber o formato do endereço; risco baixo. | `main.py` | Lido |
| A7 | Um link de skill com `..` no caminho pode apontar para fora da pasta temporária. Só com um link que você mesmo cole; risco baixo. | `skills.py` | Lido |

O que foi olhado e está bem: guarda de acesso local (Host/Origin), chaves escondidas na tela, envio de arquivos com
limite de tamanho, imagens e páginas da web com cada redirecionamento conferido, cartões `.caliope` sem escrita fora
da pasta, nomes de colunas fixos no banco, desfazer/voltar com cópia comprimida, pontos de salvamento completos.

## 2. Custo de prompt (medido, não estimado)

Última linha `Prompt budget` do seu `caliope.log` (jogo de 29/11, janela 8192):

| Parte | Tokens |
|---|---|
| Fixa (sistema) | 4.290 (descrição do cartão 1.860, regras 545, lembretes 361, seu personagem 347, arsenal 240) |
| Variável | 2.081 (regras em jogo 691, lore 379, cena planejada 338) |
| História recente | 771 (5 mensagens) |

A história ainda é a menor fatia. Isso não se resolve movendo contas para o código: vem do tamanho do cartão e dos
livros de regras marcados. Fica como recomendação (seção 4), porque mexe no que o Aedo sabe e precisa ser medido com
o modelo ligado. O `engine.log` atual não tem linhas `prompt eval time`, então não há medida nova de segundos.

## 3. O que a IA ainda faz

| Chamada | Quando | Decisão |
|---|---|---|
| Narrar a resposta, `/pergunta` ao Aedo, Continuar | sempre que você pede | fica na IA |
| 2ª chamada (tracker) | só quando o texto levanta uma pergunta que o código não responde | **reduzir (P1, P2, P3)** |
| Ler sua ficha escrita no chat | até 4 primeiras mensagens | **código primeiro (P4)** |
| Título do Canto | ao fechar um capítulo sem dar título | **código (P5)** |
| Epílogo, Musa, gerar cartão, preencher personagem, tradução, correção ortográfica, trabalhos do mural | só quando você clica | fica na IA: é escrever, não contar |
| Descrição da imagem da cena | só com imagens ligadas | fica na IA: o código montaria um desenho pior |

## 4. Plano

Regra de todas as etapas: nada específico de um cartão; quando o código não tem certeza, não mexe; o que muda sozinho
aparece embaixo da resposta e o Desfazer devolve; testes antes e depois.

**Etapa A: consertos**
- [x] A1 reenviar cobra a habilidade e guarda a técnica de novo
- [x] A2 resumo limpo quando a resposta resumida é apagada
- [x] A3 limites nos números das configurações
- [x] A4 mensagem clara para nome repetido
- [x] A5 aviso usa um nome de verdade, não "The"
- [x] A6 recusar pedido de imagem vindo de outro site
- [x] A7 recusar `..` no caminho da skill

**Etapa B: da IA para o código** (com *Track by code* ligado, que é o padrão)
- [x] P1 treino, estudo e avanço: o código reconhece pelo **seu** texto ("I train", "eu estudo") e soma o EXP da tabela
- [x] P2 dano, cura e gasto de recurso **com número** na história ("you lose 3 Mana", "você sofre 5 de dano"): o código aplica
- [x] P3 hora do dia e clima em cartões sem calendário ("na manhã seguinte", "começa a chover"): o código anota
- [x] P4 ficha **completa** escrita no chat em linhas "Campo: valor": o código lê; qualquer rótulo desconhecido ou campo do cartão faltando continua indo para a IA
- [x] P5 título do Canto feito pelo código (lugar e quem estava), sem chamada

**Não fazer agora** (precisa de medida com o modelo real ou de uma decisão sua)
- Trocar missões, lugares novos e dano sem número por etiquetas do Aedo: um modelo 8B esquece etiquetas.
- Encolher a parte fixa do prompt (arsenal e lembretes só quando importam): medir antes, porque muda o que o Aedo sabe
  e pode quebrar o reaproveitamento da leitura.
- Epílogo e imagens pelo código.

## 5. Resultado

Feito na versão **3.15.0**: todos os itens das etapas A e B. Testes: 647 passando, 14 pulados (arquivos de cartão que
não estão no PC, `reportlab` ausente e um servidor falso que precisa de shell).

**Não verificado:** nada foi jogado no navegador nem com o modelo real. As leituras novas por código só acertam as
frases que conhecem (em inglês e português); quando não reconhecem, o comportamento é o de antes. Vale jogar alguns
turnos e olhar as linhas embaixo das respostas ("HP -5", "Time: night"): se alguma estiver errada, **Desfazer** devolve,
e desligar *Track by code* nas configurações volta ao jeito antigo (P1 a P3).

**Ganho esperado, não medido:** menos turnos com a segunda chamada (cerca de 13 s cada na sua placa), só nos casos
que o código agora responde. P4 raramente se aplica em cartões com muitos campos. P5 economiza muito pouco.

**Quer o título do Canto escrito pela IA de volta?** É uma troca simples: o título por código (lugar e pessoas) é
menos bonito.
