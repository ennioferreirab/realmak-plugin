# Habilitação por ficha (caminho novo, desligado por padrão)

A habilitação parte da **ficha de habilitação** de cada empresa no Cérebro (`cerebro_ficha`) em vez de pesquisar documento por documento a cada edital. A leitura do edital não muda: as exigências vêm de `analise/edital.json`, lido pelo modelo forte. Nada aqui muda o contrato do card: as saídas (`candidatos.json`, `downloads.json`, `analise/habilitacao/<alias>.json`, `analise/habilitacao.json`) são as mesmas.

## 1. Qual caminho vale

No começo de cada item de habilitação (`triagem-cerebro`, `pesquisa-habilitacao-*`, `habilitacao-*`, `habilitacao`), rode na pasta da licitação:

```bash
python3 /plugin-realmak/skills/analisar-habilitacao/scripts/modo_ficha.py agents/analisador-edital
```

- `{"modo": "atual", ...}`: siga a skill como sempre e **ignore este arquivo**.
- `{"modo": "ficha", ...}`: siga as seções abaixo.

Ordem da chave: arquivo `agents/analisador-edital/habilitacao_modo.json` do card (teste), variável `REALMAK_HABILITACAO_MODO` do daemon, `modo-padrao.json` da skill (repositório, hoje `atual`). Só o Líder Realmak liga o padrão, por PR. Erro ao rodar o script vale `atual`. Em dúvida, `atual`.

## 2. O que a ficha entrega (ferramenta `cerebro_ficha`; formato do realmak-brain, DECISOES.md #39)

`cerebro_ficha(empresa, data, secao?, servico?, documento?, limite?, deslocamento?)` devolve o que a empresa **tem**, já medido, cada dado com `documento` (`doc-…`) e `pagina`. `data` é a da sessão (sem data, hoje): validade e vencimento das certidões são calculados nela. Seções: `atestados`, `tecnico`, `financeiro`, `certidoes`, `juridico`, mais `lacunas`.

- **Entrada do cálculo** (`calcular_ficha.py quantidades`): uma linha por entrada de `quantidades[]` de cada atestado: `documento`, `contrato` = `numero_contrato` (sem ele, `orgao|inicio|fim`), `tipo`, `quantidade`, `unidade`, `capacidade{valor,unidade}`, `pagina` = a primeira de `paginas`, `periodo`; atestado `sem_quantidade` entra com `quantidade: null` (vira `nao_lidos`). Copie só os tipos que a exigência pede.
- `atestados.itens[]`: `documento`, `orgao`, `periodo{inicio,fim}`, `numero_contrato`, `cat`, `art`, `objeto`, `quantidade_status` (`completa`, `parcial`, `sem_quantidade`) e `motivo_sem_quantidade`, `quantidades[]` por `tipo` com `unidade`, `capacidade{valor,unidade}`, `quantidade`, `paginas`, e `itens_sem_quantidade`. A ficha **não soma entre atestados** (cópias e adendos repetem o contrato): quem soma é `calcular_ficha.py`, que conta cada contrato e tipo uma vez. `atestados.maior_quantidade_por_tipo` é só pista. Paginar com `limite` (até 100) e `deslocamento`, ou filtrar com `servico` (texto ou id do tipo, ex.: `ar_condicionado`); `documento` traz todos os itens de um atestado.
- `tecnico`: responsáveis técnicos com registro e vigência, registro da PJ e dos profissionais no conselho com validade, acervo (CAT/CAO).
- `financeiro`: balanço por exercício (ativo, passivo, patrimônio líquido, receita, resultado) e `indices` LC, SG, LG. LG só é exato com o realizável a longo prazo; sem ele a ficha traz o declarado ou um `limite_inferior`: não decida só por ele (abra o balanço e grave o RLP).
- `certidoes[]`: uma por série vigente, com `emissao`, `validade_ate`, `situacao` (`vigente`, `vencida`, `validade não determinada`), `dias_para_vencer`.
- `juridico`: contrato social vigente (capital, sócios, administradores, CNAE), atos e modelos de declaração.

Campo `não verificado` nunca vira valor nem "não consta".

