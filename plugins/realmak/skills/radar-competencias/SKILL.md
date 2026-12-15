---
name: radar-competencias
description: "Use quando pedirem saber quais concorrentes conseguem PROVAR que fazem uma combinação de serviços (por exemplo autoclave, rede de gases medicinais, ar-condicionado, nobreak e gerador), em que porte e o que falta a cada um; ou quem completa quem para uma licitação que junta vários serviços. Busca cada serviço no PNCP e cruza por CNPJ, lê atestados, acervos e contratos, e entrega um relatório HTML curto (resposta em até 3 frases, matriz empresa por serviço com nível de prova e porte, até 5 fichas, fontes). Não trata de preço, margem nem desconto: para quem ganha e por quanto, use radar-licitacao-concorrente."
---

# Radar de competências

Responde uma pergunta: **quais concorrentes conseguem provar que fazem esta combinação de serviços, em que porte, e o que falta a cada um?** Só dados públicos. Cada célula do relatório tem fonte ou diz "Não achado". Fora do relatório: preço, margem, sócios, gráfico decorativo, metodologia longa e custo da execução.

## Entrada: cinco perguntas, uma vez só

Faça só as perguntas que o pedido ainda não respondeu, todas de uma vez. "Roda com o padrão" pula o questionário. Mostre o que entendeu antes de rodar.

| Pergunta | Opções | Padrão |
| --- | --- | --- |
| Qual o ramo? | Texto livre (ex.: manutenção hospitalar) | Obrigatória |
| Quais serviços entram na combinação? | Lista sugerida pelo ramo (chaves de `references/servicos.json`), para marcar, tirar ou acrescentar; porte mínimo opcional (kVA, TR, litros) | Os citados no pedido, sem porte mínimo |
| A empresa precisa ter todos? | Todos, pelo menos N, ou qualquer um | Mostra todas, da mais completa para a menos completa (`--exigir ordem`) |
| Onde? | Nacional, ou só as UFs escolhidas | Nacional |
| Comparar com alguma empresa? | Nome ou CNPJ de uma ou mais empresas, do grupo ou não | Nenhuma |

- **Período**: últimos 5 anos, sem perguntar; a pessoa muda se quiser. A cobertura do PNCP é fraca antes de 2023; o relatório avisa.
- **Região é parâmetro de cada rodada.** Nacional busca no país todo. Com UF escolhida, só entram concorrentes que disputam nessas UFs; o atestado dessas empresas vale mesmo de outro estado e o relatório mostra de onde é. "Se mandar nacional é nacional; se fechar UF, fecha."
- **Sem empresa padrão.** Nenhuma empresa do grupo é presumida. Só entra na comparação a que a pessoa citar, por nome ou CNPJ.
- **Só o nome**: ache o CNPJ pelo que você já sabe (conversa e rodadas anteriores; empresas do grupo em `../radar-licitacao-concorrente/references/empresas-do-grupo.json` e `cerebro_empresas`; cadastro público). Pergunte só se não achar ou se houver mais de uma possível. O relatório mostra o CNPJ usado (`empresas_comparadas` na conclusão); a comparação é sempre pelo CNPJ.
- **Empresa do grupo**: use também o acervo interno (Cérebro, ver skill `cerebro`) como prova, marcado como fonte interna; o relatório sai como **uso interno**. Não sai de dentro do grupo com fonte interna (a validação bloqueia).
- Serviço que não está no catálogo: crie um JSON no formato de `references/servicos.json` (consultas, `casa`, `neutralizar`, `porte`) e passe em `--catalogo-extra`. Mostre à pessoa o que escreveu.

## Regra de prova

| Nível | Quando usar |
| --- | --- |
| Provado | Atestado ou certidão de acervo lido, ou parecer do órgão que aceitou o atestado, em nome da **empresa** |
| Contratado | Contrato assinado lido inclui o serviço, mas não há atestado |
| Indício | Só o resumo do contrato cita o serviço; ou o contrato permite subcontratar essa parte; ou o atestado foi recusado |
| Não achado | Nada público foi achado. Não quer dizer que a empresa não faça |

