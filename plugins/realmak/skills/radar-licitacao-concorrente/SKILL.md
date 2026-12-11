---
name: radar-licitacao-concorrente
description: Use quando pedirem um radar de concorrentes ou competidores em licitações, a partir de um ramo (por exemplo, manutenção de ar-condicionado no DF ou no país) ou de um CNPJ concorrente. Mostra quem ganha, quanto, onde e com que desconto; destrincha a oferta dos 5 maiores (como foram as outras propostas, exequibilidade, custo, margem estimada); levanta sócios, vitórias e estados de atuação, carteira de contratos, riscos, confronto com as empresas do grupo e oportunidades; e entrega um relatório HTML no modelo fixo, com fonte em cada número e lacunas explícitas.
---

# Radar de competidores em licitações

Responde a uma pergunta: **quem ganha as licitações deste mercado, com que preço, e onde dá para competir?** Usa só dados públicos oficiais. Serve ao grupo hoje e pode virar produto, então cada número sai com fonte e o que não foi possível levantar aparece como lacuna, nunca inventado.

## Entrada

A pessoa informa **um ramo ou um CNPJ**. Faça no máximo quatro perguntas curtas, de uma vez, e só as que a pessoa ainda não respondeu. Se ela disser "roda com o padrão", não pergunte nada.

| Pergunta | Padrão |
| --- | --- |
| Região | A unidade da federação citada (uma ou várias); "Brasil" ou "nacional" lê o país e detalha os 5 estados com mais valor; sem citação, Distrito Federal |
| Período | Últimos 12 meses até hoje |
| Tipo de objeto | Os serviços do catálogo federal que descrevem o ramo (mostre quais escolheu) |
| Faixa de valor | Sem filtro |

No modo ramo, ache os códigos de serviço com `dadosabertos_buscar_servico_catser` (sem essa ferramenta, use a busca do catálogo de serviços em catalogo.compras.gov.br) e diga o que fica de fora. Ramos já mapeados:

| Ramo | Códigos de serviço | Fica de fora |
| --- | --- | --- |
| Manutenção de ar-condicionado | 2771, 22454, 3492 | Contratos de manutenção predial ou de facilities que incluem ar-condicionado sem item próprio |

## Como rodar

Trabalhe numa pasta da rodada (`PASTA`, ex.: `radar-<ramo>-<uf>-<data>/`). Os scripts ficam em `scripts/` desta skill, usam só a biblioteca padrão do Python, guardam cache e podem rodar de novo sem duplicar nada. Quem faz o quê:

| Passo | Quem faz | Sai |
| --- | --- | --- |
| 1. Coleta de base | scripts | `coleta.json`, `perfis.json`, `carteira-<cnpj>.json` |
| 2. Oferta dos 5 maiores e oportunidades | subagentes baratos | `fichas/<cnpj>.json`, `oportunidades.json` |
| 3. Conferência, leitura e revisão de texto | modelo principal e revisor | campos de leitura nas fichas e `geral.json` |
| 4. Relatório | scripts e modelo fixo | `dados.json` e o HTML |
| 5. Conferir e entregar | modelo principal | resposta curta |

### Modelos por tarefa

Cada tarefa vai para o modelo mais barato que dá conta dela. Fable, Astra e outros modelos de topo nunca entram em nenhuma etapa do relatório, nem no design nem na revisão: são caros e não melhoram o resultado.

```
Radar de competidores
├── Nível 0 · script, sem modelo
│   ├── coleta, perfis, carteira               coletar.py · perfil_empresas.py · carteira.py
│   ├── filtro de oportunidades                filtrar_oportunidades.py
│   ├── conferência da revisão                 conferir_revisao.py
│   └── montagem e validação                   preparar_dados.py · custo_execucao.py · juntar_fichas.py · montar_relatorio.py
├── Nível 1 · pequeno (Haiku), esforço alto ou extra alto
│   ├── garimpo de documentos                  um por compra
│   ├── oportunidades                          um por estado
│   ├── paginação e cópia fiel de buscas longas
│   └── conferência por amostra                números e links contra a fonte
├── Nível 2 · médio (Sonnet), esforço alto
│   ├── extrator da oferta                     um por empresa; lê edital, ata e planilhas
│   └── revisor de texto e resumo              um por empresa; escreve o resumo da empresa
└── Nível 3 · principal (Opus), esforço alto
    ├── escolhe as compras e dispara os subagentes
    ├── confere divergências abrindo o documento
    ├── escreve leituras, margem e geral.json
    └── confere o HTML e entrega
```

