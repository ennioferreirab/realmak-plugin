# Fontes do radar: o que é público, onde está e as armadilhas

Levantado em 09/12/2026 com cinco compras federais de manutenção de ar-condicionado no DF. Vale para compras federais da Lei 14.133. Estados e municípios só aparecem no portal nacional (PNCP).

## Resumo: o que dá e o que não dá para obter sozinho

| Quero saber | Dá? | Onde |
| --- | --- | --- |
| Quem venceu, por quanto, estimado, órgão, modalidade | Sim | Dados abertos do Compras.gov.br (`scripts/coletar.py`) |
| Todas as vitórias de um CNPJ, porte, uso de benefício de pequena empresa | Sim | Dados abertos do Compras.gov.br (`scripts/coletar.py`) |
| Cadastro, regime, punições federais | Sim | Receita (espelho público) e Portal da Transparência (`scripts/perfil_empresas.py`) |
| Sócios: nome completo, papel, data de entrada, faixa etária | Sim | Receita (espelho público). O CPF vem com parte oculta na origem; estado de sócio pessoa física não consta (caminho: Junta Comercial do estado da sede) |
| Quanto cada estado compra e quem vence em cada um | Sim | Dados abertos do Compras.gov.br sem filtro de estado (`coletar.py --uf BR`); inclui estados e municípios que compram pelo sistema federal |
| Contratos vigentes, aditivos, notas faturadas, equipe alocada e preço por posto | Sim, no Executivo federal | Portal de transparência do Contratos.gov.br (`scripts/carteira.py`) |
| Edital, planilha estimada do órgão, contrato assinado e aditivos | Quase sempre | PNCP (arquivos da compra e do contrato) |
| Preço por posto e por grupo de serviço do vencedor | Muitas vezes | Texto do contrato e termos aditivos |
| Participantes, propostas, lances, eliminações com motivo, recursos | Raro | Só quando o órgão publica a ata ou o termo de homologação no portal próprio (Senado, Câmara, tribunais e Ministério Público costumam publicar; ministérios, quase nunca). O PNCP não traz. |
| Planilha de preços dos concorrentes que perderam | Muito raro | Mesmo lugar da ata, quando o órgão publica as propostas ou a análise das planilhas |
| Proposta e planilha de custos do vencedor | Raro | Aditivos de repactuação costumam republicar a planilha; a proposta em si quase nunca é publicada (1 em 88 arquivos examinados) |
| Quem disputou e perdeu, taxa de vitória | Não, para 2024 em diante | Portal da Transparência só tem participantes até 04/2024 e só do Executivo |
| Lances e proposta de qualquer pregão | Só com uma pessoa | "Acompanhamento da compra" do Compras.gov.br pede confirmação humana (captcha). Não contorne: registre como caminho manual. Alternativa: pedido pela Lei de Acesso à Informação com o número do processo. |

## 1. Dados abertos do Compras.gov.br

`https://dadosabertos.compras.gov.br` (especificação em `/v3/api-docs`). Sem chave. Cerca de 2 consultas por segundo; acima disso devolve 429.

- `/modulo-pesquisa-preco/3_consultarServico` (`codigoItemCatalogo`, `estado`, `dataCompraInicio`, `dataCompraFim`): itens vencidos por código de serviço e estado. É a espinha do ranking.
- `/modulo-contratacoes/1.1_..._Id` e `2.1_..._Id` (`tipo=idCompra`, `codigo`): dados da compra e itens com estimado e resultado.
- `/modulo-contratacoes/3_consultarResultadoItensContratacoes_PNCP_14133` (`niFornecedor` e datas): todas as vitórias de um CNPJ. Só vencedores.
- `/modulo-fornecedor/1_consultarFornecedor` (`cnpj`, `ativo=true`): porte e situação no cadastro de fornecedores.

Armadilhas: o identificador da compra às vezes vem sem o zero à esquerda (complete até 17 dígitos); na visão de itens o código de serviço costuma vir vazio, então cruze item a item com a pesquisa de preço; a região é a da unidade compradora; orçamento sigiloso vem com "estimado" igual ao resultado e não serve para desconto; o módulo OCDS não traz participantes nem lances.