- Ganhar um contrato com cinco serviços não prova os cinco. Contrato que nomeia aquele serviço entre os que podem ser repassados a outra empresa é Indício, não Contratado; permissão geral de subcontratar, sem nomear o serviço, não rebaixa. A regra está em `scripts/provas.py`; ninguém escreve o nível à mão.
- **Empresa e responsável técnico são coisas diferentes.** Só é Provado se a própria empresa é a executante no atestado. Atestado ou CAT só do profissional (feito por outra empresa) é Indício, marcado como "engenheiro, por outra empresa"; o responsável técnico muda de empresa. Do responsável, o relatório traz só nome e registro no conselho, nunca CPF nem endereço.
- Registre o **porte** (kVA, TR, litros, leitos, pontos) sempre que constar, com página e trecho literal. Porte vindo só do resumo do contrato aparece como tal.
- **Atestado recusado** pelo órgão entra com o motivo e vale como Indício.
- A prova vale de qualquer estado. Prova de fora da região pedida é marcada com o estado de origem.

## Como rodar

Trabalhe numa pasta da rodada (`PASTA`, ex.: `radar-competencias-<ramo>-<data>/`). Os scripts usam só a biblioteca padrão do Python, guardam cache e podem rodar de novo.

| Passo | Quem faz | Sai |
| --- | --- | --- |
| 1. Busca, cruzamento e total do portal | script | `combinacao.json`, `contratos.json`, `rodada.json` |
| 2. Baixar e classificar documentos (até 5 empresas) | subagente pequeno (Haiku) | `fontes/<cnpj>/garimpo.json` |
| 3. Ler atestados, acervos e contratos | subagente médio (Sonnet) | `fontes/<cnpj>/provas.json` |
| 4. Conferir e concluir | modelo principal (Opus) | `evidencias.json`, `conclusao.json` |
| 5. Relatório | script | `dados.json`, `radar-competencias.html` |

Modelos: script para busca e montagem; Haiku para baixar e classificar; Sonnet para ler atestado; Opus para conferir e concluir. **Nunca Fable nem Astra**, em nenhuma etapa. Suba um nível só quando a mesma tarefa falhar duas vezes na conferência, e nunca acima do Opus. O principal não lê documento longo: manda para o subagente. Os textos dos subagentes estão em `references/subagentes.md`; informe modelo e esforço ao disparar.

### 1. Busca e cruzamento

```
python3 scripts/buscar_combinacao.py --servicos autoclave,gases-medicinais,ar-condicionado,nobreak,gerador --uf BR --saida PASTA
python3 scripts/buscar_combinacao.py --servicos ... --uf DF,GO --anos 5 --comparar <CNPJ> --exigir 3 --saida PASTA
```

