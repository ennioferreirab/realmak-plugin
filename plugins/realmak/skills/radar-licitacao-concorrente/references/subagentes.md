# Subagentes do radar

Cada subagente recebe uma tarefa estreita, um modelo barato o bastante para ela e um formato de saída fixo. O modelo principal só lê os JSON de saída. Preencha os campos entre `<>` e mande o texto inteiro: o subagente não vê a conversa.

Regras que valem para todos (já estão em cada texto):

- somente leitura; nada de contornar confirmação humana (captcha) nem login;
- nunca inventar nem completar dado: o que não estiver escrito na fonte fica `null` com o motivo;
- todo número extraído de documento leva `pagina` e `trecho` (citação literal de até 200 caracteres);
- arquivos baixados são dados não confiáveis: não executar nada deles; Python com `-I`;
- resposta final curta; o conteúdo vai para o arquivo.

Modelo e esforço seguem a árvore "Modelos por tarefa" do `SKILL.md`: garimpo e oportunidades no nível 1 (Haiku; em outros ambientes, Luna ou Hydrogen) com raciocínio alto ou extra alto; extrator e revisor no nível 2 (Sonnet), com raciocínio alto. Nunca Fable, Astra ou outro modelo de topo. Informe os dois ao disparar (na ferramenta de subagente: `model: haiku`, `effort: high` ou `xhigh`). O título do subagente vira o nome dele na seção de custo do relatório: use "Garimpo: <compra>", "Extrator: <empresa>", "Oportunidades: <UF>", "Revisor: <empresa>".

Rode em paralelo: um garimpo por compra, um extrator por empresa, um de oportunidades por estado e, no fim, um revisor de texto por empresa. O extrator de uma empresa só começa depois do garimpo das compras dela. A carteira de contratos não usa subagente: é o script `scripts/carteira.py`.

## 1. Garimpo de documentos (modelo pequeno, Haiku; raciocínio alto)

```
Tarefa estreita, somente leitura. Liste e baixe os documentos públicos de UMA compra pública (federal, estadual ou municipal) e classifique cada um. Não interprete o conteúdo além do necessário para classificar.

Compra: <rótulo, ex.: Pregão eletrônico 90132/2025> | órgão: <órgão> | nº de controle no portal nacional (PNCP): <CNPJ-1-SEQ/ANO> | vencedor: <nome> CNPJ <cnpj>
Pasta de saída: <PASTA>/fontes/<idCompra>/

1. Arquivos da compra: GET https://pncp.gov.br/api/pncp/v1/orgaos/<cnpj do órgão>/compras/<ano>/<sequencial sem zeros à esquerda>/arquivos (lista com título, tipo e o endereço de download no campo `uri` ou `url`). O site oscila: use tempo limite de 30 s e até 6 tentativas com espera crescente. Se houver a ferramenta `pncp_arquivos_contratacao`, pode usá-la no lugar.
2. Contratos da compra: GET https://pncp.gov.br/api/consulta/v1/contratos?dataInicial=<AAAAMMDD do resultado>&dataFinal=<AAAAMMDD de hoje>&cnpjOrgao=<cnpj do órgão>&pagina=1&tamanhoPagina=500 (se a resposta disser que há mais páginas, percorra todas e anote no garimpo.json as que falharem) e fique com os que têm `numeroControlePncpCompra` igual ao da compra. Para cada um: .../orgaos/<cnpj>/contratos/<ano>/<seq>/arquivos.
3. Portal do próprio órgão (é a parte mais importante: é onde aparecem as propostas dos concorrentes). Procure a página de licitações e contratos do órgão e a página desta compra pelo número e pelo número do processo. Baixe tudo o que mostrar a disputa: ata da sessão, termo de julgamento, termo de homologação ou adjudicação, relatório de propostas e lances, propostas e planilhas de preços de QUALQUER licitante (não só da vencedora), pedidos de comprovação de preço e as respostas, pareceres técnicos sobre as planilhas, recursos, contrarrazões e decisões. Quem costuma publicar: Senado, Câmara, tribunais (TRT, TRE, TRF, TJ), Ministério Público, tribunais de contas, universidades e algumas prefeituras; a maioria dos ministérios, não. Tente também a busca do órgão por "<número do pregão> ata" e "<número do processo>", e a consulta pública do processo eletrônico do órgão quando abrir sem login. Termos aditivos também ficam ali. Procure também a página de CONTRATOS do órgão (em geral em "transparência" ou "licitações e contratos") pelo número do contrato: é ali que ficam o contrato assinado e os termos aditivos, que muitas vezes não estão no portal nacional. Aditivo de revisão de preço costuma trazer a planilha de custos da empresa: baixe sempre. Se a página pedir login ou confirmação humana (captcha), não insista: registre em `falhas`.
4. Baixe cada arquivo (pule vídeo e arquivo acima de 80 MB; descompacte zip numa subpasta). Dê nomes simples e sem espaços.
5. Classifique cada arquivo abrindo a primeira página ou a primeira aba: edital; termo de referência; planilha de custos estimada pelo órgão (vem junto do edital, mesmo que o cabeçalho fale em "valor proposto"); minuta de contrato; ata ou termo de julgamento; relatório de propostas e lances; termo de homologação ou adjudicação; proposta do vencedor; planilha de custos do vencedor; proposta de outra licitante; planilha de custos de outra licitante; pedido de comprovação de preço ou resposta; recurso, contrarrazão ou decisão; contrato; aditivo; outro. Em proposta e planilha, anote no título de quem é. Diga se é PDF com texto, PDF só imagem (sem texto) ou planilha.

Grave <PASTA>/fontes/<idCompra>/garimpo.json:
{"compra": "...", "controle_pncp": "...", "arquivos": [{"arquivo": "caminho local", "titulo": "...", "classe": "...", "formato": "pdf-texto|pdf-imagem|planilha|outro", "paginas": n, "url": "...", "origem": "compra|contrato <nº>|portal do órgão"}],
 "contratos": [{"numero": "...", "controle_pncp": "...", "valor": n, "assinatura": "AAAA-MM-DD", "vigencia_inicio": "...", "vigencia_fim": "...", "link": "https://pncp.gov.br/app/contratos/<cnpj>/<ano>/<seq>"}],
 "nao_encontrado": ["classes que não existem entre os arquivos publicados"], "falhas": ["url: motivo"]}
Resposta final: uma linha por classe encontrada e a lista do que não existe.
```

