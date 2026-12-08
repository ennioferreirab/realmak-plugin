# AGENTS.md

Deploy do MCP e prévia no Stage: [DEPLOY.md](DEPLOY.md).

## PROJECT VISION

Vale para pessoas e agentes e prevalece sobre regras mais restritivas deste arquivo para Stage e desenvolvimento.

- A Realmak está em desenvolvimento, com poucos usuários. Prioridade: entregar funcionando para Ennio validar.
- Simplicidade e eficiência de desenvolvedor sênior: resolva na origem, com a solução mais simples. Toda configuração necessária fica no repositório e é aplicada pelo deploy normal; nada pode depender de passo manual no servidor.
- Stage e desenvolvimento: deploy rápido autorizado, inclusive direto na VPS, sem esperar etiquetas ou aprovação. Agentes podem aplicar `pronto` e `stage` e fazer merge na `main` para o Stage. Produção (`pd`) continua exigindo autorização de Ennio.
- Segurança proporcional à fase: aplique o que for barato. Se for custoso, entregue e registre a pendência no PR e em `PENDENCIAS-SEGURANCA.md` na raiz do repositório.
- Pronto é validado: depois de cada deploy, teste o fluxo afetado como o usuário usa (link, card, busca) antes de reportar. Merge, deploy e funcionando são estados diferentes.
- Corrija direto quando for mais rápido que delegar. Evite rodadas extras de revisão, pacotes de ensaio e relatórios intermediários.
- Melhoria contínua: pergunte a Ennio antes de iniciar ou prolongar um ciclo.

## Links do ACERVO

O ACERVO no Drive segue o padrão de second brain do Obsidian (LLM Wiki): originais imutáveis em `_CEREBRO/…`, páginas geradas em `_CEREBRO/INDICE`, `_INDICE.md` como catálogo e `AGENTS.md` como esquema. Existem dois tipos de link, que não se misturam:

- **Navegação (IA e Obsidian):** os `[[wikilinks]]` das páginas geradas e dos `AGENTS.md` do ACERVO. Servem para seguir de página em página e até o arquivo; não precisam ser clicáveis no Drive pela web. Não é defeito. Formato: skill oficial [obsidian-markdown](https://github.com/obsidianmd/obsidian-skills/blob/main/plugins/obsidian/skills/obsidian-markdown/SKILL.md).
- **Link para pessoas:** o `original.link` devolvido pelas ferramentas `cerebro_*` (o Brain monta o link do Drive pelo ID do arquivo; o MCP o repassa). É o link que se mostra ao usuário e o que se testa quando o assunto é abrir original. Nunca troque por link de página do índice.
- **Raiz da navegação:** o vault é a raiz do ACERVO; os documentos da empresa ficam no **Cérebro v2** (arquivos em `_CEREBRO/`, acessados via ferramentas `cerebro_*` do MCP) e as licitações ficam em `LICITACOES` como originais. Arquivo fora de `_CEREBRO` leva link pelo caminho a partir da raiz (`[[LICITACOES/…/arquivo.pdf|rótulo]]`). Abrir só `_CEREBRO` é visão reduzida.
- **Todo documento citado em página gerada leva link** para algo que existe; nome sem link só para "arquivo não localizado". Páginas são montadas pelo gerador do Brain, sem IA: formato e regras ficam no código e na conferência automática dele, não neste arquivo. Mudança de formato passa por exemplo de antes e depois aprovado por Ennio, e a correção vale para todas as páginas, não só para o exemplo apontado.

## Deploy no Stage

- No Stage (VPS, `/srv/mcp-realmak`, usuário `deploy`), implante só com `scripts/vps/deploy.sh`. `docker compose up` sem `compose.vps.yaml` tira o contêiner das redes `mcp-realmak` e `realmak-previa`, e `/mcp` público responde 502 (26/11/2026). O script confere as redes e o 401 de `/mcp`.