Regras:
- Suba um nível só quando a mesma tarefa falhar duas vezes na conferência; nunca acima do Opus.
- O principal não lê documento longo nem resposta longa de ferramenta: manda para o nível 1 ou 2.
- Ao disparar, informe modelo e esforço (na ferramenta de subagente: `model: haiku` ou `sonnet`, `effort: high` ou `xhigh`).
- Em outro ambiente, use o equivalente de cada nível (pequeno: Luna ou Hydrogen; médio e principal: o modelo intermediário e o melhor modelo abaixo do topo).

### 1. Coleta de base (scripts, sem gastar modelo)

```
python3 scripts/coletar.py ramo --catser 2771,22454,3492 --uf DF --inicio AAAA-MM-DD --fim AAAA-MM-DD --grupo references/empresas-do-grupo.json --saida PASTA
python3 scripts/coletar.py ramo --catser 2771,22454,3492 --uf BR --top-ufs 5 --inicio AAAA-MM-DD --fim AAAA-MM-DD --grupo references/empresas-do-grupo.json --saida PASTA
python3 scripts/coletar.py cnpj --cnpj 00000000000000 [--uf DF] --inicio AAAA-MM-DD --fim AAAA-MM-DD --grupo references/empresas-do-grupo.json --saida PASTA
```

No modo CNPJ o relatório é sobre uma empresa só: sai uma ficha (a dela), com tudo o que venceu no período, e os passos 2 e 3 valem para essa ficha. Passe `--uf` quando a pessoa pediu uma região; sem ele, vale o país inteiro.

`--uf` aceita um estado, vários separados por vírgula ou `BR`. Com `BR`, a coleta mede todos os estados, escolhe os `--top-ufs` com mais valor e detalha só esses; os demais entram no quadro por estado, sem detalhe. O valor de registro de preços é o teto da ata: confira na saída se algum estado entrou na lista por causa de uma ata só e diga isso no relatório (na primeira rodada nacional, Alagoas ficou em 2º por uma ata estadual de R$ 97 mi).

Gera `PASTA/coleta.json`: ranking, compras com estimado e vencedor, compradores, modalidades, descontos, evolução mensal, a base das fichas dos 5 maiores (presença no país, preço por tipo de órgão, compras no recorte) e as empresas do grupo marcadas por CNPJ. Leva de 10 a 30 minutos por estado grande, porque o Compras.gov.br aceita cerca de 2 consultas por segundo (o país com 5 estados detalhados, 677 compras, leva de 30 a 45 minutos). Leia `avisos` e repita se alguma compra não veio.

```
python3 scripts/perfil_empresas.py --cnpjs <os 5 maiores, separados por vírgula> --saida PASTA
python3 scripts/carteira.py --cnpjs <os mesmos> --saida PASTA --palavras "<palavras do ramo, ex.: ar.condicionado|climatiza|refrigera|VRF|chiller>"
```

`perfis.json` traz cadastro (porte, idade, atividade, sede, capital, regime), sócios (nome completo, papel, data de entrada, faixa etária e CPF como a Receita publica, com parte oculta; quando o sócio é empresa, o estado e os sócios dela) e punições nos quatro cadastros federais. `carteira-<cnpj>.json` traz os contratos em vigor, aditivos, notas faturadas e a equipe com preço mensal do posto (cerca de 10 minutos para 5 empresas). A carteira cobre o Executivo federal e o Senado; o resto vira lacuna automática.

### 2. Oferta destrinchada e oportunidades (subagentes)

Para cada um dos 5 maiores, escolha de 1 a 3 compras: a maior do recorte e, se houver, a de maior desconto e a mais recente. Dispare os subagentes de `references/subagentes.md` em paralelo. Cada um tem tarefa estreita, modelo indicado e saída em arquivo, com página e trecho da fonte:

| Subagente | Modelo | Faz | Grava |
| --- | --- | --- | --- |
| Garimpo de documentos | Pequeno (Haiku), raciocínio alto | Baixa e classifica os arquivos públicos da compra e do contrato, no portal nacional e no portal do órgão, com atenção à ata, às propostas e às planilhas dos concorrentes | `fontes/<idCompra>/garimpo.json` |
| Extrator da oferta | Sonnet, raciocínio alto | Lê os documentos de uma empresa e extrai a disputa completa (todas as propostas, eliminações e planilhas), enquadramento, custo e contrato | `fichas/<cnpj>.json` |
| Revisor de texto | Sonnet | Encurta e simplifica os textos da ficha, sem mudar fato (roda no passo 3) | `fichas/<cnpj>.json` |
| Oportunidades | Pequeno (Haiku), raciocínio alto a extra alto | Busca contratos e atas vigentes do ramo, um subagente por estado | `oportunidades-bruto.jsonl` |

