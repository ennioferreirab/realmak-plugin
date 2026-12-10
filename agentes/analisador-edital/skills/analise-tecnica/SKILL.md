---
name: analise-tecnica
description: Item `tecnica` (E2). Lê `cabecalho.tipo_objeto` de `analise/edital.json` e segue a skill certa — analisar-edital-manutencao ou analisar-edital-fornecimento — gravando `analise/tecnica.json`. Existe porque o fluxo não escolhe skill por campo de arquivo.
---

# Análise técnica

## Entradas
- `analise/edital.json` (item `edital`, E1): `cabecalho.tipo_objeto`, `atencao`, `habilitacao` (grupo `tecnica`).
- `analise/habilitacao.json` (item `habilitacao`, E2) e, quando necessário, os parciais em `analise/habilitacao/<alias>.json`: atestados, CATs e provas técnicas já validados.
- Pasta da licitação ([pasta-licitacao](../pasta-licitacao/SKILL.md)).
- Quando o objeto envolver **ar-condicionado, climatização ou gerador**: [referencias/DIRETRIZES-DIRECAO.md](../../referencias/DIRETRIZES-DIRECAO.md), seções 1 a 6 (lido a partir da pasta de definição do agente).
- Em toda licitação: `analise/edital.json.registro_precos` (seção 7 das diretrizes: registro de preços e adesão à ata).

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
4. **Diretrizes da direção (ar-condicionado, climatização ou gerador):** sempre que o objeto envolver ar-condicionado, climatização ou gerador, leia [referencias/DIRETRIZES-DIRECAO.md](../../referencias/DIRETRIZES-DIRECAO.md) antes de fechar `analise/dados-analise.json` e `analise/tecnica.json` e aplique os pontos do arquivo na análise:
   - Publique o bloco **"Diretrizes da direção"** em `analise/dados-analise.json` (grupo `"Diretrizes da direção"` em `dados_servico` com os achados e a página/trecho do edital/TR, mais item em `leitura_rapida`, saindo automaticamente nos HTMLs e no Markdown publicados) e registre o resumo objetivo em `analise/tecnica.json` (`conclusao.resumo` e pontos críticos em `conclusao.atencao[]` / `conclusao.ressalvas[]`).
   - Os preços de referência servem apenas para comparar com o valor do edital (nunca para formar o preço da proposta, que continua vindo da base de custos), e as diretrizes **não são regra de corte** (nunca descartam o edital nem definem `conclusao.viavel = "nao"` por si sós).
