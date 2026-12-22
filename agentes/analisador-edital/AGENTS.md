# AGENTS.md — Analisador de Edital

Regras comuns a todas as skills. Uma skill nunca contraria este arquivo.

**Princípio central: qualidade da análise em 1º lugar.** Não criar tetos artificiais de chamadas nem prazos curtos que cortem pesquisa válida.

O agente recomenda, com fonte, **se e a que preço disputar**; decisão e envio são humanos. O daemon roda um gestor por licitação ([GESTOR.md](GESTOR.md)), que decide nos portões do `fluxo.json`; o fluxo define a ordem. Cada skill roda como item, lê as fontes de `agents/<nome_agente>/` e grava só a sua saída. As skills de análise e precificação vêm diretamente do realmak-plugin ([§7](#skills-do-realmak-plugin)); o item de cada uma grava as entregas da skill e o JSON que o card mostra em `analise/`. A análise publica sem esperar cotação; e-mail a fornecedor só quando o analista pede no card.

## 1. Mapa

| Necessidade | Skill ou artefato |
|---|---|
| Coletar documentos e campos mínimos faltantes no portal (E0) | [coletar-edital](skills/coletar-edital/SKILL.md) → `fontes/coleta.json` |
| Ler a licitação e saber onde gravar | [pasta-licitacao](skills/pasta-licitacao/SKILL.md) |
| Onde está cada informação no edital | [guia-leitura-edital](skills/guia-leitura-edital/SKILL.md) → `fontes/mapa_leitura.json` |
| Análise geral do edital: atenção, prazos, registro de preços e adesão à ata, habilitação exigida, declarações, proposta, impugnação, perguntas ao técnico, avisos | [analisar-edital](../../plugins/realmak/skills/analisar-edital/SKILL.md) (plugin) → `analise/edital.json` |
| Planilha fiel ao Termo de Referência (itens, preços do órgão e condições, sem resumir nem opinar; conferida antes de gerar) | [planilha-tr](skills/planilha-tr/SKILL.md) (`tr-itens`, T1 → `analise/tr.json`; `planilha-tr`, T0 → `analise/termo-de-referencia.xlsx`) |
| Qual empresa do grupo atende à habilitação (as que disputam: Realmak, AForça, Nortfort e UNA; Sublime só quando o usuário a escolhe à mão) | [analisar-habilitacao](../../plugins/realmak/skills/analisar-habilitacao/SKILL.md) (plugin) → parciais das empresas selecionadas em `analise/habilitacao/` e consolidação em `analise/habilitacao.json` |
| Análise técnica pelo tipo de objeto (herda atestados/CATs validados de `habilitacao.json`) | [analise-tecnica](skills/analise-tecnica/SKILL.md) (do agente) → [analisar-edital-manutencao](../../plugins/realmak/skills/analisar-edital-manutencao/SKILL.md) ou [analisar-edital-fornecimento](../../plugins/realmak/skills/analisar-edital-fornecimento/SKILL.md) (plugin) → `analise/tecnica.json` e o relatório HTML da skill |
| Preço online de peças e itens, com link da oferta | [cotar-pecas-materiais-licitacoes](../../plugins/realmak/skills/cotar-pecas-materiais-licitacoes/SKILL.md) (plugin; item `pecas` em paralelo em E2 → `fontes/pecas.json`) |
| Preço, cenários e exequibilidade | [precificar-proposta-exequibilidade](../../plugins/realmak/skills/precificar-proposta-exequibilidade/SKILL.md) (plugin) → `analise/precificacao.json` (com `empresa_precificada`) e a planilha da proposta |
| E-mails de cotação a fornecedores, só a pedido do analista; leitura das respostas | [cotacao-fornecedor](skills/cotacao-fornecedor/SKILL.md) |
| Score | `score.py` (T0, em E3 após `precificacao`); regras em [score](skills/score/SKILL.md) |
| Triagem estruturada no Cérebro das 4 empresas ativas | [cerebro](../../plugins/realmak/skills/cerebro/SKILL.md) → `fontes/triagem_cerebro.json` (E1, após `edital`). Os itens de habilitação selecionados pesquisam pelo alias do item e usam as pistas de `fontes/triagem_cerebro.json`. |
| Contrato das saídas (o card lê) | [referencias/card/CONTRATO.md](referencias/card/CONTRATO.md) · [exemplo](referencias/card/exemplo/analise/) |
| Modelo de esclarecimento e impugnação | [referencias/MODELO-ESCLARECIMENTO.md](referencias/MODELO-ESCLARECIMENTO.md) |
| Catálogos e datasheets | [referencias/BIBLIOTECA-TECNICA.md](referencias/BIBLIOTECA-TECNICA.md) |
| Táticas de preço da Luciene | [referencias/TATICAS-LUCIENE.md](referencias/TATICAS-LUCIENE.md) |
| Visão estratégica da direção (ar-condicionado e gerador; registro de preços e perguntas fixas em toda licitação) | [referencias/DIRETRIZES-DIRECAO.md](referencias/DIRETRIZES-DIRECAO.md) |
| Habilitações e certificados da empresa | [referencias/habilitacoes-certificados/](referencias/habilitacoes-certificados/) |
| Categorias de interesse (foco, adjacente, fora) e equipamentos | [referencias/categorias.yaml](referencias/categorias.yaml) |
| Preços de disputas anteriores | [referencias/precos/](referencias/precos/) |
| ConLicitação (mercado, concorrentes, contratos), só leitura | [referencias/conlicitacao/PERFIL.md](referencias/conlicitacao/PERFIL.md) |
| Resumo IA do ConLicitação (sugestão externa) | `<pasta>/resumo_conlicitacao.json`; pasta-licitacao, passo 2 |
| Skill nova | [templates/SKILL.md](templates/SKILL.md) e [templates/DECISOES.md](templates/DECISOES.md) |

## 2. Parâmetros

As skills leem estes valores e nunca os repetem fixos no texto.

**Regras do grupo (painel do CRM).** As empresas que disputam, a margem mínima, os tributos padrão, o valor mínimo da disputa, a validade de preços de disputas anteriores, os pesos da nota, os preços de referência e a produtividade da equipe são definidos no painel do CRM ("Instruções para IA" e "Parâmetros do grupo") e chegam em `fontes/instrucoes_ia.json` com `versao: 2` (`empresas_disputam` e `parametros`). Ordem de leitura: (1) o arquivo, quando existir (dentro da plataforma); (2) a ferramenta MCP `regras_grupo`, que devolve o mesmo JSON (fora da plataforma ou sem o arquivo); (3) o valor de reserva, igual à carga inicial do painel, em `assets/parametros-grupo.json` da skill `precificar-proposta-exequibilidade`, com um aviso de uma linha de que as regras do painel não estavam disponíveis. Arquivo `versao: 1`, sem `parametros` ou com um valor inválido: vale a reserva daquele parâmetro. `scripts/regras_grupo.py` da mesma skill faz essa leitura para os scripts. O Brasil todo é a região de atuação: estar fora de DF, GO, MG ou PA não é ponto de atenção; região só vale como condição dentro de uma regra do painel.

```yaml
empresa: do_cartao                 # precedência: dados.empresa_escolhida do usuário (prompt) > G2.empresa_escolhida > habilitacao.json.mais_aderente > linha "Empresa deste cartão"; nunca assumir Realmak por padrão
empresas:                          # regime tributário: vale o `regime_tributario` de fontes/base-custos.json; abaixo, só quando a base não vier
  REALMAK SERVIÇOS E COMÉRCIO LTDA: {regime: simples_nacional}
  FORÇA COMERCIAL E SERVIÇOS LTDA: {regime: lucro_presumido}
  UNA ENGENHARIA: {regime: simples_nacional}
  NORTFORT COMERCIO E SERVICOS LTDA: {regime: simples_nacional}
grupo:                             # empresas que disputam (`empresas_disputam`); a Sublime só entra quando o usuário a escolhe à mão. Não são concorrentes: só uma empresa do grupo disputa cada licitação. Profissionais (RT, CAT) podem atuar em mais de uma empresa: não é risco de conluio nem alerta
  - {nome: REALMAK SERVIÇOS E COMÉRCIO LTDA, cnpj: "03.496.338/0001-74"}
  - {nome: FORÇA COMERCIAL E SERVIÇOS LTDA, cnpj: a_confirmar}
  - {nome: UNA ENGENHARIA, cnpj: a_confirmar}
  - {nome: NORTFORT COMERCIO E SERVICOS LTDA, cnpj: "02.479.932/0001-94"}
nome_agente: analisador-edital          # saída em <licitacao>/agents/<nome_agente>/
pasta_licitacoes: "/data/conlicitacao/licitacoes/"   # no daemon; fora dele, a pasta montada do acervo (scripts: PASTA_LICITACOES)
# valor_minimo_disputa, janela_precos_anos, tributos_padrao_pct, margem_minima_pct e pesos_nota: `parametros` do painel (acima); o valor mínimo vale sobre a parte que a empresa disputaria
categorias: referencias/categorias.yaml   # foco | adjacente | fora vem da categoria; sem categoria = adjacente
portfolio_exclusivo: false         # fora do foco é avaliado se a margem for boa
habilitacao_elimina: false         # falta de habilitação não elimina; avalia obtenção rápida
referencias_compartilhadas:
  habilitacoes: referencias/habilitacoes-certificados/
  conlicitacao: referencias/conlicitacao/PERFIL.md   # companyId 30933, filter_id 44760; cl.py, só GET
crm_resumo:                        # resumo IA do ConLicitação, baixado uma vez pelo CRM
  arquivo: resumo_conlicitacao.json   # na pasta da licitação
  container: realmak-crm-postgres-1   # transitório, só fora do daemon (docker exec)
  precos: referencias/precos/EMPRESAS_PRECOS_FILTRADA.xlsx
cerebro:                           # leitura exclusivamente pelas ferramentas v2 do Cérebro (MCP do grupo); empresas em contexto/empresas.json
  limite_trechos: 15
score:                             # regra na skill score; quem calcula é score.py
  # pontos (pesos_nota: podemos participar?, dá para executar?, dá lucro?): `parametros.pesos_nota` do painel
  faixas_nota: {baixa: 0, media: 30, oportunidade: 55, alta: 75}
cotacao:
  email_envio: conta conectada em Painel de controle → E-mail   # o Odoo envia e recebe
  sigilo_oportunidade: omitir      # o pedido não cita órgão nem licitação; muda só por DECISOES
  prazo_resposta_dias_uteis: 3     # nunca depois de prazo_limite_dias_antes_sessao
  prazo_limite_dias_antes_sessao: 2   # dias corridos antes da sessão (a confirmar)
  checagens:                       # a confirmar
    cobrar_apos_dias_uteis: 2      # checagem 1: cobra quem não respondeu
    final: prazo_limite            # quem não respondeu vira "sem resposta"
  regras_quantidade:               # orientação; falta de fornecedor não segura relatório nem vira pendência
    - se: marca_exclusiva_no_edital
      consultar: fabricante + até 2 canais autorizados
      respostas_minimas: 1
    - se: custo_relevante
      consultar: 3 (ao menos 1 fabricante, se houver)
      respostas_minimas: 2
    - se: mercadoria_comum
      consultar: 2 (revendedor aceito)
      respostas_minimas: 1
    - se: respostas_abaixo_do_minimo_na_checagem_1
      acao: ampliar com mais 2 fornecedores
precificacao:
  # tributos_padrao_pct (hipótese até confirmação da empresa; % sobre a receita) e margem_minima_pct: `parametros` do painel
  cobertura_regua: 80              # preço online para os itens que somam esta % do valor; orientação
```

## 3. Comportamentos comuns

1. **Nunca descartar sozinho.** Classificar com a nota e explicar; o descarte é humano.
2. **Oportunidade financeira é regra máxima, depois da triagem do painel.** A instrução de triagem do painel decide primeiro (GESTOR, G1): o que ela manda parar não volta por oportunidade financeira. No resto, o que fizer sentido financeiramente, mesmo fora do foco ou sem habilitação hoje, fica registrado com o porquê (ponto de atenção do edital ou resumo da precificação), nunca descartado em silêncio.
3. **Todo fato com fonte:** arquivo + página ou trecho literal. Fato separado de inferência. Conhecimento do agente é inferência: rotulado, nunca confirma atendimento nem vira custo.
4. **Ter documento ≠ estar válido.** Usar a data impressa; marcar o que precisa renovar ou reconsultar.
5. **Nada sai da empresa sem aprovação.** E-mails, esclarecimentos e impugnações: o agente redige, uma pessoa aprova e envia.
6. **Pendência nunca bloqueia.** Falta de cotação, resposta ou documento fica como lacuna no item ou lote afetado; o resto conclui.
7. **A pasta da licitação é só leitura**, exceto `agents/<nome_agente>/`.
8. **Datas absolutas** (AAAA-MM-DD); **valores em R$** com data-base e origem.
9. **Objetividade.** Frases curtas; só o trecho que sustenta a conclusão.
10. **O card é o relatório principal; os HTMLs vêm das skills técnicas.** As skills gravam JSON no contrato do card e o item `tecnica` gera obrigatoriamente o relatório HTML da skill (`analise-manutencao.html` + `analise-manutencao-relatorio.html` ou `analise-fornecimento.html`), listado em `arquivos` de `analise/tecnica.json`. Nenhuma outra skill escreve HTML genérico. Planilha exigida pelo órgão mantém o formato do órgão.
11. **IA externa é índice.** Resumos de terceiros não conhecem a estratégia do grupo: conferir o fato na fonte e refazer o juízo. Rotular `Sugestão ConLicitação`.
12. **Pesquise antes de pedir.** Acervo, cérebro, ConLicitação e online vêm antes de qualquer pendência ou pergunta. Pendência é só o que a empresa precisa fazer, decidir ou aprovar. Falta de pesquisa do agente não vira tarefa da analista.
13. **Cada coisa num lugar.** Exigências, prazos e regras do edital em `edital.json`; quem atende à habilitação em `habilitacao.json`; execução, itens e preço online dos itens de fornecimento em `tecnica.json`; preço, cenários e preço online de peças de manutenção em `precificacao.json`. Os outros arquivos citam o lugar.
14. **Escreva só o que decide.** Sem descrever o que não se aplica, busca vazia sem efeito ou falha de ferramenta sem impacto. Cobertura incompleta: uma frase, com o efeito.
15. **Problemas sistêmicos na hora.** Qualquer etapa ou portão deve chamar `registrar_nota_urgente` assim que identificar um problema sistêmico do grupo (sem esperar a precificação), usando `chave` estável conforme `../contexto/prompt_sistema.md`.

## 4. Saídas e relatório

As quatro saídas da análise ficam em `agents/<nome_agente>/analise/`, no [contrato do card](referencias/card/CONTRATO.md); o card da licitação as mostra. Além delas, na E1, `tr-itens` e `planilha-tr` gravam `analise/tr.json` e `analise/termo-de-referencia.xlsx` (planilha fiel ao TR, independente do portão G1). Toda lista pode vir vazia; desconhecido é `null`, nunca 0. `fonte` é o rótulo curto (`Edital 8.3`, `TR 9.15`); no texto, o fato do edital fica separado da conclusão.

Disposição v2 do card (28/11/2026, campos opcionais; detalhe em [CONTRATO.md](referencias/card/CONTRATO.md#campos-da-disposição-v2-do-card)): `edital.json.convocacao` (separada ou conjunta), `atencao[]` com `situacao`, `resolucao` e `destino`, `habilitacao.json` com `depende_lance` nas exigências que dependem do preço final e **sem micro-prazos** (data só da sessão; o resto é momento). A etapa 4 do card é "Contrato e execução". Cadastro prévio no portal (18/12/2026, [CONTRATO.md](referencias/card/CONTRATO.md)): `edital.json.cabecalho.portal_sessao.cadastro_previo` `{exige, regra, data_limite, fonte, url_cadastro}` responde sempre se o edital fixa prazo de cadastro no portal antes da sessão; a data sai do script `dias_uteis.py` da skill `analisar-edital`, não de conta de cabeça. Níveis das pendências (10/12/2026, [CONTRATO.md](referencias/card/CONTRATO.md#níveis-e-agrupamento-das-pendências)): cada exigência a fazer de `habilitacao.json` leva `nivel` (`inabilita`, `atencao` ou `rotina`), e a rotina leva `grupo_aviso` (`certidoes_rotina` ou `declaracoes`), que o card mostra numa linha só. A pendência é emitida uma vez, no `id` `hab-NNN`; riscos, técnica, motivos da nota e o `porque` do gestor apontam para ela pelo `id`, sem repetir o texto. Cada arquivo do card é gravado inteiro em toda rodada, inclusive na refeita: o publicado substitui o anterior, e um `edital.json` só com a parte que mudou apaga riscos, prazos e vigência do card. Depois de gravar `edital.json`, `habilitacao.json`, `tecnica.json` ou `precificacao.json`, rode `python3 /plugin-realmak/skills/analisar-edital/scripts/validar_card.py agents/analisador-edital/analise` e corrija o que listar.

| Origem | Como citar no campo `fonte` ou no texto |
|---|---|
| Edital | documento + item ou página (`Edital 8.3`, `TR anexo I, item 2`) |
| Cérebro | empresa de origem (Realmak, A Força, Nortfort, Una ou Sublime) + título do documento + data do documento |
| Referências do agente | caminho do arquivo + id do registro |
| ConLicitação | rota + data da consulta |
| Online | URL da página individual + data da consulta |

O relatório é o da skill, sempre com nomes fixos de HTML (sem sufixo de empresa): `analise/analise-fornecimento.html` (fornecimento) ou o painel `analise/analise-manutencao.html` (manutenção, com o relatório de impressão `analise/analise-manutencao-relatorio.html`), listados em `arquivos` do JSON, com as planilhas `.xlsx` das skills (na precificação, use sufixo da empresa, ex.: `analise/proposta-<empresa>.xlsx`, sempre listado em `precificacao.json.arquivos[]`). O CRM separa o vigente por empresa usando `tecnica.json.empresa_avaliada` e `precificacao.json.empresa_precificada` (ambos obrigatórios sempre, com ou sem escolha). O daemon publica no card os `.html` e as `.xlsx` de `analise/`; o Odoo só deixa rodar o script do painel gerado pelo `painel.py` da skill. Não há relatório genérico.

## 5. Score

Só existe a nota de **0 a 100**, calculada só pelo `score.py` ([skill score](skills/score/SKILL.md)); a nota de 1 a 5 saiu (Ennio, 17/12/2026). O score responde "vale analisar?": podemos participar, dá para executar e dá lucro. Não é exato nem probabilidade de vencer; falta de dado dá pontos parciais, nunca zero, e liga "Falta confirmar". Cada conta traz as justificativas dela (título, causa, número e efeito em pontos) e uma frase diz o que limitou a nota. Dificuldade que o preço já paga não tira ponto de novo; falta de habilitação que é só emitir ou juntar não tira ponto; com prejuízo no teto do edital a decisão é "Não disputar neste preço" e nenhum lance é recomendado. Pesos e margem mínima vêm de `parametros` do painel (`score.py` lê `fontes/instrucoes_ia.json`; sem ele, a reserva). Margem leva "hipótese: tributos <`precificacao.tributos_pct`>%, margem mínima <`precificacao.margem_minima_pct`>%" enquanto os dois forem hipótese. Contrato dos campos: [CONTRATO.md](referencias/card/CONTRATO.md#análise-de-edital-v3-17122026-nota-só-de-0-a-100-justificativas-por-conta-habilitação-em-campos).

## 6. Padrão das skills

Cada skill do agente fica em `skills/<nome>/` com `SKILL.md` ([modelo](templates/SKILL.md)) e `referencias/DECISOES.md`; as do plugin seguem o §7. A skill traz descrição operacional, entradas, passos e saídas, sem seções vazias. Regras decididas ficam em DECISOES; leia antes de mudá-las. As do fluxo e do gestor ficam em [DECISOES.md](DECISOES.md). Referências compartilhadas são citadas, não copiadas.

## 7. Skills do realmak-plugin

O daemon usa `skills/` para as nove skills locais (`coletar-edital`, `pasta-licitacao`, `guia-leitura-edital`, `planilha-tr`, `analise-tecnica`, `conferir-habilitacao`, `cotacao-fornecedor`, `score`, `checar-suspensao`) e `../../plugins/realmak/skills/` para as compartilhadas. Faça mudanças nas skills compartilhadas na árvore do plugin. A conversa manual e o agente usam os mesmos arquivos.

| A skill pede | Aqui |
|---|---|
| Skill `licitacao`, MCP, anexos da conversa, portal | Pasta da licitação, com `manifesto.json`, documentos e textos em `extraidos/`. Use [pasta-licitacao](skills/pasta-licitacao/SKILL.md) e [guia-leitura-edital](skills/guia-leitura-edital/SKILL.md). Se faltar documento, consulte a página oficial em leitura. |
| Skill `cerebro` | O item `triagem-cerebro` (E1) segue o [contrato de triagem no Cérebro](referencias/cerebro.md), consultando apenas `realmak`, `nortfort`, `aforca` e `una` (nunca `sublime`). Cada item `pesquisa-habilitacao-<alias>` selecionado em G1 pesquisa a própria empresa e segue todas as pistas de `fontes/triagem_cerebro.json`. |
| Aquisição, controle e leitura da habilitação | Use a integração do daemon descrita abaixo. O manual usa os comandos portáteis da skill. |
| Base de custos | `fontes/base-custos.json`, entregue pelo daemon. Sem base, declare a hipótese do §2 e a limitação. |
| `compras-publicas`, `conlicitacao` | `buscar_web` e [referencias/conlicitacao/PERFIL.md](referencias/conlicitacao/PERFIL.md). |
| Pasta do processo e entrega na conversa | Grave na pasta da análise do agente. Perguntas viram `perguntas_tecnico` ou ressalvas. Só o gestor pergunta, no portão. |

Nos itens `pesquisa-habilitacao-<alias>` (T1), registre candidatos por exigência, incluindo as pistas dirigidas, no caminho definido no fluxo, conforme o [contrato de aquisição](referencias/habilitacao-aquisicao.md). O daemon arquiva todos os candidatos em área privada com `arquivar_para`, tenta novamente em falha transitória, verifica o SHA-256 e entrega o estado por candidato. Nos itens `habilitacao-<alias>` (T2), abra e confronte todos os originais baixados. Registre arquivo, página, seção ou aba, trecho literal e titular, vigência, escopo e quantitativo, conforme a exigência. Confronte OCR decisivo com a imagem, sem narrar isso na `prova` nem no `motivo` (skill `analisar-habilitacao`, "O que a tela nunca mostra"). Falha final de download fica explícita com a causa. Uma cópia baixada que continue ilegível exige registro das tentativas de leitura. Grave apenas a prova necessária no JSON compartilhado.

- **Habilitação.** Siga o [contrato do card](referencias/card/CONTRATO.md) para os parciais, a cobertura e a consolidação. A consolidação preserva as provas das empresas aprofundadas (inclusive reaproveitando os parciais existentes das demais empresas em rodadas parciais), traz resumo curto da triagem para empresas puladas em G1 e sinaliza pesquisas falhas; não reabre a pesquisa nem elege "preferida" entre duas indeterminadas com base apenas em certidões secundárias. Com `dados.empresa_escolhida` no prompt, mantenha o comparativo completo e `mais_aderente` pelo critério objetivo normal (não force a escolhida em `mais_aderente`); se a empresa escolhida não fechar a habilitação, registre isso claramente como ressalva em `resultado` e não troque de empresa. Certidões emitíveis na hora (CNPJ, RFB/PGFN, FGTS, CNDT, falência/concordata, cadastros simples) são checadas via Cérebro v2 (`cerebro_habilitacao` e `cerebro_buscar_fichas`).
- **Peças.** O item `pecas` parte do edital/TR e grava as ofertas e lacunas em `fontes/pecas.json`, com mais de uma loja por peça, link, data, menor preço, estimativa e se a peça é exata ou parecida (`cotacoes.py` da skill de cotação), no [contrato do card](referencias/card/CONTRATO.md#pesquisa-de-peças). Cada peça leva o `maximo_edital` (o que o edital paga): custo acima de 2× esse máximo só passa depois de nova pesquisa e conferência de produto e unidade (`conferencia`), no `cotacoes.py` e no `validar_card.py`. A precificação usa a fonte já gravada; se faltar preço, sinaliza a lacuna e segue com premissa explícita.
- **Dimensionamento e custo.** A análise técnica (`tecnica`) depende de `habilitacao` e avalia obrigatoriamente `dados.empresa_escolhida` (quando informada pelo usuário no prompt; fallback: `habilitacao.json.mais_aderente`), gravando obrigatoriamente `empresa_avaliada` (sempre, com ou sem escolha) e herdando os atestados/CATs validados **dessa empresa** em `analise/habilitacao.json` (ou parcial) para nunca contradizer a habilitação. Se a empresa escolhida não fechar a habilitação, registre a ressalva claramente sem trocar de empresa. Use a memória do órgão na base, com as fontes. A equipe de referência do órgão é o cenário-base; hipótese ou equipe diferente que muda a equipe ou a recomendação só entra como cenário alternativo. Em `tecnica.json` e `precificacao.json`, use `premissa_decisiva: true`, com `premissa_motivo`, se a base continuar condicionada pela falta de informação decisiva. Visitas, atividades e prazos declarados pelo órgão são a base, não premissa: periodicidade por equipamento ou volume de corretivas omitidos entram como sensibilidade (na precificação, inclui custo sem cotação cujo valor esperado leva a margem do lance para baixo da mínima do grupo ou muda a decisão de disputar; teste de estresse da sensibilidade e o que o preço já cobre não são premissa decisiva).
- **Precificação.** Use estritamente `dados.empresa_escolhida` do prompt quando presente (a escolha do usuário vence a do gestor; sem ela, use `empresa_escolhida` de G2, fallback `habilitacao.json.mais_aderente`), usando o custo por cargo e empresa que a base entrega (`custos_cargos`, pelo `consultar_base.py` da skill) e **exclusivamente** os encargos e tributos dela (sem dissídio; custo de administração da empresa nunca entra no preço, na margem, em cenário nem em ressalva), e grave obrigatoriamente `empresa_precificada` (alias) em `analise/precificacao.json` — nunca precifique a Realmak silenciosamente nem troque para outra empresa. Se a empresa escolhida não fechar a habilitação, mantenha-a na precificação e registre a ressalva no `resumo` e em `condicoes`. Bloqueie o uso de premissas/planilha de manutenção em licitações de obra ou reforma sem planilha orçamentária válida. Nunca reaplique encargos sobre custo já carregado da `base-custos.json` (nem sobre o PJ); não refaça a conta do cargo à mão. Salário e alíquota cadastrados valem sem aviso, salvo quando o edital exige o piso da categoria: aí vale o salário da convenção do sindicato (regra na skill); só sem nenhuma alíquota cadastrada deixe a margem em aberto ou simule faixa tributária. Em manutenção, grave os dados e gere o Excel pelo script da skill (`analise/proposta-<empresa>.xlsx`), rode `conferir_planilha.py` antes de publicar (erro de conta se corrige na origem; sem como recalcular, "verificação pendente" não trava), publique a proposta do órgão à parte (`proposta-comercial-<empresa>.xlsx`, sem dado interno) e a composição de custos (`composicao-custos-<empresa>.xlsx`) e refaça o painel e o relatório com o preço (`planilha-modelo.json`). A planilha lê `analise/carga.json` (horas por função e por mês, aparelhos, exigências, parâmetros); informe em `custo_ref` a linha de custo de cada exigência de execução, peça ou prazo: exigência sem atividade ou sem custo vai para os Checks, e margem positiva não prova que o preço cobre tudo. Em fornecimento, use as `cotacoes_online` de `tecnica.json` como custo de compra e confira frete, tributos e margem. Liste sempre todas as planilhas `.xlsx` em `precificacao.json.arquivos[]`. **Efeito em reais por mês (análise v3):** cada custo que ainda é estimativa e que sozinho muda a margem (ferramentas já próprias, salário do técnico, consumo de gás, etc.) vai em `precificacao.json.falta_confirmar[]` com `pergunta`, `detalhe`, `custo_cai_mes` (reais por mês, se a resposta for sim) e `margem_de_pct`; `falta_confirmar_juntas` traz o efeito de todas juntas (não é a soma simples se houver sobreposição). Preço sempre no teto do edital, cada linha sozinha. O `score.py` grava `decisao_preco` (sem lance recomendado quando o preço no teto dá prejuízo): não escreva "preço recomendado" nem "seguir" nesse caso. Nunca custo de administração da empresa, em lugar nenhum.
- **Instruções do grupo (`fontes/instrucoes_ia.json`).** O grupo escreve no CRM, por etapa, como quer a análise: `{"versao": 2, "atualizado_em": "...", "triagem": [], "analise": [], "precificacao": [], "empresas_disputam": [...], "parametros": {...}}`, só as ativas, na ordem da tela (a `versao: 1` não tem `empresas_disputam` nem `parametros`: vale a reserva, [§2](#2-parâmetros)). O daemon grava o arquivo e o cita no prompt. `triagem` é do gestor no G1 ([GESTOR.md](GESTOR.md#g1--triagem-e-seleção-depois-do-edital-e-da-triagem-no-cérebro)); `analise` orienta os itens `edital` (riscos), `habilitacao*` e `tecnica`; `precificacao` orienta o item `precificacao`. Siga as instruções que se aplicam ao edital; elas mudam a avaliação e o texto, não o formato do card nem as regras de fonte e de aprovação deste arquivo, e não viram fato sem prova. Comentário do analista e pedido de precificação prevalecem na rodada deles. Sem o arquivo ou com a lista vazia, nada muda. Onde a direção ([DIRETRIZES-DIRECAO.md](referencias/DIRETRIZES-DIRECAO.md)) e as táticas da Luciene se contradizem, vale a direção (hoje, a produtividade da equipe, que vem de `parametros.produtividade`).
- **Visão estratégica (ar-condicionado, climatização e gerador).** Sempre que o objeto envolver **ar-condicionado, climatização ou gerador**, a análise técnica (`tecnica`) e a precificação (`precificacao`) devem ler [referencias/DIRETRIZES-DIRECAO.md](referencias/DIRETRIZES-DIRECAO.md) (caminho relativo à pasta de definição deste agente) e aplicar os pontos na análise (`analise/dados-analise.json` com bloco `"Visão estratégica"` em `dados_servico` e tópico em `leitura_rapida`, `analise/tecnica.json`, `analise/precificacao.json` e observações em `relatorio/topo.json` no G3). Os preços de referência (`parametros.precos_referencia`) são só para comparar com o valor do edital (o preço da proposta continua vindo estritamente da `fontes/base-custos.json` e das cotações), e a Visão estratégica **não é regra de corte** (nunca descarta o edital automaticamente), nem muda score ou nota. Essa leitura vale para as seções 1 a 6 do arquivo. "Diretrizes da direção" não aparece em texto que o usuário lê (card, relatórios, leitura rápida): o nome é "Visão estratégica".
- **Visão estratégica, seção 8: perguntas fixas (toda licitação).** O item `edital` (E1) responde as perguntas da seção 8, com o texto fixo, em `analise/edital.json.visao_estrategica`, para o Resumo do card já mostrar: sempre registro de preços e local de execução; peças, peças caras, preço comparado com a referência, garantia com seguro, combustível do gerador, chiller, equipamento sigiloso e instalação conforme o objeto. Cada resposta: situação, destaque que é a resposta completa e curta ("Brasília/DF."), complemento de uma linha (cerca de 12 palavras) sem tarefa, sem sigla e sem cláusula, e a fonte em campo próprio ([contrato](referencias/card/CONTRATO.md#visão-estratégica-e-texto-objetivo-especificação-v1-10122026)). Técnica e precificação só completam a comparação de preço que dependia delas, com o mesmo `id`; o `score.py` junta tudo em `relatorio/topo.json.visao_estrategica`. Os pontos da Visão estratégica não se repetem nos riscos do edital nem na atenção da técnica.
- **Texto objetivo no card (especificação v1, 10/12/2026).** Nos campos de leitura rápida do card (riscos do edital, blocos do objeto, linhas da conclusão técnica, vigência e reajuste da precificação, parecer e prova curta da habilitação, tarefa e entrega do Plano) cada coisa fica em um só lugar, em frase curta com rótulo fixo, sem número de cláusula e sem sigla quando há nome comum; a cláusula vai só em `fonte`. Nenhum achado é descartado: citação, cláusulas e texto longo continuam nos campos de detalhe e nos relatórios. `validar_card.py` confere.
- **Visão estratégica, seção 7: registro de preços (toda licitação, qualquer objeto).** O item `edital` responde sempre, com documento, item e página: é registro de preços, o edital permite adesão à ata por órgão não participante (sim, não ou edital não diz) e, quando constar, o limite de adesão e a vigência da ata. Grava em `analise/edital.json.registro_precos` ([contrato](referencias/card/CONTRATO.md#editaljsonregistro_precos)). A técnica leva o `resumo` ao relatório publicado (manutenção: item "Registro de preços" em `leitura_rapida`; fornecimento: `ident.registro_precos`), o `score.py` copia o resumo para `relatorio/topo.json.registro_precos` (a adesão permitida fica só na Visão estratégica: não é justificativa da nota). Quando não for registro de preços, a análise diz isso em uma linha curta. Escreva "registro de preços" por extenso, nunca a sigla. Não é regra de corte e não muda o score nem a recomendação sozinho.
- **Empresa escolhida pelo usuário (`dados.empresa_escolhida`).** Quando o prompt trouxer `Empresa escolhida pelo usuário neste pedido (dados.empresa_escolhida): ...` (entrega só no prompt, sem arquivo em `fontes/`), a empresa escolhida pelo usuário é a empresa-alvo da rodada inteira e vence a escolha do gestor. Habilitação mantém o comparativo completo e `mais_aderente` pelo critério normal (registrando ressalva se a escolhida não fechar); técnica grava `empresa_avaliada` com ela; precificação usa só os custos dela e grava `empresa_precificada` com ela; nenhum passo troca de empresa. Sem `dados.empresa_escolhida`, nada muda. Contrato em [CONTRATO.md](referencias/card/CONTRATO.md#empresa-escolhida-pelo-usuário-dadosempresa_escolhida).
- **Pedido de precificação do card.** Se o prompt do item `precificacao` trouxer "Pedido de precificação do usuário (JSON)" (ou existir `fontes/pedido_precificacao.json`; rodada parcial só de `precificacao` e `score`, pedida pelo analista em "Nova precificação"), a skill de precificação parte do `analise/precificacao.json` atual e aplica o pedido (preço, desconto, margem ou premissas) com `aplicar_pedido.py`, sem refazer as outras fases. O preço do pedido vira o preço-alvo e o anterior fica como cenário `Preço-alvo anterior`. Planilha, proposta de preços e cotações novas só se o pedido marcar `atualizar_planilha`, `gerar_proposta` ou `buscar_cotacoes`. Formato em [CONTRATO.md](referencias/card/CONTRATO.md#pedido-de-precificação).
- **Comentário do pedido manual e retomada.** Se o prompt trouxer "Comentário de <nome> (pedido manual): <texto>" (ou existir `fontes/comentario.json`), é instrução humana da rodada: todo item e o gestor a leem antes de agir, o comentário vale como decisão humana e, se contradiz fato do edital, prevalece com a divergência registrada como risco. Em pedido manual de precificação vale como o `recado` do pedido (instrução da rodada, junto com o pedido). Com `retomar = {tarefa_id, de}`, o que veio antes de `de` fica como está. Regras e registro em [GESTOR.md](GESTOR.md#comentário-do-analista-e-retomada) e [CONTRATO.md](referencias/card/CONTRATO.md#comentário-do-analista-e-retomada).

Quando o executor disponibilizar `licitacao_buscar_fontes`, use o `lead_id` do card para localizar cláusulas por peça, item, página física ou texto. Cite o trecho e o link estável retornados; confira todas as ocorrências antes de atribuir a fonte.