**De onde vem a ficha.** (1) `fontes/ficha/<alias>.json`, quando existir: ficha de teste entregue na pasta do card, no mesmo formato (nunca existe em análise real). (2) A ferramenta `cerebro_ficha`. Sem nenhuma das duas, caminho atual para essa empresa.

Regras de leitura da ficha:

- **Dado com documento e página** é prova da ficha. Cite documento e página em `prova` (as regras de redação de [SKILL.md](../SKILL.md) valem: sem nome de arquivo no texto, links só na linha `Cópias:`).
- **Atestado `sem_quantidade` ou `parcial`, balanço sem RLP, certidão com `validade não determinada`, seção em `lacunas`**: a ficha não responde. Vai para a abertura do original (seção 4). Nunca é "não tem".
- **Ausência** (a empresa não tem o documento) só vale como "falta" quando a ficha e uma busca dirigida (`cerebro_buscar_fichas` ou `cerebro_buscar_texto`) concordam.
- Ficha de uma empresa nunca serve a outra. Confira o CNPJ do documento.
- Sem a ferramenta, com erro, ficha vazia ou empresa sem ficha: **volte ao caminho atual para essa empresa** e diga em uma linha em `pesquisa_incompleta` por que a ficha não valeu. Nunca invente prova nem marque `atende` sem ficha.

## 3. Como cada item roda no modo ficha (procedimento enxuto)

A ficha **é** a pesquisa. No modo ficha **não se faz a varredura do caminho atual**: nada de `cerebro_buscar_fichas` nem `cerebro_buscar_texto` por exigência, de passadas de descoberta, de busca por CAT/atestado numerado nem de `cerebro_habilitacao`. As seções "Triagem por empresa e lote", "Onde procurar", "Arquivar e conferir os originais" e "Localização sem julgamento" de SKILL.md não valem aqui (valem as regras de classificação, conferência por cláusula, atestados, nível e saída do card). Uma busca dirigida só existe para uma linha que a ficha não responde (seção 2) e para provar a falta de um documento que a ficha também não lista.

**Chamadas à ficha (todas as etapas).** `cerebro_ficha(empresa, data da sessão)` **sem `secao`** devolve tudo de uma vez (listas longas vêm cortadas com o total); aprofunde só o que precisar, com `secao`, `servico` (filtro do objeto do edital, ex. `ar_condicionado`), `limite` (até 100) e `deslocamento`. Uma consulta por empresa e seção; não repita a mesma.

**`triagem-cerebro`** (E1): para as 4 empresas ativas, `cerebro_ficha`; cruze cada exigência eliminatória de `edital.json` com a ficha e grave o mesmo `fontes/triagem_cerebro.json` de [cerebro.md](../../../../agentes/analisador-edital/referencias/cerebro.md) (`exigencias`, `empresas_alvo`, `pistas` com documentos e páginas da ficha). Quantidades e percentuais: `calcular_ficha.py quantidades`. Faça as chamadas `cerebro_ficha` das 4 empresas **na mesma resposta** (em paralelo), uma só vez e já enxutas: `secao` das que decidem a elegibilidade (`atestados` com `servico` do objeto e `limite` 15 a 20, `tecnico`, `financeiro`), sem a ficha inteira de cada empresa; se faltar um dado, uma segunda rodada paralela e dirigida (`secao`, `servico`). Depois escreva o JSON. Sem `cerebro_buscar_texto` nem `cerebro_buscar_fichas`; `cerebro_provar` só para uma prova decisiva por exigência eliminatória. Todas as empresas que a triagem indicar continuam sendo avaliadas (a segunda é estratégica).