5. **Registro de preços (toda licitação, seção 7 das diretrizes):** leve `analise/edital.json.registro_precos.resumo` ao relatório publicado, com a fonte: em manutenção/`outro_servico`, o item `["Registro de preços", "<resumo>"]` em `leitura_rapida` de `analise/dados-analise.json`; em fornecimento, `ident.registro_precos` de `analise/dados-fornecimento.json`. Quando não for registro de preços, a linha diz isso (ex.: "Não é registro de preços: contratação por contrato de 12 meses (Edital 1.1, p. 1)."). Sem `registro_precos` no edital, leia o edital e responda do mesmo modo. Escreva por extenso, nunca a sigla. Não muda `conclusao.viavel`.
6. Em `conclusao`, não cite a rodada, a herança da habilitação nem `empresa_avaliada`: a seção Habilitação já mostra quais empresas foram analisadas.
   - `conclusao.atencao[]`: preencha um objeto `{"titulo": "", "o_que_fazer": "", "fonte": ""}` por ponto de atenção técnico:
     - `titulo`: obrigatório, frase curta, completa e natural (≤ 120 caracteres — **nunca corte palavra no meio**; ex.: `"Chiller de 120 TR acima do maior atestado (100 TR)"`).
     - `o_que_fazer`: frase curta (≤ 200 caracteres) com a ação prática (ex.: `"Conferir atestados no Cérebro ou somar atestados, se o edital permitir"`).
     - `fonte`: referência curta do edital/TR/minuta (ex.: `"TR 6.3"`).
     - `ref` (opcional): o `id` da exigência de habilitação (`hab-NNN`) quando o ponto é a mesma pendência que já está na habilitação, como o credenciamento exigido ou a CAT. Com `ref`, escreva só o efeito técnico na execução, sem repetir o que juntar. Pendência só documental, como certidão, declaração ou ato societário, não vira ponto técnico.
   - `conclusao.ressalvas[]`: lista curta alinhada a `conclusao.atencao[]` (usada pelo score, topo do card e cards antigos), com a ressalva principal e mais útil na posição 0 (≤ 100 caracteres recomendada, máximo 200). A ressalva que vem de uma exigência da habilitação vai como `{"texto": "...", "ref": "hab-NNN"}`, com a mesma `ref` do ponto em `atencao[]`; as outras ficam em string. Todo ponto de `atencao[]` com `ref` tem a sua ressalva `{texto, ref}` com a mesma `ref`, e `validar_card.py` acusa a que faltar. Uma ressalva por pendência: não junte duas exigências (por exemplo, a CAT e o credenciamento) numa frase só. O card pula a ressalva com `ref` na linha da técnica, então prefira na posição 0 uma ressalva técnica sem `ref`, quando houver.
   - Em reexecuções, nunca copie `tecnica.json` de tarefa anterior sem atualizá-lo para este contrato vigente (`conclusao.atencao[]`, `conclusao.ressalvas[]` em strings ou `{texto, ref}` e `entrega.prazo` separado de `entrega.vigencia`/`vigencia_fonte`).
   - Sem códigos internos nem nomes de arquivo em `resumo`, `ressalvas[]` ou `atencao[]`; `score.py --validar` e `validar_card.py` conferem.
   - `conclusao.resumo` não nomeia as pendências de habilitação que `atencao[]` e `ressalvas[]` já apontam por `ref`: diga a contagem e o efeito na execução (ex.: "2 pendências de habilitação pesam na execução; ver pontos de atenção"). `validar_card.py` acusa a frase do resumo que traz a sigla ou o nome próprio do rótulo dessas pendências (CBMDF, CAT, Socomec).
   - Cada linha de `itens[]` (`atende`) e de `sla[]` (`viavel`) marcada `nao` ou `verificar` leva `motivo` (≤ 160 caracteres: o que falta, o que não foi confirmado ou o que o edital não diz) e `o_que_fazer` (≤ 200: a próxima ação), em linguagem simples ([contrato](../../referencias/card/CONTRATO.md)). `verificar` sem dizer a dúvida não serve a quem lê o card.
7. Em `entrega`, separe estritamente início de vigência:
   - `prazo`: **apenas o início do serviço ou prazo inicial de entrega** (ex.: `"10 dias após a assinatura"`, `"1º dia útil após divulgação no PNCP; ART em 10 dias, PMOC em 30 dias"`), **sem repetir a vigência** (`12 meses`, `60 meses`, `prorrogável` nunca entram em `entrega.prazo`).
   - `local` e `fonte`: local de execução/entrega e referência curta de início/local/geral.
   - `vigencia` (string curta ≤ 120 caracteres, ex.: `"12 meses, prorrogável até 60"`, coerente com `edital.json.vigencia`) e `vigencia_fonte` (referência curta do edital para a vigência, ex.: `"Edital 14.1"` / `"TR 9.2"`, reaproveitando `edital.json.vigencia.fonte` quando vier dele). Se o edital, TR e minuta forem omissos sobre vigência, deixe `vigencia` vazio `""` (ou `null`) — nunca invente.
8. Grave `analise/tecnica.json` no [contrato do card](../../referencias/card/CONTRATO.md), com `empresa_avaliada` **obrigatório** (alias efetivamente avaliado; o CRM separa o vigente por empresa por esse campo) e `arquivos` **obrigatório e não vazio** listando os HTMLs gerados pela skill com seus **nomes fixos** (sem sufixo de empresa: `analise/analise-fornecimento.html`; na manutenção/`outro_servico`, o painel `analise/analise-manutencao.html` primeiro e o relatório de impressão `analise/analise-manutencao-relatorio.html`) e as planilhas `.xlsx` geradas. Identifique o nome da empresa avaliada nos metadados/capa do arquivo de dados (`ident`) para ficar claro ao abrir o HTML. Uma única `saida`.
9. Antes de encerrar, valide obrigatoriamente a pasta com `python3 <pasta_skills>/analisar-edital/scripts/validar_card.py analise` (e `score.py --validar`). Se faltar HTML no disco ou em `arquivos`, se sobrar `{marcador}` não preenchido no HTML, ou se houver problema em `conclusao.atencao`, `conclusao.ressalvas` ou `entrega.vigencia`, **gere e corrija antes de concluir** — nunca encerre com `arquivos: []`.

## Limites
- Não repita o que a análise do edital já traz; parta dela.
- Não decide participação nem preço.

Decisões: [referencias/DECISOES.md](referencias/DECISOES.md).
