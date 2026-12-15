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

- Ennio liberou o uso do Mac dele em 15/12/2026, sem pedir nem avisar a cada rodada, **só** para ler e baixar documento público, com o Chrome de perfil separado e nada instalado. A liberação cobre o Mac ligado, com Tailscale e T3 abertos; não cobre instalar nada nem usar o Chrome, as abas, os cookies ou as senhas dele. **Para qualquer outra pessoa, a pergunta continua**: peça OK antes de cada rodada.
- **O desafio aparece às vezes.** No teste de 15/12/2026 a página do pregão abriu sem desafio de manhã e, mais tarde no mesmo dia, mostrou um quadro de 400 x 600 pedindo para escolher imagens. O detector funcionou: o script parou, nada foi clicado, o Chrome separado fechou e o perfil foi apagado. Não afrouxe o detector. Ao detectar, o script grava `desafio.png` e `desafio.json` (domínio, tamanho e posição do quadro) na pasta `modo-mac/`, para quem lê saber se o desafio era real. Se a pessoa não estiver para resolver, o pregão vira item de "O que falta confirmar" no relatório, com o link da compra.
- A listagem das 41 propostas, a abertura do fornecedor e o download **ainda não foram testados na página real**: só dá para testar com a pessoa na frente do Mac, para resolver o desafio.
- Os pacotes técnicos de alguns pregões chegam compactados (`.zip`, `.rar`, `.7z`, às vezes em partes: `Qualificacao tecnica.part1.rar`, `part2`...). O script baixa todas as partes e aceita pacotes de "Habilitação" e de "Qualificação técnica"; parte que falta vira lacuna (`pacotes_incompletos` e `falhas` em `resultado.json`) e o pacote incompleto não se abre. O pacote vem com documento pessoal: abra no servidor, guarde só atestado, acervo, registro, proposta e contrato, e apague o resto (identidade, CPF, carteira de motorista).
- Não roda em rotina automática.
- Se o Mac não estiver disponível, ou a pessoa não autorizar: o item fica como lacuna com o link da compra e a opção de pedido pela Lei de Acesso à Informação (número do processo e do pregão, órgão, pedido dos anexos técnicos das licitantes).

## Primeira execução em uma página nova

O script foi escrito sem acesso ao `cdp.mjs` do teste de 15/12/2026 (arquivo que ficou no Mac). Os textos dos botões vêm da descrição da página. Rode antes com `--so-listar --depurar`, confira `lista.png` e `pagina.txt` e ajuste `CONFIG` (abaPropostas, botaoAnexos, situacoes). A parte mecânica (Chrome separado, clique, download, filtro de documento pessoal, captcha, fechamento e apagamento do perfil) foi testada contra uma página local de teste, não contra o Compras.gov.br.

Depois do download, o subagente "Baixar e classificar" (`subagentes.md`) classifica os arquivos e apaga o que sobrar de documento pessoal. Os anexos baixados do Compras.gov.br ficam na pasta da rodada: não copie para o repositório nem para outro servidor.