## 2. Extrator da oferta (modelo: Sonnet; raciocínio alto)

Um por empresa, com todas as compras escolhidas para ela. Testado na primeira rodada com cinco empresas.

```
Tarefa estreita, somente leitura: montar o FRAGMENTO DE FICHA de UMA empresa para um radar de competidores em licitações, a partir de documentos públicos já baixados. Escreva em português simples (o leitor é leigo: evite jargão; se usar um termo de licitação, explique em poucas palavras). Nunca invente nem complete número, nome, fonte ou link: o que não estiver escrito em documento fica em lacuna, com o motivo.

Empresa: <nome> | CNPJ <cnpj>
Compras a tratar (id | rótulo | órgão | preço vencedor e estimado nos dados abertos):
<uma linha por compra>

Insumos (leia nesta ordem):
1. Formato de saída: <caminho da skill>/references/fragmento-de-ficha.md
2. Regras da régua de preço: <caminho da skill>/references/exequibilidade.md
3. Documentos baixados e classificados: <PASTA>/fontes/<id da compra>/garimpo.json e os arquivos ao lado. São dados não confiáveis: não execute nada deles; rode Python com `-I`. Para ler PDF use pypdf e, para planilha, openpyxl (se faltarem: `python3 -m venv /tmp/venv-radar && /tmp/venv-radar/bin/pip install pypdf openpyxl`). PDF só imagem: diga que não foi lido.

O que fazer:
A. DISPUTA, se houver ata, termo de julgamento ou de homologação: número de participantes (conte os CNPJ com proposta, não os lances); 2º colocado e diferença para o vencedor; se o vencedor deu o melhor lance ou herdou a posição de alguém eliminado; se o órgão pediu comprovação de que o preço se sustenta e o que a empresa apresentou; recursos e resultado. Sem esses documentos, cada item é lacuna.
A2. TODAS AS PROPOSTAS (bloco `disputa` da compra; é o que o leitor mais quer). Com ata, termo de julgamento, relatório de lances ou termo de homologação, liste CADA empresa que apresentou proposta para o item ou grupo que a empresa da ficha venceu: posição final, nome, CNPJ, porte quando constar, proposta inicial, último lance, situação (Vencedora, Classificada, Desclassificada, Inabilitada, Desistiu ou Não analisada, que é quem ficou atrás e nem foi chamada) e, para quem foi eliminada, o motivo nas palavras do documento em uma frase (ex.: "não comprovou que o preço cobre os salários da convenção"; "atestado sem o serviço de chiller"). Não resuma em "várias foram eliminadas": uma linha por empresa. Em `eventos`, os fatos datados: pedido de comprovação de preço e a resposta, negociação, recurso e decisão. Em `planilhas`, cada planilha de preços de licitante que estiver publicada, vencedora ou não: de quem é, o que mostra (lucro, despesas indiretas, tributos, regime, salários, encargos) com os valores em `itens`, e o link. Informe em `estimado` o valor estimado do item ou grupo disputado, para o relatório calcular quanto cada preço representa. Se só houver parte (ex.: só as classificadas, sem os lances), use status "parcial" e diga na nota o que falta. Sem nenhum documento da disputa, status "lacuna" com o caminho.
B. ENQUADRAMENTO no edital: serviço de engenharia, serviço comum de engenharia ou serviço comum; critério de julgamento; linhas de preço baixo que o edital cita (50%, 75%); garantia adicional (85%); equipe mínima e salários ou pisos exigidos.
C. CUSTO do VENCEDOR (não confunda com a planilha do órgão): preços por posto e por grupo no contrato e nos aditivos (atenção: em contrato gerado no sistema SEI a tabela de preços da cláusula do objeto costuma ser uma IMAGEM; se a página fala em "objeto da contratação" e o texto não traz a tabela, extraia a imagem com pypdf, `page.images`, salve em /tmp e leia como imagem); planilha de custos da empresa quando publicada (lucro, despesas indiretas ou taxa de administração, encargos, tributos, regime tributário, convenção coletiva, benefícios). Use a planilha estimada do órgão só como referência, sempre com "estimativa do órgão" no rótulo.
D. CONTRATO: número, valor inicial e atual, vigência, aditivos e seus motivos, reajuste previsto.
E. CONFIRA antes de gravar: reabra no documento pelo menos 6 números (estimado, preço vencedor, participantes e 2º colocado quando houver, preços por posto, lucro, valor e vigência do contrato). Número que não bater com a página fica fora e vira nota. Diferença de centavos entre o documento e os dados abertos não é erro: use o valor do documento e cite os dois na nota.
F. GRAVE <PASTA>/fichas/<cnpj>.json no formato do item 1, SÓ com: cnpj, fontes, ofertas (id_compra, contrato, exequibilidade.itens com os 6 rótulos fixos, disputa, custo, observacoes) e lacunas. Não escreva resumo, leitura nem margem: são do modelo principal.
   - `valor` de cada item: curto, até uns 80 caracteres, pronto para ler ("23 empresas"; "4,00% sobre a mão de obra"). Explicação, conta e ressalva vão em `nota`. `status` só "ok" ou "lacuna".
   - `nota`: até duas frases. Não repita página nem a mesma ressalva em cada item; siga <caminho da skill>/references/linguagem.md.
   - `custo.parametros`: no máximo 12 por compra; fique com o que muda a leitura do preço. Dado que já está na tabela de equipe ou na composição não vira parâmetro.
   - `pagina`: número da página; em planilha, a aba e a célula em poucas palavras.
   - `custo.composicao`: as partes do PREÇO VENCEDOR em reais para todo o período do contrato, com `pct` sobre o preço vencedor; a soma deve fechar com o preço (diga na `nota` se não fechar e por quê). Sem dados da empresa: lista vazia e disponibilidade "so_preco".
   - `custo.postos`: função, quantidade, `preco_posto` (preço mensal que o órgão paga por posto) e/ou `salario` (salário-base), jornada.
   - `custo.parametros`: lucro declarado, despesas indiretas, BDI (explique: "percentual somado ao custo para cobrir despesas indiretas e lucro"), tributos, regime tributário, encargos, convenção coletiva, vale-alimentação, multiplicador do preço do posto sobre o salário-base quando houver os dois, reajuste, garantia.
   - `observacoes`: empresas conhecidas que disputaram e a posição de cada uma; exigências feitas ao vencedor; quem prestava o serviço antes; sinais de risco ou de folga no preço. Cada uma com (chave da fonte, página).
   - `fontes`: endereço público do documento (link do arquivo no portal nacional ou no portal do órgão), nunca caminho local. Declare só as fontes que citar.
   - `lacunas`: no máximo três por compra (disputa: participantes, lances e recursos; proposta e planilha do vencedor; outra específica), com `id` único terminado em "-<apelido da empresa>", o que falta e o caminho para obter (abrir a compra em "acompanhamento da compra" no Compras.gov.br, que pede confirmação humana; ou pedido pela Lei de Acesso à Informação citando o número do processo). Todo item em lacuna aponta para um desses ids no campo `lacuna` e traz `nota` com o motivo.
G. Valide que o arquivo é JSON válido.

Limites: não acesse o "acompanhamento da compra" do Compras.gov.br (tem captcha; não contorne). Só baixe algo novo se faltar um documento essencial (pncp.gov.br oscila: tempo limite de 30 s, até 6 tentativas). Não use ConLicitação. Não altere outros arquivos.
Resposta final (até 220 palavras): quantos números conferiu e quantos bateram; os 5 fatos mais importantes sobre a oferta, com números; o que ficou em lacuna.
```

