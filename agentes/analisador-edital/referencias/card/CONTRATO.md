# Contrato do card (agente → card)

O card da licitação lê estes quatro arquivos, gravados pelos itens do fluxo em `licitacoes/<id>/agents/analisador-edital/analise/`. As skills do realmak-plugin não conhecem este contrato: o [AGENTS.md](../../AGENTS.md#skills-do-realmak-plugin) diz como o item o preenche a partir das entregas delas.

O agente grava em `licitacoes/<id>/agents/analisador-edital/analise/`. Toda lista pode vir vazia. `fonte` é o rótulo curto (`Edital 8.3`, `TR 9.15`). Datas `AAAA-MM-DD` ou `AAAA-MM-DDTHH:MM` (Brasília). Valores em reais, número.

`edital.json` (skill `analisar-edital`). O arquivo é a análise inteira e substitui o anterior no card: toda rodada, inclusive a refeita, grava todas as seções. `validar_card.py` recusa o arquivo sem `versao`, `gerado_em`, `cabecalho`, `atencao`, `prazos` ou `habilitacao`.

```json
{"versao": 1, "gerado_em": "AAAA-MM-DDTHH:MM",
 "cabecalho": {"modalidade": "", "orgao": "", "uasg": "", "objeto": "", "tipo_objeto": "manutencao|fornecimento|outro_servico|misto", "uf_execucao": ["DF"],
   "valor_estimado": 0, "valor_sigiloso": false, "valor_estimado_fonte": "", "valor_estimado_escopo": "global|lote|item",
   "criterio": "", "modo_disputa": "", "portal": "", "link": "",
   "portal_sessao": {"nome": "", "url": "", "id_no_portal": "", "fonte": "",
     "cadastro_previo": {"exige": true, "regra": "", "data_limite": "AAAA-MM-DD ou \"\"", "fonte": "", "url_cadastro": ""}}},
 "convocacao": {"modo": "separada|conjunta", "fonte": ""},
 "atencao": [{"titulo": "", "ponto": "", "gravidade": "muito_alta|alta|media|baixa", "fonte": "", "o_que_fazer": "",
   "situacao": "aberto|resolvido", "resolucao": "", "destino": {"tipo": "exigencia|precificacao|tecnica|edital|etapa", "ref": ""}}],
 "prazos": [{"prazo": "", "data": "", "fonte": "", "observacao": "", "grupo": "sessao|validade|contrato|outros", "momento": ""}],
 "registro_precos": {"e_registro_precos": true, "fonte": "", "adesao": "sim|nao|edital_nao_diz|null", "adesao_fonte": "",
   "limite_adesao": "", "limite_adesao_fonte": "", "vigencia_ata": "", "vigencia_ata_fonte": "", "resumo": ""},
 "visao_estrategica": [{"id": "", "pergunta": "", "situacao": "sem_alerta|atencao|nao_verificado|nao_se_aplica", "destaque": "", "resposta": "", "fonte": "", "exibir": true,
   "comparacao": {"edital": {"valor": 0, "unidade": "", "inclui": ""}, "referencia": {"valor": 0, "unidade": "", "inclui": ""}, "mesma_base": true, "vezes": null}}],
 "objeto_blocos": [{"texto": "", "valor_anual": 0, "ate": false, "fonte": ""}],
 "vigencia": {"tipo": "contrato|ata", "meses": 12, "prorrogavel_ate_meses": 60, "conta_a_partir_de": "assinatura", "texto": "", "fonte": "",
   "mecanismo_correcao": "reajuste_indice|repactuacao|ambos|omisso|vedado|null", "indice": "", "data_base_orcamento": ""},
 "habilitacao": [{"id": "", "rotulo": "", "grupo": "juridica|fiscal|trabalhista|economico_financeira|tecnica", "exigencia": "", "fonte": "", "observacao": ""}],
 "declaracoes": [{"declaracao": "", "tipo": "padrao|especifica", "fonte": ""}],
 "proposta": [{"topico": "", "texto": "", "fonte": ""}],
 "impugnacao": [{"restricao": "", "fundamento": "", "prazo": "", "fonte": "", "prazo_passou": false}],
 "perguntas_tecnico": [{"pergunta": "", "fonte": ""}],
 "avisos": [{"data": "", "tipo": "aviso|esclarecimento|impugnacao|retificacao", "resumo": "", "mudou": ""}],
 "avisos_consultados": true,
 "nao_lido": [{"arquivo": "", "motivo": ""}],
 "dados_essenciais": {"completo": true, "base": "", "faltam": [{"documento": "|null", "dado": "", "fonte": "", "impede": "", "pedir": "", "procurado": ""}]},
 "documentos": [{"arquivo": "", "origem": "plataforma|pncp|portal|anexo"}]}
```

`habilitacao.json` (skill `analisar-habilitacao`):
`exigencias[].validade`: data ISO ou texto curto, só para documento que vence. Em atestado, CAT, CAO, ART/TRT/RRT, ato constitutivo, cartão CNPJ, inscrição ou cadastro de contribuinte e declarações da própria empresa fica vazio (`""`): eles não têm prazo de validade e a falta de data não é pendência (Ennio, 26/11/2026).
Quando houver original de habilitação, `prova` diz qual documento é (em linguagem natural), a página, seção ou aba quando ajuda, o trecho curto que decide e o confronto com os dados aplicáveis à exigência (titular, datas, validade, exercício ou escopo). A mesma prova indica o endereço permanente da cópia na licitação, na linha final `Cópias: ...`. Sem leitura do original, a exigência documental fica `verificar` se não houver outra prova válida, com “Validação pendente” e a lacuna documental descrita. Uma cópia disponível permite download mesmo com a conferência pendente. O Odoo acrescenta `controle_validacao[]` à resposta da habilitação somente a partir do dossiê privado do usuário autenticado, sem anexá-lo ao JSON compartilhado. Cada registro vincula empresa, SHA-256 e exigência ao original. Inclui arquivo, localizador, trecho literal, parecer `confere|diverge|pendente`, conclusão ou motivo e modelo efetivo. O parecer do leitor não substitui a avaliação de habilitação.

**Prova em tópicos (14/12/2026).** `exigencias[].prova_itens` é opcional e aditivo: 2 a 4 objetos `{rotulo, texto}` (rótulo de até 40 caracteres, texto de uma frase). O card os mostra em "O que a IA achou no acervo" e, sem eles, usa as linhas `- Rótulo: texto` de `prova`. Com `nivel: "inabilita"` (recomendado em `atencao` com vários documentos), grave os tópicos e `prova` em linhas, uma por achado ou grupo de documentos, com `Cópias: ...` e os links sempre em linha própria ao final (o card corta desse ponto em diante no texto e tira os PDFs de lá). Nenhum dos dois começa com "Exigido: ...". Em análise gerada a partir de 14/12/2026 19h UTC, `validar_card.py` recusa, em `inabilita`, `prova` (sem as cópias) com mais de 260 caracteres num parágrafo só e sem `prova_itens`.

**Prova sem bastidor (14/12/2026).** `prova`, `prova_itens`, `prova_curta` e `motivo` são lidos pela analista. Neles não entram: bastidor de leitura ("OCR", "conferido na imagem", "imagem da página", "leitura visual", "no texto lido", "no texto indexado"), nome de arquivo com hash ou extensão (cite "atestado do Colégio Militar de Brasília (09/10/2015)" ou "CAT nº ..."), link `/brain/...` nem bloco literal de cabeçalho ou CNPJ. A conferência visual ou do OCR continua obrigatória e fica só no controle interno (`metodo_leitura`). Nome de arquivo e link existem apenas na última linha `Cópias: ...` da `prova`. Em análise gerada a partir de 14/12/2026 19h30 UTC, `validar_card.py` recusa o bastidor de leitura, o nome de arquivo terminado em hash e o link fora dessa linha.


Se houver diferença material na ordenação, indique em `mais_aderente` a primeira empresa, inclusive se a avaliação continuar indeterminada. Use `null` em empate material ou impedimento demonstrado em todas. Declare a situação em `resultado`. No card, `mais_aderente` vira a sugestão de empresa que disputa (`empresa_disputante`, origem `ia`). A escolha de uma pessoa (origem `manual`) não é sobrescrita por nova análise.

```json
{"versao": 1, "gerado_em": "", "mais_aderente": "aforca|realmak|una|nortfort|null", "resultado": "",
 "empresas": [{"empresa": "aforca|realmak|una|nortfort", "aderencia": "alta|media|baixa|nao_atende", "resumo": "",
   "parecer": [{"rotulo": "Fecha|Atenção|Decidem|Barra", "texto": ""}],
   "exigencias": [{"id": "", "rotulo": "", "risco_principal": false, "exigencia": "", "fonte": "", "situacao": "atende|parcial|nao_atende|verificar", "prova": "", "prova_itens": [{"rotulo": "", "texto": ""}], "prova_curta": "", "validade": "", "entrega": "",
    "depende_lance": false, "nivel": "inabilita|atencao|rotina", "grupo_aviso": "certidoes_rotina|declaracoes", "grupo": "juridica|fiscal|trabalhista|economico_financeira|tecnica", "etapa_envio": "sessao|proposta|habilitacao", "ordem_edital": 1, "item_edital": "", "bloqueia": false, "momento": "ate_convocacao|diligencia|contrato|orientacao", "risco_inabilitacao": false, "motivo_bloqueio": "", "motivo": "",
    "assinaturas": [{"nome": "", "papel": "", "pagina": 1, "local": "", "como_assinar": "", "assinado": true, "forma": "modelo|retornado", "conferencia": ""}],
    "acao": {"tipo": "emitir|consultar|localizar_prova|decidir", "onde": "", "o_que": "", "quem": "", "ate": ""}}],
   "pendencias": [{"ref": "hab-NNN"}, {"ref": null, "texto": "", "nivel": "inabilita|atencao|rotina"}]}],
 "emitiveis": [""], "perguntas_tecnico": [{"pergunta": "", "fonte": ""}],
 "pesquisa_incompleta": [{"empresa": "realmak", "motivo": "<tentativas e impacto>"}]}
```

### Campos opcionais da habilitação

O contrato segue na versão 1. Os campos são opcionais tanto no consolidado quanto nos parciais.

- `grupo` vem de `edital.json`, com o mesmo enum de `habilitacao[].grupo`, e agrupa as exigências no card.
- `motivo` resume em até 120 caracteres a lacuna documental ou o impedimento quando `situacao` for diferente de `atende`.
- `acao` indica uma providência concreta. Informe `o_que`, `quem` e `ate` em `AAAA-MM-DD` ou vazio se o prazo estiver em aberto. Com `acao`, o card exibe “Ação necessária” (inclusive em `atende`, quando falta só coletar). Sem ela, o card interpreta `atende` como “Comprovado”, `parcial` como “Ação necessária” e `nao_atende` ou `verificar` como “Não comprovado”. Veja o critério de `situacao` abaixo. `prova` permanece como evidência na coluna Prova.
- `pesquisa_incompleta` reúne por empresa, no topo do card, **somente** falhas reais de acesso, teto ou tempo que deixaram itens sem pesquisa suficiente numa empresa que deveria ter sido pesquisada. Empresas puladas de propósito na escolha de empresas em GE (ou em G1 no fluxo antigo) **não** entram em `pesquisa_incompleta`; ficam apenas em `empresas[]` com o resumo curto da consulta ao Cérebro, sem aviso. Informe o alias, o que ficou sem conferir e o impacto, em linguagem de quem lê o card: sem `hab-NNN`, sem id de documento e sem bastidor da busca (rodada, ferramenta, paginação, contagem de resultados). Preserve a marcação `cobertura[].estado: "falha"` e os dados de consulta para o G2. Em saídas antigas sem `pesquisa_incompleta`, o card usa os registros de cobertura com estado `falha`.

### Níveis e agrupamento das pendências

Combinado com o realmak-crm em 10/12/2026, pedido do Líder Realmak aprovado por Ennio. O registro está em `/data/OpenBot/Shared/realmak/2026-12-10-pendencias-unicas/CONTRATO.md`. Os campos são opcionais: a análise antiga sem eles continua válida e o card a mostra como antes. Nenhuma exigência sai da análise; o nível só ordena e agrupa o "a fazer", que é a exigência com `situacao` diferente de `atende` ou com `acao`.

- `empresas[].exigencias[].nivel`: grave em toda exigência a fazer, nos parciais e no consolidado. O valor diz o que acontece se a prova faltar na sessão.
  - `"inabilita"`: a falta tira a empresa e não se resolve com emissão pela internet. Exemplos: atestado, CAT ou CAO cujo conteúdo não cobre parcela ou quantitativo, ou de profissional sem o vínculo que o edital exige na sessão, ato societário que não existe ou não está registrado, registro no conselho inexistente, credenciamento ou autorização específica (CBMDF, fabricante), capital ou patrimônio mínimo.
  - `"atencao"`: pode gerar diligência ou depende de decisão. Exemplos: ressalva de balanço, ato societário ou registro que existe e falta juntar ou está desatualizado (pedir a certidão na Junta ou no órgão), escolha do RT, CAT de profissional fora do quadro quando o edital aceita membro da equipe, certidão que não se emite pela internet ou não sai a tempo.
  - `"rotina"`: certidões e consultas emitidas na internet (FGTS, falência, CNDT, federal, estadual, distrital ou municipal, CNPJ, sanções, SICAF) e declarações redigidas pela empresa.
- `empresas[].exigencias[].grupo_aviso`: obrigatório com `nivel: "rotina"` e só com ele.
  - `"certidoes_rotina"`: o card mostra uma linha por empresa, "Certidões de rotina: N a emitir/renovar", com a lista dentro. Certidão que vence antes da sessão, mas se renova pela internet, fica no grupo.
  - `"declaracoes"`: o card mostra uma linha "Declarações a gerar (N)", com a lista dentro.
  - A certidão que não dá para emitir ou renovar a tempo sai do grupo, com `atencao` ou `inabilita`, e aparece destacada.
- Ordem no card: `inabilita`, `atencao` e depois as linhas de rotina; dentro do nível, `ordem_edital`.
- **Identificador estável:** a pendência é a exigência de `id` `hab-NNN` (ou `hab-NNN-NN` no desdobramento da pauta), igual em todas as empresas e em todas as rodadas do mesmo card. Ao refazer `edital.json`, a análise reaproveita o `id` e o `rotulo` da rodada anterior para a mesma exigência e dá número novo só à exigência nova. Cada documento exigido continua como exigência própria; o nível não junta documentos diferentes numa linha. O `rotulo` também é igual para o mesmo `id`, porque a chave do checklist do card (`checklist_fazer`) vem dele. Cada `id` aparece uma vez por empresa.
- **Referência em vez de repetição:** quem cita a pendência fora da habilitação usa o `id`:
  - `edital.json` `atencao[].destino {tipo: "exigencia", ref}`;
  - `tecnica.json` `conclusao.atencao[].ref` e `conclusao.ressalvas[].ref` (opcionais);
  - `relatorio/topo.json` `motivos_nota[].ref` (opcional).
  O texto da pendência fica só na exigência.
- `empresas[].pendencias[]`: `{"ref": "hab-NNN"}` por pendência `inabilita` ou `atencao`, na ordem dos níveis. Pendência fora da pauta vai como `{"ref": null, "texto", "nivel"}`. A rotina não entra, porque o card a agrupa pelo `grupo_aviso`. Strings ficam só em análise antiga.
- `ultima_conferencia.ainda_pendentes_ref`: lista dos `id` ainda a fazer, ao lado de `ainda_pendentes` (legado).
- **Prosa sem número de pendências (0.25.0).** `empresas[].resumo`, `resultado`, `ultima_conferencia.resumo`, `tecnica.json` `conclusao.resumo`, todo texto de `precificacao.json` e de `relatorio/topo.json` e o `porque` do gestor não trazem contagem de pendências, em algarismo ou por extenso ("6 inabilitam", "9 a fazer", "quatro pendências"): só a tela conta, com a regra dela (checklist, depois do lance), e o número da prosa divergia. Digam o que decide pelo rótulo curto, uma vez, sem repetir a ação. `validar_card.py` e `score.py --validar` recusam.
- **Ato societário e registro público.** Ato constitutivo, contrato social, alterações, consolidação e registro em nome atualizado existem em registro público: prova não achada ou desatualizada é `atencao` (pedir a certidão ou a cópia). Só é `inabilita` quando o `motivo` prova que o ato exigido não existe ou não está registrado. Duas rodadas do mesmo edital dão o mesmo nível; o nível só muda com prova nova escrita no `motivo`.
- **Atestado e CAT de profissional fora do quadro (0.25.1).** A mesma prova dá a mesma conclusão em toda rodada. Confira em dois passos, nesta ordem:
  1. **Conteúdo.** A parcela exigida conta se está na CAT ou no atestado registrado nela ("CAT com registro de atestado"). Se alguma parcela ou quantitativo não aparece em nenhum dos dois, a situação é `parcial` e o nível é `inabilita`, com a parcela que falta no `motivo`.
  2. **Profissional.** Se é RT atual (certidão do conselho na data) ou do quadro com prova, a situação é `atende`. Se não é RT atual nem do quadro:
     - o edital aceita membro da equipe que participará do serviço ou não exige vínculo na habilitação (ex.: "em nome do(s) responsável(is) técnico(s) e/ou membros da equipe técnica que participarão do serviço"): `parcial`, nível `atencao`, `acao` de indicar o profissional e obter o compromisso dele de participar (e o vínculo na fase que o edital pedir);
     - o edital exige vínculo na data da sessão (quadro permanente, RT na certidão): `parcial`, nível `inabilita`, com a cláusula no `motivo`.

  O `motivo` diz o nome do profissional, que ele não é RT atual e a cláusula que decide. Ex.: "Ladislau e Moisés não são RT atual; o TR 9.41.1 aceita membro da equipe: falta o compromisso de participar".
- **Motivo obrigatório com nível (0.25.1).** Exigência a fazer com `nivel` `inabilita` ou `atencao` traz `motivo`, inclusive com `situacao: "atende"` e `acao`. `validar_card.py` recusa o motivo vazio e também recusa atestado ou CAT `atende` cuja `prova` diz que o profissional não é RT nem do quadro.
- `tecnica.json` `conclusao.ressalvas[]`: a ressalva que vem de uma exigência vai como `{"texto", "ref": "hab-NNN"}`, uma por pendência, com a mesma `ref` do ponto em `conclusao.atencao[]`; as outras continuam em string. Todo ponto de `atencao[]` com `ref` tem a ressalva correspondente com a mesma `ref` (`validar_card.py` confere). O score leva a `ref` da ressalva para o motivo da nota.
- `relatorio/topo.json` `motivos_nota[]`: o motivo que vem de uma exigência (contagem de uma só pendência que inabilita ou ressalva técnica com `ref`) leva a `ref`. `score.py --validar` acusa o motivo que repete uma ressalva com `ref` e não a traz.
- Item que depende do lance (`depende_lance: true`) leva `nivel: "atencao"`, sem grupo; `depende_lance` não muda.
- Texto corrido não repete a pendência (0.24.0): `tecnica.json` `conclusao.resumo` e `precificacao.json` `resumo` e `condicoes[].texto` apontam o Plano, sem nomear a pendência, sem número de pendências e sem `hab-NNN`. Risco do edital ligado a exigência não diz "inabilita" no título (o card mostra o nível), e exigência com risco no edital nunca é `rotina`. Declaração da própria empresa é `rotina`; a que depende de ato de outro (vistoria agendada, visto de servidor, terceiro) é `atencao`. `validar_card.py` confere os quatro pontos.
- O código fica só nos campos de referência (`id`, `destino.ref`, `ref`, `ainda_pendentes_ref`). `resumo`, `resultado`, `pendencias[].texto`, `motivo`, `acao.o_que` e `pesquisa_incompleta[].motivo` citam a exigência pelo rótulo, sem `hab-NNN` ou `hab-NNN-NN`. Vale também para todo texto de `precificacao.json` e `relatorio/topo.json` e para o `porque` do gestor: o card não retira esses códigos. `validar_card.py <analise/>` confere precificação, topo e habilitação.
- `validar_card.py` confere os valores, o código fora do texto, o grupo só com rotina, o que nunca é rotina, o `id` repetido e o rótulo divergente entre empresas. `--pendencias` mostra a contagem por nível e as linhas que o card vai exibir.

### Critério de `situacao` (fonte única)

Vale para `analisar-habilitacao`, `conferir-habilitacao` e `montagem-proposta`. "Habilitação não comprovada" só aparece quando não há como a empresa cumprir de verdade.

- `atende`: a empresa cumpre o requisito, inclusive quando falta só **coletar** (colher assinatura, emitir ou reemitir documento, confirmar vigência, juntar a prova do vínculo do RT que já é RT ou do quadro, preencher a proposta com o lance). Registre a providência em `acao`; o card mostra "Ação necessária" e conta o item como atendido.
- `parcial`: dúvida real de equivalência (ex.: o atestado talvez não cubra o objeto) ou atendimento que depende de terceiro, como a CAT de profissional que não é RT atual nem do quadro (ver "Atestado e CAT de profissional fora do quadro"). Motivo de coleta não é `parcial`.
- `nao_atende`: impedimento comprovado (a empresa não tem como cumprir).
- Itens com `etapa_envio: "proposta"` não entram na conta da habilitação.

### Critério de bloqueio da disputa (fonte única)

Esta seção é a fonte única de classificação de bloqueio para `analisar-habilitacao`, `conferir-habilitacao` e `montagem-proposta` (não duplicar em `analisar-edital*`, que apenas registra o momento de cobrança da exigência):

- **`bloqueia: true` (Bloqueia a disputa):** somente o que impede cadastrar a proposta e dar lance na sessão: empresa impedida/suspensa ou sem cadastro/credenciamento ativo no portal; proposta inicial sem preço aprovado ou fora do modelo exigido no cadastro; declarações obrigatórias marcadas no sistema no cadastro da proposta **somente** se houver fato comprovado que impeça declarar com veracidade (a falta de arquivo sozinha não bloqueia); garantia de proposta ou vistoria **obrigatória** não cumpridas antes da sessão; amostra/documento exigido junto com a proposta inicial.
- **`bloqueia: false` + `momento` + `risco_inabilitacao`:** todo o resto.
  - `momento`: `"ate_convocacao"` (habilitação a anexar quando convocado: certidões, declarações, assinatura do RT, vínculo do RT), `"diligencia"` (só se o pregoeiro pedir), `"contrato"` (etapa **Contrato e execução**, obrigações do vencedor: visto CREA de outro estado, garantia, ART, PMOC, credenciamento no fabricante) ou `"orientacao"` (dica "se acontecer X, faça Y"). Orientação e diligência levam o `etapa_envio` da etapa que pode originá-las (ex.: a diligência sobre a CAO fica em `"habilitacao"`), nunca na de contrato.
  - `risco_inabilitacao: true` quando, se não resolvido até o momento, leva à inabilitação (ex.: certidão de falência vencida na sessão, falta da assinatura do RT, vínculo sem prova).
- **`situacao: "atende"` nunca bloqueia** (`bloqueia: false`). Fim do "na dúvida, bloqueia": na dúvida, use `bloqueia: false`, `risco_inabilitacao: true` e `motivo_bloqueio` começando pelo momento + `"verificar (<item>)"`.
- **`motivo_bloqueio`** começa sempre pelo momento (`"Antes da sessão —"`, `"Na convocação —"`, `"Em diligência —"`, `"Orientação —"`, `"Antes do contrato —"`) e cita a cláusula do edital.
- **Sem duplicar ações:** nunca repetir a mesma ação em dois itens. Uma exigência só vira dois itens quando são ações distintas com conclusão própria (ex.: assinar declaração de indicação do RT × comprovar vínculo do RT). Vários arquivos da mesma ação usam o rótulo exato da exigência de `habilitacao.json` em `exigencia`.
- **Controle de fluxo do agente:** `bloqueia` de pergunta/execução do gestor (`GESTOR.md`, `AGENTS.md`) é controle de fluxo interno e nunca vai para `exigencias[].bloqueia`.

### Parciais de habilitação

A [pesquisa, aquisição e leitura](../habilitacao-aquisicao.md) geram os insumos de cada parcial. Estes insumos são operacionais e ficam fora do contrato v1 do card.

Cada `analise/habilitacao/<alias>.json` usa o mesmo envelope v1, com apenas a empresa do item, `mais_aderente: null` e uma avaliação por exigência do edital. Acrescente `cobertura[]` na raiz; a consolidação reúne os registros dos quatro parciais, preserva os campos por linha e reúne os motivos de pesquisa incompleta por alias sem duplicar.

```json
{"empresa":"realmak","exigencia":"<texto do edital>","fonte":"TR 8.3","eliminatoria":true,
 "estado":"prova_lida|vias_esgotadas|falha|pendente",
 "tentativas":[{"via":"cerebro_buscar_texto","consulta":"<termo ou identificador>","resultado":"<motivo, achado ou via esgotada>"}]}
```

`prova_lida` indica que a cópia foi aberta e confrontada, independentemente do parecer. `vias_esgotadas` exige registro das vias aplicáveis consultadas e mantém `verificar` se faltar prova. Use `falha` para erro, teto, tempo ou executor interrompido e `pendente` para etapa ainda não executada. Nem saída ausente nem lacuna documental vira `nao_atende` sem evidência de impedimento. A consolidação só altera a síntese e a indicação da mais aderente, preservando as provas e as lacunas. Use `atende` para prova aplicável conferida; `parcial` para dúvida de equivalência ou atendimento condicionado a ação demonstrável; `nao_atende` para impedimento comprovado; `verificar` se faltar prova, leitura ou cobertura. Para certidão emitível ou declaração a preparar, descreva o canal, a ação e o responsável sem afirmar que já existe documento válido.

Se o item da empresa não concluir nesta rodada, o daemon pode entregar a última avaliação válida (`empresas[]` não vazio) no parcial `analise/habilitacao/<alias>.json`, com `rodada_anterior: {avaliado_em, motivo}` na raiz. Preserve os pareceres, provas, ações e cobertura desse parcial. Inclua a empresa na avaliação de `mais_aderente` pelos mesmos critérios e indique em `empresas[].resultado` que a avaliação vem da rodada anterior, com a data quando disponível.

Somente para empresas cujo item não concluiu e que não têm avaliação válida entregue, recrie as linhas `verificar` a partir do edital, com grupo e lacuna documental. Em ambos os casos, registre a falha operacional da rodada atual em `pesquisa_incompleta`, sem substituir uma avaliação válida por uma lacuna.

### Campos da disposição v2 do card

Todos opcionais; análise antiga sem eles continua válida e o card trata a ausência (etapas separadas, ponto de atenção aberto, nenhum item "já pode adiantar"). Combinado com o realmak-crm em 28/11/2026. O script `analisar-edital/scripts/validar_card.py` confere estas regras (`python3 validar_card.py <pasta analise/>`; sai com 1 e lista o que corrigir).

- `edital.json.convocacao`: `{modo, fonte}`. `"separada"`: o pregoeiro pede primeiro a proposta ajustada e só depois de aceita pede a habilitação (ex.: Edital 8.1 e 10.1/10.3). `"conjunta"`: proposta e habilitação no mesmo pedido; o card junta as etapas 2 e 3. `fonte` é o item do edital. Sem base no edital, `null` (nunca inventar).
- `edital.json.atencao[]` (o que o card mostra em "Riscos do edital"):
  - `gravidade`: `"muito_alta"` (selo "Muito alto", acima de "Alta") quando algum local de atendimento só é acessado por barco ou aeronave, e nos casos que as instruções de Análise do grupo mandarem; `"alta"`, `"media"` ou `"baixa"` pelo efeito previsto no edital. Serviço fora de Brasília é `"media"` e limite de preço inexequível é `"baixa"` (`analisar-edital/references/avisos-do-grupo.md`).
  - `situacao`: `"aberto"` (pede ação ou decisão; padrão se ausente) ou `"resolvido"` (já atendido ou virou orientação).
  - `resolucao`: frase curta de até 160 caracteres, obrigatória quando resolvido (ex.: `"Atende: CAO de 1.140 TR"`).
  - `destino`: `{tipo, ref}`, obrigatório quando resolvido e recomendado nos abertos. `tipo` em `"exigencia"` (`ref` = `id` da exigência, o `hab-NNN` de `habilitacao[]`), `"etapa"` (`ref` = `"sessao"|"proposta"|"habilitacao"|"contrato"`), `"precificacao"`, `"tecnica"` ou `"edital"` (`ref` vazio; a tela vai à seção). O card mostra os abertos, recolhe os resolvidos ("Resolvidos · N") e liga cada um ao destino.
  - **Preenchimento da proposta e lance (regras eliminatórias):** alertas de erros no preenchimento da proposta ou do lance no portal que o edital trata como causa de desclassificação ou recusa entram aqui em `edital.json.atencao[]` (sem seção nova e sem campo novo), com `titulo` começando por `"Proposta e lance:"` (≤ 80 caracteres), `fonte` com a cláusula do edital/TR, `o_que_fazer` dizendo o que conferir ao preencher, `gravidade` pelo efeito, `situacao: "aberto"` e `destino: {"tipo": "edital", "ref": ""}`. Se o edital não trouxer regra eliminatória sobre o tema, não gerar alerta. Nunca entram como tarefa, exigência, item de checklist ou pendência em `habilitacao.json`, plano ou pacote.
- `habilitacao.json.empresas[].exigencias[].depende_lance` (booleano, padrão `false`): `true` no que depende do preço final (proposta ajustada, planilha de composição de custos, qualquer anexo com preço). O card mostra "Já pode adiantar" nos itens a fazer com `depende_lance` falso. O mesmo campo vai nos `itens[]` de `agents/montagem-proposta/indice-envio.json`, e o vínculo exigência↔arquivo segue pelo rótulo `exigencia`. A montagem e a conferência preservam o campo; item com `depende_lance: true` só confirma com o lance informado por uma pessoa (regra de `pendente: true` e motivo "Gerada com o preço de referência; refazer com o lance final", sem mudar).
- Sem micro-prazos (Ennio, 28/11/2026): `prazos[]` e o prazo de etapa trazem data só para a sessão e para prazos que o edital fixa em calendário. Depois da convocação não há prazo em horas no card: o texto vira momento, no campo opcional `prazos[].momento` (`"quando o pregoeiro pedir"`, `"quando a proposta for aceita"`), com `data` vazia. O prazo em horas, se existir, fica em `observacao` ou na `fonte`, nunca como prazo de etapa.
- Etapa 4 do card = **Contrato e execução** (`momento: "contrato"`): obrigações do vencedor depois do resultado. A orientação de diligência fica junto à etapa que pode originá-la (ver `momento`, acima).

### Pesquisa de peças

`fontes/pecas.json` contém `versao: 1`, `estado: "concluida"|"parcial"|"nao_se_aplica"`, `cotacoes_online` com a linha de oferta descrita em `tecnica.json` e `pendencias` com `item` e `motivo`. Cada oferta identifica a peça ou kit e preserva compatibilidade, embalagem e frete em `observacao`. Preço sem oferta confirmada fica em `pendencias` sem valor fictício. Se a análise técnica ainda não existir, extraia o escopo do edital/TR e use os identificadores dele; a precificação faz a correspondência. Peças sob demanda fora do lance ficam identificadas à parte em `pendencias` e não entram no custo recorrente. Registre em `estimativas[]` cada referência sem oferta confirmada com `item`, `preco_unit`, `unidade`, `base`, `data` se conhecida e `observacao`. A base identifica a faixa, o histórico ou o produto análogo. Use `cobertura` com `total`, `com_oferta`, `com_estimativa` e `sem_referencia`, contando cada item uma vez. A precificação usa as duas listas e declara a cobertura; o campo de ofertas mantém o formato atual. Aditivo (17/12/2026): `pecas[]` traz uma linha por peça com `grupo`, `peca`, `serve_em`, `quantidade`, `tipo` (`exata`, `parecida` ou `a_cotar`), `quem_paga` (`verba`, `mensalidade` ou `edital não diz`), `lojas[]` (`loja`, `preco`, `url` da página do produto, `como` = `página` ou `busca`, `data`, `frete` e `prazo_dias` quando a loja informa), `menor_preco`, `estimativa` (o preço do meio entre as lojas, ou a estimativa manual com `estimativa_base`) e `custo_posto` (preço mais impostos e frete, dividido pela embalagem); `data_pesquisa` e `observacao_pesquisa` completam. Quem grava é `cotacoes.py` da skill de cotação. O painel da análise lê `pecas`; peça sem loja entra como estimativa, sem alarde.

`tecnica.json` (`analisar-edital-manutencao` ou `analisar-edital-fornecimento`):

```json
{"versao": 1, "gerado_em": "", "tipo": "manutencao|fornecimento", "empresa_avaliada": "realmak|nortfort|aforca|una",
 "conclusao": {"viavel": "sim|com_ressalvas|nao", "resumo": "", "linhas": [{"rotulo": "", "texto": ""}], "ressalvas": ["", {"texto": "", "ref": "hab-NNN"}],
   "atencao": [{"titulo": "", "o_que_fazer": "", "fonte": ""}]},
 "itens": [{"item": "", "descricao": "", "quantidade": 0, "unidade": "", "exigencias": [""], "atende": "sim|nao|verificar", "motivo": "", "o_que_fazer": "", "fonte": ""}],
 "cotacoes_online": [{"item": "", "preco_unit": 0, "unidade": "", "fornecedor": "", "link": "", "data": "", "observacao": ""}],
 "escopo": [{"frente": "", "descricao": "", "fonte": ""}],
 "equipe": [{"funcao": "", "quantidade": 0, "jornada": "", "fonte": ""}],
 "sla": [{"indicador": "", "exigido": "", "viavel": "sim|nao|verificar", "motivo": "", "o_que_fazer": "", "fonte": ""}],
 "entrega": {"prazo": "", "local": "", "fonte": "", "vigencia": "", "vigencia_fonte": ""},
 "dimensionamento": {"carga_horas_mes": 0, "horas_disponiveis_mes": 0, "cobertura_pct": 0, "folga_pct": 0, "primeiro_ciclo": "", "pior_sla": ""},
 "arquivos": [{"rotulo": "", "caminho": ""}]}
```

**Por que está em dúvida ou não atende.** Toda linha de `itens[]` com `atende` ou de `sla[]` com `viavel` igual a `nao` ou `verificar` traz `motivo` e `o_que_fazer`; o card mostra os dois num balão sobre a situação, para quem não leu o edital.
- `motivo` (≤ 160 caracteres): uma frase dizendo o que falta à empresa, o que ainda não foi confirmado ou o que o edital deixa sem resposta. Não repita a exigência nem o nome do item.
- `o_que_fazer` (≤ 200 caracteres): uma frase com a próxima ação concreta e, se houver, a data limite.
- Linguagem simples, sem códigos internos nem nomes de arquivo; explique a sigla na primeira vez.
- Exemplo: `"motivo": "Não encontramos carta do fabricante, exigida junto com a proposta."`, `"o_que_fazer": "Pedir a carta à assistência autorizada antes da sessão."`
Com `sim`, deixe os dois vazios.

`itens` vale para fornecimento e para peças da manutenção; `escopo`, `equipe` e `sla` só para manutenção. `empresa_avaliada` (**obrigatório**, sempre com ou sem escolha manual) identifica o alias da empresa avaliada pela análise técnica (`realmak`, `aforca`, `nortfort`, `una` ou `sublime`): segue `dados.empresa_escolhida` quando informado pelo usuário, ou `habilitacao.mais_aderente` quando não houver escolha. O CRM usa esse campo junto com `precificacao.empresa_precificada` para controlar o vigente por empresa. `conclusao.resumo`, `conclusao.ressalvas[]` e `conclusao.atencao[]` não citam a rodada, a herança da habilitação nem `empresa_avaliada` (a seção Habilitação já mostra as empresas analisadas). `conclusao.ressalvas[]` permanece como lista curta (usada pelo score, topo do card e cards antigos; posição 0 = ressalva principal curta, recomendada até ~100 caracteres, máximo 200, sem códigos internos nem nomes de arquivo): string, ou `{"texto", "ref"}` quando a ressalva vem de uma exigência da habilitação (uma por pendência; `ref` = `id` `hab-NNN`). `conclusao.atencao[]` (opcional aditivo) lista os pontos de atenção técnicos em objetos `{"titulo", "o_que_fazer", "fonte", "ref"}` (`ref` opcional: o `id` `hab-NNN` quando o ponto é a mesma pendência da habilitação; o card liga em vez de repetir): `titulo` obrigatório (≤ 120 caracteres), `o_que_fazer` opcional em frase curta (≤ 200 caracteres) e `fonte` opcional com referência curta do edital (`TR 6.3`, `Edital 7.4`), sem códigos internos nem nomes de arquivo. Quando `conclusao.atencao[]` vier preenchida, a tela nova do card usa `atencao[]` e ignora `ressalvas[]`; sem ela, cada ressalva vira um ponto só com título — mantenha `conclusao.ressalvas[]` alinhado em strings. Em `entrega`, `prazo` traz **apenas o início do serviço ou prazo inicial de entrega** (ex.: `"10 dias após a assinatura"`, `"1º dia útil após divulgação no PNCP"`), **sem repetir a vigência**; `local` traz o local e `fonte` a referência de início/local/geral. Os campos planos opcionais `vigencia` (string curta ≤ 120 caracteres, ex.: `"12 meses, prorrogável até 60"`) e `vigencia_fonte` (referência curta opcional do edital para a vigência, ex.: `"Edital 14.1"` / `"TR 9.2"`) concentram **somente ali** a vigência do contrato/ata — reaproveite a fonte de `edital.json.vigencia` quando vier dele; se o edital for omisso, deixe vazio `""` ou `null` (nunca invente); sem `vigencia`, a linha "Vigência" some na tela. `cotacoes_online` é a pesquisa de preço por item na internet (preço real, link individual da oferta, data), que vinha do relatório antigo e passa a ser parte de `analisar-edital-fornecimento`.

`precificacao.json` (`precificar-proposta-exequibilidade`; preços de peças por `cotar-pecas-materiais-licitacoes`):

```json
{"versao": 1, "gerado_em": "", "empresa_precificada": "realmak|nortfort|aforca|una", "valor_estimado": 0,
 "custo_mensal": 0, "preco_mensal": 0, "preco_global": 0, "bdi_pct": 0, "margem_pct": 0,
 "exequivel": "sim|no_limite|nao", "resumo": "",
 "sensibilidade": [{"rotulo": "", "margem_pct": 0}], "condicoes": [{"id": "", "texto": ""}],
 "pecas_grupos": [{"rotulo": "", "itens": 0, "valor_anual": 0, "maximo_anual": 0, "situacao": ""}],
 "pecas_itens": [{"grupo": "", "item": "", "nome": "", "quantidade_anual": 0, "unidade": "", "maximo_edital": 0, "custo_unitario": 0, "origem": "conferido|anuncio|percentual|sem_preco", "link": "", "anuncios": [{"loja": "", "preco": 0, "link": ""}], "mediana": 0, "regra": "mediana|sem_anuncio"}],
 "vigencia_precificacao": {"meses_iniciais": 12, "prorrogavel_ate_meses": 60, "mecanismo": "", "indice_ou_cct": "", "data_base": "", "clausula": "", "base_fechamento": "", "recomendacao": "",
   "linhas": [{"rotulo": "Vigência|Reajuste", "destaque": "", "texto": ""}]},
 "cenarios": [{"nome": "", "preco_global": 0, "margem_pct": 0, "exequivel": "sim|no_limite|nao", "destaque": false}],
 "faixas_lance": [{"tipo": "teto|alvo|equilibrio", "rotulo": "", "preco_mensal": 0, "preco_global": 0, "desconto_teto_pct": 0, "lucro_mensal": 0, "margem_pct": 0, "nota_curta": "", "explicacao": ""}],
 "componentes": [{"componente": "mao_de_obra|operacao|pecas|tributos|margem", "valor_mensal": 0, "fonte": "", "resumo": ""}],
 "cidades_atendidas": {"origem": "", "itens": [{"cidade": "", "uf": "", "km": 0}], "km_ida_volta_total": 0, "combustivel_estimado": 0},
 "cotacoes_online": [{"item": "", "preco_unit": 0, "unidade": "", "fornecedor": "", "link": "", "data": "", "observacao": ""}],
 "arquivos": [{"rotulo": "", "caminho": ""}]}
```

Em `precificacao.json`, `tributos_pct` e `margem_minima_pct` opcionais registram os pontos percentuais efetivamente usados no cenário-base, e `margem_pct` fica com a margem calculada. O score lê `tributos_pct` e `margem_pct` e só identifica como hipótese a alíquota padrão utilizada por falta de dado; a margem mínima ele lê do arquivo do grupo (`assets/parametros-grupo.json` da skill `precificar-proposta-exequibilidade`), e `margem_minima_pct` deve repetir esse valor, que o card mostra. Na ausência de alíquota explícita, o score pode calculá-la com o componente mensal de tributos e o preço mensal do mesmo cenário-base.

**Sem piso seguro** (aditivo, 0.54.0; Ennio, 18/12/2026): a precificação nova não grava `piso_sugerido`, não grava a faixa `faixas_lance[].tipo = "piso_seguro"` nem o cenário "Margem mínima"; ficam teto, preço-alvo e zero a zero (`equilibrio`). Análise antiga que os traz continua válida (o validador aceita; o card, o painel, o relatório e a planilha não os mostram). A margem mínima (`margem_minima_pct`, do parâmetro do grupo; hoje 3) só mede se o preço-alvo dá lucro. O limite de inexequibilidade do edital (75% ou 50% do orçado) continua como aviso, não como faixa.

`exequivel`, no principal e em cada cenário, sai sempre da regra (`classificar`, de `aplicar_pedido.py`): preço acima do orçado é `nao` (com `exequivel_motivo: "acima do valor orçado"`); depois, `margem_pct` contra a margem mínima do grupo (negativa: `nao`; abaixo da mínima: `no_limite`; senão `sim`). O que foi escrito na precificação é regravado pelo item `selo-preco` do fluxo, que roda em toda rodada, e pelo score. Sem `margem_pct`, o item fica sem rótulo, salvo se o teto reprovar. Preço abaixo do limite de 75% ou 50% só gera aviso.

**Lance que soma a verba de peças** (opcional e aditivo; desde 0.48.0): quando `edital.json.cabecalho.unidade_lance.inclui_pecas` é `true`, a precificação grava `lance_inclui_pecas: true` e os campos de preço (`preco_mensal`, `preco_global`, `custo_mensal`, `tributos_pct`, `margem_pct`, `valor_estimado_disputado`, `faixas_lance[]`, `cenarios[]`) são do **lance total** (serviços + verba de peças), o mesmo valor que o analista digita no sistema do órgão. A parte de serviços e a da verba ficam em dois blocos de detalhe:

```json
"lance_inclui_pecas": true,
"servicos": {"preco_mensal": 117337.03, "preco_global": 1408044.36, "custo_mensal": 64607.36, "tributos_pct": 22.5, "margem_pct": 22.44, "teto_mensal": 147001.73},
"pecas_no_lance": {"preco_mensal": 52713.71, "preco_global": 632564.51, "custo_mensal": 60205.0, "tributos_pct": 28.54, "fonte": "TR 9.6 e 9.7"}
```

`preco_mensal`, `preco_global` e `custo_mensal` do arquivo são a soma dos dois blocos (a verba toda usada ao custo de varejo cotado); `tributos_pct` é a média ponderada pelo preço. `margem_pct` é a margem do lance total. A tela do card que lê só os campos de antes passa a mostrar o lance e a margem certos sem mudança; `servicos` e `pecas_no_lance` são detalhe que a tela pode mostrar. `validar_card.py` confere a soma, o teto e as faixas, e recusa texto que diga que a verba fica fora do lance. Com `premissa_decisiva: true`, `margem_premissa_pct` (margem do lance total com o dado não confirmado no valor esperado) é obrigatória e não pode repetir a margem de um teste da `sensibilidade` (estresse não é premissa; o score tira parte dos pontos pelos testes que ficam abaixo da mínima).

**Peças item a item** (`pecas_itens`, opcional): é a tabela de peças do card. Definições na skill de precificação; `validar_card.py` confere a origem, os números e a soma por grupo. **Custo pela mediana** (opcional e aditivo; desde 0.50.0): `anuncios[]` (até 3, `{loja, preco, link}`, preço por unidade do item do edital), `mediana` (o preço do meio; com 2 anúncios, a média) e `regra` (`mediana` ou `sem_anuncio`). Com 2 ou mais anúncios a `mediana` é obrigatória e o `custo_unitario` parte dela (mediana mais 5% de frete e perdas, até +25% com impostos); anúncio acima de 2× o máximo só entra com `conferencia`. `regra: "sem_anuncio"` exige `custo_unitario` = `maximo_edital` × 1,05. Em `pecas_grupos[]`, `regra: "fora_da_lista"` exige `valor_anual` = `maximo_anual` × 1,05 (a verba do edital mais 5%, sem custo de administração). Análise antiga sem esses campos continua válida. Item com `custo_unitario` acima de 2× o `maximo_edital` leva `conferencia: {pesquisado_de_novo, mesmo_produto, mesma_unidade, base}` (a peça foi pesquisada de novo e o produto e a unidade batem com os do edital); sem ela o validador recusa. Sem o campo, o card mostra só os grupos. `condicoes[]`, `sensibilidade[]`, `resumo` e `recomendacao` são registro da rodada e não aparecem na Precificação do card (`resumo` só quando não há faixa de lance nem cenário).

**Faixas de lance** (opcionais e aditivas; `cenarios[]` continua como antes, e análise sem elas segue válida). `faixas_lance` (até 4, um por `tipo`) responde por quanto ofertar, com o custo do cenário-base. `rotulo` até 28 caracteres; `nota_curta` opcional com até 3 palavras; `explicacao` obrigatória (tooltip), até 220 caracteres. `desconto_teto_pct` é omitido sem teto (orçamento sigiloso) ou com preço acima dele, e a faixa `teto` é omitida sem teto. Definições: skill [precificar-proposta-exequibilidade](../../../../plugins/realmak/skills/precificar-proposta-exequibilidade/SKILL.md#faixas-de-lance). `validar_card.py` confere. No pedido de precificação, `aplicar_pedido.py` recalcula a lista quando já existe (não a cria em análise antiga).

**Testes de risco (saíram em 15/12/2026).** `testes_risco` não é mais gravado; o validador e o card aceitam análise antiga que o traz, e um pedido de precificação sobre ela o remove.

**Como o preço foi calculado** (`componentes[]`): uma linha por parcela (`mao_de_obra`, `operacao`, `pecas`, `tributos`, `margem`), com `valor_mensal`, `fonte` e `resumo` opcional de até 140 caracteres, em linguagem do usuário, dizendo o que entrou na parcela. A tela usa `resumo` e, sem ele, `fonte`.

**Cidades atendidas** (`cidades_atendidas`, opcional): só com duas ou mais cidades. `origem` é a capital do estado onde o serviço é prestado; `km`, a distância por estrada só de ida (`null` sem rota: a tela mostra "acesso a verificar"); `km_ida_volta_total`, a soma de ida e volta a cada cidade; `combustivel_estimado`, pelos `parametros` da base (`preco_litro` ÷ `km_por_litro`). Quem grava é `scripts/cidades_atendidas.py`, da skill de precificação.

**Teto:** compara o `preco_global` com `valor_estimado_disputado`, ou com `valor_estimado` quando a disputa é do objeto inteiro; na disputa de parte sem o orçado dela, com `edital.json.cabecalho.valor_estimado` (acima do total, passa de qualquer parte). Preço igual ao orçado não passa. Com `cabecalho.valor_sigiloso: true` ou sem orçado, não há teto.

**Piso de exequibilidade sobre o valor orçado** (campos opcionais de `precificacao.json`; a regra é `avaliar_piso`, de `aplicar_pedido.py`, e o score usa a mesma):

- `valor_estimado_disputado`: orçado só dos itens ou lotes que a empresa disputa, no mesmo período do `preco_global`. É com ele que o piso compara; sem ele, compara com `valor_estimado` apenas quando a disputa é do objeto inteiro.
- `escopo_parcial: true`: o `preco_global` cobre só parte do objeto. Sem o orçado da parte (e também quando `edital.json.cabecalho.criterio` julga por item, lote ou grupo que não seja único), o piso não reprova: vira aviso.
- `julgamento_por_preco: false`: não há disputa de preço (credenciamento, preço fixado pelo órgão). O piso não se aplica.
- `equipe_base`: `"local"`, obrigatório no serviço fora do DF. O custo-base não leva viagem desde Brasília; a equipe saindo de lá é só um item de `cenarios[]` (`analisar-edital/references/avisos-do-grupo.md`).
- `servico_engenharia`: `true` para obra ou serviço que o certame chama de engenharia, com limite de 75% do orçado (Lei 14.133/2021, art. 59, §4º); `false` para bens e serviços em geral, com limite de 50% (IN Seges/ME 73/2022, art. 34). Abaixo do limite é aviso, e nunca torna o preço `nao`. Sem o campo, vale `cabecalho.tipo_objeto` (`manutencao` é engenharia, `fornecimento` não); quando não dá para saber, abaixo de 75% vira aviso.

### Pedido de precificação

Quando o analista pede uma nova precificação no card, o daemon passa o pedido no prompt do item `precificacao` ("Pedido de precificação do usuário (JSON): {...}") e/ou grava `fontes/pedido_precificacao.json` na pasta do agente antes da rodada parcial (`precificacao` e `score`), removendo o arquivo nas rodadas sem pedido; a skill grava o JSON do prompt nesse arquivo para o script. Percentuais em pontos percentuais, valores em reais:

```json
{"modo": "preco|desconto|margem|premissas", "preco_mensal": 0, "desconto_pct": 0, "margem_pct": 0,
 "premissas": {"folha_pct": 0, "pecas_fator": 1, "tributos_pct": 0, "margem_pct": 0},
 "atualizar_planilha": false, "gerar_proposta": false, "buscar_cotacoes": false,
 "recado": "", "pedido_por": 0, "pedido_em": "AAAA-MM-DDTHH:MM:SS"}
```

Só o campo do `modo` é obrigatório (`premissas` aceita qualquer subconjunto; `folha_pct` é a variação sobre a folha atual e `pecas_fator` é multiplicador). Em `precificacao.json` voltam, além do contrato acima: `pedido` (eco do pedido), `preco_anterior` (`preco_mensal`, `preco_global`, `margem_pct`), `avisos_pedido[]` (textos) e, em `cenarios[]`, `preco_mensal` e `origem` opcionais: `"pedido"` marca o cenário do pedido (o card mostra "pedido seu"), `"anterior"` o `Preço-alvo anterior`; sem `origem` é cenário da IA. Saídas antigas continuam válidas.

Em `tecnica.json` e `precificacao.json`, `premissa_decisiva` (booleano opcional) indica que a conclusão-base ainda depende de hipótese que muda equipe ou recomendação ou, em `precificacao.json`, de custo ou insumo sem cotação ou comprovação que, sozinho e dentro da faixa testada, leva a margem do lance, no valor esperado, para abaixo da margem mínima do grupo ou muda a decisão de disputar ou o lance. Teste de estresse (±20%, todos os custos sobem, uma pessoa a mais) e o que o preço já cobre não são premissa decisiva: ficam em `sensibilidade`. Marque `true` somente se a hipótese ainda afetar a conclusão publicada. Junto com `true`, grave `premissa_motivo` (texto, até 90 caracteres, sem código nem nome de arquivo): o que falta confirmar e o efeito, ex.: `"Salário do operador sem base: a R$ 3.500, a margem cai a 3,7%"`; é o que o "Por quê?" da nota mostra. Não marque por detalhe omitido quando o órgão declarou o regime (visitas, atividades, prazo de atendimento): isso é sensibilidade. Cite a hipótese, a faixa e a lacuna no resumo e mantenha o seu efeito em cenário alternativo. O score trata essa dimensão como inconclusiva, salvo se houver prejuízo até no cenário mais favorável, cobrando o máximo do edital (nota 1). Saídas antigas continuam válidas.

Acréscimos:

- `cotacoes_online[]`: uma linha por oferta usada; `item` é o de `itens[].item`; `observacao` leva condição comercial, frete, embalagem, "BASE DE CUSTO … compatibilidade não confirmada" e referência de compra pública. Em `tecnica.json`, fornecimento; em `precificacao.json`, peças da manutenção.
- `dimensionamento` (só manutenção): os números que o script da skill imprimiu (carga, horas disponíveis, cobertura, folga), mais o primeiro ciclo e o pior SLA em texto. Desconhecido é `null`.
- `arquivos[]` (`tecnica.json` e `precificacao.json`): entregas da skill para o analista abrir pelo card, `caminho` relativo à pasta do agente (`analise/…`). O daemon publica à vista os `.html` e as planilhas `.xlsx`; ignora o resto, caminho com `..` e arquivo fora da pasta. Em **`tecnica.json`**, `arquivos[]` é **obrigatório e não pode vir vazio**, e cada arquivo listado deve existir no disco (arquivo regular, tamanho > 0, dentro da pasta do agente). Os HTMLs mantêm **sempre os nomes fixos** abaixo (sem sufixo de empresa; o CRM separa o vigente por empresa usando `tecnica.json.empresa_avaliada` e `precificacao.json.empresa_precificada`):
  - `tipo: "manutencao"` (inclui `outro_servico`/obra): deve listar `analise/analise-manutencao.html` (primeiro, painel cujo script vem do `painel.py` da skill) e `analise/analise-manutencao-relatorio.html` (relatório para impressão), gerados por `gerar_analise.py`.
  - `tipo: "fornecimento"`: deve listar `analise/analise-fornecimento.html` (gerado por `gerar_fornecimento.py`, com `analise/analise-fornecimento.xlsx` quando gerada).
  - Em **`precificacao.json`**, as planilhas `.xlsx` têm nome livre com sufixo da empresa (recomendado `analise/proposta-<empresa>.xlsx`) e devem ser sempre listadas em `arquivos[]`.
  - O validador `validar_card.py` e o daemon barram `tecnica.json` sem os HTMLs obrigatórios listados e presentes no disco ou sem `empresa_avaliada`, e `precificacao.json` sem `empresa_precificada`.

Exemplo dos quatro arquivos: [exemplo/analise/](exemplo/analise/).

### Empresa escolhida pelo usuário (`dados.empresa_escolhida`)

Quando o analista refaz uma ou mais partes da análise escolhendo uma empresa específica no card, o daemon envia `dados.empresa_escolhida` (chave minúscula aceita: `realmak`, `aforca`, `nortfort`, `una`, `sublime`; o card oferece as que têm itens de habilitação no `fluxo.json`: `realmak`, `aforca`, `nortfort`, `una`) **somente no prompt** (não há arquivo em `fontes/`). A escolha do usuário vence a escolha do gestor (G2). **Sem `dados.empresa_escolhida`, nada muda.**

- **Prompt de todos os itens da rodada** (logo após `"Empresa deste cartão: ..."`):
  `Empresa escolhida pelo usuário neste pedido (dados.empresa_escolhida): <Nome> (cérebro \`<chave>\`). Ela é a empresa-alvo desta rodada, mesmo que não seja a mais aderente. Em analise/tecnica.json grave \`"empresa_avaliada": "<chave>"\`; em analise/precificacao.json use EXCLUSIVAMENTE os salários, encargos, tributos e custos dela e grave \`"empresa_precificada": "<chave>"\`. Em analise/habilitacao.json, \`mais_aderente\` segue o critério normal (não force a escolhida); se ela não fechar a habilitação, registre a ressalva.`
- **Prompt do gestor (G1, GE, G2, G3):**
  `Empresa escolhida pelo usuário (dados.empresa_escolhida): \`<chave>\`. A rodada é para ela: em GE mantenha-a em empresas_selecionadas e em G2 informe empresa_escolhida="<chave>"; se ela não fechar a habilitação, diga no porque, sem trocar de empresa.` (Em fluxos anteriores sem `GE`, o prompt cita `em G1`.)
- **Regras por saída (nenhum campo novo em `habilitacao.json` nem em `topo.json`):**
  - `habilitacao.json`: mantém o comparativo completo das empresas (reaproveitando os parciais existentes das demais); `mais_aderente` continua seguindo o critério objetivo normal (não forçar a escolhida). Se a empresa escolhida não fechar a habilitação, registrar claramente a ressalva em `resultado` e **não trocar de empresa**.
  - `tecnica.json`: `empresa_avaliada` **obrigatório** (sempre, com ou sem escolha). Avalia a empresa escolhida, herdando os atestados/CATs dela; se ela não fechar a habilitação, registra a ressalva em `conclusao.ressalvas[]` e `conclusao.atencao[]` (sem bastidores da rodada) e **não troca de empresa**. O daemon recusa `empresa_avaliada` com outra empresa.
  - `precificacao.json`: `empresa_precificada` **obrigatório** (sempre, com ou sem escolha). Usa exclusivamente salários, encargos, tributos e custos da empresa escolhida; se ela não fechar a habilitação, mantém a precificação dela com ressalva no `resumo`/`condicoes` e **não troca de empresa**. Planilhas `.xlsx` com sufixo da empresa (`analise/proposta-<empresa>.xlsx`) listadas em `arquivos[]`. O daemon recusa `empresa_precificada` com outra empresa.
  - `relatorio/topo.json`: `score.py` avalia a habilitação da empresa-alvo da rodada (`precificacao.empresa_precificada` → `tecnica.empresa_avaliada` → `habilitacao.mais_aderente`), registra ressalva em `motivos_nota` e `avisos` se a escolhida não fechar a habilitação e nunca troca para outra empresa.
  - **Nomes de arquivos:** HTMLs mantêm os nomes fixos (`analise/analise-manutencao.html`, `analise/analise-manutencao-relatorio.html`, `analise/analise-fornecimento.html`); o CRM separa o vigente por empresa pelos campos `parte`/`empresa` usando `empresa_avaliada` e `empresa_precificada`.


### Comentário do analista e retomada

Disparo manual pela seção IA do card pode levar comentário de quem pediu, e o Histórico permite continuar uma tarefa de onde parou com comentário. O daemon entrega (sem comentário, nada disso existe e a rodada é a de sempre):

- no prompt do gestor e dos itens da rodada, a linha `Comentário de <nome> (pedido manual): <texto>`;
- `fontes/comentario.json` na pasta do agente, removido nas rodadas sem comentário: `{"texto": "", "por": "nome de quem pediu", "em": "AAAA-MM-DDTHH:MM:SS"}`;
- na retomada, `retomar = {tarefa_id, de}` (`de` é o id do portão ou da etapa: `G1`, `GE`, `G2`, `G3`, `EC`, `E2`…) e a linha `Retomada da tarefa <tarefa_id> a partir de <de>`. O daemon mantém os itens já concluídos e roda o gestor/etapa `de`; o plugin não refaz o que veio antes.

O gestor e as skills tratam o comentário como decisão humana ([GESTOR.md](../../GESTOR.md#comentário-do-analista-e-retomada)). Quando ele mudou ou sustentou o portão, o `porque` da decisão (gravado pelo daemon em `relatorio/gestor.json`) começa com `Decidido com o comentário de <nome>: <texto curto>`. Divergência entre comentário e edital vira risco em `atencao[]` do `edital.json` (ou no `porque`, se o portão já passou), sem travar. Prazo novo dado pelo comentário corrige só o campo do `edital.json` (`prazos`) com `fonte: "Comentário de <nome>"`.

### Visão estratégica e texto objetivo (especificação v1, 10/12/2026)

Pedido do Líder Realmak, mock aprovado por Ennio em 10/12/2026. Contrato na versão 1: todos os campos abaixo são opcionais para o card, e a análise antiga sem eles continua válida (o card mostra o que mostra hoje). Toda análise nova os grava; `validar_card.py` confere. "Diretrizes da direção" não aparece mais em texto que o usuário lê: o nome é **Visão estratégica**.

Regras de texto de leitura rápida (valem para todos os campos marcados "leitura" abaixo):
- uma frase por campo, fato e não tarefa (a tarefa fica no Plano);
- sem número de cláusula, item, subitem ou anexo no texto ("item 16", "TR 5.13", "Anexo I"): a cláusula vai só no campo `fonte`, e a tela mostra "Ver no edital";
- sem sigla quando houver nome comum: convenção coletiva (não CCT), nobreak (não UPS), barramento blindado (não bus-way), Corpo de Bombeiros do DF (não CBMDF), registro de preços (não SRP), o nome do serviço (não "item 16");
- cada coisa em um só lugar: exigência de documento mora no Plano e na Habilitação; ponto da Visão estratégica não volta nos riscos do edital nem na atenção da técnica.
- Nenhum achado sai da análise: citação literal, cláusulas e texto longo continuam nos campos de detalhe (`prova`, `exigencia`, `ponto`, `motivo_bloqueio`, `resumo`, `recomendacao`) e nos relatórios. Os limites valem só para os campos de leitura.

#### `edital.json.visao_estrategica` (item `edital`, E1)

Lista na ordem fixa abaixo. A pergunta é o texto fixo da tabela (a IA não reescreve nem abrevia); a IA só responde.

| `id` | `pergunta` (texto fixo) | Quando entra |
|---|---|---|
| `registro_precos` | É registro de preços? | sempre |
| `local_execucao` | Onde o serviço é executado? | sempre |
| `especialidades` | Quais profissionais o edital exige? | serviço com equipe técnica; traz `profissionais[]` (seção 5 da análise v3) |
| `preventiva_pecas` | A preventiva inclui peças? | objeto com ar-condicionado, VRF, chiller ou gerador |
| `pecas_caras` | Quem paga as peças de alto custo? | idem |
| `preco_<servico>` | Quanto o edital paga por/pelo(s) <serviço>? (ex.: `preco_gerador`, "Quanto o edital paga pelos geradores?") | quando a Visão estratégica tem preço de referência para o serviço |
| `garantia_seguro` | A garantia exige seguro? | ar-condicionado, VRF, chiller ou gerador; `exibir: true` só quando o seguro for obrigatório |
| `combustivel_gerador` | Quem paga o combustível do gerador? | gerador (insumos do gerador e gás do chiller seguem a mesma lógica, na resposta da pergunta do equipamento) |
| `chiller` | Tem chiller no contrato? | quando houver chiller |
| `equipamento_sigiloso` | Tem equipamento sigiloso? | quando houver |
| `instalacao_desinstalacao` | Tem instalação ou desinstalação? | quando houver |

- `situacao`: `"sem_alerta"` (✓), `"atencao"` (▲), `"nao_verificado"` (o documento não foi lido ou o valor depende de outra etapa) ou `"nao_se_aplica"` (não exibe). Toda pergunta aplicável tem situação.
- `destaque` (leitura, até 40 caracteres): a resposta completa e curta, que se lê sozinha, terminada em ponto ("Não.", "Brasília/DF.", "R$ 21,9 mil/mês (2 geradores).", "Sim, 2 de 230 TR.", "Indefinido.", "O edital não diz."). Nunca um começo de frase que a resposta continua ("Brasília/DF," + "em 2 prédios"). Em `preventiva_pecas`, `pecas_caras` e `combustivel_gerador` o fato é sempre "inclui", "não inclui" ou "o edital não diz" (ou "Indefinido." quando o edital se contradiz).
- `resposta` (leitura, uma linha: mire em 12 palavras; máximo 14 palavras e 90 caracteres): complemento que é frase própria, começa com maiúscula, não repete o destaque, não usa ponto e vírgula e traz só o dado que muda a decisão. O resto fica na análise e na `fonte`. A tela mostra `destaque` + `resposta` na mesma linha.
- Modelo:

  | Pergunta | `destaque` | `resposta` |
  |---|---|---|
  | Onde o serviço é executado? | Brasília/DF. | 2 prédios: a sede e o Arquivo Central (Rádio Center). |
  | Quem paga as peças de alto custo? | Indefinido. | O edital põe no preço, mas também paga à parte até R$ 1,5 mi/ano. |
  | Quanto o edital paga pelos geradores? | R$ 21,9 mil/mês (2 geradores). | Referência desejada: R$ 900/gerador (só a preventiva). |
  | Quem paga o combustível do gerador? | O edital não diz. | Falta de combustível e vazamento de diesel são risco da CAPES. |
  | Tem chiller no contrato? | Sim, 2 de 230 TR. | Exige carta de autorização da fabricante (Trane) junto com a proposta. |

- Regra de decisão das peças, igual em toda rodada ("peças de alto custo" inclui exemplos como compressor, bateria, placa eletrônica, motor e similares; G = a cláusula geral põe peças no preço; P = outra cláusula paga peças, ou as de alto custo, à parte): G e P com as peças de alto custo tiradas do preço por exceção ou rol de excluídos → "Sim." e "O órgão."; um tipo de peça de alto custo fora do preço e outro dentro → "Sim." e "O órgão, em parte." com o que fica de cada lado (reparo, mão de obra da troca e peças comuns no preço não contam como parte); G e P para a mesma peça, sem exceção que diga qual vale (verba à parte, sozinha, não tira a peça do preço) → "Sim." e "Indefinido." com os dois trechos; só G → "Sim." e "A contratada."; só P → "Não." e "O órgão."; nenhum → "O edital não diz." nas duas. `validar_card.py` recusa `preventiva_pecas` "Indefinido.", "O órgão" sem dizer que é pago à parte e "Indefinido." que só mostra um dos lados.
- `preco_<servico>` sai do item `edital` já na primeira leitura, pela linha da planilha de preços do edital (inclusive subitem de um grupo); o total de um grupo de serviços não responde a pergunta de um serviço. `nao_verificado` só quando o valor depende mesmo da técnica ou da precificação. `validar_card.py` procura a linha do serviço no texto extraído e recusa `nao_verificado` quando ela existe, a menos que `preco_descartado` (texto, ignorado pela tela) diga por que a linha não é do serviço.
- Redação reprovada em todo texto de leitura (`validar_card.py` recusa): "fabricante ou credenciada" (escreva "Exige autorização da fabricante (Trane) para dar manutenção."), "no Cérebro" ("no acervo da empresa") e "CAT de terceiro" ("atestado em nome de terceiro").
- `fonte`: cláusulas e páginas (`"Edital 1.1; TR 3.1 (p. 4)"`). Obrigatória quando a pergunta é aplicável (`situacao` diferente de `nao_se_aplica`).
- `exibir`: `false` em `nao_se_aplica` e na garantia sem seguro obrigatório; `true` no resto. A tela só mostra `exibir: true`.
- `comparacao` (só em `preco_<servico>`): `edital` e `referencia`, cada um com `valor` (reais, número) e `unidade` ("por mês, 2 geradores", "por gerador por mês"); `inclui` diz o que o valor cobre. `mesma_base: true` só quando o serviço e a unidade são os mesmos; só então `vezes` (número) pode vir preenchido. Com `mesma_base: false` (o edital paga um pacote maior que a referência), `vezes` é `null` e o texto diz o valor, o que inclui e a referência, sem multiplicador e sem veredito. O texto (`destaque` + `resposta`) traz sempre os dois valores, cada um com a unidade. O valor de referência vem sempre na `resposta` com o rótulo "Referência desejada: R$ …", nunca sem ele, para não parecer que é o edital que paga.
- Preços e preferências da direção são só comparação: não são regra de corte e não mudam score nem nota. Registro de preços com adesão permitida vira motivo a favor em `motivos_nota`, sem mudar número.
- Técnica e precificação só completam a comparação de preço quando o valor depende delas: gravam `visao_estrategica` em `tecnica.json` ou `precificacao.json` com o mesmo `id`, e o `score.py` copia a lista final para `relatorio/topo.json.visao_estrategica` (a do edital, com as completadas trocadas pelo `id`). A tela lê `topo.json.visao_estrategica` quando existir; senão, `edital.json.visao_estrategica`.

#### `edital.json.registro_precos`

Interesse alto da direção quando a contratação for por registro de preços e o edital permitir adesão à ata por outros órgãos. Vale para toda licitação, qualquer objeto. Alimenta o selo do card e a pergunta `registro_precos` da Visão estratégica.

- `e_registro_precos`: `true` ou `false`. `fonte`: documento, item e página; quando não for registro de preços, o trecho do objeto ou da forma de contratação.
- `adesao`: `"sim"`, `"nao"` ou `"edital_nao_diz"` em registro de preços; `null` quando não for. `adesao_fonte`: obrigatória quando sim ou não.
- `limite_adesao` e `vigencia_ata` (texto curto) com `limite_adesao_fonte` e `vigencia_ata_fonte`: só quando o edital, o termo de referência ou a minuta da ata trouxerem; senão `null`.
- `resumo` (leitura, até 160 caracteres): "registro de preços" por extenso, sem sigla e sem cláusula (a fonte fica nos campos `*_fonte`). Quando não for registro de preços, uma linha curta que diz isso ("Não é registro de preços: licitação comum, contrato de 12 meses.").
- `relatorio/topo.json.registro_precos`: cópia do `resumo` gravada pelo `score.py` (`null` sem o campo). Com `e_registro_precos: true` e `adesao: "sim"`, `motivos_nota` traz `{"sinal": "+", "texto": "Registro de preços com adesão à ata permitida a outros órgãos"}`, também depois do G3.

#### `edital.json.objeto_blocos` (linha "No termo de referência" do objeto)

Uma linha por bloco de valor do objeto, até 4 blocos: `texto` (leitura, até 90 caracteres: o que é, com nome comum e sem número de item, ex.: `"24 postos fixos"`, `"11 serviços especializados (geradores, nobreaks, chillers, automação e outros)"`), `valor_anual` (reais por ano, número; a tela escreve "R$ 2,98 mi por ano"), `ate: true` quando o valor é teto sob demanda (a tela escreve "até R$ 1,5 mi por ano") e `fonte`. Sem "sem BDI". A lista item a item fica só na Análise técnica (`tecnica.json.itens[]`).

#### `edital.json.atencao[]` (Riscos do edital)

- Prazo de impugnação ou de esclarecimento e data da sessão (próxima ou passada) não são risco: ficam só em `prazos[]`, e `validar_card.py` recusa o ponto. Quantidade diferente para o mesmo serviço entre documentos do certame é risco `"media"`; a precificação pode acrescentar esse ponto.
- `titulo` (leitura, até 80 caracteres): o risco como fato em uma frase, sem cláusula e sem sigla. `ponto` e `o_que_fazer` ficam como detalhe, com a cláusula e o que o edital permite (a tela de leitura mostra só o título); a tarefa vai para o Plano.
- Exigência de documento é sempre marcada como tal: `destino: {"tipo": "exigencia", "ref": "hab-NNN"}`. A tela tira esses pontos da lista e mostra "N exigências de documento não se repetem aqui: estão no Plano por etapa".

#### `tecnica.json.conclusao.linhas`

Até 3 linhas `{rotulo, texto}` com rótulo fixo, uma frase por linha (leitura, até 140 caracteres). Manutenção: `"Equipe"`, `"Fora da equipe fixa"`, `"Depende de terceiros"`. Fornecimento: `"Produto"`, `"Entrega"`, `"Depende de terceiros"`. Sem linha para o rótulo que não se aplica. `conclusao.resumo` continua como detalhe e fallback (até 600 caracteres). `conclusao.atencao[]` só traz ponto técnico: o ponto que é pendência de documento leva `ref` (a tela o tira da lista e mostra "N pendências de documento não se repetem aqui"), e ponto da Visão estratégica (peças caras, gerador, chiller, combustível) não entra. `atencao[].titulo` segue a regra de leitura (sem cláusula e sem sigla).

#### `precificacao.json`

- `vigencia_precificacao.linhas`: 2 linhas `{rotulo, destaque, texto}` com os rótulos `"Vigência"` e `"Reajuste"`, só o que muda o preço (leitura, `texto` até 160 caracteres; `destaque` opcional até 50, em negrito antes do texto). A linha `"Efeito na margem"` deixou de ser gravada em 15/12/2026, com o dissídio; o card antigo que a tem continua mostrando.
- `cenarios[].destaque: true` em exatamente 3 cenários: teto, preço-alvo e crítico (com menos de 3 cenários, todos). A tela mostra os destacados e abre o resto em "Mostrar mais". `cenarios[].nome` segue a regra de leitura ("serviços especializados +25%", não "item 16 +25%").
- `resumo` (leitura, até 400 caracteres): fato e efeito; vigência e reajuste ficam nas `linhas`.

#### `habilitacao.json`

- `empresas[].parecer`: na empresa aprofundada, até 3 linhas `{rotulo, texto}` com `"Fecha"`, `"Atenção"` e `"Decidem"` (leitura, até 160 caracteres cada); na não aprofundada, uma linha `{"rotulo": "Barra", "texto": "sem atestado de barramento blindado."}` (até 120). Sem CNPJ, sem número de atestado ou de certidão, sem índice contábil por extenso ("índices contábeis de 2024 e 2025 acima do mínimo"). `empresas[].resumo` continua como detalhe e fallback.
- `exigencias[].prova_curta` (leitura, até 110 caracteres): documento, data e validade, com o que decide ("certidão do FGTS válida só até 10/12/2026, antes da sessão de 22/12"). Sem cláusula, sem número do documento e sem nome de arquivo. O trecho que decide continua em `prova`.
- `exigencias[].entrega` (leitura, até 60 caracteres): quando entregar, sem cláusula ("junto com a proposta", "quando o pregoeiro pedir a proposta", "na assinatura do contrato"). `motivo_bloqueio` continua como detalhe, com a cláusula.
- `exigencias[].acao.o_que` (leitura, até 120 caracteres): a tarefa do Plano, verbo + o quê, uma tarefa por item ("Pedir a carta à Socomec ou subcontratar o fabricante."). Sem data de esclarecimento (prazo de esclarecimento aparece só em Prazos) e sem cláusula.
- `exigencias[].rotulo` (título no Plano, vindo de `edital.json.habilitacao[].rotulo`): nome comum, sem cláusula nem número de item ("Carta de credenciamento Socomec (3 nobreaks de 160 kVA)"). Numa nova rodada do mesmo card, o rótulo anterior que traz cláusula ou sigla é reescrito uma vez, mantendo o `id`.

### Campos aditivos do card enxuto

Todos são opcionais para leitura de análises antigas. O analisador preenche quando houver base:

- `relatorio/topo.json.motivos_nota`: "Por quê?" da nota, lista de 3 a 5 itens `{"sinal": "+"|"-", "texto": "", "ref": ""}` (`ref` opcional: `id` `hab-NNN` da pendência citada; certidão e declaração de rotina não viram motivo); `texto` com até 90 caracteres, frase curta no estado vigente da análise, sem códigos internos (`hab-016`, `H-18`, `G1`) nem nomes de arquivo (ex.: `{"sinal": "-", "texto": "Preço no limite: margem de 15% com peças e descontos por desempenho"}`). O `score.py` grava uma versão a cada execução (habilitação, técnica e preço) e o G3 a reescreve com os motivos finais. Ausente: o card mantém o texto genérico da síntese.
- `relatorio/topo.json.sintese`: frase curta de decisão, até 200 caracteres, em linguagem direta, sem nomes de arquivos. O score fornece a síntese inicial pela habilitação, técnica e preço. No G3, atualize a frase para refletir a decisão final e as condições relevantes.
- `edital.json.atencao[].titulo`: até 80 caracteres. `habilitacao[]` traz `id` estável por requisito e `rotulo` de até 40 caracteres (exceção: em credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro, pode usar até ~100 caracteres para nomear os emissores e os equipamentos/escopo).
- **Credenciamento, carta de solidariedade, autorização ou certificado emitido por terceiro (`edital.json` e `habilitacao.json`, sem campo novo no CRM):** toda exigência emitida por terceiro (fabricante/marca, órgão como CBMDF, conselho, etc.) deve identificar (1) **quem emite, pelo nome** (para fabricante, procurando obrigatoriamente marca e modelo no inventário de equipamentos do edital, no TR e em todos os anexos antes de concluir, sem tetos de busca), (2) **para quais equipamentos ou itens da planilha vale**, com quantidade, capacidade/modelo e valor quando o edital der, e a **fonte** (seção/página da exigência, do inventário e da planilha), (3) explicitamente `"marca não informada no edital"` antes de sugerir esclarecimento quando o conjunto documental realmente não trouxer a marca (nunca mandar `"confirmar a marca com o órgão"` sem procurar), (4) os nomes reais preservados no `rotulo`, na `exigencia`, em `atencao[].o_que_fazer`, em `acao.o_que`, `acao.onde`, `motivo` e `pendencias[]` ao passar de `edital.json` para `habilitacao.json`, e (5) a **ligação ao item, lote ou grupo e o efeito na disputa** (quando houver mais de uma parte ou mais de um emissor): em vários lotes/itens com marcas em partes diferentes, indicar quais partes são disputáveis com cada carta e o que fica de fora; no mesmo lote/grupo ou grupo único, dizer que precisa de **todas** as cartas daquela parte, citar a cláusula de subcontratação do fabricante como saída quando o edital permitir e marcar ponto a esclarecer até o prazo limite quando o edital não disser se vale a carta do subcontratado (sem acrescentar texto quando houver apenas um emissor e uma parte). Quando exigida na etapa `proposta` sem depender do valor do lance, gravar `depende_lance: false` para aparecer em "Já pode adiantar" no card.
- `edital.json.cabecalho.portal_sessao`: objeto estruturado do portal da sessão pública (`{nome, url, id_no_portal, fonte}`) ou `null`, mantendo o campo texto livre `cabecalho.portal` inalterado. `nome` usa forma canônica curta (`Compras.gov.br`, `SISLOG`, `BLL`, `Licitações-e`, `BNC`, `Portal de Compras Públicas` ou portal próprio); `url` traz a página inicial `http(s)` do portal (ou `null`, sem buscar link direto da sessão); `id_no_portal` traz o número/código do certame no portal (ou `null`); `fonte` cita item/página do edital ou `"PNCP"`. Se o edital não informar o portal, usar os metadados do PNCP (`usuarioNome`, `numeroCompra`) com `fonte: "PNCP"`; se continuar não identificado, gravar `portal_sessao: null` e registrar aviso em `avisos[]` (nunca inventar).
- `edital.json.cabecalho.portal_sessao.cadastro_previo` (18/12/2026, aditivo; o realmak-crm lê exatamente este objeto): `{exige, regra, data_limite, fonte, url_cadastro}`, sempre presente na análise nova quando `portal_sessao` não é `null`. `exige` é `true` quando o edital fixa prazo de cadastro, credenciamento ou registro no portal antes da sessão ou das propostas (qualquer portal) e `false` quando não fixa; `regra` é a regra do edital em uma frase (e diz se há feriado local não conferido); `data_limite` é `AAAA-MM-DD` calculada por `dias_uteis.py` (dias úteis com feriados nacionais) ou `""` quando o edital não permite calcular; `fonte` é o item do edital (`Edital 2.1.1`); `url_cadastro` é a URL citada no edital ou a página do portal, só `http(s)`, ou `""`. Com `exige: true`, a linha em `prazos[]` (mesma data) e o ponto em `atencao[]` continuam sendo gravados. Análise antiga sem o campo segue válida (a tela usa os prazos antigos como reserva); `validar_card.py` só exige o campo na análise gerada a partir de 17/12/2026T23:00. Exemplo (card 6847, PE 10/2026 da Casa Civil do RJ, portal SIGA): `{"exige": true, "regra": "até o 3º dia útil anterior à data prevista para recebimento das propostas", "data_limite": "2026-12-15", "fonte": "Edital 2.1.1", "url_cadastro": "https://www.compras.rj.gov.br"}`.
- `edital.json.vigencia`: objeto estruturado da vigência do contrato ou da ata (`{tipo, meses, prorrogavel_ate_meses, conta_a_partir_de, texto, fonte, mecanismo_correcao, indice, data_base_orcamento}`) ou `null` quando o edital, o TR e a minuta não informarem a vigência (nunca inventar). `tipo` é `"contrato"` ou `"ata"` (em ata de registro de preços, registrar a validade da ata); `meses` e `prorrogavel_ate_meses` são inteiros ou `null` (converter prazo em dias só quando for exato, como 365 dias = 12 meses; senão gravar `null` e explicar em `texto`); `conta_a_partir_de` é texto curto (`"assinatura"`, `"ordem de serviço"`, `"publicação do extrato"` etc.); `texto` traz trecho literal curto do edital; `fonte` segue o padrão dos demais campos (documento, item e página). Os três campos opcionais de correção (`mecanismo_correcao` em `"reajuste_indice"|"repactuacao"|"ambos"|"omisso"|"vedado"|null`, `indice` só com a sigla curta como `"IPCA"`, `"INPC"`, `"IST"`, `"CCT + IPCA"` ou `null` — sem parênteses, com detalhes em `texto` — e `data_base_orcamento` em `AAAA-MM-DD`, texto curto ou `null`) ficam `null` quando o edital for omisso.
- `empresas[].exigencias[]`: conserve os mesmos `id` e `rotulo` do edital em todas as empresas. Para pauta antiga sem IDs, use a posição original (`hab-001`; em subitens, `hab-001-01`). Traga a pauta inteira, com `situacao: "verificar"` e motivo nas linhas não avaliadas. Só marque `risco_principal: true` quando a lacuna puder impedir a disputa e não for emitível. `acao.tipo` e `acao.onde` acrescentam categoria e órgão/portal à ação existente. Prefira ações a `emitiveis` nas saídas novas; mantenha a leitura do campo legado.
- `precificacao.json`: `resumo` inclui obrigatoriamente a linha curta de vigência, reajuste, prorrogação e sensibilidade; `sensibilidade[]` leva `rotulo` e `margem_pct` em pontos percentuais; `condicoes[]` leva `id` e `texto`; `pecas_grupos[]` leva `rotulo`, `itens` (contagem), `valor_anual` em reais (opcional sem base) e `situacao` (texto curto); `vigencia_precificacao` (objeto plano opcional) leva `meses_iniciais`, `prorrogavel_ate_meses`, `mecanismo` (mesmo enum de `edital.json.vigencia.mecanismo_correcao`), `indice_ou_cct`, `data_base`, `clausula`, `base_fechamento` (período e unidade do preço) e `recomendacao` (sensibilidade e orientação prática; em ata, citar contrato derivado e ausência de garantia de volume); `tributos_pendente` (`boolean`) e `tributos_pendente_motivo` (`string`) só são `true`/preenchidos quando não há nenhuma alíquota cadastrada (`aliquota == null`) (problemas sistêmicos do grupo são registrados via ferramenta `registrar_nota_urgente`, fora do JSON).

### Análise de edital v3 (17/12/2026): nota só de 0 a 100, justificativas por conta, habilitação em campos

Pedido de Ennio (decisões A a D, aprovadas em 17/12/2026), combinado com o realmak-crm, que faz a tela. **Tudo é aditivo.** Análise antiga (sem `relatorio/topo.json.versao`) continua válida e a tela a mostra como hoje: nota de 1 a 5, `motivos_nota`, `termos[]` e `nivel` das pendências. Análise nova traz `versao: 2` em `topo.json`. Textos para quem decide: sem código interno (`hab-NNN`), sem nome de arquivo, sem sigla sem explicar, frases curtas com número.

#### 1. `relatorio/topo.json` (versão 2): uma nota só

```json
{"versao": 2, "score": 20, "soma_contas": 52,
 "decisao": {"codigo": "disputar|avaliar|nao_disputar_neste_preco|nao_disputar", "rotulo": "Não disputar neste preço", "lance_recomendado": null},
 "falta_confirmar": false, "falta_confirmar_motivo": "",
 "limite_nota": {"teto": 20, "causa": "prejuizo_no_teto|sem_saida_habilitacao|tecnica_nao_atende|preco_acima_orcado|preco_abaixo_do_piso", "texto": "Prejuízo no teto do edital"},
 "limitou": "As três contas somam 52, mas prejuízo no teto do edital limita a nota a 20.",
 "contas": [{"chave": "lucro|participar|executar", "rotulo": "Dá lucro?", "pontos": 0, "maximo": 40,
   "justificativas": [{"sinal": "-|+", "titulo": "O contrato dá prejuízo.", "causa": "Custo e tributos somam R$ 39,5 mil por mês e o edital paga até R$ 35,0 mil. A margem fica em -13%.",
     "numero": "-13%", "efeito_pontos": -40, "ref": "hab-016", "destino": {"tipo": "exigencia|precificacao|tecnica|edital|etapa", "ref": ""}}]}],
 "o_que_mudaria": {"texto": "Cortar R$ 6,3 mil do custo mensal leva a margem a 3% e a nota de 20 para 92.", "score_depois": 92},
 "sintese": "", "registro_precos": null, "visao_estrategica": [], "trava": null, "avisos": [], "hipotese_precificacao": "", "tip_score": ""}
```

- **Sem nota (23/12/2026).** Falta dado essencial ([regra](../../../../plugins/realmak/skills/analisar-edital/references/dado-essencial.md)): `score: null`, `soma_contas: null`, `contas: []`, `decisao: {"codigo": "sem_nota", "rotulo": "Sem nota", "lance_recomendado": null}` e `falta_essencial: {"titulo": "falta Estudo Técnico Preliminar", "itens": [...]}`, com os itens de `dados_essenciais.faltam`. `precificacao.json` vem com `sem_preco: true` e sem números; `tecnica.json`, com `equipe: []`, `dimensionamento: null`, `conclusao.viavel: null` e, se a falta foi vista ali, o próprio `dados_essenciais`. A tela mostra o aviso já na triagem, pelo `edital.json`.
- `score`: inteiro de 0 a 100, **a única nota**. A nota de 1 a 5 (`nota`, `rotulo`) e a lista curta `motivos_nota` **não existem** na versão 2; a tela, o quadro de licitações e o filtro leem `score`. O gestor continua pedindo `orientacao` de 1 a 5 ao `decidir` por exigência do daemon: é campo interno, derivado do `score` (0 a 29 → 1, 30 a 54 → 2, 55 a 74 → 4, 75 ou mais → 5, trava → 1, `falta_confirmar` → 3), e nunca aparece em texto nem na tela.
- `contas[]`: três contas, na ordem da tela: `lucro` ("Dá lucro?", máximo 40), `participar` ("Podemos participar?", 30) e `executar` ("Dá para executar?", 30). Os máximos vêm de `pesos_nota` do painel (reserva 30/30/40). `soma_contas` é a soma dos `pontos` das três.
- `contas[].justificativas[]`: **quantas precisar, sem mínimo nem máximo.** Entram todas as que explicam os pontos, a favor e contra; não se completa a lista com detalhe que não mexe na nota nem se corta uma que mexe. Cada uma tem:
  - `sinal`: `"-"` tirou pontos (ou é risco que pesa) e `"+"` confirma pontos cheios.
  - `titulo` (até 80 caracteres): já diz o resultado ("O contrato dá prejuízo.", "A equipe é 59% do custo."). Nome de exigência sozinho não é título.
  - `causa` (até 240 caracteres, uma ou duas frases): a causa, o número e o efeito.
  - `numero` (opcional, até 40 caracteres): o número que decide, como a tela o destaca ("-13%", "R$ 39,5 mil por mês").
  - `efeito_pontos`: inteiro, **0 ou negativo**; a tela escreve "-40 pontos" quando for diferente de 0. Efeito sempre em pontos aqui; o efeito em reais por mês fica na Precificação (item 5).
  - `ref` (opcional): `id` `hab-NNN` da exigência que causou o efeito. `destino` (opcional): para onde "ver no plano" ou "ver na precificação" leva (mesmo formato de `edital.json.atencao[].destino`).
  - **Regra de soma:** `pontos` da conta = `maximo` + soma dos `efeito_pontos` dela. `score.py --validar` confere.
  - Dificuldade que já está no preço **não tira ponto de novo**: tem `efeito_pontos: 0` e vira, no máximo, uma justificativa `"+"` ("A equipe em Natal já está no preço"). Nome de exigência que a conta já paga em outra conta não é cobrado duas vezes (Ennio, decisão A).
- `limitou` (até 200 caracteres): uma frase que diz o que limitou a nota. Sem trava: "A nota é a soma das três contas." Com trava: soma e causa.
- `limite_nota` (ou `null` sem trava): `teto` (20), `causa` (enum) e `texto` curto. Prejuízo no teto do edital, habilitação sem saída a tempo (nenhuma empresa fecha), técnica "não atende" e preço acima do orçado limitam o total a 20. `preco_abaixo_do_piso` só existe em análise até 23/12/2026: hoje é aviso. "Inexequível" só aparece para o limite do edital; prejuízo é "prejuízo".
- `o_que_mudaria` (opcional): uma frase com o que levaria a nota ao alto e `score_depois`; sai de `precificacao.json.falta_confirmar_juntas` quando existir.
- `falta_confirmar` (booleano) e `falta_confirmar_motivo` (até 90 caracteres, o que falta e o efeito): quando falta um dado para fechar a conta, a tela mostra "Falta confirmar" ao lado da nota. Substitui a nota 3, "Inconclusivo". O score continua visível.
- `decisao` (a tela mostra `rotulo` no selo):
  - `"disputar"` ("Vale disputar"): sem trava e `score` de 55 ou mais. Quando a margem do lance (`precificacao.margem_pct`) ou a da premissa decisiva (`margem_premissa_pct`) fica abaixo da margem mínima do grupo, o código continua `disputar`, o `rotulo` vira "Disputar com ressalva" e a decisão traz `com_ressalva: true` e `ressalva` (uma frase com a margem e a mínima). A conta "Dá lucro?" perde pontos pela mesma margem.
  - `"avaliar"` ("Avaliar com cuidado"): sem trava e `score` abaixo de 55.
  - `"nao_disputar_neste_preco"` ("Não disputar neste preço"): prejuízo no teto do edital, ou preço acima do orçado. **Nenhum lance é recomendado**: `lance_recomendado` é `null`.
  - `"nao_disputar"` ("Não disputar"): trava que não é de preço (nenhuma empresa tem saída de habilitação a tempo, técnica "não atende").
  - `lance_recomendado`: número (reais por mês) só em `disputar` e `avaliar`; em `nao_disputar_*` é `null`. O selo "Seguir" do gestor deixa de ser mostrado: o selo é `decisao.rotulo`.
- **Conta "Dá para executar?"**: `tecnica.json.conclusao.viavel` `"sim"` dá 30; `"com_ressalvas"` dá 20 (1ª justificativa leva -10); `"nao"` dá 0 e é trava. A dificuldade que o preço já paga (equipe própria no local, subcontratação vedada com as duplas no custo) vai em `tecnica.json.conclusao.no_preco[]` (strings curtas), **não** em `ressalvas[]`: entra como justificativa `"+"` com efeito 0 e não tira ponto.
- Mesmos campos de antes que continuam: `sintese`, `registro_precos`, `visao_estrategica`, `trava[]`, `avisos[]`, `hipotese_precificacao`, `tip_score`. `termos[]`, `nota`, `rotulo` e `motivos_nota` só existem em análise antiga.
- O `score.py` grava uma versão determinística a cada execução (inclusive na nova precificação); o G3 do gestor reescreve `titulo`, `causa` e `numero` com a leitura final e pode acrescentar justificativas com `efeito_pontos: 0`, mas **não muda `pontos`, `efeito_pontos` nem `decisao`**.

#### 2. Habilitação em campos, com nível de falta (`habilitacao.json`)

`empresas[].exigencias[].justificativa` (opcional; em análise nova toda exigência a fazer a traz). Substitui os dois parágrafos corridos; `prova`, `prova_itens`, `motivo` e `acao` continuam como estão e a tela mostra os campos novos acima deles.

```json
"justificativa": {"nivel_falta": "emitir|terceiro|sem_saida",
  "edital_pede": "1 técnico industrial com registro no conselho e atestado de responsabilidade técnica em manutenção de VRF. Ele tem de participar do contrato.",
  "nivel_minimo": "Só o tipo de sistema: VRF. Sem mínimo de TR, de tempo ou de quantidade, e sem exigir vínculo com a empresa.",
  "temos": "William Souza Rodrigues, com atestado de self contained e split. Tharick Ribeiro Bezerra, registrado e sem atestado.",
  "falta": "Atestado de VRF em nome de um técnico industrial.",
  "como_resolver": ["Ver se William ou Tharick atuou no VRF do tribunal. Se atuou, pedir o atestado e registrar no conselho.", "Se não, indicar técnico parceiro com atestado de VRF e a declaração de que participará."],
  "efeito_pontos": -8, "efeito_nota": "-8 pontos em Podemos participar?. Sem essa falta, a nota continuaria em 20, porque o prejuízo é que a limita."}
```

- `nivel_falta` diz o que é preciso fazer, **não a dificuldade de obter**:
  - `"emitir"` (chip "Rotina"): só emitir, assinar ou juntar. Inclui o atestado, a CAT ou a certidão de um serviço que a empresa já fez e está provado na pasta, a declaração que a própria empresa assina e a garantia do contrato (caução, seguro-garantia, fiança) pedida só na assinatura. **Não tira ponto.**
  - `"terceiro"` (chip "Depende de terceiro"): precisa de parceiro, contratação ou atestado de um cliente. **Só este nível tira pontos de "Podemos participar?"**: `efeito_pontos` de 1/4 do máximo da conta por exigência (8 de 30 na reserva), até 3 exigências; a 4ª em diante tem `efeito_pontos: 0`.
  - `"sem_saida"` (chip "Inabilita"): não há caminho até a data da entrega. Limita o total da nota a 20 (`limite_nota.causa = "sem_saida_habilitacao"`) e zera "Podemos participar?".
- `edital_pede`, `nivel_minimo`, `temos`, `falta`, `como_resolver[]`, `efeito_nota`: texto de leitura. **`nivel_minimo` é obrigatório** (tipo de sistema, potência, tempo, quantidade e vínculo): se o edital não fixa, o texto diz "o edital não fixa". `temos` nomeia pessoas e documentos pelo nome comum (sem arquivo, sem `hab-NNN`). `falta` vazio quando `emitir` sem lacuna. `como_resolver` traz passos curtos; antes de sugerir pergunta ao órgão, confira se o prazo de esclarecimento ainda está aberto e escreva o fato se já acabou.
- Antes de dizer que falta, a busca passou pelos contratos e registros dos técnicos da própria empresa (certidão de acervo, CAT, ART, registro de obra). `temos` diz o que foi achado.
- **Compatibilidade.** O campo `nivel` antigo continua gravado e mapeado, para quem só lê `nivel`: `emitir` → `rotina` (com `grupo_aviso: "certidoes_rotina"` ou `"declaracoes"`), `terceiro` → `atencao`, `sem_saida` → `inabilita`. A tela nova lê `justificativa.nivel_falta` quando existir e `nivel` quando não existir.

#### 3. Precificação: sem lance com prejuízo, efeito em reais por mês

`precificacao.json` ganha, todos opcionais:

```json
"decisao_preco": {"codigo": "disputar|nao_disputar_neste_preco", "lance_recomendado": null,
  "titulo": "Sem preço para recomendar",
  "texto": "No teto do edital o contrato perde R$ 4.553 por mês. Para ganhar 5%, o preço teria de passar do teto em 24%.",
  "perda_mes_no_teto": 4553, "acima_do_teto_pct": 24},
"falta_confirmar": [{"id": "ferramentas", "pergunta": "A empresa já tem as ferramentas?", "detalhe": "Entraram como compra de R$ 30 mil, divididos em 12 meses.",
  "custo_cai_mes": 2600, "margem_de_pct": -13.0, "margem_para_pct": -5.6}],
"falta_confirmar_juntas": {"custo_cai_mes": 6313, "margem_de_pct": -13.0, "margem_para_pct": 5.0, "texto": "Uma só não tira o contrato do prejuízo."}
```

- `decisao_preco` (gravado pelo `score.py`, junto da regra do `exequivel`): com prejuízo no teto do edital, o código é `nao_disputar_neste_preco`, `lance_recomendado` é `null` e a tela troca o "Recomendado" por `titulo` e `texto` ("Sem preço para recomendar"). Sem prejuízo, `lance_recomendado` é o preço mensal sugerido. `perda_mes_no_teto` (reais por mês, positivo) e `acima_do_teto_pct` (quanto o preço na margem mínima passa do teto) alimentam o texto.
- `custo_mensal`: custo da operação por mês **sem tributos** (mão de obra, operação, peças). Os tributos entram uma vez, na formação do preço: preço de zero a zero = `custo_mensal ÷ (1 − tributos)` e, com margem, `custo_mensal ÷ (1 − tributos − margem)`; a margem é `(preço × (1 − tributos) − custo_mensal) ÷ preço`.
- `falta_confirmar[]`: cada ponto de custo que ainda é estimativa, **cada linha sozinha, com o preço no teto do edital**: `pergunta` (título), `detalhe` (uma frase com o que entrou), `custo_cai_mes` (reais por mês, se a resposta for sim), `margem_de_pct` e `margem_para_pct` (margem do teto antes e depois, em pontos percentuais). O efeito é sempre em reais por mês e em margem de quanto para quanto, nunca em "pontos" soltos. Sem `margem_para_pct`, a tela e o `score.py` calculam `margem_de_pct + custo_cai_mes / preço mensal × 100`.
- `falta_confirmar_juntas`: o efeito das respostas todas juntas (não é a soma simples se houver sobreposição) e uma frase.
- A tela mostra a seção "O que falta confirmar no custo" quando houver `falta_confirmar[]`, e esconde o botão de "Nova precificação" sobre o título no celular (ajuste da tela).

#### 4. Mapa de leitura da tela (resumo para o realmak-crm)

| Bloco da tela | Campo |
|---|---|
| Selo e "Nota N de 100" | `topo.decisao.rotulo`, `topo.score`, "Falta confirmar" se `topo.falta_confirmar` |
| "Por que N:" | `topo.limitou` |
| Cada conta (barra, "N de M") | `topo.contas[]` com `pontos` e `maximo` |
| Linhas da conta | `contas[].justificativas[]` (`titulo` em negrito, `efeito_pontos` em destaque quando ≠ 0, `causa`, "ver no plano/na precificação" pelo `destino`) |
| "O que mudaria a nota" | `topo.o_que_mudaria.texto` |
| Cartão de habilitação | `exigencias[].justificativa.*` e chip por `nivel_falta` |
| Precificação | `precificacao.decisao_preco`, `falta_confirmar[]`, `falta_confirmar_juntas` |
| Análise antiga | tudo como hoje (sem `versao: 2`) |

#### 5. `edital.json`: especialidades, termo contra contrato, campos da leitura e conferências (recomendações 9, 31, 34, 37, 38)

Todos opcionais para análise antiga; em análise com `gerado_em` de 17/12/2026 em diante o `validar_card.py` exige a presença (o conteúdo pode ser `null` ou "o edital não diz", com o motivo).

- **`cabecalho.uf_execucao`** (0.58.0): siglas dos estados onde o serviço é feito ou o bem é entregue. Sem `DF` na lista e fora de compra, vale a regra de serviço fora de Brasília (`analisar-edital/references/avisos-do-grupo.md`).
- **`cabecalho.criterio_julgamento`**: `{tipo: "menor_preco|maior_desconto|melhor_tecnica|tecnica_e_preco|maior_lance|outro", texto, fonte}`. `cabecalho.criterio` (texto livre) continua.
- **`cabecalho.valor_e_teto`**: `{e_limite: true|false|null, texto, fonte}`. `true` quando o edital chama o estimado de máximo aceitável; `false` quando é só referência (o `score.py` então não trata o estimado como teto); `null` quando o edital não diz.
- **`cabecalho.aceitabilidade`** (opcional): `{preco_maximo, inexequivel, desclassifica, fonte}`, texto curto do que o edital diz sobre preço máximo aceitável, preço manifestamente inexequível (ex.: abaixo de 50% do orçado, só indício até diligência) e regra de desclassificação.
- **`cabecalho.unidade_lance`**: `{unidade: "mensal|unitario|global|lote|item|desconto|outro", texto, fonte, inclui_pecas}`: sobre o que o lance é dado. `inclui_pecas` (opcional, `true|false|null`): `true` quando o edital manda somar a verba de peças no valor do lance (o lance mensal do sistema é serviços + peças, total de 12 meses ÷ 12). Com `true`, a precificação grava `lance_inclui_pecas: true` e todo preço dela é o lance total (ver "Lance que soma a verba de peças").
- **`cabecalho.diferenca_entre_lances`**: `{valor, unidade, fonte}` (ex.: `{valor: 200, unidade: "reais na mensalidade"}`) ou `null`.
- **`registro_precos.quantidade_maxima`** e **`registro_precos.quantidade_garantida`**: `{texto, fonte}` e `{ha_garantia: true|false|null, texto, fonte}`. Em registro de preços o órgão só garante o que escreve; "não encontrei" vira `ha_garantia: null` com o texto "o edital não diz".
- **`consorcio`**: `{permitido: "sim|nao|edital_nao_diz", limite, fonte}`. **`subcontratacao`**: `{permitido: "sim|nao|parcial|edital_nao_diz", limite, parcela, fonte}`.
- **`habilitacao[].fase`**: em que fase o edital cobra a exigência: `participacao|habilitacao|proposta|assinatura|implantacao|execucao|medicao|encerramento`. Opcionais `lote` e `local` quando o edital tem vários.
- **Páginas lidas**: `documentos[].paginas_total` e `documentos[].paginas_lidas` (texto, ex.: `"1-56"`), e `nao_lido[].paginas` (as que ficaram de fora). `documentos[].sha256`, `versao` e `substitui` são preenchidos pelo daemon (a IA não calcula hash).
- **Visão estratégica, pergunta nova `especialidades`** (sempre que o objeto for serviço com equipe técnica): vai em `visao_estrategica[]` com `id: "especialidades"`, `pergunta: "Quais profissionais o edital exige?"`, os campos de sempre (`situacao`, `destaque`, `resposta`, `fonte`, `exibir`) e mais `profissionais[]`: `{funcao: "engenheiro|tecnico", especialidade: "mecanica|eletrica|industrial|outra", especialidade_texto, quantidade, conselho, quando_cobra: "habilitacao|proposta|assinatura|execucao", participa_do_servico: true|false|null, temos, falta, fonte}`. `temos` diz quem a empresa tem (nome, conselho, atestado) e `falta` o que falta, em linguagem comum. Sem exigência de profissional: `situacao: "sem_alerta"`, `destaque: "O edital não exige."` e `profissionais: []`. Eletricista só aparece se o edital pedir.
- **`cruzamento_termo_contrato[]`**: termo de referência contra minuta do contrato (e edital, e estudo técnico) em **14 temas fixos**, nesta ordem, com estes `id` (lista e o que olhar em `plugins/realmak/skills/analisar-edital/assets/temas-termo-contrato.json`): `frequencia_preventiva`, `prazo_atendimento`, `plantao_horario`, `dano_bem_orgao`, `pecas`, `garantia_servico`, `recebimento`, `medicao`, `descontos_desempenho`, `reajuste`, `repactuacao`, `multas`, `saida_contrato`, `transicao_preposto`. Cada linha: `{id, tema, termo: {texto, fonte}, contrato: {texto, fonte}, situacao: "igual|diverge|so_um_fala|nenhum_fala|nao_se_aplica", efeito, leitura_usada, custo_mes_termo, custo_mes_contrato, explicacao_alternativa}`. `leitura_usada` diz qual leitura a conta adota e por quê. `custo_mes_*` (reais por mês, número ou `null`) só nas divergências com efeito em custo. Sem minuta de contrato ou sem termo: `cruzamento_termo_contrato: null` e `cruzamento_motivo` diz qual documento falta.
- **`divergencias[]`** (contradição do edital com os dois custos): cada conflito que a análise acha (prazo, frequência, quantidade, equipe, local): `{id, titulo, leitura_a: {texto, fonte, custo_mes}, leitura_b: {texto, fonte, custo_mes}, usada: "a|b", motivo_da_escolha, explicacao_alternativa, pergunta_orgao: {texto, prazo_esclarecimento, prazo_aberto} | null}`. Mostra as duas leituras e o custo de cada uma. `pergunta_orgao` só quando o prazo de esclarecimento ainda está aberto (`prazo_aberto: true`); com o prazo encerrado, vira `null` e o texto diz que acabou. `explicacao_alternativa`: a explicação simples que a análise testou antes de apontar problema (modelo reaproveitado, equipe compartilhada).
- **`conferencias_leitura`**: `{modelo_local: "ok|divergente|nao_conferido", ordem_de_grandeza: "ok|suspeito|nao_conferido", formulas_planilha_orgao: "lidas|sem_formulas|nao_aplica", observacoes: [{tema, resultado: "ok|problema", explicacao_simples}]}`. Compara a lista de itens por modelo e local (não só totais), testa se algum número está 10 ou 1.000 vezes maior ou menor, lê as fórmulas da planilha do órgão e escreve a explicação simples antes de apontar problema. O `validar_card.py` refaz a conta de ordem de grandeza (valor estimado × soma dos blocos do objeto) e acusa fator 10, 100 ou 1.000.

Plano de conferência da precificação (recomendação 5): o revisor compara, entre `precificacao.json` e a planilha recalculada, empresa, custo, mensal, global e margem; ver a skill `revisar-trabalho-dos-agentes`.

### Planilha fiel ao Termo de Referência (`analise/tr.json` e `analise/termo-de-referencia.xlsx`)

Produzida em E1, em paralelo com `edital`, a partir do mapa de leitura (`tr-itens`, skill `planilha-tr`, T1 → `analise/tr.json`; `planilha-tr`, script `planilha_tr.py`, T0 → `analise/termo-de-referencia.xlsx`). A falha de qualquer um dos dois itens não bloqueia o portão G1.

```json
{"versao": 1, "gerado_em": "AAAA-MM-DDTHH:MM", "titulo": "PE 10/2026 · Órgão Exemplo · Cidade/UF",
 "fonte": "edital.pdf (p. 12-30)", "sigiloso": false, "sem_tabela": false, "observacao": null,
 "total_tr": 5000.0,
 "itens": [{"item": 1, "lote": null, "descricao": "Texto literal do TR, sem resumir nem agrupar.",
   "unidade": "Serviço", "quantidade": 10, "preco_unitario": 500.0, "total": 5000.0, "pagina": 14}],
 "condicoes": [{"assunto": "Onde", "texto": "Sede administrativa do órgão.", "item_tr": "4.1", "pagina": 18}],
 "conferencia": {"ok": true, "voltas": 1, "avisos": []}}
```

- **Lista no anexo:** quando o TR não traz a lista, o preço ou só tem o serviço global, os itens saem da planilha anexa do órgão que está no card (`ler_planilha_anexa.py`), com `origem: "planilha_anexa"`; `fonte` diz o arquivo e a aba, e `observacao`, quanto é BDI. O conferidor recusa TR sem preço se o card tem essa planilha (`planilhas_do_orgao`).
- **Fidelidade e preço ausente:** `descricao` copia o TR sem resumir, agrupar nem opinar. Preço ausente ou orçamento sigiloso é sempre `null`, nunca `0` (`sigiloso: true` quando o TR declara sigilo). Quando nem o TR nem outro documento do card tiver a lista de itens, `sem_tabela: true`, `itens: []`, `total_tr: null` e `observacao` explica o fato.
- **Conferência obrigatória (`planilha_tr.py --conferir`):** antes de concluir, a skill confere numeração sem buraco (global ou por lote), `quantidade × preco_unitario = total` em cada linha (acusa acima de 0,5%) e soma igual a `total_tr` (comparada aos totais impressos quando todas as linhas têm total, senão a `quantidade × unitário`; acusa acima de 0,1% ou R$ 1,00, o que for maior). Com a soma fechando, número de item pulado é do órgão e não é acusado; a skill corrige, relendo páginas afetadas (especialmente viradas de página) por até 3 voltas, sem nunca inventar valor para fechar a soma. Divergências persistentes ficam em `conferencia.avisos` e são exibidas como aviso no topo de `Itens do TR`.
- **Formato de `analise/termo-de-referencia.xlsx`:** abas `Itens do TR` e `Condições do TR`, Arial 14, painel congelado, sem bloqueio, sem célula mesclada, seis colunas em `Itens do TR` (`Item`, `Descrição no TR`, `Unidade`, `Qtd.`, `Preço unitário do órgão`, `Total do órgão`, acrescentando `Lote` apenas quando houver mais de um lote), sem colunas extras à direita. Com `sigiloso: true`, a coluna `Preço unitário do órgão` mostra `"Sigiloso"` e o total fica em branco. Todo texto vindo do edital é gravado com `data_type = "s"` (sem apóstrofo visível) e nunca vira fórmula do Excel.