"Pequeno" é o menor modelo da casa (Haiku; em outros ambientes, o equivalente, como Luna ou Hydrogen). Tarefa de busca e de cópia fiel vai para ele com o raciocínio no alto ou no extra alto: sai mais barato que subir de modelo e erra menos que o mesmo modelo no padrão. Ao disparar, informe modelo e esforço (na ferramenta de subagente: `model: haiku`, `effort: high` ou `xhigh`).

Depois do subagente de oportunidades:

```
python3 scripts/filtrar_oportunidades.py PASTA --uf DF[,RJ,SP] --ramo "<palavras do ramo, sem acento>" [--exigir "manuten|operacao"] [--excluir "veiculo|frota"] [--misto "predial|facilities|hidrossanit|elevador"]
```

O filtro separa o que é só do ramo, o que é contrato mais amplo com o ramo incluso (`--misto`) e a compra de material, que fica fora. As palavras são suas: escolha conforme o ramo (os exemplos acima são de manutenção de ar-condicionado). Depois leia os 15 maiores contratos da lista e os que o resumo aponta por citarem outro estado: o local que o portal informa é a sede do órgão, não o da execução. O que for executado em outro estado, exclusivo de fabricante ou classificado errado, corrija em `PASTA/oportunidades-ajustes.json` (formato no cabeçalho do script) e rode o filtro de novo.

O modelo principal não lê documento longo nem resposta longa de ferramenta: recebe os arquivos, confere e consolida. Sem ferramenta de subagente no ambiente, faça os mesmos passos em sequência, um documento por vez.

O que é público, onde buscar e as armadilhas de cada fonte estão em `references/fontes.md`. Leia antes de disparar.

### 3. Conferir e escrever a leitura (modelo principal)

1. **Confira por amostra.** Para cada ficha, abra pelo menos um trecho citado pelo extrator e veja se o número bate com a página. Número que não bate sai. Quando dois subagentes divergirem sobre o mesmo fato, abra o documento e conte você: na primeira rodada, um disse 18 participantes e outro 23; o termo de homologação tinha 23.
2. **Complete cada `fichas/<cnpj>.json`** com os campos do modelo principal descritos em `references/fragmento-de-ficha.md`:
   - `disputas_extra`: disputas em que a empresa entrou e que você achou fora das compras das fichas (opcional). As que estão nas atas lidas entram sozinhas: o script cruza os participantes de todas as fichas por CNPJ;
   - `ofertas_leitura`: por compra, a leitura da exequibilidade (aplique `references/exequibilidade.md`) e a margem;
   - `preco_leitura`, `outros_servicos`, `confronto` e `leitura` (pontos fortes, pontos fracos e como competir, em frases curtas apoiadas nos dados da própria ficha);
   - `nome_curto` da empresa e, em cada compra de `ofertas_leitura`, `prazo_meses` (o período que o preço vencedor cobre, lido no contrato ou no edital; em obra, deixe sem) e `orgao` quando o nome do cadastro for sigla ou nome antigo.
   "Como competir" descreve o que a empresa fez e o que conferir antes de disputar. Não dê número de lance nem prometa calendário: "venceu a 91,3% do estimado; calcule o menor preço que cobre sua equipe" em vez de "dá para ganhar com 2 pontos a menos"; "o contrato vai até julho de 2028 e pode ser prorrogado" em vez de "só volta em 2028".
   Só escreva "não é público" quando conferiu que o órgão não publica. Se não buscou ou não achou, escreva "não foi levantado".
3. **Margem é sempre estimativa rotulada, ou lacuna.** Só estime com base escrita:
   - planilha do vencedor pública: use o lucro declarado, dizendo sobre que parte do preço ele incide e que é lucro orçado, não realizado. Taxa de administração e despesas indiretas não são lucro;
   - sem planilha do vencedor, mas com a planilha do órgão e o preço por posto do contrato: compare o desconto dado com a soma de lucro e despesas indiretas que o órgão previu, e diga que vale "se os custos forem os do órgão";
   - regime tributário do cadastro diferente do usado pelo órgão muda a conta: diga em que sentido, mostre a conta e cite o ano do registro (o cadastro não prova o regime do ano do contrato);
   - a faixa já diz a que parte do preço se refere e sob que hipótese ("0% a 4% na equipe"; "0% a 5%, se os custos forem os do órgão");
   - sem nada disso, é lacuna. Desconto sobre o estimado nunca é margem.
   A base de custos do grupo (`precificacao_base_custos`) só entra quando cargo e salário forem comparáveis aos do contrato. Ela é interna e sigilosa: use para calcular a faixa, não copie números, marque `base_interna: true` e mantenha o relatório como uso interno (a validação bloqueia o uso externo).
