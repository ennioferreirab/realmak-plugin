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

**Base comum, da triagem à consolidação.** Rode `python3 /plugin-realmak/skills/analisar-habilitacao/scripts/calcular_ficha.py bases agents/analisador-edital`. Para card antigo siga a preparação em cerebro.md na triagem. Nunca derive o mínimo do inventário ou do resumo da empresa. Para cada grupo percentual, use o ID exato (inclusive sufixo), os tipos, a faixa e a unidade comuns. Rode `python3 /plugin-realmak/skills/analisar-habilitacao/scripts/calcular_ficha.py quantidades entrada.json agents/analisador-edital` e preserve o JSON integral em `calculos.json.quantidades`. Só envie o ID e dados complementares como prazo. Não fixe mínimo, base ou percentual por empresa. Grave a ressalva na prova e mantenha `verificar` quando a interpretação alterar o resultado. Não reutilize parciais com outra base.

**`triagem-cerebro`** (E1): para as 4 empresas ativas, `cerebro_ficha`; cruze cada exigência eliminatória de `edital.json` com a ficha e grave o mesmo `fontes/triagem_cerebro.json` de [cerebro.md](../../../../agentes/analisador-edital/referencias/cerebro.md) (`exigencias`, `empresas_alvo`, `pistas` com documentos e páginas da ficha). Quantidades e percentuais: `calcular_ficha.py quantidades`. Faça as chamadas `cerebro_ficha` das 4 empresas **na mesma resposta** (em paralelo), uma só vez e já enxutas: `secao` das que decidem a elegibilidade (`atestados` com `servico` do objeto e `limite` 15 a 20, `tecnico`, `financeiro`), sem a ficha inteira de cada empresa; se faltar um dado, uma segunda rodada paralela e dirigida (`secao`, `servico`). Depois escreva o JSON. Sem `cerebro_buscar_texto` nem `cerebro_buscar_fichas`; `cerebro_provar` só para uma prova decisiva por exigência eliminatória. Todas as empresas que a triagem indicar continuam sendo avaliadas (a segunda é estratégica). **Segunda empresa estável entre rodadas:** se `fontes/triagem_cerebro.json` de uma rodada anterior desta licitação já existe, leia `empresas_alvo` dele e mantenha as mesmas empresas, a não ser que a ficha de hoje mude uma exigência eliminatória (diga qual no `porque`); empresa indicada não sai, e empresa nova só entra com esse motivo.