## 2. Portal nacional de compras públicas (PNCP)

Responde de forma irregular fora do Brasil ou em horário de pico (de 0,4 s a mais de 1 minuto). Use tempo limite de 30 s e até 6 tentativas com espera crescente.

- Arquivos da compra: `https://pncp.gov.br/api/pncp/v1/orgaos/{cnpj}/compras/{ano}/{seq}/arquivos` (lista) e `.../arquivos/{n}` (baixa). O sequencial vai sem zeros à esquerda. O edital costuma vir como zip dentro de zip.
- Itens, histórico e resultado: `.../itens`, `.../historico`, `.../itens/{n}/resultados`. O detalhe `.../compras/{ano}/{seq}` devolve 301: não use.
- Contratos de uma compra: `https://pncp.gov.br/api/consulta/v1/contratos?dataInicial=AAAAMMDD&dataFinal=AAAAMMDD&cnpjOrgao=...&pagina=1&tamanhoPagina=500`, janela de no máximo 365 dias, filtrando por `numeroControlePncpCompra`. Do `numeroControlePNCP` do contrato (`CNPJ-2-SEQ/ANO`) sai o sequencial para `.../orgaos/{cnpj}/contratos/{ano}/{seq}/arquivos` e `/termos`. Nunca adivinhe o sequencial.
- Busca por assunto (contratos e atas vigentes por região): ferramenta `pncp_pesquisar`. A busca de atas não traz valor.

Armadilhas: em contrato gerado no sistema SEI, a tabela de preços por posto da cláusula do objeto costuma ser uma imagem dentro do PDF (a extração de texto não pega; extraia a imagem e leia); `pncp_buscar_contratos` filtra o texto só na página devolvida, então "nenhum resultado" não prova ausência; alguns contratos existem no PNCP sem arquivo (o PDF está no portal do órgão); o valor do contrato no PNCP é o inicial, o atual está no último termo ou no Contratos.gov.br; PDF só imagem fica registrado como "não lido".

O que o PNCP não tem, nas compras examinadas: ata, termo de julgamento, lances e proposta do vencedor.

## 3. Portal de transparência do Contratos.gov.br

`https://contratos.comprasnet.gov.br/transparencia/{contratos|faturas|terceirizados}`. Público, sem login. `scripts/carteira.py` faz a consulta por CNPJ (1 a 2 minutos por empresa).

Traz, por contrato do Executivo federal: valor atual com aditivos, vigência já prorrogada, número de aditivos, empenhos, notas faturadas, equipe alocada (função, jornada, escolaridade e custo mensal do posto) e arquivos (contrato, termos, garantias).

Confiabilidade medida em 66 contratos vigentes há mais de 90 dias: 91% têm empenho, 65% têm nota faturada, e só 37% dos contratos com mão de obra dedicada têm a equipe cadastrada. Quando a equipe está cadastrada, vem completa. A lista de empenhos é incompleta em vários contratos (empenhado menor que faturado): para medir execução, use o faturado e trate empenhado e pago como piso. O campo "situação" não é confiável: calcule a vigência pelas datas.

Fora do alcance: Senado, Câmara, Ministério Público e Judiciário não usam esse sistema. Para eles, PNCP e o portal do próprio órgão. As ferramentas `contratosgovbr_*` e a API `/api/contrato/...` não respondiam em 09/12/2026 (404 ou pedido de token). `compras_contratos_vigentes_por_cnpj` leva cerca de 60 minutos por CNPJ e achou menos contratos que o portal: use só como conferência.

## 4. Portal do próprio órgão

É onde aparece a disputa, quando aparece. Procure sempre, para a compra principal de cada um dos 5 maiores.