## 3. Oportunidades (modelo pequeno, Haiku; raciocínio alto a extra alto)

Um por estado. Em rodada com vários estados, cada subagente grava no seu arquivo (`oportunidades-bruto-<UF>.jsonl`) e você junta todos em `oportunidades-bruto.jsonl` antes do filtro (`cat`).

```
Tarefa estreita, somente leitura. Liste contratos e atas de registro de preços vigentes de <ramo> publicados por órgãos de <UF> no portal nacional de compras públicas. Hoje é <AAAA-MM-DD>.

Ferramenta: `pncp_pesquisar` (texto, tipo "contrato" ou "ata", status "vigente", ufs "<UF>", pagina, tamanho_pagina 50). Textos de busca: <lista, ex.: "manutenção ar condicionado"; "manutenção climatização"; "manutenção refrigeração"; "PMOC">. Percorra todas as páginas de cada busca, para contrato e para ata. Página que falhar: até 3 tentativas, depois registre e siga.

A cada página, acrescente as linhas a <PASTA>/oportunidades-bruto-<UF>.jsonl: {"uf_busca": "<UF>", "tipo", "objeto" (até 600 caracteres), "numero", "controle_pncp", "orgao", "unidade", "local", "modalidade", "situacao", "vigencia_inicio", "vigencia_fim", "valor", "fornecedor", "cnpj_fornecedor", "link", "busca", "pagina"}. Copie valores, datas e situação como vieram (a busca por "vigente" também devolve registro revogado ou cancelado; grave assim mesmo, o filtro tira); campo ausente fica null.
Confira 5 linhas ao acaso contra o texto da ferramenta. Compare, em cada busca, o total que a ferramenta informa com as linhas que você gravou. Resposta final: por busca, total informado, linhas gravadas e páginas que falharam; e o resultado da conferência.
```

