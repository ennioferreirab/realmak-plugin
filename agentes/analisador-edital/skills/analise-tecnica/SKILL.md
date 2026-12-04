---
name: analise-tecnica
description: Item `tecnica` (E2). Lê `cabecalho.tipo_objeto` de `analise/edital.json` e segue a skill certa — analisar-edital-manutencao ou analisar-edital-fornecimento — gravando `analise/tecnica.json`. Existe porque o fluxo não escolhe skill por campo de arquivo.
---

# Análise técnica

## Entradas
- `analise/edital.json` (item `edital`, E1): `cabecalho.tipo_objeto`, `atencao`, `habilitacao` (grupo `tecnica`).
- `analise/habilitacao.json` (item `habilitacao`, E2) e, quando necessário, os parciais em `analise/habilitacao/<alias>.json`: atestados, CATs e provas técnicas já validados.
- Pasta da licitação ([pasta-licitacao](../pasta-licitacao/SKILL.md)).

## Passos
1. Leia `analise/habilitacao.json` (e os parciais aplicáveis). Defina explicitamente como empresa principal avaliada (`empresa_avaliada` em `analise/tecnica.json`) o alias de **`habilitacao.json.mais_aderente`** (use a empresa padrão do cartão apenas como fallback se `habilitacao.json` estiver ausente ou sem `mais_aderente`). Herde explicitamente os atestados e CATs validados dessa empresa e nunca contradiga a habilitação (por exemplo, não afirme limite inferior de capacidade/TR quando uma CAT ou atestado validado em `habilitacao.json` comprovar capacidade superior).
2. Leia `cabecalho.tipo_objeto` e escolha a skill e o HTML obrigatório:

   | `tipo_objeto` | Siga | HTML obrigatório em `analise/` e em `tecnica.json.arquivos` |
   |---|---|---|
   | `manutencao` | [analisar-edital-manutencao](../../../../plugins/realmak/skills/analisar-edital-manutencao/SKILL.md) | `analise/analise-manutencao.html` (1º) e `analise/analise-manutencao-relatorio.html` (via `gerar_analise.py`) |
   | `fornecimento` | [analisar-edital-fornecimento](../../../../plugins/realmak/skills/analisar-edital-fornecimento/SKILL.md) | `analise/analise-fornecimento.html` (e `.xlsx`, via `gerar_fornecimento.py`) |
   | `misto` | Manutenção que inclui peças: só a de manutenção. Bens com contrato de manutenção no mesmo edital: as duas, num único `tecnica.json` com `tipo` do objeto de maior valor; os itens de bens em `itens[]` e o serviço em `escopo`, `equipe` e `sla` | Os HTMLs correspondentes ao `tipo` escolhido (e, se aplicáveis, os dois) |
   | `outro_servico` | A de manutenção, gravando `tipo: "manutencao"` e preenchendo os passos que fizerem sentido (escopo, equipe, SLA, conclusão); o que não se aplicar fica com lista vazia (`[]`) ou `"Não se aplica"` | `analise/analise-manutencao.html` (1º) e `analise/analise-manutencao-relatorio.html` (via `gerar_analise.py` — **obrigatório mesmo para obra/serviço sem carga mensal recorrente**) |
   | ausente ou `edital.json` sem texto | Confira o objeto no edital e decida pela tabela; diga a escolha em `conclusao.resumo` | O HTML correspondente ao `tipo` escolhido |

3. Leia o `SKILL.md` escolhido por inteiro e execute a análise completa (nunca limite a rodada apenas à herança da habilitação). É skill do realmak-plugin: siga o [AGENTS.md §7](../../AGENTS.md#skills-do-realmak-plugin) para onde ler os documentos e gravar as entregas (pasta do processo = `analise/`; nada na conversa). Em manutenção/`outro_servico`, monte `analise/dados-analise.json` e rode `python3 <pasta_skills>/analisar-edital-manutencao/scripts/gerar_analise.py analise/dados-analise.json analise`. Em fornecimento, monte `analise/dados-fornecimento.json` e rode `python3 <pasta_skills>/analisar-edital-fornecimento/scripts/gerar_fornecimento.py analise/dados-fornecimento.json analise`. Em reexecuções, atualize os dados e regenere os HTMLs.
4. Em `conclusao`, não cite a rodada, a herança da habilitação nem `empresa_avaliada`: a seção Habilitação já mostra quais empresas foram analisadas. A ressalva é uma frase curta (até ~200 caracteres) do que importa para executar, por exemplo "Dimensionamento de carga e SLA pendentes: anexos I a XIII do TR fora do acervo". Sem códigos internos nem nomes de arquivo; `score.py --validar` confere.
5. Grave `analise/tecnica.json` no [contrato do card](../../referencias/card/CONTRATO.md), com `arquivos` **obrigatório e não vazio** listando os HTMLs gerados pela skill (`analise/analise-fornecimento.html`; na manutenção/`outro_servico`, o painel `analise/analise-manutencao.html` primeiro e o relatório de impressão `analise/analise-manutencao-relatorio.html`) e as planilhas `.xlsx` geradas. Uma única `saida`.
6. Antes de encerrar, valide obrigatoriamente a pasta com `python3 <pasta_skills>/analisar-edital/scripts/validar_card.py analise` (e `score.py --validar`). Se faltar HTML no disco ou em `arquivos`, **gere e corrija antes de concluir** — nunca encerre com `arquivos: []`.

## Limites
- Não repita o que a análise do edital já traz; parta dela.
- Não decide participação nem preço.

Decisões: [referencias/DECISOES.md](referencias/DECISOES.md).