- Senado: `https://www6g.senado.gov.br/transparencia/licitacoes-e-contratos/licitacoes?ano=AAAA` (ache a linha pelo objeto; o número do Senado é o do Compras.gov.br sem o 90 na frente). A página da licitação lista comunicados com PDF: análises das planilhas da vencedora, diligências, documentos de habilitação e o termo de homologação com propostas, lances, mensagens e recursos. Contratos e aditivos em `/contratos?empresa=NOME&ano=AAAA`. Há também dados abertos em `https://adm.senado.gov.br/adm-dadosabertos/api/v1/contratacoes/contratos?cnpjCpfEquals=<dígitos>` (aditivos e equipe por função, sem valores).
- EBSERH (hospitais universitários federais): publica o processo inteiro de cada compra, sem login e sem confirmação humana, pelo link "Inteiro teor dos processos de compra" do portal (gov.br/ebserh); a pesquisa pública comum do sistema pede confirmação humana, esse link não. Vêm termo de julgamento, termo de homologação, pareceres sobre os atestados de cada licitante chamada, recursos, contrarrazões, decisões e a proposta do vencedor (visto na Concorrência 90054/2025 do HC-UFTM, 74 arquivos).
- Tribunais (TRT, TRF, TRE): em geral publicam em "transparência". O portal do TRT da 1ª Região recusou o acesso automático (proteção contra robôs): fica como caminho manual. O TRF da 2ª Região publica despacho, termo de referência, proposta do contratado e contrato das contratações diretas.
- Estados e municípios que compram pelo Compras.gov.br (Alagoas, prefeituras do Rio): no portal nacional costuma haver só o edital; o resto fica no processo eletrônico do ente, quase sempre com login.
- Ministérios: páginas de licitações e contratos em gov.br/<órgão>, com o PDF do contrato.
- Ministério Público Federal: listas em transparencia.mpf.mp.br.

## 5. Cadastro e punições

- Cadastro: `https://brasilapi.com.br/api/cnpj/v1/{cnpj}` (espelho mensal dos dados abertos do CNPJ da Receita: abertura, atividade, sede, capital, sócios, Simples, regime). Alternativa: `https://minhareceita.org/{cnpj}`. A consulta no site da Receita pede confirmação humana.
- Punições: arquivos diários em `https://portaldatransparencia.gov.br/download-de-dados/{ceis|cnep|cepim|acordos-leniencia}`. A página lista as datas disponíveis; o arquivo é um zip com CSV em Latin-1 separado por ponto e vírgula. Confira o CNPJ completo e a raiz de 8 dígitos.
- Não dá sem pessoa ou chave: API do Portal da Transparência (pede chave gratuita, por cadastro de e-mail), página de consulta de sanções (confirmação humana), lista de inidôneos do TCU (sistema fora do ar desde 22/05/2026) e cadastro de improbidade do CNJ.
- Participantes de licitações: `https://portaldatransparencia.gov.br/download-de-dados/licitacoes/AAAAMM` traz participantes por item com marca de vencedor, só do Executivo e só até 04/2024. Serve para histórico, não para o período atual.

## 6. Base de custos do grupo

`precificacao_base_custos` traz os salários por cargo, os padrões do grupo (vale refeição e transporte) e os encargos e tributos de cada empresa. É interna e sigilosa. Serve para estimar a margem de um concorrente quando a equipe e o preço por posto são conhecidos (compare o preço do posto com o custo que o grupo teria). Nunca copie números da base para o relatório; mostre só a faixa de margem, com `base_interna: true`, e mantenha o relatório como uso interno.

## 7. Registro da sessão (custo da execução)

O Claude Code grava a conversa em `~/.claude/projects/<pasta>/<sessão>.jsonl` (ou na pasta de configuração do ambiente) e cada subagente em `<sessão>/subagents/agent-*.jsonl`, com o uso de tokens de cada resposta (entrada, saída, leitura e gravação de cache), o modelo e a hora. `scripts/custo_execucao.py` soma isso na janela da rodada. Não há preço em dinheiro por resposta: o relatório mostra tokens e tempo.

## 8. ConLicitação

Só complemento interno (mensagens de pregões monitorados pelo grupo). Marque a origem e não use em relatório que saia do grupo: não foi conferido se o contrato permite revenda.