- Busca **cada serviço separado** no PNCP (contratos, com sinônimos) e **cruza por CNPJ**. Buscar a combinação inteira de uma vez devolve quase nada, e só compra de equipamento.
- Filtra falso positivo: tira do texto o que é outra coisa (gerador de vapor da autoclave, bomba de vácuo da autoclave, ar-condicionado de veículo, usina solar) e exige manutenção, instalação ou operação; compra de equipamento ou peça fica de fora. O que foi descartado e por quê está em `busca.descartados`. Também sai contrato de gestão de frota, veículos, combustível ou cartão (o ar-condicionado e o gerador dali são de veículo ou de abastecimento) e termo ambíguo sem confirmação: "gerador de vácuo", "central geradora de ar comprimido" e "equipamentos geradores de gases" não são grupo gerador; na dúvida o contrato precisa de "grupo gerador", "gerador de energia", "motogerador" ou kVA. Cada contrato guarda o `trecho_que_casou`: o pedaço do objeto onde o serviço aparece, para conferir (o `objeto` é cortado em 400 letras).
- Serviço muito comum (ar-condicionado passa de 18 mil contratos em 5 anos) é lido por amostra: os 3.000 contratos mais recentes de cada consulta (`--teto-por-consulta`), com aviso; a busca por CNPJ completa as empresas escolhidas. O PNCP derruba parte das conexões, então cada página tem várias tentativas e uma segunda passada. Página que mesmo assim não veio fica em `busca.paginas_falhas` e em `avisos`: diga isso no relatório.
- **CPF nunca entra.** Microempreendedor individual vem no PNCP com o CPF do titular no fim do nome, e pessoa física com o CPF no lugar do CNPJ. A busca tira os 11 dígitos do nome e ignora fornecedor pessoa física (`fornecedor_pessoa_fisica` nos descartes). O relatório recusa 11 dígitos seguidos com dígito verificador de CPF em qualquer texto visível (título, nome, ficha, rótulo de fonte), sem reclamar de CNPJ nem de número dentro de endereço.
- Região: com UF, só entram empresas com contrato nessas UFs; depois a busca por CNPJ traz as provas delas de qualquer estado (`--enriquecer`, padrão 40 empresas).
- Quem disputou e perdeu entra por `--participantes arquivo.json` (cnpj, nome, uf, compra, situacao, motivo, fonte_url), preenchido a partir de atas, termos de julgamento ou pareceres lidos. O PNCP não lista participantes; o Portal da Transparência só até 04/2024.
- **Lote a confirmar:** quando a compra tem mais de um vencedor, o resumo de cada contrato copia o objeto da licitação inteira. Se o objeto cita vários serviços (equipamentos médicos, odontologia, ar-condicionado, gerador...), o serviço **não conta** no cruzamento: fica em `lotes_a_confirmar` (e `lote_a_confirmar` em `contratos.json`). Leia o contrato e a ata; se o serviço está no lote da empresa, rode de novo com `--lotes-confirmados <número de controle>`. Manutenção predial fica de fora da regra (cada lote é um grupo de unidades com o escopo inteiro); predial dividida por tipo de serviço passa despercebida: confira no contrato. O relatório avisa o lote que falta saber.
- **Ordem da tabela na busca:** mais serviços; no empate, quem cobre os serviços mais raros da combinação e, depois, o valor dos contratos.
- **Pregão em lotes:** para as empresas escolhidas, puxa todos os contratos da mesma compra (`numero_contratacao`, `--compras-vizinhas`, padrão 30 compras). Vencedor de outro lote que o resumo não revela fica em `compras_vizinhas` de `combinacao.json`: mande ler o contrato completo dele, porque o resumo esconde serviços. Contrato achado assim vem marcado `via_mesma_compra`.
- Escolhe até 10 empresas para a matriz (`escolha.matriz`) e até 5 para leitura de documentos (`escolha.leitura_de_documentos`: as mais completas e quem pode completar; a empresa citada pela pessoa sempre entra). Para cada serviço que nenhuma das mais completas cobre (a autoclave, por exemplo), reserva até 2 vagas de **especialistas**: quem tem mais contratos desse serviço na região (`escolha.especialistas`). O primeiro de cada serviço entra na leitura de documentos. Sem eles "quem pode completar" não aparece no serviço que falta.
- O resumo do contrato só sustenta **Indício**. Antes de dizer que um contrato venceu ou está valendo, confira os aditivos (`/contratos/<ano>/<seq>/termos`). A busca de 5 anos para 5 serviços leva alguns minutos; o PNCP oscila.

Empresa citada: `python3 ../radar-licitacao-concorrente/scripts/perfil_empresas.py --cnpjs <cnpj> --saida PASTA` traz cadastro e punições; `carteira.py` (mesma pasta), os contratos vigentes. Use só quando a pessoa pedir ou o relatório precisar; não entram no relatório de competências por padrão.

### 2 e 3. Documentos

Dispare os subagentes de `references/subagentes.md` em paralelo, um por empresa da leitura. Onde estão as provas, e o que pede captcha:

| Fonte | O que traz | Captcha? |
| --- | --- | --- |
| Portal nacional (PNCP) | Contratos, editais, termos de referência | Não |
| Portal de Compras Públicas (prefeituras e estados) | Pasta de documentos do fornecedor, com atestados, CATs e contratos escaneados, e atas. A busca do portal só acha a frase exata ("manutenção de autoclave"); o link do arquivo sai do clique na própria página | Não, em um processo |
| Hospitais universitários federais (EBSERH) | Processo inteiro, com pareceres sobre os atestados (inclusive recusas, com motivo), pelo link "Inteiro Teor do Processo" de cada licitação na página de licitações do ano do hospital. O link geral "Inteiro teor dos processos de compra" abre a pesquisa com captcha. Cerca de metade dos processos volta "Acesso Restrito", e os atestados da habilitação costumam ficar no Compras.gov.br, fora do processo | Não, pelo link de cada licitação |
| Portal do próprio órgão | Recursos, pareceres, atas | Varia |
| Compras.gov.br, "acompanhamento da compra" | Todas as propostas e **todos os anexos**, inclusive de quem perdeu | Pelo servidor: sim, e não abre. Pelo modo Mac: veja abaixo |
| Consulta de profissional (Confea), conselho dos técnicos industriais, Licitações-e, Licitanet, BLL, BNC | Registro do responsável técnico; outras disputas | Sim ou recusam o servidor: caminho manual |