4. **Revisão de texto e resumo.** O extrator escreve para não perder nada; o relatório precisa ser lido em uma passada. Copie `fichas/` para `fichas-bruto/` e dispare o revisor de texto (Sonnet, um por empresa, texto em `references/subagentes.md`). Ele escreve o `resumo` da empresa (duas ou três frases, só com números que já estão na ficha), encurta valores e notas, troca jargão conforme `references/linguagem.md`, marca os percentuais de destaque e junta lacunas repetidas. `python3 scripts/conferir_revisao.py fichas-bruto/<cnpj>.json fichas/<cnpj>.json` precisa dar 0 problemas: nenhum número, fonte ou item pode mudar. O conferidor não percebe troca de sentido sem número novo (um "acima" que virou "abaixo"): releia os itens de destaque contra o trecho citado. Seus próprios textos (leitura, achados) seguem as mesmas regras, e o conferidor avisa quando sobra jargão ou termo de bastidor neles.
5. **Escreva `PASTA/geral.json`** (chaves em `references/fragmento-de-ficha.md`): de 3 a 6 `achados` que alguém da diretoria leria sozinhos, `disputas_do_grupo` e `grupo_nota`, `espacos` (onde dá para competir) e as `lacunas` gerais. Mais dois cuidados, porque o ranking soma coisas diferentes:
   - `ranking_notas`: uma linha curta por empresa das 5 maiores com o prazo do contrato e o valor por ano, e com o que não for do ramo (na primeira rodada, R$ 307 mil de uma obra punham uma empresa em 4º; sem a obra ela ficava em 5º). Confira o objeto das compras que definem as primeiras posições;
   - `orgaos_nomes`: o nome atual dos órgãos dos 5 maiores compradores, conferido no edital (o cadastro traz nomes antigos, como "Ministério da Cidadania").
   Contrato que termina não é licitação certa: serviço contínuo pode ser prorrogado por até 10 anos. Diga isso sempre que apontar contratos que vencem como oportunidade.

### 4. Montar o relatório (scripts e modelo fixo)

```
python3 scripts/preparar_dados.py PASTA --ramo "<nome do ramo>" --fica-de-fora "<o que o recorte não cobre>" [--uso interno|externo]
python3 scripts/custo_execucao.py PASTA --transcript <registro .jsonl da sessão> --inicio AAAA-MM-DDTHH:MM [--fim ...]
python3 scripts/juntar_fichas.py PASTA [--grupo references/empresas-do-grupo.json]
python3 scripts/montar_relatorio.py --validar PASTA/dados.json
python3 scripts/montar_relatorio.py PASTA/dados.json PASTA/radar-<ramo>-<uf>.html --versoes
```

`custo_execucao.py` soma, no registro da sessão, os tokens de cada resposta do agente principal e dos subagentes dentro da janela da rodada (entrada, saída, leitura e gravação de cache, por modelo e por agente) e o tempo; vira a última seção do relatório, recolhida. Anote a hora em que a rodada começou. Etapas feitas por script entram por `PASTA/etapas.json`. Sem registro de sessão no ambiente, pule: a seção não aparece. `--versoes` gera o relatório recolhido e o expandido (tudo aberto, menos fontes e custo da execução), um com link para o outro.

`preparar_dados.py` cria o `dados.json` com o que vem da coleta e dos perfis e deixa em lacuna o que depende dos passos 2 e 3. `juntar_fichas.py` encaixa fichas, carteira, oportunidades e a parte geral, troca as chaves de fonte por números, tira fontes não usadas e desce para a nota o valor que veio comprido demais. Mudou um fragmento? Rode os quatro comandos de novo. A validação precisa fechar com 0 erros; trate os avisos. O formato do `dados.json` está em `references/dados-do-relatorio.md`.

O visual vem de `assets/modelo-relatorio.html` e é fixo: página única, sem scripts e sem rede. Não edite HTML nem CSS à mão e não mude o modelo durante uma rodada. Mudança de design é trabalho separado, pedido pela pessoa, feito no nível 3 (Opus), nunca com Fable ou Astra.

### 5. Conferir e entregar