**`pesquisa-habilitacao-<alias>`** (E2, T1): (1) monte a pauta comum de [SKILL.md](../SKILL.md#pauta-comum-de-pesquisa); (2) `cerebro_ficha` da empresa; (3) **toda** linha da pauta é classificada contra a ficha em `atende`, `falta`, `so_emitir`, `declaracao` ou `nao_responde`, com documento e página, e grava uma linha em `comparacao.json` (abaixo). Cada `habilitacao[]` do `edital.json` vira uma linha (desdobrada em `hab-NNN-NN` como no caminho atual), mais uma linha por declaração de `declaracoes[]` que seja documento a anexar, com `id` `decl-NN` (NN = posição em `declaracoes[]`, 1 a N; passo no portal, clicar ou marcar, nunca vira linha; nunca junte duas exigências numa linha). Use só ids do edital (`hab-NNN`, `hab-NNN-NN`, `decl-NN`); linha que não existe lá leva `rotulo`, `exigencia` e `fonte`. (4) Rode `calcular_ficha.py quantidades` e grave `fontes/habilitacao/<alias>/calculos.json` como `{"quantidades": <saída do script>}`; as certidões não precisam de conta à mão: grave `validade` na linha e o montador calcula. (5) Grave `candidatos.json` **só** com o que o T2 precisa abrir: a linha que a ficha não responde e a prova decisiva (atestado, CAT, balanço, ato) de cada eliminatória que a ficha responde; no máximo os documentos que decidem. Para pegar a `ref` de um documento, chame `cerebro_provar(empresa, documento)` nele: só os candidatos. A linha que a ficha responde por inteiro leva `candidatos: []` e, em `tentativas`, `{"via": "ficha", "consulta": "<seção e chave>", "resultado": "<o que a ficha mostra, com documento e página>"}`.

`comparacao.json`: `{"empresa": "<alias>", "data": "AAAA-MM-DD", "linhas": [{"id": "hab-005", "resultado": "atende|falta|so_emitir|declaracao|nao_responde", "documento": "doc-…", "pagina": 3, "valor": "o que a ficha mostra, em linguagem de negócio", "abrir": false}]}`. `abrir: true` = o T2 confere o original. `valor` diz o que o documento prova (órgão, data, quantidade), sem código `hab-NNN`, sem nome de arquivo, sem `doc-…` e sem número de cláusula. Campos opcionais que o montador usa (quanto mais a linha traz, menos o T2 escreve):

- `rotulo` (parte do rótulo da linha desdobrada, ex.: "contrato social"), `exigencia` e `fonte` da linha desdobrada;
- `documento_nome` (nome comum do documento para a linha `Cópias:`, ex.: "Contrato social consolidado (2023)") e `documentos[{documento, pagina, nome}]` para outros documentos da mesma linha;
- `curta` (prova curta até 110 caracteres), `validade` (AAAA-MM-DD da certidão) e `emitivel_na_hora`;
- **`pendencia`**: `{"tipo", "o_que", "onde", "quem", "ate"}` sempre que a linha só fecha depois de uma ação que ainda não foi feita. `tipo`: `consultar` (Cadin, CEIS, CNEP, SICAF a consultar), `visto` (visto do conselho a pedir), `prazo` (prazo a cumprir depois da sessão ou da assinatura), `condicionada` (declaração que promete algo que só existe depois, como escritório ou equipe), `decidir`, `terceiro`, ou `emitir`/`assinar` (certidão a emitir pela internet, declaração-modelo a assinar: continuam `atende`). **Linha com `consultar`, `visto`, `prazo`, `condicionada`, `decidir` ou `terceiro` nunca fica `atende`** (cautela, abaixo);
- `etapa_envio`, `momento` e `entrega`, só quando o edital diz algo diferente do padrão.

**Conferências que o modo ficha não pode pular** (a ficha mostra o registro, não a cláusula): (a) **conselho e UF**: confira o conselho e a UF que a cláusula escreve (ex.: "CREA-PR e/ou CFT") contra o registro da empresa e dos profissionais em `tecnico`; registro de outra UF não "basta": se a cláusula cita a UF do órgão, ou se dois trechos do edital divergem (TR e Anexo), a linha é `atende` com `nivel: "atencao"` (nunca sem nível quando o `motivo` registra divergência ou ressalva) e o `motivo` diz a divergência e o que falta (visto, registro antes do início); (b) **o mínimo mais exigente** entre edital, TR e Termo de Justificativas vale como risco; (c) **vínculo e data** do profissional na data da sessão; (d) **titular e CNPJ** do documento.

**`baixar-habilitacao-<alias>`**: o daemon baixa só os candidatos. Pouca coisa para baixar é o ganho.

**`habilitacao-<alias>`** (E2, T2): **o script monta o arquivo; o modelo só revisa e completa.** Não escreva `analise/habilitacao/<alias>.json` à mão, não rebusque no Cérebro, não leia o código dos scripts, o `CONTRATO.md` nem históricos de rodadas anteriores, e **não abra nem releia documento de linha com `abrir: false`** (o `valor` da comparação, com documento e página, já é a prova). Na pasta do agente (`agents/analisador-edital`):

1. `python3 /plugin-realmak/skills/analisar-habilitacao/scripts/montar_habilitacao.py <alias>` monta, a partir de `edital.json`, `comparacao.json`, `calculos.json` e `downloads.json`, **uma linha de saída por linha da pesquisa** (nunca funde), com rótulo, exigência, fonte, grupo, item, ordem, etapa, momento e entrega do edital, situação pelo resultado da pesquisa e pelas contas do script (`atende` só com `resultado: "atende"`; `parcial` quando o script devolve `parcial`, `indeterminado` ou `nao_provado`; `verificar` para `nao_responde`), prova com os links `Cópias:`, nível, ação, justificativa, parecer e `pendencias`. Grava também `cautela.json` e imprime as linhas que a cautela rebaixou, as linhas a revisar e os erros do validador.
2. Abra o original só das linhas `abrir: true` e das que o script listou em "revisar", o trecho que decide. Escreva **só o que o script não sabe** em `fontes/habilitacao/<alias>/revisao.json`: `{"empresa": {"aderencia", "resumo", "resultado", "parecer": [{rotulo, texto}], "perguntas_tecnico", "pesquisa_incompleta", "mais_aderente"}, "linhas": {"hab-013-01": {"situacao", "nivel", "motivo", "prova", "prova_itens", "prova_curta", "acao": {"o_que","quem","ate","tipo","onde"}, "justificativa": {...}}}}`. Em `revisao.json` a situação só pode ficar **igual ou mais restrita** que a calculada; subir `nao_responde` para `atende` exige `prova_original: {"documento": "doc-…", "pagina": N}`. `nao_atende` só com impedimento comprovado, dito no `motivo`. Corrija pelo erro que o script listar.
3. Rode o script de novo até sair `montagem: OK`. Ele já confere a cobertura do edital, a cautela e o validador da habilitação; não é preciso rodar `validar_card.py` nem `conferir_cobertura.py` à parte.

**Cautela (regra do script, não do modelo).** Linha com ação pendente nunca fica `atende`: consulta a fazer (Cadin, CEIS, CNEP, SICAF), visto do conselho a pedir, prazo a cumprir depois da sessão ou da assinatura, declaração condicionada a algo que só existe depois do contrato (escritório, base, equipe) e decisão ou terceiro por vir caem para `parcial` (a consulta ainda não feita, para `verificar`), mesmo que o `valor` ou o `motivo` diga o contrário. O script olha o campo `pendencia` da pesquisa e o texto da linha (`valor`, `motivo`, `prova_curta`, `acao.o_que`). Emitir certidão pela internet e assinar declaração-modelo seguem `atende` com `acao`. Linhas com níveis ou pendências diferentes ficam **separadas**; fundir linhas apaga pendência. `conferir_cobertura.py` repete a regra sobre o arquivo final.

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

`quantidades`: `{"exigencias": [{"id": "hab-012-01", "periodo_minimo_meses": 24}], "linhas": [{"documento": "doc-...", "contrato": "id do contrato", "tipo": "split", "quantidade": 50, "unidade": "un", "pagina": 3, "status": "verificado", "periodo": {"inicio": "2005-12-30", "fim": "2008-12-30"}, "titular_ok": true}]}` (para valor absoluto explícito no edital, sem percentual, informe `minimo`, `tipos` e `unidade`). Saída por exigência: `requerido`, `provado`, `saldo`, `conta`, `resultado` (`atende`, `parcial`, `indeterminado`, `nao_provado`), `parcelas`, `descartadas` (com motivo), `nao_lidos`, `meses`.

`certidoes`: `{"sessao": "AAAA-MM-DD", "linhas": [{"chave": "fgts", "documento": "doc-...", "validade": "AAAA-MM-DD", "emitivel_na_hora": true}]}`. Saída: `vigente`, `vence_antes_da_sessao` (ação `emitir`), `validade_nao_lida` ou `vencida_nao_emitivel_na_hora`.

`indices`: `{"operador": ">", "minimos": {"lg": 1, "lc": 1, "sg": 1}, "balancos": [{"exercicio": 2025, "documento": "doc-...", "pagina": 4, "ativo_circulante": 0, "passivo_circulante": 0, "realizavel_lp": 0, "exigivel_lp": 0, "ativo_total": 0, "patrimonio_liquido": 0, "capital_social": 0}], "capital_minimo": null, "pl_minimo": null}`. LG = (AC + RLP) / (PC + ELP); LC = AC / PC; SG = AT / (PC + ELP).