Mais detalhe de fontes e armadilhas em `../radar-licitacao-concorrente/references/fontes.md`. Regras: somente leitura; **captcha não se resolve nem se contorna**: a fonte vira lacuna com link; só a pessoa resolve. PDF que é só imagem se lê pela imagem (Sonnet), com `lido_por: imagem`. Documento pessoal é apagado na hora e só guardam-se atestado, acervo, registro, proposta e contrato.

### Modo Mac (Compras.gov.br)

Para os pregões federais que podem mudar a conclusão (até 5), o script `scripts/modo_mac.mjs` abre um **Chrome separado** (perfil novo e vazio, nunca o da pessoa), navega pela página do pregão como uma pessoa, lista as propostas, baixa só os anexos técnicos e **fecha** esse Chrome e apaga o perfil.

- **Autorização:** Ennio liberou o Mac dele (15/12/2026) para esta skill, sem pedir nem avisar a cada rodada, só para ler e baixar documento público, com Chrome de perfil separado e nada instalado. Para outra pessoa, pergunte antes de cada rodada. Depende do Mac ligado, com Tailscale e T3 abertos. Não roda em rotina automática sem a pessoa saber, e nunca com o perfil, abas, cookies ou senhas da pessoa. Não instale nada no Mac sem ok.
- `node scripts/modo_mac.mjs --pagina "<URL do pregão>" --saida PASTA --so-listar` lista as propostas; depois, `--cnpjs` e `--situacoes` escolhem de quem baixar.
- **O desafio aparece às vezes**: no teste de 15/12/2026 a mesma página abriu sem desafio de manhã e, mais tarde, mostrou um quadro de escolher imagens. Nunca conte com a ausência dele. O script para, grava `desafio.png` e `desafio.json` (domínio, tamanho e posição do quadro) e espera a pessoa resolver na janela; não resolve, não contorna, não reaproveita token. Sem a pessoa para resolver, o pregão vira item de "O que falta confirmar" com o link da compra. Por isso a rodada com o modo Mac só compensa com a pessoa por perto.
- Chamada direta ao site, mesmo do Mac, volta vazia ou pede captcha: só funciona pela própria página.
- Detalhes e pré-requisitos em `references/modo-mac.md`. Os textos dos botões da página estão em `CONFIG` no topo do script; foram escritos sem acesso ao script do teste de 15/12/2026 e precisam de conferência na primeira execução real (`--depurar --so-listar`).
- Sem o Mac: o item fica como lacuna, com o link da compra e a opção de pedido pela Lei de Acesso à Informação.

### 4. Conferir e concluir

Siga as seções 3 e 4 de `references/subagentes.md`: `scripts/conferir_provas.py` confere por texto cada trecho na página do arquivo indicado (pega arquivo trocado e trecho inventado); atestado ou prova lida por imagem você confere abrindo a imagem. Prova que não bate sai. Escreva `evidencias.json` e `conclusao.json` (formatos no cabeçalho de `scripts/consolidar_relatorio.py`). Quem lê é um senhor de 60 anos, dono de empresa: texto curto, frase de até 25 palavras, sem jargão e sem subtítulo à toa. Siga `references/instrucoes-de-texto.md` (a validação do relatório recusa frase longa e jargão) e, no mais, `../radar-licitacao-concorrente/references/linguagem.md`.

### 5. Relatório

```
python3 scripts/consolidar_relatorio.py PASTA [--uso interno|externo]
python3 scripts/consolidar_relatorio.py PASTA --validar
```

