---
name: analise-tecnica
description: Item `tecnica` (E2). Lê `cabecalho.tipo_objeto` de `analise/edital.json` e segue a skill certa — analisar-edital-manutencao ou analisar-edital-fornecimento — gravando `analise/tecnica.json`. Existe porque o fluxo não escolhe skill por campo de arquivo.
---

# Análise técnica

## Entradas
- `analise/edital.json` (item `edital`, E1): `cabecalho.tipo_objeto`, `atencao`, `habilitacao` (grupo `tecnica`).
- `analise/habilitacao.json` (item `habilitacao`, E2) e, quando necessário, os parciais em `analise/habilitacao/<alias>.json`: atestados, CATs e provas técnicas já validados.
- Pasta da licitação ([pasta-licitacao](../pasta-licitacao/SKILL.md)).
- Quando o objeto envolver **ar-condicionado, climatização ou gerador**: [referencias/DIRETRIZES-DIRECAO.md](../../referencias/DIRETRIZES-DIRECAO.md) (lido a partir da pasta de definição do agente).

## Passos
1. Leia `analise/habilitacao.json` (e os parciais aplicáveis). Defina explicitamente a empresa-alvo avaliada (`empresa_avaliada` em `analise/tecnica.json` — **obrigatório sempre, com ou sem escolha**, aceitando `realmak`, `aforca`, `nortfort`, `una` ou `sublime`) seguindo esta precedência:
   - **Com `dados.empresa_escolhida` no prompt** (`Empresa escolhida pelo usuário neste pedido (dados.empresa_escolhida): ...`): use **obrigatoriamente** a chave escolhida pelo usuário como `empresa_avaliada`, mesmo que não seja `habilitacao.json.mais_aderente`, e **nunca troque de empresa**.
   - **Sem `dados.empresa_escolhida`:** use `habilitacao.json.mais_aderente` (use a empresa padrão do cartão apenas como fallback se `habilitacao.json` estiver ausente ou sem `mais_aderente`).
   Herde explicitamente os atestados e CATs validados **dessa empresa** (`empresa_avaliada`) e nunca contradiga a habilitação (por exemplo, não afirme limite inferior de capacidade/TR quando uma CAT ou atestado validado em `habilitacao.json` comprovar capacidade superior). Se a empresa escolhida pelo usuário não fechar a habilitação, registre isso claramente como ressalva em `conclusao.ressalvas[]` e `conclusao.atencao[]` (em linguagem simples, sem bastidores da rodada nem códigos internos) e mantenha a avaliação para ela sem trocar de empresa.
2. Leia `cabecalho.tipo_objeto` e escolha a skill e o HTML obrigatório:

   | `tipo_objeto` | Siga | HTML obrigatório em `analise/` e em `tecnica.json.arquivos` |
   |---|---|---|
   | `manutencao` | [analisar-edital-manutencao](../../../../plugins/realmak/skills/analisar-edital-manutencao/SKILL.md) | `analise/analise-manutencao.html` (1º) e `analise/analise-manutencao-relatorio.html` (via `gerar_analise.py`) |
   | `fornecimento` | [analisar-edital-fornecimento](../../../../plugins/realmak/skills/analisar-edital-fornecimento/SKILL.md) | `analise/analise-fornecimento.html` (e `.xlsx`, via `gerar_fornecimento.py`) |
   | `misto` | Manutenção que inclui peças: só a de manutenção. Bens com contrato de manutenção no mesmo edital: as duas, num único `tecnica.json` com `tipo` do objeto de maior valor; os itens de bens em `itens[]` e o serviço em `escopo`, `equipe` e `sla` | Os HTMLs correspondentes ao `tipo` escolhido (e, se aplicáveis, os dois) |
   | `outro_servico` | A de manutenção, gravando `tipo: "manutencao"` e preenchendo os passos que fizerem sentido (escopo, equipe, SLA, conclusão); o que não se aplicar fica com lista vazia (`[]`) ou `"Não se aplica"` | `analise/analise-manutencao.html` (1º) e `analise/analise-manutencao-relatorio.html` (via `gerar_analise.py` — **obrigatório mesmo para obra/serviço sem carga mensal recorrente**) |
   | ausente ou `edital.json` sem texto | Confira o objeto no edital e decida pela tabela; diga a escolha em `conclusao.resumo` | O HTML correspondente ao `tipo` escolhido |