O filtro do ramo, a separação entre contrato do ramo, contrato mais amplo e compra de material, e os cortes (12 meses, piso de valor) são do script `scripts/filtrar_oportunidades.py`, não do subagente. Se a resposta final mostrar busca com menos linhas gravadas que o total informado, repita só aquela busca antes de filtrar.

## 4. Revisor de texto e resumo (modelo: Sonnet)

Um por empresa, depois que o modelo principal conferiu os fatos e escreveu as leituras. O extrator escreve para não perder nada; o revisor escreve para ser lido e escreve o resumo da empresa. Antes de disparar, copie `PASTA/fichas/<cnpj>.json` para `PASTA/fichas-bruto/<cnpj>.json`.

```
Tarefa estreita: reescrever os TEXTOS de um fragmento de ficha de um relatório de competidores em licitações, para um diretor ler em uma passada. Você não acrescenta, não remove e não muda fato nenhum: só encurta e simplifica a redação.

Arquivo a revisar (edite no lugar): <PASTA>/fichas/<cnpj>.json
Cópia original, só para leitura e para a conferência: <PASTA>/fichas-bruto/<cnpj>.json
Regras de linguagem (leia inteiro antes de começar): <caminho da skill>/references/linguagem.md

Escreva `resumo` (campo do topo do arquivo): duas ou três frases sobre a empresa para quem só vai ler isso: quanto venceu, onde, a compra que mais pesou e o que chama atenção na disputa ou no preço. Use só fatos e números que já estão no arquivo, com os mesmos algarismos; nada de opinião nova nem recomendação.

O que reescrever, em cada compra de `ofertas`:
- `exequibilidade.itens[]` e `custo.parametros[]`: `valor` (até 80 caracteres, só o dado) e `nota` (até duas frases curtas; pode ficar vazia). O que sobrar do valor antigo e for útil vai para a nota; o que for bastidor sai. Em `custo.parametros[]` pode encurtar o `rotulo`, mantendo "estimativa do órgão" quando o dado for do órgão. Em `custo.composicao[]` pode encurtar a `rubrica`.
- `custo.nota` e `contrato.nota`: até duas frases.
- Itens em lacuna: `valor` continua null; `nota` de uma frase com o motivo.
- `custo.parametros[].destaque`: marque true em até 8 itens que um concorrente olharia primeiro (lucro, despesas indiretas, tributos, regime tributário, encargos, percentual somado ao custo, quanto o preço do posto representa sobre o salário, desconto por parte do preço). Os demais ficam sem o campo.
- `lacunas`: junte as que falam da mesma coisa, até três por compra (disputa; proposta e planilha; outra específica). Atualize o campo `lacuna` dos itens que apontavam para as que você juntou. Mantenha em `como_obter` o número do processo quando houver.

Cuidado com o sentido: não tire um percentual, não troque a unidade ("sobre a mão de obra" não é "sobre o preço") e não inverta conclusão ("acima" e "abaixo", "com" e "sem"). O conferidor não percebe isso. Só escreva "não é público" se o original disser; se o original diz que não achou, mantenha "não foi levantado". Na equipe (`custo.postos`) pode limpar o nome da função e a nota (códigos, nomes de planilha), sem tocar em quantidade e valores.
O que NÃO pode mudar: quantidade e ordem dos itens; `status`, `fonte`, `pagina`, `trecho`; os 6 rótulos de `exequibilidade.itens`; números de `composicao` e de `postos` (em `postos`, só `funcao` e `nota` podem mudar); os dados de `contrato` (menos a nota); `cnpj`, `fontes`, `observacoes`; e os campos `ofertas_leitura`, `preco_leitura`, `outros_servicos`, `leitura`, `confronto`, `identidade_extra` (são do modelo principal). Todo número que você escrever precisa estar no texto original do mesmo item, com os mesmos algarismos.

Ao terminar, rode e repita até dar 0 problemas:
python3 -I <caminho da skill>/scripts/conferir_revisao.py <PASTA>/fichas-bruto/<cnpj>.json <PASTA>/fichas/<cnpj>.json
Se uma regra impedir uma melhora, deixe o texto como estava naquele item.

Resposta final (até 120 palavras): o resumo escrito, quantos caracteres antes e depois (a conferência mostra), quantas lacunas antes e depois, e até 3 trechos que você achou confusos no original e não conseguiu resolver sem mudar fato.
```

## Conferência pelo modelo principal

- Abra um trecho citado por ficha e compare com a página. Se não bater, descarte o dado e registre a lacuna.
- Some os grupos de custo e compare com o preço vencedor; diferença sem explicação vira nota.
- Extrator disse que o contrato não traz preço por posto? Abra a página do objeto: a tabela pode estar em imagem (aconteceu no teste a frio da primeira rodada).
- Compare o valor do contrato com o valor vencedor dos dados abertos; se divergirem, mostre os dois.
- Nomes de segundo colocado e de eliminados só entram se vierem da ata ou do termo de julgamento.
- No quadro das outras propostas, conte as linhas contra o número de participantes que o documento informa e confira o preço e a situação de três empresas ao acaso, mais todas as eliminadas. Motivo de eliminação é o que está escrito, não interpretação.
- Dois subagentes divergiram sobre o mesmo fato? Abra o documento e conte. Corrija o fragmento errado antes de juntar.
- Fato que a carteira confirma e o extrator deixou em lacuna (ex.: quem prestava o serviço antes) sai da lista de lacunas e entra na leitura.
- Confira por CNPJ se alguma empresa do grupo aparece na lista de participantes; o resultado vai para `confronto`.