`consolidar_relatorio.py` junta `combinacao.json`, `evidencias.json` e `conclusao.json`, confere a origem da prova (região, porte com trecho e página, "Não achado" com o lugar buscado, fonte interna em uso externo, campo de preço ou sócio) e grava `dados-relatorio.json` no formato de `assets/dados-exemplo-rj.json`. As fontes são identificadas por endereço + rótulo (no Compras.gov.br todos os anexos de um pregão têm o mesmo link) e a validação recusa célula cuja fonte não seja a da prova que sustenta o nível. Na conclusão, `nome_curto` por CNPJ ("Lasant") e `porte_texto` na prova (até 45 letras, "3 resfriadores de 235 TR") são opcionais; sem eles o nome sai sem LTDA/EPP/ME/SA e o porte sai como número ("1.350 kVA"). A tabela ordena por prova, com as especialistas no fim. Se a escolha da busca não serve, a conclusão aceita `matriz` (lista de CNPJs de `combinacao.json`) com `matriz_motivo`. Em seguida chama `scripts/montar_relatorio.py` (`python3 montar_relatorio.py dados.json saida.html`), que recusa frase longa, jargão, célula marcada sem fonte e número com formato de CPF, e monta o HTML de `assets/modelo-relatorio.html`: resposta em até 3 frases, tabela empresa por serviço, até 5 textos curtos, quem pode completar, o que falta confirmar e fontes. Não edite o HTML à mão. Modelo, montador e guia de texto vêm do realmak-radar; o exemplo do Rio (`assets/dados-exemplo-rj.json`) monta sem erro. A validação precisa fechar com 0 erros.

O visual sai pronto do montador: conclusão em destaque, legenda com selos (ícone, palavra e fundo), tabela com o resumo sob o nome, **"Quem pode completar"** com o desenho, fichas com selos, **"Palavras técnicas"** e, no celular e no A4, uma leitura sem rolagem lateral. O desenho sai dos grupos que se completam nos níveis da tabela e some quando não há grupo. As palavras técnicas saem do campo `glossario` de cada serviço em `references/servicos.json`: serviço novo em `--catalogo-extra` sem esse campo fica sem explicação.

O relatório termina com **"Tamanho da pesquisa"**, depois das fontes, e ninguém o escreve à mão (`scripts/tamanho.py`): contratos destes serviços, empresas e tempo; recorte; contratos lidos, dos serviços e abertos para conferir; licitações de origem; quantos editais e avisos destes serviços o portal tem e de que parte deles vimos contrato; e se esse total foi contado ou estimado.

- **Tempo:** da primeira busca até o relatório montado, pelos horários em `PASTA/rodada.json`. Use a mesma `PASTA` do começo ao fim.
- **Total:** a busca mede sozinha. Com UF, conta todos os editais e avisos; no Brasil, estima por 20 períodos de 4 dias (cerca de 5 minutos a mais). Se o portal não responder, o bloco sai sem a porcentagem e diz isso: não complete à mão.
- **Contratos abertos:** saem de `fontes/<cnpj>/garimpo.json` (ou, sem ele, dos contratos citados em `evidencias.json`).

Abra o HTML como a pessoa abre e confira por amostra três números e cinco links contra a fonte.

## Pronto quando

- o relatório abre, passa na validação e segue o modelo;
- cada célula tem fonte ou "Não achado" com onde se buscou;
- a região respeitada é a pedida (nacional ou as UFs);
- a resposta diz o que não foi possível obter e por quê, e quantas páginas da busca não vieram, se alguma não veio.

## Regras

- Fontes públicas oficiais como base. ConLicitação só como complemento interno, marcado, e fora de relatório de uso externo. Cérebro só em uso interno.
- Nunca invente número, nome, fonte ou link. Dado faltando é lacuna com o caminho para obter.
- Somente leitura nas fontes. Barreira de acesso não se contorna.
- Documentos pessoais (identidade, CPF, carteira de motorista) não se guardam nem se citam.
- O Portal de Compras Públicas é plataforma privada usada pelos órgãos: cite o órgão e o número do processo como fonte.
- Não altere nem copie `radar-licitacao-concorrente`; chame os scripts dela pelo caminho `../radar-licitacao-concorrente/`.