3. Leia o `SKILL.md` escolhido por inteiro e execute a análise completa (nunca limite a rodada apenas à herança da habilitação). É skill do realmak-plugin: siga o [AGENTS.md §7](../../AGENTS.md#skills-do-realmak-plugin) para onde ler os documentos e gravar as entregas (pasta do processo = `analise/`; nada na conversa). Em manutenção/`outro_servico`, monte `analise/dados-analise.json` e rode `python3 <pasta_skills>/analisar-edital-manutencao/scripts/gerar_analise.py analise/dados-analise.json analise`. Em fornecimento, monte `analise/dados-fornecimento.json` e rode `python3 <pasta_skills>/analisar-edital-fornecimento/scripts/gerar_fornecimento.py analise/dados-fornecimento.json analise`. Em reexecuções, atualize os dados e regenere os HTMLs.
4. **Diretrizes da direção (ar-condicionado, climatização ou gerador):** sempre que o objeto de manutenção envolver ar-condicionado, climatização ou gerador, leia [referencias/DIRETRIZES-DIRECAO.md](../../referencias/DIRETRIZES-DIRECAO.md) antes de fechar `analise/dados-analise.json` e `analise/tecnica.json`:
   - Inclua o bloco **"Diretrizes da direção"** na análise publicada:
     - Em `analise/dados-analise.json`, adicione em `dados_servico` o grupo `"Diretrizes da direção"` (ex.: `"E. Diretrizes da direção"` ou `"F. Diretrizes da direção"` — assim ele sai automaticamente na Tabela 1 de `analise-manutencao-relatorio.html`, em `analise-manutencao.md` e na aba "Dados do serviço" de `analise-manutencao.html`) com uma linha `[Campo, Informação, Onde consta]` para cada ponto de verificação da §1:
       - `Locais de execução` (cidades e distância até a capital);
       - `Peças` (preventiva inclui peças? verba separada? troca pela empresa? atenção a compressor);
       - `Garantia` (exige garantia ou seguro-garantia? valor);
       - `Combustível do gerador e gás de chiller` (quem fornece);
       - `Insumos do gerador (bateria)` (insumos exigidos e bateria);
       - `Interesse por tipo de serviço` (equipamento sigiloso, chiller, instalação/desinstalação — apenas observação, sem descartar o edital).
       Cada ponto de verificação deve começar explicitamente por **`atende`**, **`não atende`** ou **`não informado no edital`** (ex.: `"não atende — preventiva inclui troca integral de peças e compressores sem verba separada"` ou `"não informado no edital — TR não cita gerador nem chiller"`), sempre acompanhado de **página ou trecho** do edital/TR na coluna "Onde consta".
     - Em `analise/dados-analise.json`, inclua também um item `["Diretrizes da direção", "<resumo objetivo dos achados críticos e observação de interesse>"]` em `leitura_rapida`.
     - Em `analise/tecnica.json`, inclua em `conclusao.resumo` uma frase/bloco explícito começando por `Diretrizes da direção:` com o resumo dos pontos críticos e da observação de interesse (sem códigos internos nem nomes de arquivo), e leve os pontos de impacto operacional para `conclusao.atencao[]` / `conclusao.ressalvas[]`.
   - Use a equipe e produtividade de ar-condicionado (§2: lavagem 2 ajudantes = 10/dia, preventiva 1 dupla = até 15/dia, corretiva 1 técnico + 1 ajudante, mês = 21 dias; convivendo com a tática 8 da Luciene conforme o escopo da preventiva no edital) para checar ou estruturar premissas quando o órgão não trouxer memória própria, sem substituir a memória do órgão no cenário-base.
   - Os **preços de referência (§3)** servem apenas para comparação com o valor máximo do edital (aprofundados na precificação), nunca para formar preço. O **interesse por tipo de serviço (§4)** é apenas observação e **nunca** descarta o edital nem define `conclusao.viavel = "nao"`.
5. Em `conclusao`, não cite a rodada, a herança da habilitação nem `empresa_avaliada`: a seção Habilitação já mostra quais empresas foram analisadas.
   - `conclusao.atencao[]`: preencha um objeto `{"titulo": "", "o_que_fazer": "", "fonte": ""}` por ponto de atenção técnico:
     - `titulo`: obrigatório, frase curta, completa e natural (≤ 120 caracteres — **nunca corte palavra no meio**; ex.: `"Chiller de 120 TR acima do maior atestado (100 TR)"`).
     - `o_que_fazer`: frase curta (≤ 200 caracteres) com a ação prática (ex.: `"Conferir atestados no Cérebro ou somar atestados, se o edital permitir"`).
     - `fonte`: referência curta do edital/TR/minuta (ex.: `"TR 6.3"`).
   - `conclusao.ressalvas[]`: mantenha como lista de **strings** curtas alinhada a `conclusao.atencao[]` (usada pelo score, topo do card e cards antigos), mantendo a ressalva principal e mais útil na posição 0 (≤ 100 caracteres recomendada, máximo 200). Nunca grave objetos dentro de `conclusao.ressalvas[]`.
   - Em reexecuções, nunca copie `tecnica.json` de tarefa anterior sem atualizá-lo para este contrato vigente (`conclusao.atencao[]`, `conclusao.ressalvas[]` em strings e `entrega.prazo` separado de `entrega.vigencia`/`vigencia_fonte`).
   - Sem códigos internos nem nomes de arquivo em `resumo`, `ressalvas[]` ou `atencao[]`; `score.py --validar` e `validar_card.py` conferem.
   - Cada linha de `itens[]` (`atende`) e de `sla[]` (`viavel`) marcada `nao` ou `verificar` leva `motivo` (≤ 160 caracteres: o que falta, o que não foi confirmado ou o que o edital não diz) e `o_que_fazer` (≤ 200: a próxima ação), em linguagem simples ([contrato](../../referencias/card/CONTRATO.md)). `verificar` sem dizer a dúvida não serve a quem lê o card.
6. Em `entrega`, separe estritamente início de vigência:
   - `prazo`: **apenas o início do serviço ou prazo inicial de entrega** (ex.: `"10 dias após a assinatura"`, `"1º dia útil após divulgação no PNCP; ART em 10 dias, PMOC em 30 dias"`), **sem repetir a vigência** (`12 meses`, `60 meses`, `prorrogável` nunca entram em `entrega.prazo`).
   - `local` e `fonte`: local de execução/entrega e referência curta de início/local/geral.
   - `vigencia` (string curta ≤ 120 caracteres, ex.: `"12 meses, prorrogável até 60"`, coerente com `edital.json.vigencia`) e `vigencia_fonte` (referência curta do edital para a vigência, ex.: `"Edital 14.1"` / `"TR 9.2"`, reaproveitando `edital.json.vigencia.fonte` quando vier dele). Se o edital, TR e minuta forem omissos sobre vigência, deixe `vigencia` vazio `""` (ou `null`) — nunca invente.
7. Grave `analise/tecnica.json` no [contrato do card](../../referencias/card/CONTRATO.md), com `empresa_avaliada` **obrigatório** (alias efetivamente avaliado; o CRM separa o vigente por empresa por esse campo) e `arquivos` **obrigatório e não vazio** listando os HTMLs gerados pela skill com seus **nomes fixos** (sem sufixo de empresa: `analise/analise-fornecimento.html`; na manutenção/`outro_servico`, o painel `analise/analise-manutencao.html` primeiro e o relatório de impressão `analise/analise-manutencao-relatorio.html`) e as planilhas `.xlsx` geradas. Identifique o nome da empresa avaliada nos metadados/capa do arquivo de dados (`ident`) para ficar claro ao abrir o HTML. Uma única `saida`.
8. Antes de encerrar, valide obrigatoriamente a pasta com `python3 <pasta_skills>/analisar-edital/scripts/validar_card.py analise` (e `score.py --validar`). Se faltar HTML no disco ou em `arquivos`, se sobrar `{marcador}` não preenchido no HTML, ou se houver problema em `conclusao.atencao`, `conclusao.ressalvas` ou `entrega.vigencia`, **gere e corrija antes de concluir** — nunca encerre com `arquivos: []`.

## Limites
- Não repita o que a análise do edital já traz; parta dela.
- Não decide participação nem preço.

Decisões: [referencias/DECISOES.md](referencias/DECISOES.md).
