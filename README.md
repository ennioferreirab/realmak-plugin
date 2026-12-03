# realmak-plugin

Servidor MCP remoto (Streamable HTTP, caminho `/mcp`) que dá aos analistas de licitação da Realmak, dentro do Claude e do Codex, quatro grupos de ferramentas, e um plugin com as skills que ensinam a usá-las, instalável nos dois. Só as ferramentas `licitacao_*` escrevem, e só na licitação do Odoo, como a pessoa que entrou.

A versão atual do plugin é **0.12.0**. Veja os [limites](#limites-do-mvp) no fim.

O checkout também fornece os [agentes do CRM](agentes/), fora do pacote do plugin. O Analisador de Edital usa as mesmas [skills publicadas](plugins/realmak/skills/) e mantém [o contrato de saídas do card](agentes/analisador-edital/referencias/card/CONTRATO.md).

## Ferramentas

Até 58 ferramentas, em quatro grupos, conforme o acesso da pessoa.

| Grupo | Prefixo | Qtd. | Para quê |
| --- | --- | --- | --- |
| Compras públicas | `pncp_*` (18), `dadosabertos_*` (11), `contratosgovbr_*` (7), `compras_*` (1) | 37 | PNCP, Compras.gov.br e Contratos.gov.br: busca por texto no PNCP, contratos vigentes por CNPJ, licitações, itens, vencedores, documentos e histórico de editais, atas, contratos, fornecedores, CATMAT/CATSER e preços praticados |
| ConLicitação | `conlicitacao_*` | 8 | Achar licitação no site (UASG, edital, processo, órgão, objeto, UF), detalhe com itens e impugnações, contratos por fornecedor, filtros, boletins, pregões monitorados e mensagens |
| Cérebro | `cerebro_*` | 6 | `cerebro_empresas`, `cerebro_buscar`, `cerebro_fatos` e, para chaves com acesso ao dataset de registros, `cerebro_esquema`, `cerebro_consulta`, `cerebro_provas` |
| Licitações da plataforma | `licitacao_*` | 7 | Buscar e abrir a pasta da licitação no Odoo (JSON), ler o texto dos documentos, link de download, registrar nota, anexar arquivo na Saída IA (pasta "Agentes MCP") e deixar o status no card. Só no login de pessoa |

As ferramentas de compras foram extraídas do projeto [mcp-brasil](https://github.com/Mcp-Brasil/mcp-brasil) (MIT). Veja [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

### Ferramentas de licitação (Odoo)

As `licitacao_*` só aparecem para quem entrou pelo login de pessoa e tem as licitações liberadas no Odoo (grupo de vendedor). A chave de bot não carrega e-mail e não as vê.

1. O servidor chama as rotas internas do módulo `realmak_mcp` do realmak-crm (`{ODOO_MCP_URL}/realmak_mcp/v1/...`) com o segredo compartilhado e `X-Realmak-Act-As: <e-mail>`. O Odoo roda a chamada como essa pessoa: valem as regras de acesso dela.
2. O segredo é criado pelo Odoo no volume `mcp-realmak-odoo` e lido a cada chamada (`ODOO_MCP_SECRET_FILE`). Nunca aparece em erro nem em log.
3. Arquivos não passam pela conversa: `licitacao_link_arquivo` e `licitacao_enviar_arquivo` devolvem links assinados, presos à pessoa e ao arquivo, sem login. Antes de emitir o link de leitura, `licitacao_link_arquivo` confirma o acesso da pessoa ao módulo de licitações no Odoo e devolve um link curto único (`link` em `/a/<codigo>`, válido por 30 minutos e por várias vezes; abre a visualização com prévia PDF para Word/Excel quando configurada e botão de download, ou `?b=1` para baixar o original em `attachment`). Os links legados em `/mcp/arquivos/...` continuam aceitos por compatibilidade. A cada uso, o Odoo confere a permissão sobre o documento. O link de envio vale 15 minutos, uma vez, com limite de 50 MB em `/mcp/arquivos/envio/...`.
4. Toda escrita fica no card: nota interna no histórico, arquivo na Saída IA e a faixa "Claude de <pessoa> · <status>".

Uma pessoa só com o Odoo (sem o cérebro) também entra pelo login; ela vê as `licitacao_*` e não vê as `cerebro_*`.

Resultados grandes são cortados em cerca de 100 mil caracteres, com um aviso para refinar o filtro ou paginar. O `conlicitacao_ler_boletim` já devolve só uma página resumida de cada vez.

### Ferramentas de registros do cérebro

`cerebro_empresas` descobre as empresas liberadas (Realmak, AForça, Nortfort, UNA e Sublime), o nível total/parcial, as áreas do parcial e a disponibilidade de registros. As outras cinco ferramentas recebem `empresa`, com padrão `realmak`, e identificam a empresa em todo resultado. No acesso parcial também devolvem `acesso.areas`.

O agente informa que uma resposta sem empresa explícita se refere à Realmak; se houver dúvida no contexto, pergunta antes de consultar. Para o grupo, consulta cada empresa liberada separadamente. No parcial informa as áreas consultadas. Os ids de `cerebro_consulta` só devem ser usados em `cerebro_provas` da mesma empresa.

`cerebro_empresas` recebe `{}`. Nas outras cinco ferramentas, passe `empresa` explicitamente. `os` só é aceito em `cerebro_buscar`, `cerebro_fatos` e `cerebro_provas`; busca e fatos usam `limit`, enquanto SQL usa `limite`. A skill `cerebro` traz a tabela completa de parâmetros e exemplos. Os seletores dos cérebros não se aplicam às ferramentas do Odoo ou das compras públicas. A ordem de atualização do gateway, servidor MCP e skills está na [seção 8 do deploy](DEPLOY.md#8-atualização-multiempresa-gateway-mcp-e-skills).

Para quem entrou pelo login de pessoa, cada `original` com a slug da página ganha `link` (URL curta `/a/<codigo>`) e `expira_em` (30 minutos, sem login e sem e-mail na URL), no lugar de `brain_link` e `brain_download_link`. O token assinado fica salvo no SQLite em `/data/links.sqlite` (com registro de acessos e limpeza automática dos vencidos); ao abrir o link curto, o servidor chama `GET {GALEED_API_URL}/original?slug=` com a chave de serviço da empresa e `X-Galeed-Act-As`, e o gateway confere o escopo da pessoa. A página de visualização oferece o botão para baixar (`?b=1`). Links legados em `/mcp/arquivos/cerebro/...` continuam funcionando; chave de bot continua com os links do painel.

As três ferramentas de registros aparecem se ao menos uma empresa liberada responder `registros: true` em `GET /acesso`. A autorização continua sendo conferida pelo gateway em cada chamada. Respostas definitivas 200/403 ficam em cache por 5 minutos por hash da identidade e empresa; indisponibilidade não entra no cache. Empresa e escopo parcial vêm antes do conteúdo para permanecerem visíveis mesmo em respostas cortadas. Se um cliente guardar a lista de ferramentas, pode ser preciso reconectar.


## Como funciona a autenticação

Há duas portas de entrada:

- **Pessoas (plugin no Claude Desktop, Cowork e Claude Code):** login OAuth na página do próprio servidor, com Google Workspace, conta do Galeed ou código por e-mail. Veja "Login de pessoa" abaixo.
- **Bots e scripts:** a chave de bot do Galeed (`gld_live_...`) vai como token Bearer.

### Chave de bot

1. O cliente envia `Authorization: Bearer <chave>` em cada requisição.
2. Na primeira vez que vê uma chave, o servidor chama `GET {GALEED_API_URL}/facts?limit=1` com ela. `200` vale; `401` e `403` não valem.
3. O resultado, válido ou inválido, fica em cache por 5 minutos, indexado pelo sha256 da chave. A chave nunca é gravada em disco nem em log.
4. Se o Galeed não responder, o servidor recusa o acesso com `503` e uma mensagem clara (falha fechada). Ele nunca libera sem conferir.
5. A mesma chave é repassada às ferramentas `cerebro_*`. O `/acesso` identifica o brain, que é comparado com as chaves de serviço configuradas. O bot só consulta essa empresa; uma empresa diferente é recusada antes da leitura.

Uma chave válida libera compras e ConLicitação; as ferramentas do cérebro dependem da descoberta da empresa e os registros do acesso total. O login do site e o token da API do ConLicitação ficam só no servidor.

**Como pegar a chave.** No painel do Galeed do seu cérebro, em Acesso, crie um bot com acesso a todas as áreas, vá em Conectar, Chaves do cérebro, e clique em Gerar chave. A chave inteira aparece uma única vez; copie na hora. Quem administra o cérebro faz isso. Trate a chave como senha: não vai para chat, print nem Git.

### Login de pessoa (OAuth)

Fica desligado até o `.env` ter `MCP_REALMAK_PUBLIC_URL`, `MCP_REALMAK_OAUTH_SECRET`, `GALEED_SERVICE_KEYS` (ou a variável legada `GALEED_SERVICE_KEY`) e ao menos uma forma de login. Desligado, o servidor não publica metadados OAuth e o `401` volta sem `resource_metadata`, como antes.

1. O aplicativo descobre o OAuth pelo `401` (`/.well-known/oauth-protected-resource/mcp`), se registra em `/mcp/oauth/register` (só redirects para `claude.ai`, `claude.com`, `localhost` e o deep link `claude://claude.ai` do app, mais os de `MCP_REALMAK_OAUTH_REDIRECT_HOSTS`) e abre `/mcp/oauth/authorize` com PKCE S256. Todas as rotas do login ficam sob `/mcp/oauth/`; só os metadados `/.well-known/oauth-*` ficam na raiz.
2. A página mostra as formas de login configuradas: Google Workspace (restrito a `GOOGLE_WORKSPACE_DOMAIN`), conta do Galeed (o servidor confere a senha no `/auth/login` do Galeed e encerra a sessão) ou código de 6 dígitos por e-mail (10 minutos, 5 tentativas; a página não revela se o e-mail tem acesso).
3. Com o e-mail provado, o servidor pergunta ao Galeed se ele tem acesso (`GET /v1/acesso` por empresa configurada, em paralelo, com a chave de serviço daquela empresa e `X-Galeed-Act-As: <email>`) e, se não tiver, pergunta ao Odoo se ele tem as licitações liberadas. Sem nenhum dos dois, a página diz isso e não emite nada.
4. O aplicativo recebe um access token `rmk_...` (1 hora) e um refresh token `rmkr_...` (30 dias). O refresh confere o acesso de novo.
5. Cada ferramenta `cerebro_*` chama o Galeed com a chave de serviço da empresa escolhida e o e-mail da pessoa. Vale o grant dela no Galeed: tirar o acesso no painel corta em até 5 minutos (cache), e o refresh seguinte falha.

Nada fica em banco: códigos, tokens e cadastros de cliente vão cifrados com `MCP_REALMAK_OAUTH_SECRET`. Trocar o segredo desconecta todo mundo. No Claude Code, quando o header `Authorization` está configurado, o cliente não tenta OAuth, então a chave de bot continua valendo como antes.

Uma pessoa com acesso de leitura só a algumas áreas recebe 403 em `cerebro_esquema`, `cerebro_consulta` e `cerebro_provas`: o Galeed exige escopo total no dataset de registros.

## Instalar o plugin

O plugin `realmak` traz 11 skills e declara o conector do servidor (`https://app.realmakservicos.com.br/mcp`). O plugin não pede chave: cada pessoa entra pelo login, e precisa ter acesso concedido no Galeed ou no Odoo.

| Skill | Para quê |
| --- | --- |
| `analisar-edital` | Análise geral de qualquer edital: prazos, habilitação, declarações, impugnação |
| `analisar-edital-manutencao` | Serviço de manutenção: escopo, peças e materiais, equipe, SLA. Entrega Excel, Markdown e HTML |
| `analisar-edital-fornecimento` | Fornecimento de bens: itens, exigências do produto, entrega. Entrega Excel e HTML |
| `analisar-habilitacao` | Compara AForça, Realmak, UNA e Nortfort diante da habilitação e lista as pendências |
| `descricao-empresa` | Registra o contexto estratégico por empresa para priorizar a pesquisa de habilitação |
| `precificar-proposta-exequibilidade` | Preço e planilha de exequibilidade de manutenção, com a base de custos do grupo (custo por cargo, encargos e tributos por empresa) |
| `cotar-pecas-materiais-licitacoes` | Cotação de peças e materiais com link por item |
| `auditar-proposta-concorrente-manutencao` | Auditoria de proposta concorrente e minuta de recurso |
| `licitacao` | Trabalhar na licitação da plataforma (Odoo) |
| `cerebro` | Consultar os cérebros das empresas |
| `conlicitacao` | Buscar no ConLicitação |
| `compras-publicas` | PNCP, Compras.gov.br e Contratos.gov.br |

Só `licitacao`, `cerebro`, `conlicitacao` e `compras-publicas` citam ferramentas do servidor. As demais citam apenas outras skills, para funcionarem igual no Claude, no Codex e dentro da plataforma de licitações. Ao escrever ou alterar uma skill de análise, não cite nome de ferramenta: aponte para a skill que a documenta.

A mesma pasta `plugins/realmak` serve aos dois aplicativos:

| Arquivo | Claude | Codex |
| --- | --- | --- |
| Catálogo do repositório | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` |
| Manifesto do plugin | `plugins/realmak/.claude-plugin/plugin.json` | `plugins/realmak/.codex-plugin/plugin.json` |
| Conector | `plugins/realmak/.mcp.json` | o mesmo arquivo |
| Skills | `plugins/realmak/skills/*/SKILL.md` | as mesmas, com `agents/openai.yaml` para o nome na interface |

A versão é a mesma nos dois manifestos. Ao lançar uma versão, altere os dois.

As saídas da análise de manutenção (painel HTML, relatório em PDF, planilha e Markdown) são geradas pelo script da skill: `python plugins/realmak/skills/analisar-edital-manutencao/scripts/gerar_analise.py dados.json pasta`, com o exemplo em `assets/exemplo-dados.json`. A planilha-modelo de fornecimento sai de `scripts/gerar_modelos_analise.py`; para regerar as duas planilhas-modelo, rode `uv run --with openpyxl python scripts/gerar_modelos_analise.py`.

### Claude Code

```bash
claude plugin marketplace add ennioferreirab/realmak-plugin
claude plugin install realmak@realmak
```

Depois, dentro do `claude`, rode `/mcp`, escolha o servidor `realmak` e autentique pelo navegador. Para testar sem instalar, use `claude --plugin-dir ./plugins/realmak`.

### Codex

```bash
codex plugin marketplace add ennioferreirab/realmak-plugin
codex plugin add realmak@realmak
codex mcp login realmak
```

O último comando abre o navegador para o login do conector. Confira com `codex plugin list` (deve mostrar `realmak@realmak` instalado) e `codex mcp list`. Para testar a partir de uma cópia local, passe o caminho da pasta do repositório em `marketplace add`. Para atualizar, rode `codex plugin marketplace upgrade` e instale de novo.

### Claude Desktop (Chat e Cowork)

Instale com o app no **modo Chat** (ícone de balão, não o `</>`). O modo importa: no Chat o plugin vai para a conta e aparece como "from realmak-plugin"; no modo Code ele é instalado só localmente, aparece como "from realmak" e o Connect liga apenas as sessões do Code. Nesse caso a tela do plugin continua em "Not added" mesmo com o login feito, e o Chat e o Cowork ficam sem as ferramentas.

1. Abra Customize, Plugins, Add, Add marketplace, Add from a repository, e informe `ennioferreirab/realmak-plugin`. Instale o plugin `realmak`.
2. Na aba Connectors do plugin, clique em Connect (Vincular), confirme o conector que vem preenchido e entre com Google, conta do Galeed ou código por e-mail. A tela deve mostrar "Connected · Custom". Se preferir, o conector também pode ser adicionado à mão: Customize, Connectors, `+`, Add custom connector, com a URL `https://app.realmakservicos.com.br/mcp`.

   Não coloque `headers` com `${user_config...}` no `.mcp.json` do plugin: o Desktop não resolve esse valor e o botão Vincular fica travado.

   Para usar uma chave de bot num cliente, o conector manual leva Authentication: No sign-in e o header `Authorization: Bearer <chave gld_live_...>`.

   Fonte: [Getting started with custom connectors using remote MCP](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp).

As skills chamam as ferramentas pelo nome (`cerebro_buscar`, `conlicitacao_buscar_licitacao`...). O nome completo pode ter prefixo conforme o aplicativo.

## Configuração do servidor

Só variáveis de ambiente. Veja [.env.example](.env.example). Nada de segredo vai para o repositório.

| Variável | Para quê |
| --- | --- |
| `GALEED_API_URL` | Obrigatória. Raiz do gateway, terminando em `/v1`. Sem valor padrão |
| `GALEED_SERVICE_KEYS` | Uma chave de serviço por empresa: `realmak=<chave>,aforca=<chave>,nortfort=<chave>,una=<chave>,sublime=<chave>`. Só aceita esses nomes. Entradas vazias/desconhecidas são ignoradas |
| `GALEED_SERVICE_KEY` | Compatibilidade: usada como `realmak` apenas sem `GALEED_SERVICE_KEYS` |
| `GALEED_TIMEOUT_MS` | Tempo máximo por chamada ao Galeed (padrão 30000) |
| `CONLICITACAO_URL` | Padrão `https://consultaonline.conlicitacao.com.br` |
| `CONLICITACAO_TOKEN` | Token da API (cabeçalho `x-auth-token`) |
| `CONLICITACAO_LOGIN`, `CONLICITACAO_SITE_PASSWORD` | Login do site do ConLicitação |
| `CONLICITACAO_SESSION_FILE` | Onde guardar o cookie de sessão (num volume, modo 0600) |
| `MCP_REALMAK_TOKEN_CACHE_SECONDS` | Cache da validação de chave (padrão 300) |
| `MCP_REALMAK_MAX_RESULT_CHARS` | Teto por resultado (padrão 100000) |
| `MCP_CEREBRO_MODO` | `v1` (padrão) ou `v2`. Em `v2` aparecem as 9 ferramentas do contrato v2 (`1.7`) do cérebro novo (`cerebro_habilitacao`, `cerebro_buscar_fichas`, `cerebro_provar`, `cerebro_mapa`, `cerebro_buscar_texto`, `cerebro_relacoes`, `cerebro_rt_comprovado`, `cerebro_documentos_da_entidade`, `cerebro_documentos_ligados`), sem tirar nenhuma do v1. Ausente ou inválido = `v1`: nada muda |
| `GALEED_V2_SERVICE_KEY` | Só no modo `v2`: chave de serviço do Acervo v2, usada com `X-Galeed-Act-As` quando a pessoa entra pelo login. Chave de bot vai direto ao `/v2` |
| `MCP_REALMAK_HOST`, `MCP_REALMAK_PORT` | Endereço de escuta (padrão `127.0.0.1:8095`) |
| `ODOO_MCP_URL` | Endereço interno do Odoo (na VPS, `http://web:8069`). Sem ele, as `licitacao_*` ficam escondidas |
| `ODOO_MCP_SECRET_FILE` | Arquivo do segredo criado pelo Odoo (na VPS, `/run/realmak-mcp/secret`). `ODOO_MCP_SECRET` aceita o valor direto, para teste |
| `ODOO_MCP_TIMEOUT_MS` | Tempo máximo por chamada ao Odoo (padrão 60000) |
| `MCP_REALMAK_ARQUIVO_MAX_MB` | Teto do envio por link (padrão 50) |

Publicação no servidor, com Docker e Caddy: [DEPLOY.md](DEPLOY.md).

## Desenvolvimento

```bash
docker build --target build -t mcp-realmak:dev .
docker run --rm -v "$PWD:/work" -w /work -e UV_PROJECT_ENVIRONMENT=/tmp/venv \
  mcp-realmak:dev uv run --frozen pytest
docker run --rm -v "$PWD:/work" -w /work -e UV_PROJECT_ENVIRONMENT=/tmp/venv \
  mcp-realmak:dev uv run --frozen python scripts/check_local.py
```

O `check_local.py` confere `/healthz`, o `401` sem chave, o `tools/list` pelo cliente MCP, os exemplos de parâmetros da skill contra os schemas reais e o repasse da chave ao Galeed.

## Limites do MVP

- Fora das `licitacao_*`, só leitura. Não há ferramentas para monitorar ou desmonitorar pregões, nem para gravar no cérebro.
- As `licitacao_*` exigem o login de pessoa. No Claude Code com a chave de bot no header, elas não aparecem.
- Não lê pastas do servidor de arquivos. Sem as `licitacao_*`, nas skills de análise o analista anexa os arquivos à conversa.
- A busca do ConLicitação no site só alcança licitações classificadas nas atividades contratadas pela Realmak.
- Uma única conta do ConLicitação (login e token) para todos os analistas. A chave do Galeed controla quem entra, não quem vê o quê no ConLicitação.
- O formato exato de alguns campos do site do ConLicitação (por exemplo `bidding_info`) não é documentado; o servidor repassa o que vem, sem links assinados, e ordena os avisos por data quando consegue.
- Estado em memória: o cache de chaves se perde ao reiniciar. O cookie de sessão do ConLicitação sobrevive no volume.
- Os dados de compras públicas vêm de APIs de terceiros. Confira na fonte oficial antes de usar em proposta ou recurso.

## Licença

MIT. As ferramentas de compras incorporam código do mcp-brasil, também MIT, com os avisos em [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

A ferramenta `licitacao_buscar_fontes` pesquisa as passagens dos documentos de um card usando as permissões da pessoa no CRM. Consulte o [contrato e os exemplos por item, página e texto](plugins/realmak/skills/licitacao/SKILL.md#localizar-e-citar-uma-passagem-do-card).