**`pesquisa-habilitacao-<alias>`** (E2, T1): (1) monte a pauta comum de [SKILL.md](../SKILL.md#pauta-comum-de-pesquisa); (2) `cerebro_ficha` da empresa; (3) **toda** linha da pauta (cada `habilitacao[]` do `edital.json`, desdobrada como no caminho atual em `hab-NNN-NN`, mais uma linha por declaração de `declaracoes[]` que seja documento a anexar, com `grupo_aviso: "declaracoes"`; passo no portal (clicar, marcar) nunca vira linha; nunca junte duas exigências numa linha) é classificada contra a ficha em `atende`, `falta`, `so_emitir` ou `nao_responde`, com documento e página; (4) grave `fontes/habilitacao/<alias>/comparacao.json` (abaixo) e rode `calcular_ficha.py` para quantidades, certidões e índices, gravando a saída em `calculos.json`; (5) grave `candidatos.json` **só** com o que o T2 precisa abrir: a linha que a ficha não responde e a prova decisiva (atestado, CAT, balanço, ato) de cada eliminatória que a ficha responde; no máximo os documentos que decidem. Para pegar a `ref` de um documento, chame `cerebro_provar(empresa, documento)` nele: só os candidatos. A linha que a ficha responde por inteiro leva `candidatos: []` e, em `tentativas`, `{"via": "ficha", "consulta": "<seção e chave>", "resultado": "<o que a ficha mostra, com documento e página>"}`.

`comparacao.json`: `{"empresa": "<alias>", "data": "AAAA-MM-DD", "linhas": [{"id": "hab-005", "resultado": "atende|falta|so_emitir|nao_responde", "documento": "doc-…", "pagina": 3, "valor": "o que a ficha mostra", "abrir": false}]}`. `abrir: true` = o T2 confere o original.

**Conferências que o modo ficha não pode pular** (a ficha mostra o registro, não a cláusula): (a) **conselho e UF**: confira o conselho e a UF que a cláusula escreve (ex.: "CREA-PR e/ou CFT") contra o registro da empresa e dos profissionais em `tecnico`; registro de outra UF não "basta": se a cláusula cita a UF do órgão, ou se dois trechos do edital divergem (TR e Anexo), a linha é `atende` com `nivel: "atencao"` (nunca sem nível quando o `motivo` registra divergência ou ressalva) e o `motivo` diz a divergência e o que falta (visto, registro antes do início); (b) **o mínimo mais exigente** entre edital, TR e Termo de Justificativas vale como risco; (c) **vínculo e data** do profissional na data da sessão; (d) **titular e CNPJ** do documento.

**`baixar-habilitacao-<alias>`**: o daemon baixa só os candidatos. Pouca coisa para baixar é o ganho.

**`habilitacao-<alias>`** (E2, T2): leia `comparacao.json`, `calculos.json` e `candidatos.json`; **não rebusque no Cérebro** e **não abra nem releia documento de linha com `abrir: false`** (o `valor` da comparação, com documento e página, já é a prova; cópia assinada e validade já estão nele). Abra só os originais das linhas com `abrir: true`, o trecho que decide. Monte a parcial no contrato de sempre copiando o formato de `agentes/analisador-edital/referencias/card/exemplo-v3/analise/habilitacao.json` (**não leia CONTRATO.md nem o código de `validar_card.py`**). Valide assim, de uma vez (o validador exige a pasta em `<x>/<y>/analise`): `V=/tmp/v-<alias>; rm -rf $V; mkdir -p $V/x/y/analise && cp analise/edital.json $V/x/y/analise/ && cp analise/habilitacao/<alias>.json $V/x/y/analise/habilitacao.json && python3 /plugin-realmak/skills/analisar-edital/scripts/validar_card.py $V/x/y/analise`; corrija o que listar sobre `habilitacao.json`. Antes de validar, confira a cobertura: `python3 /plugin-realmak/skills/analisar-habilitacao/scripts/conferir_cobertura.py analise <alias>` (lista a linha de `habilitacao[]` que ficou sem exigência: grave-a, mesmo que seja só emitir; avisa a declaração de `declaracoes[]` sem linha). Escreva a parcial uma vez, com todos os campos, e corrija pelo erro do validador. `situacao` segue a tabela de SKILL.md; o que o script devolve manda na conta: `atende` só com `resultado: "atende"`; `parcial` quando o script devolve `parcial` ou `indeterminado` com o original ainda por abrir; `nao_atende` só com impedimento comprovado. A conta aparece no `motivo`/`prova_itens` com as parcelas (documento, página, quantidade) e o mínimo.

**`habilitacao`** (consolidação): igual ao caminho atual. Regra que vale nos dois: avaliação de rodada anterior de empresa pulada pela triagem não entra (DECISOES.md #36).

## 4. Documento novo lido: grava de volta na ficha

Quando o original abrir um dado que a ficha não tinha (quantidade por tipo, período, CAT, RT, validade, credenciamento), anote em `fontes/habilitacao/<alias>/ficha_novos.json`:

```json
{"empresa": "realmak", "lido_em": "AAAA-MM-DD", "campos": [
  {"documento": "doc-...", "campo": "itens", "grupo_idx": 0, "tipo_equipamento": "split", "valor": 50, "unidade": "un", "pagina": 3, "trecho": "...", "origem": "analisador-edital"}
]}
```

Quando `cerebro_ficha_gravar` estiver no agente (confira em `ferramentas` de `agente.json`; entra só depois de o realmak-crm expor a ferramenta no daemon), grave cada dado com ela: `documento`, `item` (ou `descricao` de item novo), `quantidade`, `unidade`, `capacidade`, `pagina` e `trecho` literal (o servidor confere o trecho na página; erro 422 = trecho ou número fora da página, corrija e releia). **Em teste (card de teste, `habilitacao_modo.json` do card) só o arquivo local; nada vai ao Acervo.** O dado novo grava `verificado` só quando o trecho literal e a página foram conferidos no original.

## 5. Regras que não mudam

- A leitura do edital e o contexto do modelo forte não se enxugam nem se resumem.
- Nenhum `atende` sem documento e página de origem. `prova_curta`, `prova_itens`, `acao`, `nivel`, `nivel_falta` e demais campos seguem SKILL.md.
- Percentual e quantidade: sempre `calcular_ficha.py`. O mínimo mais exigente entre edital, TR e Termo de Justificativas vale como risco (regra de Atestados da skill).
- Todas as empresas indicadas pela triagem são avaliadas, cada uma com sua ficha.

## 6. Formatos do `calcular_ficha.py`

Linha com **equivalência em aberto** (ex.: "split VRF" que talvez não conte como VRF): `duvida: true` e `motivo_duvida`; ela não entra em `provado`, aparece em `com_duvida` e, se só com ela a conta fecha, o resultado é `parcial` (decisão do técnico), nunca `atende`.

`quantidades`: `{"exigencias": [{"id": "hab-012-01", "tipos": ["split", "janela"], "unidade": "un", "percentual": 50, "base": 352, "periodo_minimo_meses": 24}], "linhas": [{"documento": "doc-...", "contrato": "id do contrato", "tipo": "split", "quantidade": 50, "unidade": "un", "pagina": 3, "status": "verificado", "periodo": {"inicio": "2005-12-30", "fim": "2008-12-30"}, "titular_ok": true}]}` (ou `minimo` no lugar de `percentual` e `base`). Saída por exigência: `requerido`, `provado`, `saldo`, `conta`, `resultado` (`atende`, `parcial`, `indeterminado`, `nao_provado`), `parcelas`, `descartadas` (com motivo), `nao_lidos`, `meses`.

`certidoes`: `{"sessao": "AAAA-MM-DD", "linhas": [{"chave": "fgts", "documento": "doc-...", "validade": "AAAA-MM-DD", "emitivel_na_hora": true}]}`. Saída: `vigente`, `vence_antes_da_sessao` (ação `emitir`), `validade_nao_lida` ou `vencida_nao_emitivel_na_hora`.

`indices`: `{"operador": ">", "minimos": {"lg": 1, "lc": 1, "sg": 1}, "balancos": [{"exercicio": 2025, "documento": "doc-...", "pagina": 4, "ativo_circulante": 0, "passivo_circulante": 0, "realizavel_lp": 0, "exigivel_lp": 0, "ativo_total": 0, "patrimonio_liquido": 0, "capital_social": 0}], "capital_minimo": null, "pl_minimo": null}`. LG = (AC + RLP) / (PC + ELP); LC = AC / PC; SG = AT / (PC + ELP).