- Abra o HTML como a pessoa abre. Confira por amostra: três números contra a fonte, cinco links, e se cada ficha tem exequibilidade e custo com fonte ou lacuna explícita.
- Entregue o HTML, uma imagem do topo e um resumo curto: os achados, o que não foi possível obter e por quê, e as decisões que dependem da pessoa.

## O que importa em cada competidor

Deixe estes pontos explícitos no relatório. O que não der para levantar vira lacuna com o caminho para obter.

| Ponto | Pergunta que responde | Fonte principal |
| --- | --- | --- |
| Exequibilidade | O preço se sustenta ou está no limite? Venceu apertado ou folgado? | Estimado e resultado da compra; ata ou termo de julgamento |
| Custo | Como o preço é formado: mão de obra, peças, despesas indiretas, lucro, tributos | Proposta e planilha do vencedor; contrato; postos declarados |
| Margem estimada | Quanto sobra, em faixa | Cálculo nosso, rotulado |
| Carteira | Quanto já tem contratado, até quando, e se executa o que contrata | Contratos vigentes do CNPJ, aditivos e notas faturadas |
| Comportamento de preço | Onde entra agressivo e onde ganha com desconto baixo | Compras do recorte, por tipo de órgão e forma de contratação |
| Como foram as outras propostas | Quem mais entrou, com que preço, quem foi eliminado e por quê, e a planilha de preços de cada um | Ata, termo de julgamento, propostas e planilhas, quando o órgão publica |
| Vitórias, participações e estados | Quanto venceu no período, em que estados atua, em quantas disputas conhecidas entrou e quantas levou | Todas as vitórias do CNPJ; participações só das disputas com lista pública |
| Sócios | Quem são os donos e administradores | Cadastro aberto da Receita |
| Capacidade e risco | Porte, idade, atividade, sócios, benefício de pequena empresa, punições, recursos | Receita, cadastro de fornecedores, cadastros de punidos |
| Presença | Estados, órgãos recorrentes, outros serviços que vence | Todas as vitórias do CNPJ no período |
| Confronto com o grupo | Onde enfrentou Realmak, AForça, Nortfort, UNA, Sublime ou Alfa | Compras em comum, por CNPJ |
| Oportunidades | Contratos que vencem, atas com adesão, órgãos presos a um fornecedor | Contratos e atas do portal nacional |

## Regras

- **Fontes oficiais como base**: Compras.gov.br, portal nacional de compras públicas (PNCP), Contratos.gov.br, Portal da Transparência, Receita. ConLicitação só como complemento interno, marcado como tal, e fora de relatório que saia do grupo.
- **Nunca invente** número, nome, fonte ou link. Dado faltando aparece como lacuna com o caminho para obter.
- **Três estados, sempre visíveis**: lido na fonte, estimativa e lacuna.
- **Empresas do grupo por CNPJ**, não por nome (`references/empresas-do-grupo.json`).
- **Somente leitura** nas fontes. Não crie nem altere licitação na plataforma para montar o radar.
- **Barreiras de acesso não se contornam.** Página com confirmação humana (captcha) vira caminho manual na lista de lacunas.
- **Dados de pessoas**: sócios com nome, papel, data de entrada e CPF como a Receita publica (parte oculta). Não busque CPF completo nem endereço de pessoa em outras fontes, mesmo que apareçam em contrato social ou procuração publicados: é dado pessoal e o relatório pode sair do grupo. Estado de sócio pessoa física vira lacuna com o caminho (Junta Comercial).
- **Texto simples**: sem códigos internos e sem jargão sem explicação; as trocas de vocabulário e os limites de tamanho estão em `references/linguagem.md`. Desconto não é margem; registro de preços é teto, não gasto.
- **Valor curto, detalhe na nota**: o dado em destaque cabe em uma linha (até uns 80 caracteres); explicação, conta e ressalva vão na nota.
- **Preço abaixo da linha da lei é risco de questionamento**, nunca "desclassificado".

## Pronto quando

- o relatório abre, passa na validação e segue o modelo fixo;
- cada um dos 5 maiores tem exequibilidade, custo e o quadro das outras propostas com fonte, ou lacuna explícita com o caminho;
- toda margem está rotulada como estimativa;
- links e números conferidos por amostra;
- a resposta diz o que não foi possível obter e por quê.

A comparação entre rodadas ("o que mudou desde a anterior") foi retirada do relatório a pedido de Ennio em 10/12/2026, porque o relatório é único por enquanto. Pode voltar quando ele passar a ser periódico.
