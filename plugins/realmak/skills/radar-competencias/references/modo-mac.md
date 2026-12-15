# Modo Mac: anexos do Compras.gov.br

Por que existe: a página "acompanhamento da compra" do Compras.gov.br mostra todas as propostas e todos os anexos (atestados, certidões de acervo, registros no conselho, planilhas), inclusive de quem perdeu. Pelo servidor ela devolve resposta vazia, mesmo com o captcha resolvido por uma pessoa. No teste de 15/12/2026, no Mac de Ennio, um Chrome com perfil separado abriu o Pregão 90003/2026 do TRT da 1ª Região sem desafio visível e deu acesso a 41 propostas e aos anexos. Chamada direta ao site, mesmo do Mac, volta vazia ou pede captcha: só funciona pela própria página.

## O que o script faz (`scripts/modo_mac.mjs`)

1. Cria um perfil novo e vazio numa pasta temporária e abre um Chrome separado com ele. Recusa `--user-data-dir` e qualquer perfil da pessoa.
2. Abre a página do pregão. Se aparecer desafio visível (quadro de captcha ou texto de confirmação humana), para e espera a pessoa resolver na janela, até `--espera-desafio-min` (padrão 15). Não resolve, não contorna, não reaproveita token.
3. Abre a aba de propostas e lista as empresas (CNPJ, situação, texto da linha) em `modo-mac/propostas.json`, com uma foto da lista (`lista.png`).
4. Sem `--so-listar`: para cada empresa pedida (`--cnpjs`, `--situacoes`; até `--max-empresas`), abre os anexos pelo clique, como uma pessoa, e baixa só o que o nome indica ser anexo técnico. Documento pessoal (identidade, CPF, carteira de motorista, comprovante de residência) nunca é baixado; se vier, é apagado e só o nome fica em `ignorados`.
5. Fecha o Chrome separado e apaga o perfil, mesmo com erro ou Ctrl+C. `resultado.json` diz `chrome_fechado: true` ou não.

Saída em `PASTA/modo-mac/`: `resultado.json` (propostas, baixados, ignorados, falhas, desafio), `anexos/<cnpj>/`, `propostas.json`, `lista.png`, `rede.jsonl` (endereços que a própria página carregou, só para depurar), `log.txt`.

## O que combinar antes

- Ennio autorizou o Mac **só** para o teste de 15/12/2026. Cada nova execução precisa de OK dele naquele dia, pedido pelo agente que conduz a rodada. A autorização cobre o Mac ligado, com Tailscale e T3 abertos, e o Chrome separado; não cobre instalar nada nem usar o Chrome dele.
- Não roda em rotina automática.
- Se o Mac não estiver disponível, ou a pessoa não autorizar: o item fica como lacuna com o link da compra e a opção de pedido pela Lei de Acesso à Informação (número do processo e do pregão, órgão, pedido dos anexos técnicos das licitantes).

## Primeira execução em uma página nova

O script foi escrito sem acesso ao `cdp.mjs` do teste de 15/12/2026 (arquivo no Mac, em `/Users/ennio/.t3/scratch/2026-12-15-tarefa-autorizada-por-ennio-dono-222acfe4/`). Os textos dos botões vêm da descrição da página. Rode antes com `--so-listar --depurar`, confira `lista.png` e `pagina.txt` e ajuste `CONFIG` (abaPropostas, botaoAnexos, situacoes). A parte mecânica (Chrome separado, clique, download, filtro de documento pessoal, captcha, fechamento e apagamento do perfil) foi testada contra uma página local de teste, não contra o Compras.gov.br.

Depois do download, o subagente "Baixar e classificar" (`subagentes.md`) classifica os arquivos e apaga o que sobrar de documento pessoal. Os anexos baixados do Compras.gov.br ficam na pasta da rodada: não copie para o repositório nem para outro servidor.
