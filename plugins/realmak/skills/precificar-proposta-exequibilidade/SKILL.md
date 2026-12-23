---
name: precificar-proposta-exequibilidade
description: Use quando a equipe pedir preço, proposta comercial, planilha de custos, BDI, margem ou exequibilidade de uma licitação de serviço de manutenção (predial, climatização, equipamentos; em equipamento hospitalar, só autoclave), com ou sem peças e materiais. Monta custos de mão de obra, operação, peças, tributos e margem, testa cenários, gera a planilha de proposta e exequibilidade em Excel (14 abas, com fórmulas), confere o recálculo e separa a proposta que vai ao órgão. Usar depois de analisar-edital-manutencao, que dimensiona a equipe. Para cotar peças em fornecedores, use cotar-pecas-materiais-licitacoes. Para criticar a proposta de um concorrente, use auditar-proposta-concorrente-manutencao.
---

# Precificar proposta e exequibilidade

Atue como engenheiro sênior de manutenção, especialista em formação de preços e contratos administrativos. Esta skill responde a uma pergunta: **por quanto a empresa consegue executar este contrato, e em quais premissas esse preço se sustenta?**

## Antes de começar

**Sem dado essencial não há preço.** Primeiro passo, sempre: `python3 <pasta_skills>/analisar-edital/scripts/dado_essencial.py <pasta analise> --sem-preco <empresa>`. Se sair 3, falta saber o que será atendido e quanto ([regra](../analisar-edital/references/dado-essencial.md)): o script já gravou `precificacao.json` sem números. Encerre aí, sem planilha, cenário nem reserva. A exceção é o pedido de preço da pessoa no card, em que ela informa o número.

**Custo nunca é porcentagem do valor orçado.** "Peças a 47% do orçado", "materiais a 80% da tabela" ou "custo a 70% do referencial" tira o custo do próprio preço. Vale também para cenários e sensibilidade ("e se o custo for 60% do orçado?"). O validador recusa e a nota não sai.

**Sob demanda e obra têm conta própria.** Ordem de serviço, desconto sobre tabela e obra com planilha seguem as seções "Contrato sob demanda" e "Obra ou reforma" da [regra](../analisar-edital/references/dado-essencial.md): quantidades do órgão, horas e insumos das composições, nunca uma fração da demanda.

**Fora de Brasília, o custo-base é de equipe local**, em qualquer distância, sem viagem, hospedagem nem hora de estrada desde a sede; grave `equipe_base: "local"`. Equipe saindo de Brasília é só um cenário para comparar ([regra do grupo](../analisar-edital/references/avisos-do-grupo.md)).

O preço parte do escopo e do dimensionamento de equipe. Procure `analise-manutencao.md` na pasta do processo.

- Se existir, use os números dele. Não refaça contagens nem horas por conta própria, para que análise, proposta e eventual recurso falem dos mesmos dados.
- Se não existir, faça primeiro a análise com `analisar-edital-manutencao`. Preço formado sem carga de trabalho calculada é palpite.

Defina também **qual empresa do grupo vai disputar** (`aforca`, `realmak`, `una`, `nortfort`, ou `sublime` quando explicitamente escolhida). Tributos e encargos mudam de uma empresa para outra, então o mesmo contrato tem preço diferente em cada uma. Siga estritamente esta precedência: (1) `dados.empresa_escolhida` informado pelo usuário no prompt (`Empresa escolhida pelo usuário neste pedido (dados.empresa_escolhida): ...` — a escolha do usuário vence a escolha do gestor); (2) `empresa_escolhida` da decisão G2; (3) fallback: `mais_aderente` de `analisar-habilitacao`. Use **exclusivamente** salários, encargos, tributos e custos dessa empresa; nunca precifique a Realmak silenciosamente nem troque para outra empresa. Se a empresa escolhida pelo usuário não fechar a habilitação, **não troque de empresa**: forme o preço para ela e registre a ressalva de habilitação claramente no `resumo` e em `condicoes`. Em `analise/precificacao.json`, grave obrigatoriamente `empresa_precificada` com o alias efetivamente precificado (`realmak`, `nortfort`, `aforca`, `una` ou `sublime`) — sempre, com ou sem escolha manual.

**Bloqueio para obra ou reforma sem planilha orçamentária:** nunca aplique premissas, custos de equipe ou a planilha de manutenção em licitações de **obra ou reforma** (por exemplo, reforma de cobertura/telhado, obra civil, estrutura metálica) sem uma planilha orçamentária válida do certame ou composição própria de obra. Explicite a limitação e a pendência orçamentária em vez de inventar margem de manutenção.

Se o trabalho for feito na plataforma de licitações, leia a skill `licitacao` para abrir a licitação, achar a análise, anexar os arquivos e registrar as pendências.

## Regras do grupo (painel do CRM)

Margem mínima, tributos padrão, preços de referência e produtividade da equipe são `parametros` do painel do CRM, e `empresas_disputam` diz quais empresas disputam. Leia nesta ordem: (1) `fontes/instrucoes_ia.json` (`versao: 2`), dentro da plataforma; (2) a ferramenta MCP `regras_grupo` (mesmo JSON), fora dela ou sem o arquivo; (3) a reserva em [assets/parametros-grupo.json](assets/parametros-grupo.json), igual à carga inicial do painel, avisando o usuário em uma linha que as regras do painel não estavam disponíveis. Arquivo `versao: 1` ou parâmetro ausente ou inválido: vale a reserva daquele parâmetro. `python3 scripts/regras_grupo.py <pasta do agente ou arquivo.json>` mostra o que vale e de onde vem cada valor. Os números de negócio têm chave estável em `parametros.parametros_negocio` (`preventiva.semestral_min`, `preventiva.semestral_dia_pessoa`, `corretiva.falha_mensal_pct`, `corretiva.horas`, `equipe.dupla` e as demais), por tipo de serviço (hoje `ar_condicionado_pequeno_medio`). Ordem de quem vale: edital > ajuste no card > tipo de serviço > padrão do grupo > reserva da skill (com aviso); a skill `analisar-edital-manutencao` já os usa na conta de horas, e a precificação não refaz o tempo por aparelho nem a taxa de falha. `versoes` (`instrucoes` e `parametros`) do arquivo (`versao: 3`) são os números de versão que a análise aponta. Margem mínima, tributos e pesos valem do painel; `assets/parametros-grupo.json` só entra quando o painel não os traz. Só Realmak, AForça, Nortfort e UNA disputam; a Sublime só quando o usuário a escolhe à mão. Brasil todo: a região do edital não limita a precificação. A produtividade da direção (`parametros.produtividade`) vale acima das táticas da Luciene.

## Instruções do grupo para a Precificação

Se existir `fontes/instrucoes_ia.json` (ou, sem ele, a ferramenta `regras_grupo`), leia a lista `precificacao`: são orientações do grupo, escritas na tela de automação, e orientam o preço (faixa de desconto esperada, que cargo usar, o que conferir no edital). Sobre de onde sai a equipe, vale a [regra do grupo](../analisar-edital/references/avisos-do-grupo.md). Aplique as que dizem respeito a este edital, diga no `resumo` ou em `condicoes[]` o que cada uma mudou no preço e, se uma não puder ser cumprida (por exemplo, o preço aderente ao mercado não cobre o custo), mostre a conta em vez de forçar o número. Instrução não autoriza inventar custo nem esconder prejuízo. Sem o arquivo ou com a lista vazia, nada muda. Fora do fluxo do agente, vale o que o analista pedir na conversa.

## Pedido de precificação vindo do card

No fluxo do agente, se o prompt do item trouxer a linha `Pedido de precificação do usuário (JSON): {...}` (ou existir `fontes/pedido_precificacao.json`), a rodada é um **pedido do analista** ("Nova precificação" no card): aplique o pedido sobre a precificação atual, sem refazer custos, equipe nem as outras fases. Sem pedido no prompt nem no arquivo, ignore esta seção. Pedido vindo do prompt: grave o JSON em `fontes/pedido_precificacao.json` e use esse arquivo nos passos abaixo.

O pedido tem `modo` (`preco`, `desconto`, `margem` ou `premissas`), os números do modo (`preco_mensal`, `desconto_pct`, `margem_pct` ou `premissas` com `folha_pct`, `pecas_fator`, `tributos_pct`, `margem_pct`), `atualizar_planilha`, `gerar_proposta`, `buscar_cotacoes`, `recado`, `pedido_por` e `pedido_em`. Percentuais em pontos percentuais, `pecas_fator` como multiplicador.

1. **Parta do `analise/precificacao.json` atual.** Sem ele (ou sem custo, tributos ou preço mensal), não há base: grave a pendência e não invente número.
2. **Calcule com o script, não de cabeça:**

   ```bash
   python scripts/aplicar_pedido.py analise/precificacao.json fontes/pedido_precificacao.json analise/precificacao.json
   ```

   - `preco`: o preço mensal informado.
   - `desconto`: valor estimado × (1 − desconto) ÷ meses da vigência.
   - `margem`: preço = custo ÷ (1 − tributos − margem).
   - `premissas`: recalcula o custo (folha, peças, tributos) e acha o preço pela margem.
   - A margem é sempre (preço × (1 − tributos) − custo) ÷ preço.
3. **O que o script já grava:** o preço do pedido vira o preço-alvo (`preco_mensal`, `preco_global`, `margem_pct`, `exequivel`, componentes de tributos e margem); o cenário do pedido (`origem: "pedido"`); o `Preço-alvo anterior` (`origem: "anterior"`, avaliado com o custo de agora); o limite do edital sobre o valor orçado (75% em engenharia, 50% nos demais; só quando há disputa de preço e o orçado é do mesmo escopo) como referência; os cenários de risco da rodada anterior (conservador, crítico) reavaliados no preço do pedido (`origem: "ia"`); a sensibilidade refeita (maior impacto primeiro); `faixas_lance`, quando já existiam, recalculadas no preço e no custo do pedido (`testes_risco` e a linha "Efeito na margem" de uma precificação antiga saem); o eco em `pedido`; `avisos_pedido`; e um `resumo` novo. Margem negativa e preço acima do orçado viram `exequivel: "nao"` com o aviso; preço abaixo do limite de 75% ou 50% do orçado só leva o aviso. O script aceita só o que consegue calcular e recusa o resto com mensagem.
4. **Depois do script, você:** leia o `recado` (e a linha `Comentário de <nome> (pedido manual): <texto>` do prompt, se houver: vale como o recado, instrução humana da rodada, e a contradição com premissa da análise segue o comentário e vira aviso em `avisos_pedido`) e ajuste só o que ele pedir dentro do cálculo (por exemplo, incluir um cenário conservador com custo comprovado). Confira o `resumo`, as linhas de vigência, os `componentes[].resumo` e as `explicacao` de `faixas_lance` (o script troca por texto genérico o que o pedido invalidou; reescreva curto). Não toque nas outras saídas da análise.
5. **Só o que foi marcado:**
   - `atualizar_planilha: true`: ajuste o `dados.json` da planilha com `--dados dados.json --dados-saida dados.json` no mesmo comando do passo 2 e rode `preencher_planilha.py`. Com `false`, não gere nem altere a planilha.
   - `gerar_proposta: true`: refaça a proposta de preços com o novo preço. O documento com preço continua pendente até o lance: `pendente: true`, motivo `Gerada com o preço de referência; refazer com o lance final`. Com `false`, não gere.
   - `buscar_cotacoes: true`: busque cotações novas de peças (`cotar-pecas-materiais-licitacoes`) e refaça o custo com elas antes do passo 2. Com `false`, use as já gravadas.

## O preço é uma base, não uma lista de avisos

A precificação é o ponto de partida para a pessoa seguir (15/12/2026). Com o dado essencial em mãos, use o que está cadastrado e as cotações, sem transformar isso em aviso, risco ou tarefa. Não escreva em `resumo`, `condicoes[]`, `premissa_motivo` nem em outro texto do card:

- a competência ou a idade da base salarial, nem pedido para atualizar a base;
- confirmação de tributo com a contabilidade quando há alíquota cadastrada (serviço ou venda de peças);
- salário de cargo que está cadastrado, quando o edital não exige piso;
- pedido para cotar escritório, veículo, material de consumo, instalação ou outro custo estimado;
- quantas peças ficaram sem cotação. A origem de cada preço vai em `pecas_itens[].origem`, e basta.

**Divergência entre documentos do certame vai para os riscos.** Se a conta mostrar quantidade diferente para o mesmo serviço (ex.: laudos, limpezas, instalações) entre termo de referência, anexos e modelo de proposta, acrescente o ponto em `analise/edital.json.atencao[]`, com `gravidade: "media"`, `situacao: "aberto"`, `destino: {"tipo": "precificacao", "ref": ""}`, os dois trechos na `fonte` e a quantidade usada no preço em `o_que_fazer`. Preserve o resto do arquivo e não repita ponto que já está lá. Não grave em `condicoes[]`.

`condicoes[]` é registro da rodada e não aparece no card.

## Fontes de preço

| Preciso de | Onde buscar |
| --- | --- |
| Salário por cargo, padrões do grupo, regime, encargos e tributos de cada empresa | Base de custos do grupo (seção abaixo) |
| Piso salarial, só quando o edital o exige | Edital; sem valor nele, convenção do sindicato da categoria no local do serviço |
| Distância por estrada até cada cidade atendida | `scripts/cidades_atendidas.py` (seção "Cidades atendidas") |
| Preço de peças, insumos e materiais em fornecedores | No fluxo do agente, use `fontes/pecas.json`. Na análise manual, use a pesquisa já disponível ou rode `cotar-pecas-materiais-licitacoes` com a Tabela 5 de `analise-manutencao.md` |
| Preço praticado em compras públicas e valores homologados em certames parecidos | Skill `compras-publicas` |
| Custos que a base não tem (veículo dedicado, instrumentos, CMMS) | O analista informa; sem o dado, use preço pesquisado e identificado |

No fluxo do agente, use as ofertas e estimativas de `fontes/pecas.json` com suas bases, e o custo de cada peça é o `custo_posto` que o `cotacoes.py` gravou (mediana de até 3 anúncios mais 5% de frete e perdas; sem anúncio, o máximo do edital mais 5%): não troque por outro número. Para peças incluídas no lance, multiplique o preço unitário pelo consumo mensal estimado de cada item e some os custos; marque o consumo estimado como **(P)** e declare a cobertura. Exemplo: filtro a R$ 80, consumo estimado de duas unidades por mês, reserva de R$ 160/mês. Na planilha, use quantidade anual equivalente para a aba de peças; o script leva o total à reserva operacional uma vez. Preserve os subtotais das peças com base individual. Para as demais, a reserva é quantidade conhecida vezes preço de peça comparável, e diz o que cobre, sem duplicar custos; sem quantidade ou sem comparável, a peça fica "a cotar", fora do número. Use verba global quando a composição por item estiver indisponível. A entrega segue com a cobertura disponível.

Preço de referência pública serve para situar a proposta diante do mercado. O custo da empresa vem dos custos reais dela.

## Base de custos do grupo

A base de custos (versão 2) não tem nome de ninguém e traz:

- **cargos do grupo:** salário base, vínculo (CLT ou PJ), horas por mês (`horas_mes`), adicionais em % do salário, periculosidade e grau de insalubridade;
- **padrões do grupo:** VR e VT por dia, desconto do empregado em cada um, uniforme por mês, dias úteis, salário mínimo e percentual de periculosidade;
- **por empresa:** regime tributário, alíquota de tributos sobre o faturamento, retenção típica e encargos sociais (itens, grupos A a E e total);
- **custo por cargo e empresa (`custos_cargos`):** o custo mensal e por hora de uma pessoa, já calculado pela plataforma;
- **referências:** composições de proposta e honorários de prestadores (`modelos_proposta`) e lucro e impostos por segmento.

**Use o custo que a base já entrega** para o cargo e a empresa que vai disputar; não refaça a conta. Ela é: CLT, (salário + adicionais) × (1 + encargos A a E da empresa) + VR e VT sem o desconto do empregado + uniforme; PJ, o valor mensal, sem encargos nem benefícios, e o valor por hora (`horas_mes`).

**Custo de administração da empresa nunca entra** no preço, na margem, em cenário nem em ressalva: não rateie pessoal administrativo, sede ou despesa da empresa. **Dissídio também não entra** (regra do grupo, 15/12/2026): não projete reajuste da folha.

O esquema completo está em `references/base-custos.md`.

### Onde está

A base real não vem com o plugin, porque traz salários e custos internos.

- Na plataforma de licitações: leia a skill `licitacao`; ela diz como buscar a base da competência mais recente (ou de outra) e gravá-la como `base-custos.json` para os scripts.
- Fora da plataforma: peça ao analista o `base-custos.json` da competência mais recente, ou o caminho dele no computador.

`assets/base-custos-exemplo.json` tem valores fictícios e serve só para testar os scripts; nunca forme preço com ele.

Use a base mais recente como está. A competência não é aviso nem pendência, qualquer que seja a idade. Só empresa sem nenhuma alíquota cadastrada vira pendência.

### Como consultar

Rode `scripts/consultar_base.py` (só Python, sem dependência):

```bash
python scripts/consultar_base.py base-custos.json --listar
python scripts/consultar_base.py base-custos.json --empresa aforca
python scripts/consultar_base.py base-custos.json --empresa aforca --cargo "Técnico de manutenção"
python scripts/consultar_base.py base-custos.json --empresa aforca --cargo "Técnico de manutenção" --salario-piso 2100
```

Sem `--cargo`, sai o resumo da empresa (regime, tributos, encargos e padrões). Com `--cargo`, sai o custo mensal e por hora de uma pessoa, como a base calculou, e a linha pronta para a aba Custos MO. Só com `--salario-piso` maior que o cadastrado, ou com `--salario-premissa`, o script refaz a conta com o novo salário:

| Campo da consulta | Onde vai no modelo |
| --- | --- |
| `C_salario_base` | Custos MO, coluna C (salário com periculosidade, insalubridade e adicionais) |
| `D_encargos_adicionais` | Custos MO, coluna D (encargos sociais da empresa) |
| `E_beneficios` | Custos MO, coluna E (VR e VT sem o desconto do empregado, e uniforme) |
| `aliquota_tributos` | Premissas, B17 (alíquota tributária efetiva) |

Regras da consulta:

- **Técnico comum ou especializado.** O padrão é o técnico comum ("Técnico de manutenção"). Use "Técnico especializado" só quando o inventário tiver equipamento da lista de especializado das instruções de `precificacao` do grupo (`fontes/instrucoes_ia.json` ou a ferramenta `regras_grupo`). A lista é fechada: não amplie por semelhança (geladeira, freezer e balcão refrigerado comuns, ou refrigerador grande chamado de "minicâmara", não são câmara fria nem freezer −80; refrigeração comercial, cocção e cozinha industrial são técnico comum). Ao usar, escreva na linha da equipe o equipamento, a quantidade e as horas que justificam, e aloque só essas horas (rateio); tempo integral só se as horas desses equipamentos ocuparem a jornada. Sem equipamento da lista, não há especializado na equipe. Sem a lista do grupo, use o comum e diga isso em `condicoes[]`.
- **Salário: piso do sindicato quando o edital exige; senão, o cadastrado** (Ennio, 16/12/2026). Antes de consultar os cargos, procure a exigência no edital, no TR, na minuta e nas planilhas de custo.
  - **Há exigência** quando o documento manda o salário respeitar o piso da categoria ou a convenção coletiva, indica a convenção ou o sindicato usado como referência, ou fixa salário mínimo para o cargo. Use o piso nos cargos alcançados pela exigência, com `--salario-piso <valor>`. Se o piso for menor que o salário cadastrado, vale o cadastrado; o script já escolhe.
  - **Não é exigência** a cláusula-padrão que só manda cumprir leis trabalhistas e convenções, declarar que a proposta cobre esses custos, conferir a convenção "indicada pela Administração" sem que nenhuma tenha sido indicada, ou tratar de repactuação. Nesse caso vale o salário cadastrado: não pesquise piso, não troque por estimativa e não marque `premissa_decisiva`.
  - **Havendo exigência, confira sempre no sindicato,** mesmo quando o edital já traz o valor. Comece pela convenção que ele cita; sem citação, use a do sindicato da categoria no município onde o serviço é feito. Se o valor do edital e o da convenção diferem, vale o maior. Se a convenção não for achada, vale o valor do edital.
  - **Como achar a convenção:** busque pelo número de registro citado ou pelo nome do sindicato patronal do setor no estado (em ar-condicionado, SINDRATAR: "SINDRATAR SP convenção coletiva"), depois pelo sindicato dos trabalhadores e pela cidade. O mesmo sindicato patronal assina convenções diferentes por região: escolha a que cobre a cidade do serviço. O Mediador do Ministério do Trabalho costuma recusar acesso automático: se recusar, não insista; abra o site do sindicato, o anexo de outro edital público ou uma página que reproduza o texto registrado. Só declare que não achou depois de buscar pelos dois sindicatos e abrir as páginas encontradas.
  - **O que vale como piso:** texto com número de registro, vigência, cidade do serviço na abrangência e o valor do cargo. Sem piso próprio para o cargo, use o piso geral da categoria (salário normativo); se ele variar pelo número de empregados e esse número não for conhecido, use a faixa maior e diga isso na fonte. Use a convenção em vigor; se só achar a vencida, use a última e diga a vigência na fonte. Ajuste pela jornada do contrato e não projete o próximo reajuste. Valor de blog, anúncio de vaga ou média salarial não é piso.
  - **Registre a origem** na `fonte` de `mao_de_obra` (sindicato, vigência e valor) e na fonte da linha da planilha, com a cláusula do edital que exige.
  - **Piso exigido e não encontrado** (nem no edital, nem na convenção): use o salário cadastrado e acrescente em `analise/edital.json.atencao[]` o ponto "Edital exige o piso da categoria e ele não foi localizado", com `gravidade: "media"`, `situacao: "aberto"`, `destino: {"tipo": "precificacao", "ref": ""}`, a cláusula na `fonte` e, em `o_que_fazer`, o sindicato, o número de registro e o link da convenção que encontrou, para a pessoa abrir e conferir o valor.
- **Cargo sem salário** (`salario_base: null`): escolha o salário como premissa **(P)** com a razão (convenção coletiva, pesquisa de mercado ou o cargo mais próximo da base), repita a consulta com `--salario-premissa <valor>` e **avise em `condicoes[]`** com o texto de `condicao`.
- **Cargo que a base não tem:** use o cargo mais próximo ou uma premissa identificada e registre a escolha.
- **PJ**, como o engenheiro: é um cargo da base com vínculo `pj`. Use a consulta do cargo (valor mensal em `C_salario_base`, D e E zerados; `custo_hora` para horas avulsas). `modelos_proposta` é só referência: não use no lugar de um cargo que está na base.
- **Cenários.** Há um salário só por cargo: o cenário conservador vem de premissas (horas, equipe, corretivas), não de faixa salarial.
- **Encargos uma vez só:** nunca reaplique encargos ou benefícios sobre o `custo_mensal` calculado (use `C`, `D` e `E`, ou o custo cheio sem multiplicar de novo). Não some tributo ao custo do cargo: o tributo entra uma vez, na formação do preço.
- **Regime tributário.** Vem da base (`regime_tributario`); não presuma o regime pelo nome da empresa.
- **Alíquota cadastrada vale.** Com `tributos.aliquota` preenchida, use-a (e `por_tipo` para venda de peças, quando houver) e grave `"tributos_pendente": false`, sem ressalva, seja qual for o número de notas. `por_tipo.servico` é detalhe antigo do cadastro: quando difere de `aliquota`, ignore-o, inclusive em cenário e sensibilidade. Não monte cenário "favorável" com alíquota menor que a cadastrada.
- **Alíquota ausente:** só quando a empresa precificada (`empresa_precificada`) estiver na `base-custos.json` com `tributos.aliquota == null`:
  - **Não apresente uma margem única como definitiva:** deixe a margem definitiva em aberto (`null` ou condicionada) ou simule explicitamente uma faixa tributária (cenário com a alíquota observada e cenário conservador), sinalizando pendência de confirmação contábil.
  - Grave obrigatoriamente em `analise/precificacao.json`:
    - `"tributos_pendente": true`
    - `"tributos_pendente_motivo": "<motivo objetivo e curto, ex.: Alíquota tributária da UNA ausente na base de custos; confirmar com a contabilidade>"`
  - **Na plataforma (quando a ferramenta `registrar_nota_urgente` estiver disponível):** chame diretamente `registrar_nota_urgente` ao encontrar alíquota ausente, usando `chave` estável (ex.: `chave: "tributos:una"`), `empresa`, `titulo`, `detalhe` (motivo + ação de confirmar com a contabilidade e atualizar em Cadastros → Custos) e `link_destino: "/odoo/action-261"`.
- **Markup por segmento.** O lucro e os impostos de cada segmento mostram como a empresa costuma formar preço. Servem de comparação, não substituem a conta de tributos pela alíquota da empresa.

### Como atualizar

A base se atualiza na plataforma (Cadastros › Custos). A ingestão abaixo lê a folha no formato antigo, sem vínculo, adicionais nem itens de encargo, e o envio substitui a base inteira: use só quando o analista pedir. Para a folha nesse formato, rode a ingestão com a planilha original (`.xls` precisa do LibreOffice instalado):

```bash
uv run --with openpyxl python scripts/ingerir_custos.py TODOS_FUNCIONARIOS_2026.xls pasta-saida --competencia 2026-01 --base-atual base-atual.json
```

`--base-atual` é o `base` que `precificacao_base_custos` devolve hoje: a ingestão mantém o `km_por_litro` dele e não regrava o que alguém ajustou na plataforma (sem ele, `km_por_litro` nasce em 12). Saem `base-custos.json` (o que a skill consulta) e `base-custos.xlsx` (a mesma base para conferência, com a aba Alertas). Confira os alertas e a aba Tributos, depois envie os dois arquivos para a plataforma (a skill `licitacao` diz como). Não grave a base dentro do plugin nem num repositório.

A base é dado interno do grupo. Na proposta e nos anexos da licitação entra só a composição usada no preço, nunca a base inteira nem as faixas das outras empresas.

## O que entregar

1. **Planilha de proposta e exequibilidade** em `.xlsx`, verificada, na pasta do processo.
2. **Síntese executiva** curta: preço mensal, anual e global, intervalo seguro de preço, principais premissas, riscos e pendências.

Se o analista não indicar a pasta do processo, use a pasta onde estão os documentos do certame e informe o caminho.

## Vigência, prorrogação e reajuste

- **Prorrogação é bilateral (Lei 14.133/2021, art. 107):** a empresa pode renegociar ou recusar a prorrogação. O preço precisa se sustentar apenas na **vigência inicial** (12 meses ou até 5 anos, art. 106). Nunca embutir inflação de prorrogações no lance.
- **Unidade do lance e custos únicos:** o lance segue a unidade de julgamento do edital (mensal, unitário ou global de 12/30/60 meses). Custos únicos (mobilização, implantação, ferramentas) amortizam na vigência inicial.
- **Data-base:** no reajuste por índice, conta da data do orçamento estimado (arts. 25, § 7º e 92, § 3º); na repactuação (serviços contínuos com dedicação exclusiva ou predominância de mão de obra, art. 135), usa a CCT para mão de obra e a data da proposta para os demais custos.
- **Sem dissídio no preço:** não projete reajuste da folha, não calcule defasagem (`defasagem_reais` e `defasagem_pp` não são gravados) e não grave a linha "Efeito na margem". Diga só a vigência, o mecanismo de reajuste e a partir de quando ele vale. Quanto o preço aguenta de aumento de custo aparece em `sensibilidade`.
- **Casos:**
  - *Edital omisso ou com vedação:* a cláusula de reajuste é obrigatória por lei — peça esclarecimento ou impugne; enquanto isso, monte cenário-base sem correção e registre alerta.
  - *Ata de registro de preços (ARP):* validade de 1 ano, prorrogável por mais 1 se vantajoso (art. 84); reajuste ou repactuação só se o edital previr (Decreto 11.462/2023, art. 25, III) — sem previsão, cabe apenas revisão; o contrato derivado tem vigência e reajuste próprios e a ata não garante volume. Registre expressamente em `recomendacao` (e no `resumo`) que o contrato derivado tem vigência e reajuste próprios e que a ata não garante volume.
- **Saída:** inclua vigência, reajuste e prorrogação na síntese executiva e, no card, nas 2 linhas de `vigencia_precificacao.linhas` (ver "Campos opcionais do card"). Exemplo de síntese: `"Preço vale para os 12 meses iniciais; primeiro reajuste pelo INCC em 03/2027; prorrogável até 10 anos, sem efeito no lance."` Na planilha (`dados.json`), preencha apenas `premissas.vigencia_meses` e `proposta.reajuste` (sem aba nova).

## Passo 1: custos

Organize os custos em três blocos. Percorra todos os itens e, para cada um, decida entre incluir o valor ou registrar por que não se aplica ao escopo. Item ignorado sem registro vira custo escondido.

### Mão de obra

Cada cargo da equipe dimensionada vira uma linha da aba Custos MO, com os valores da base de custos da empresa que vai disputar.

- salários, pró-labore ou contratos de prestação;
- encargos, benefícios, férias, 13º, FGTS, adicionais e horas extras;
- responsável técnico, ART, registros e profissionais de cobertura;
- produtividade, rateio e custo de oportunidade;
- sobreaviso, acionamentos fora do horário e substituições.

### Operação

- veículo, combustível, estacionamento, pedágio, frete e remoção (fora de Brasília, a rodagem na cidade ou entre as cidades atendidas);
- ferramentas, analisadores, padrões, calibrações, manutenção e depreciação;
- EPIs, uniformes, crachás, comunicação e informática;
- sistema de gestão da manutenção: licenças, implantação, suporte, armazenamento e contingência;
- peças, insumos e materiais incluídos no preço, kits preventivos, estoque mínimo, perdas e logística (itens da Tabela 5 da análise marcados como "Incluído no preço");
- treinamentos, documentação, impressão, etiquetas e descarte;
- bases, escritório, oficina e depósito nos locais de execução;
- plantão, sobreaviso e acionamento fora do horário (na mão de obra ou em `plantao`, uma vez só);
- material de consumo e material e obra civil de instalação que o edital põe por conta da contratada;
- mobilização, inventário inicial e reforço de equipe no começo.

### Financeiro e preço

- garantia contratual, seguros e capital de giro;
- tributos pela alíquota efetiva da empresa que vai disputar, tirada da base de custos;
- contingência ligada aos riscos identificados na análise;
- custo de administração da empresa fica fora do preço, do custo, da margem e dos cenários: a planilha não tem campo nem linha para ele (regra do grupo, 15/12/2026) e qualquer valor antigo mandado em `premissas.administracao` é descartado;
- margem coerente com a exposição e com a competição;
- arredondamento e desconto, reconciliados ao preço final.

Duas regras valem para os três blocos:

- **Sem dedicação exclusiva não quer dizer sem custo.** Toda hora produtiva, responsabilidade técnica, disponibilidade, sobreaviso, deslocamento, retrabalho e gestão tem custo direto, rateado ou de oportunidade. Se o recurso já existe na empresa, demonstre o rateio.
- **Custo obrigatório não some.** Antes do preço, procure no edital e nos anexos o que fica por conta da contratada ("às expensas", "por conta da contratada", "sem ônus") e ligue cada um a uma linha de custo. Bases, plantão, mobilização, consumo e instalação têm sempre valor ou motivo de não se aplicar. Sem cotação, entra o valor estimado, com a base da estimativa na fonte (`"Estimado: <base>"`), sem aviso; deixar em branco não é opção. Ao refazer uma precificação, compare cada linha com a anterior e explique em `recomendacao` a que saiu ou caiu mais de 30%.
- **Margem não absorve custo omitido.** Cada custo aparece na sua própria linha. Uma margem que esconde custos parece maior do que é e não resiste a uma diligência.

## Passo 2: cenários e exequibilidade

Use o dimensionamento do órgão (TR, ETP e planilhas) no cenário-base, com as fontes da análise técnica. Confira a equipe e as horas da planilha de custo contra a equipe de referência do órgão e a base documentada, em vez de só herdar a análise técnica: a equipe de referência é o cenário-base do preço, e equipe diferente, maior ou menor, entra só como cenário alternativo, com motivo, diferença de custo e efeito no prazo de atendimento. Se a referência não cobrir a carga ou o prazo, mostre a conta e deixe a escolha para a pessoa. Equipe mínima obrigatória do edital e equipe escolhida por pedido humano no card prevalecem sobre a referência: a análise técnica registra a busca em `equipe_edital` (confira antes de montar a aba Custos MO) e, havendo equipe fixada, é ela que tem custo, com a conta de horas e a cobertura dela. Se a análise técnica tiver usado **(P)** ou **(R)** onde há dado do órgão, corrija o dimensionamento antes de fechar o preço. Use **(P)** do agente para lacuna documental e identifique a fonte ou a razão da hipótese.

Quando uma **(P)** ou **(R)** muda o tamanho da equipe ou a recomendação, calcule-a apenas como cenário alternativo. Se faltar insumo decisivo para um preço-base conclusivo (custo ou ritmo do serviço, nunca a quantidade, que é dado essencial), diga qual condição falta e deixe o resultado condicionado. A hipótese isolada não sustenta “inexequível”, recomendação de não disputar nem nota 1 por trava. Por isso, com premissa decisiva, inclua sempre em `cenarios[]` um cenário otimista, cobrando o máximo do edital com os custos incertos no menor valor defensável: se nem ele der lucro, a nota é 1. Nos dados do card, sinalize `premissa_decisiva: true`, com `premissa_motivo` (até 90 caracteres: o que falta confirmar e o efeito na margem), se a conclusão-base ainda depender de uma **(P)** decisiva. É decisiva a premissa que (a) muda o tamanho da equipe ou a recomendação, ou (b) é custo ou insumo sem cotação ou comprovação cujo **valor esperado** (a melhor estimativa, não o pior caso) leva a margem do lance para abaixo da margem mínima do grupo (`margem_minima_pct`, de `parametros` ou da reserva) ou muda a decisão de disputar ou o lance. **Teste de estresse não é premissa decisiva** (±20% em peças, todos os custos sobem, uma pessoa a mais, gasolina, equipe mais cara): fica só em `sensibilidade`, e o score tira dele só parte dos pontos de lucro, proporcional, sem zerar a conta. E o que o preço já cobre não é premissa: se o lance já supõe a verba de peças toda usada ao custo cotado, esse caso esperado está na margem e não se desconta de novo. Teste uma premissa por vez, variando só ela no valor esperado, e cite no `resumo` cada premissa decisiva com a margem que resulta. Propague a marca da análise técnica se o custo ainda usar a equipe condicionada por essa mesma premissa. Uma hipótese que afeta só o cenário alternativo não torna o cenário-base inconclusivo. Quando a incerteza for relevante, acrescente um cenário conservador e um crítico. Faça sensibilidade para os vetores que mais mexem no resultado: volume de corretivas, peças, horas técnicas, tributos, reajuste, mobilização e prazo de pagamento.

**Exemplo.** O TR fixa a referência de 28 h/mês para corretivas. Precifique o cenário-base com a equipe calculada para essa carga e as demais horas documentadas. Se uma hipótese de volume maior exigir quatro técnicos e produzir margem negativa, mostre esse risco só no cenário alternativo. Preserve a equipe do cenário-base e calcule a margem com esse custo; a margem negativa do alternativo não dispara a trava.

Indicadores mínimos:

- preço mensal, anual e global;
- custo mensal total e por bloco;
- margem de contribuição e operacional, em valor e em percentual;
- desconto sobre o orçamento oficial;
- horas requeridas, horas disponíveis e cobertura;
- reserva de contingência;
- ponto de equilíbrio, quando útil.

A conclusão diz em quais premissas a proposta é exequível e quais controles operacionais são indispensáveis para que continue sendo.

**Margem mínima do grupo:** leia `parametros.margem_minima_pct` antes de formar o preço, na ordem de [Regras do grupo](#regras-do-grupo-painel-do-crm). Vale para todas as empresas. Não use outro valor, nem o `margem_minima_pct` gravado numa precificação anterior. Os scripts desta skill (`aplicar_pedido.py`) e o `score.py` já a leem do mesmo lugar.

**`custo_mensal` é o custo sem tributos** (mão de obra, operação e peças, com a contingência; é a linha "Custo" da planilha, antes de "Tributos"). Nunca some tributos nem margem a ele. Os tributos entram uma vez, no preço: zero a zero = `custo_mensal ÷ (1 − tributos)`; margem = `(preço × (1 − tributos) − custo_mensal) ÷ preço`. Exemplo (6822): custo R$ 28.689, tributos 20,07%, zero a zero R$ 35.893. Não há mais "piso seguro" (preço na margem mínima) como faixa, cenário ou campo (Ennio, 18/12/2026): ficam teto, preço-alvo e zero a zero; a margem mínima só mede se o preço-alvo dá lucro. `validar_card.py` recusa o `precificacao.json` cuja `margem_pct` não bate com essa conta.

Em `analise/precificacao.json`, grave a margem operacional do cenário-base em `margem_pct`, a alíquota efetiva usada em `tributos_pct` e a margem mínima do grupo em `margem_minima_pct`. Use pontos percentuais (ex.: `19.29`, e não `0.1929`). Cite a fonte dos tributos; a da margem mínima é "Parâmetros do grupo". Na planilha, `premissas.margem_minima` recebe o mesmo valor como fração. Exemplo: se a base da empresa informa 19,29% e o preço calculado deixa 4,82%, grave `tributos_pct: 19.29` e `margem_pct: 4.82`.

Não julgue o `exequivel` de cabeça: ele sai do orçado e da margem (preço acima do orçado do mesmo escopo ou margem negativa: `nao`; abaixo da mínima: `no_limite`; senão `sim`), e no fluxo do agente é regravado por script, no cenário-base e nos alternativos. Grave `margem_pct` em todo cenário.

Grave também o que o piso de exequibilidade sobre o valor orçado precisa para comparar a mesma coisa:

- `valor_estimado_disputado`: o orçado dos itens ou lotes que a empresa disputa, no mesmo período do `preco_global`. Na disputa do objeto inteiro, é o próprio `valor_estimado`. Se o preço cobre só parte e o edital não traz o orçado dela, não grave o campo e grave `escopo_parcial: true`.
- `julgamento_por_preco: false` quando não há disputa de preço (credenciamento, preço fixado pelo órgão).
- `servico_engenharia`: `true` quando o termo de referência ou o estudo técnico chama o objeto de serviço de engenharia, comum ou não, e em obra (limite de 75% do orçado, Lei 14.133/2021, art. 59, §4º); `false` nos demais serviços e nas compras (50%, IN Seges/ME 73/2022, art. 34). Procure a classificação nos documentos: edital que traz as duas regras não decide sozinho. Abaixo do limite é [aviso baixo](../analisar-edital/references/avisos-do-grupo.md#limite-de-preço-inexequível-aviso-baixo), que não reprova.

## Lance que soma a verba de peças (revisão do card 6817, 17/12/2026)

Leia em `edital.json.cabecalho.unidade_lance` se o edital manda **somar a verba de peças no lance** (`inclui_pecas: true`; no 6817, TR 9.6 soma os itens a a h, com as peças em h, e 9.7 manda lançar no compras.gov o total de 12 meses dividido por 12). Quando manda, o lance que a empresa digita no sistema é **serviços + verba de peças**, e tudo o que o card mostra como preço é desse total:

- `lance_inclui_pecas: true`, `preco_mensal`, `preco_global`, `custo_mensal`, `tributos_pct`, `margem_pct`, `valor_estimado_disputado` (o orçado dos serviços **mais** a verba), `faixas_lance[]` (o teto também) e `cenarios[]` são do **lance total**. Não grave o lance só de serviços nesses campos: foi o erro do 6817 (R$ 117.337 de lance e R$ 147.002 de teto, quando o sistema pede R$ 170.051 e o teto é R$ 199.715).
- A parte de serviços fica como detalhe em `servicos: {preco_mensal, preco_global, custo_mensal, tributos_pct, margem_pct, teto_mensal}` e a verba em `pecas_no_lance: {preco_mensal, preco_global, custo_mensal, tributos_pct, fonte}`. `preco_mensal` do total é a soma dos dois; `custo_mensal` também; `tributos_pct` do total é a média dos dois, ponderada pelo preço. `pecas_no_lance.preco_mensal` é a verba do ano ÷ meses, pelo valor máximo do edital (sem desconto, quando o edital não o dá); `custo_mensal` é o custo de varejo posto (preço mais frete e perdas) de **toda** a lista de peças, ÷ meses: a verba toda usada ao custo cotado. `fonte` é a cláusula do edital (ex.: `TR 9.6 e 9.7`).
- `margem_pct` é a margem do lance total, com a verba toda usada ao custo cotado. É ela que a nota "Dá lucro?" usa, não a margem do teto. Se a verba sai cara (custo de varejo acima da verba), a margem total cai, e é isso que o card tem de mostrar.
- O limite do edital (75% do orçado total em serviço de engenharia, ou 50%) é **um só**, do total: em R$ por mês, `valor_estimado_disputado × limite ÷ meses`. Não calcule um segundo limite só com os serviços.
- Em `resumo`, `recomendacao`, `condicoes[]` e `componentes[]` não escreva que a verba "fica fora do lance" nem que o lance é "só dos serviços": `validar_card.py` recusa. A parcela `pecas` de `componentes[]` mostra o custo mensal das peças da verba.
- Planilha: `premissas.lance_inclui_pecas: true`, `preco_mensal` e `teto_mensal` com os totais, `verba_pecas_sob_demanda` (R$ por ano), `verba_pecas_custo` (custo de varejo de toda a verba, R$ por ano) e `verba_pecas_tributos` (fração; sem ela vale a dos tributos). O Resumo, o painel e o relatório mostram o total e deixam os serviços como detalhe.
- Pedido de precificação (`aplicar_pedido.py`): com `lance_inclui_pecas`, o `preco_mensal` do pedido é o lance total; o script mantém `servicos` e `pecas_no_lance` coerentes.

**Premissa decisiva e margem.** Se `premissa_decisiva` é `true`, grave também `margem_premissa_pct`: a margem (pontos percentuais) do lance total se o dado não confirmado ficar no **valor esperado** (a melhor estimativa, não o pior caso da faixa). O score a lê: se ela cai abaixo da margem mínima do grupo, a conta "Dá lucro?" perde pontos e a decisão vira "Disputar com ressalva". `validar_card.py` recusa `premissa_decisiva` sem ela e recusa a que repete a margem de um teste da `sensibilidade` (isso é estresse, não premissa). No 6817 a verba toda usada ao custo de varejo já está no lance (margem de 6,26%): não é premissa decisiva, e "peças 20% mais caras" (-0,04%) é só um teste de estresse. Os testes de estresse da `sensibilidade` que ficam abaixo da mínima tiram juntos até 1/4 dos pontos de lucro, na proporção de quantos falham.

## Peça com custo muito acima do máximo do edital

Custo posto de uma peça acima de **2× o máximo do edital** (`pecas_itens[].maximo_edital`) não entra no preço de olhos fechados: 10 itens do 6817 saíram 2 a 5 vezes acima (compressor de 24 mil BTU inverter a R$ 3.937 contra máximo de R$ 720; filtro secador a R$ 44,95 contra R$ 9,98). Antes de usar, pesquise de novo e confira **o mesmo produto e a mesma unidade** (capacidade em BTU, kit, pacote, metro, tipo de gás). Depois grave em `pecas_itens[].conferencia` `{"pesquisado_de_novo": true, "mesmo_produto": true, "mesma_unidade": true, "base": "o que foi conferido"}`, ou troque pelo custo certo. O `cotacoes.py` e o `validar_card.py` recusam o item acima de 2× sem essa conferência.

## Viabilidade por local (antes do preço)

Antes de formar o preço, faça a conta básica de cada local de atendimento (também com um local só): aparelhos por tipo e capacidade (TR), horas por mês, pessoas, km de ida e volta, litros a 12 km por litro, gasolina, horas de estrada e, quando houver, pedágio e diária. Monte `locais.json` com os números da análise técnica e rode:

```bash
python scripts/cidades_atendidas.py --viabilidade locais.json --base base-custos.json --uf RN --saida analise/viabilidade.json
```

- Formato de `locais.json` e das saídas: ver o início do script. `km_mes` informado vale (ex.: rodagem dentro da cidade); sem ele, o km sai da rota da capital do estado até o local, ida e volta, `viagens_mes` vezes. Com equipe local, informe sempre `km_mes`: a rodagem na cidade ou entre as cidades atendidas.
- O consumo é o `parametros.km_por_litro` da base (padrão do grupo: 12). O preço do litro é o `preco_litro` da base: não use outro.
- A saída traz `dados_servico`: as linhas "Viabilidade: <local>" prontas para o relatório. Local sem cabimento (horas acima da equipe, km sem rota) é ponto de atenção, não preço.
- Nada de custo de administração da empresa nesta conta nem no preço.

## Cidades atendidas

Quando o serviço é prestado em **duas ou mais cidades**, calcule a distância por estrada de cada uma a partir da capital do estado e grave no card:

```bash
python scripts/cidades_atendidas.py --uf PR --base base-custos.json --precificacao analise/precificacao.json Curitiba Londrina "Foz do Iguaçu"
```

- Passe todas as cidades do edital (cidade de outro estado como `Nome/UF`). `--uf` é o estado do serviço.
- O script grava `cidades_atendidas` em `precificacao.json` (origem, `km` só de ida, total de ida e volta e combustível pelos `parametros` da base). Não edite os números.
- `km: null` é cidade sem rota por estrada. Confirme no edital: atendida só por barco ou aeronave é risco muito alto e muda o custo de deslocamento. Leia os `avisos`.
- Sem o serviço de rotas (saída com erro), não grave o campo e registre a falta em `condicoes[]`.
- Para a distância até Brasília (aviso médio e cenário de comparação até 500 km), rode de novo com `--origem "Brasília/DF"` e sem `--precificacao`.
- Fora do fluxo do agente, omita `--precificacao` e use a saída.

## Passo 3: planilha

A planilha é gerada, não preenchida: 14 abas com as mesmas funções de sempre (Resumo Executivo, Proposta Comercial, Itens do Edital, Premissas, Tempo Parque e Carga, Custos MO, Custos Operacionais, BDI e Preço, Exequibilidade, Obrigações e SLA, Peças Preventiva, Equipamentos, Fontes, Checks). Cada aba abre com a resposta, e as contas acompanham o lance (o que está em amarelo se preenche; o resto é fórmula). Prepare o JSON com os números, premissas e fontes, seguindo [o formato de entrada](references/planilha.md). Cada equipamento conta uma vez, pelo item do edital; as outras visitas entram como `Rotina`, as corretivas como `Corretiva`, e laudos e gestão como `Serviço`. Quando o edital tem preço por item, preencha `itens_edital` com todos os itens. Feche primeiro os unitários, em centavos: o valor global é a soma dos itens, e o preço mensal é essa soma dividida pela vigência. O desconto informado no `resumo`, nos cenários e na planilha é o mesmo: diga quais itens o recebem e quais ficam sem desconto.

Os números de tempo e falha vêm dos parâmetros do grupo (as chaves `preventiva.mensal_min`, `preventiva.mensal_dia_pessoa`, `corretiva.falha_mensal_pct`, `corretiva.horas`, `deslocamento.km_por_litro` etc. do painel do CRM): copie para `parametros` o valor e a origem que o painel entrega. Sem a chave, a planilha usa o padrão do grupo e marca a origem como "a confirmar". Equipe mínima do edital, quando existir, vai em `premissas.equipe_minima` e em `mao_de_obra` (7ª coluna) e vale no lugar da estimativa.

**Carga da análise na planilha.** A análise (`gerar_analise.py`) grava `analise/carga.json`: horas por função e por mês, famílias de aparelhos, exigências e a origem de cada parâmetro. `preencher_planilha.py` lê esse arquivo da pasta da planilha (ou de `--carga`) e monta o quadro de pessoas por função, as horas mês a mês, a criticidade das famílias e a ligação de cada exigência com a atividade que a cumpre. Informe a linha de custo de cada exigência de execução, peça ou prazo em `custo_ref` (`{"R-01": ["Equipe (Custos MO)"]}`; exigência que não gera custo leva um motivo, como "Sem custo: ..."). Exigência de execução sem atividade ou sem linha de custo aparece nos Checks e no `validacao.json`; margem positiva não prova que o preço cobre tudo. Opcionais por linha: `equipamentos` aceita o extra de horas por vez (14ª coluna, para o que o ritmo por dia não cobre), e `mao_de_obra` aceita jornada e aproveitamento próprios (9ª e 10ª colunas) no lugar dos gerais.

```bash
python scripts/preencher_planilha.py dados.json analise/proposta-<empresa>.xlsx
python scripts/conferir_planilha.py analise/proposta-<empresa>.xlsx --card analise/precificacao.json --proposta analise/proposta-comercial-<empresa>.xlsx
```

Saem em `analise/`:

| Arquivo | Para quem |
| --- | --- |
| `proposta-<empresa>.xlsx` | Uso interno: as 14 abas, com fórmulas e valores já calculados. Nunca vai ao órgão |
| `proposta-comercial-<empresa>.xlsx` | Só a aba Proposta Comercial, em valores, sem margem, custo nem outra aba. É o que vai ao órgão |
| `composicao-custos-<empresa>.xlsx` | Equipe, custos operacionais e formação do preço, em valores, sem piso, margem mínima nem lances. Para o edital que pede composição de custos |
| `planilha-modelo.json` | As fórmulas e os resultados. O painel recalcula o lance com a mesma conta, e `gerar_proposta.py planilha` refaz a composição com o lance final |
| `validacao.json` | Resultado da conferência |

Use o sufixo da empresa nos nomes e liste cada `.xlsx` em `precificacao.json.arquivos[]`. Sem `openpyxl` no ambiente manual, rode com `uv run --with openpyxl python scripts/<script>.py`. Os scripts trazem tudo o mais de que precisam. Corrija os dados no JSON e rode de novo; não edite nem descompacte o XLSX. Quando o edital exigir planilha própria, preserve esse formato na proposta oficial. Com `itens_edital` preenchido, a proposta do órgão lista **todos os itens do edital** (no 6817, os 36), cada um com quantidade, valor unitário e total, e não só duas linhas; texto dos campos de `proposta` vai ao órgão: sem estratégia de desconto, margem, lucro nem "arredondado para baixo", e com data no formato DD/MM/AAAA.

## Passo 4: verificação

Rode `conferir_planilha.py` depois de gerar a planilha e **antes de publicar**. Ele nunca altera o arquivo entregue: recalcula uma cópia, procura erro em todas as fórmulas e compara empresa, custo, mensal, global e margem com o `precificacao.json`.

- `conferida`: recalculada por outro caminho (LibreOffice ou a biblioteca `formulas`), sem erro e sem diferença, e bate com o card;
- `pendente` ("verificação pendente"): sem como recalcular por outro caminho nesta máquina; o arquivo foi varrido atrás de erro e não tem. Publique, diga em `condicoes[]` que a conferência ficou pendente e não trave por isso;
- `divergente` (saída 1): erro de conta. **Corrija na origem** (no `dados.json` ou no `precificacao.json`, nunca na célula) e rode de novo antes de publicar. Diferença de até um centavo é arredondamento; acima disso é erro.

O resultado fica em `validacao.json` e no campo `verificacao` de `planilha-modelo.json`. Depois, confira à mão:

- a aba Checks sem ✕ na primeira lista; "ATENÇÃO" no primeiro ciclo exige reforço de equipe ou explicação em `condicoes[]`;
- o total de equipamentos e a quantidade de cada item contra o edital, não contra a própria planilha;
- mensal, anual e global fechando entre si;
- a proposta do órgão sem nenhum dado interno (o `--proposta` do script confere isso).

**Refaça o painel e o relatório com o preço**, para eles mostrarem preço, cenários e caixa pelo mesmo cálculo:

```bash
python ../analisar-edital-manutencao/scripts/gerar_analise.py analise/dados-analise.json analise
```

(`analise/planilha-modelo.json` é usado sozinho quando existe.) Antes de refazer, copie para `dados-analise.json` o que mudou na análise técnica, se mudou.

## Regras

- **Tipos de afirmação.** Diferencie dado do edital, cálculo, premissa de mercado e recomendação. Marque as premissas como editáveis e explique o impacto das mais relevantes.
- **Escopo.** Inclua somente custos compatíveis com o que o certame exige.
- **Tema tributário e jurídico.** Confirme alíquotas e normas vigentes em fonte oficial na data do trabalho. Não prometa resultado do certame.
- **Originais.** Não altere os documentos do certame.

## Pronto quando

- a empresa que vai disputar está definida; o salário vem dos cargos do grupo, e os encargos e tributos são os dela, com a competência informada;
- todos os itens dos três blocos de custo têm valor ou justificativa de não aplicação;
- a aba Checks não aponta erro e mensal, anual e global fecham entre si, e `conferir_planilha.py` não saiu `divergente` (se saiu `pendente`, está dito em `condicoes[]`);
- a proposta para o órgão saiu em arquivo próprio, sem dado interno, e o painel e o relatório foram refeitos com o preço;
- a síntese traz preço, intervalo seguro, premissas críticas e pendências;
- o arquivo está salvo na pasta do processo e o caminho foi informado.

## Campos opcionais do card

- Não grave `piso_sugerido` (saiu em 18/12/2026; análise antiga com ele segue válida). Em `sensibilidade`, use `{rotulo, margem_pct}` com margem em pontos percentuais de cada hipótese calculada, ordenada pelo maior impacto absoluto, em pontos percentuais, sobre a margem do preço-alvo. Em `condicoes`, use `{id, texto}` para condições concretas da recomendação, com ID estável. A habilitação não se repete aqui nem no `resumo`: o card já mostra cada pendência uma vez, no Plano. Quando o preço depender dela, use uma única condição sem número e sem nomear as pendências (ex.: "O preço só vale com as pendências que inabilitam resolvidas; ver Plano"), sem código `hab-NNN`. `validar_card.py` acusa frase sobre habilitação com a sigla ou o nome do rótulo da pendência (CBMDF, CAT, Socomec) e código interno no `resumo` e nas `condicoes`.
- Grave **todas** as peças da lista do edital em `pecas_itens`, uma linha por item: `{grupo, item, nome, quantidade_anual, unidade, maximo_edital, custo_unitario, origem, link}`. É a tabela de peças do card. `grupo` é igual a um `pecas_grupos[].rotulo`; `item` é o número no edital; `maximo_edital` é o preço unitário que o edital paga (`null` se sigiloso); `custo_unitario` é o custo usado no preço, com frete e perdas, igual ao da planilha; `conferencia` é obrigatória quando o custo passa de 2× o máximo do edital (seção acima); `origem` é `"conferido"` (oferta com página aberta), `"anuncio"` (estimativa por anúncio ou produto parecido), `"percentual"` (percentual do valor do edital) ou `"sem_preco"` (sem referência de mercado); `link` só com a página da oferta. **Custo pela mediana (0.50.0):** com anúncios, grave `anuncios: [{loja, preco, link}]` (até 3, do mesmo modelo e da mesma unidade, preço por unidade do item do edital), `mediana` (o preço do meio dos anúncios; com 2, a média; com 1, esse) e `regra: "mediana"`; o `custo_unitario` parte da mediana mais 5% de frete e perdas (o frete cotado pela loja substitui os 5%). `validar_card.py` recusa peça com 2 ou mais anúncios sem a `mediana`, mediana que não bate com os anúncios, custo que não parte dela e anúncio acima de 2× o máximo sem `conferencia`. **Peça sem anúncio:** `origem: "percentual"`, `regra: "sem_anuncio"` e `custo_unitario` = `maximo_edital` × 1,05; sem anúncio não há 50%, 95% nem peça parecida de outra capacidade. Análise antiga sem esses campos continua válida. A soma de `quantidade_anual` × `custo_unitario` de cada grupo fecha com o `valor_anual` dele. Verba sem lista de itens fica só em `pecas_grupos`, com `maximo_anual` igual à verba.
- Resuma peças em `pecas_grupos` com `{rotulo, itens, valor_anual, maximo_anual, situacao}`; `maximo_anual` é quanto o edital paga pelo grupo no ano. Use `itens` como contagem, `valor_anual` em reais quando calculável e `situacao` como texto curto que indique a base ou a pendência. Não conte os mesmos itens em dois grupos nem use zero para representar valor desconhecido. **Peças fora da lista** (verba do edital sem itens, curvas B e C): grave o grupo com `regra: "fora_da_lista"`, `maximo_anual` = a verba e `valor_anual` = a verba × 1,05 (5% de frete e perdas, o mesmo percentual das peças; nunca custo de administração). Não há outra proporção: o acréscimo de R$ 114 mil a R$ 143 mil que mudava a cada rodada do 6817 acabou. O validador confere.
- **Como o preço foi calculado.** Grave `componentes[]` com as cinco parcelas (`mao_de_obra`, `operacao`, `pecas`, `tributos`, `margem`), cada uma com `valor_mensal`, `fonte` e `resumo`: uma frase de até 140 caracteres, em linguagem do usuário, dizendo o que entrou na parcela. Sem código, sigla interna, cláusula nem nome de arquivo. Exemplos: "4 técnicos, 4 auxiliares, preposto, engenheiro, sobreaviso e supervisão."; "Reembolsadas fora do preço, com provisão de R$ 33.825 por mês."; "O que sobra do preço pedido. O mínimo do grupo é <margem mínima>%." As três primeiras parcelas somam o `custo_mensal`; com tributos e margem, fecham o `preco_mensal`. Parcela zerada também entra, com o motivo no `resumo`.
- **Texto objetivo do card (especificação v1, 10/12/2026).** `resumo` (até 400 caracteres) traz o fato e o efeito no preço, sem número de cláusula ou de item e sem sigla com nome comum: convenção coletiva (não CCT), serviços especializados ou o nome do serviço (não "item 16"), sem BDI como sigla. Nada se perde: o detalhe vai em `recomendacao`, `condicoes` e na planilha.
- Em `vigencia_precificacao.linhas`, grave 2 linhas, nesta ordem, só com o que muda o preço: `{"rotulo": "Vigência", "texto": "12 meses, prorrogável até 10 anos."}`, `{"rotulo": "Reajuste", "texto": "Mão de obra pela convenção coletiva do DF; insumos pelo INCC após 1 ano."}` (`texto` até 160 caracteres, `destaque` opcional até 50, sem cláusula e sem sigla com nome comum). Não há linha "Efeito na margem".
- Em `cenarios[]`, marque `destaque: true` em exatamente 3 cenários: o teto, o preço-alvo e o crítico (com menos de 3 cenários, todos). O card mostra os destacados e abre o resto em "Mostrar mais". `nome` em linguagem comum ("Crítico: serviços especializados +25%, materiais a 100% e mão de obra +5%").
- **Visão estratégica.** A comparação do valor do edital com o preço de referência da direção está em `analise/edital.json.visao_estrategica`. Só quando o item `edital` a deixou `nao_verificado` porque o valor dependia da precificação, grave em `precificacao.json.visao_estrategica` a pergunta com o mesmo `id`, no formato do contrato: mesmo serviço e mesma unidade, os dois valores com a unidade (o de referência sempre rotulado "Referência desejada: R$ …"), sem multiplicador quando o edital paga um pacote maior. Não repita essa comparação no `resumo`.
- Em `vigencia_precificacao`, grave um objeto plano opcional com `{meses_iniciais, prorrogavel_ate_meses, mecanismo, indice_ou_cct, data_base, clausula, base_fechamento, recomendacao}` resumindo o tratamento de vigência e correção usado no preço:
  - `mecanismo`: use exatamente os mesmos valores de `vigencia.mecanismo_correcao` (`"reajuste_indice"|"repactuacao"|"ambos"|"omisso"|"vedado"|null`), nunca frase longa.
  - `base_fechamento`: informe apenas para qual período e unidade o preço foi fechado (ex.: `"vigência inicial de 12 meses, valor mensal"`).
  - `recomendacao`: traga a sensibilidade e a orientação prática (em ata, cite também que o contrato derivado tem vigência e reajuste próprios e que a ata não garante volume).

## Faixas de lance

Grave em `analise/precificacao.json`, além de `cenarios[]` (que continua como antes), a lista `faixas_lance`: **por quanto ofertar** (o preço muda, o custo é o do cenário-base). Não grave `testes_risco`: o bloco saiu do card (15/12/2026). Sem base para calcular (obra sem planilha, preço condicionado), não grave.

Valores mensais salvo `preco_global`. `lucro_mensal` = preço × (1 − tributos) − custo; `margem_pct` = lucro ÷ preço × 100.

`faixas_lance`: até 3 itens, um por `tipo`, nesta ordem (`piso_seguro` saiu em 18/12/2026; análise antiga com ele só deixa de mostrá-lo):

| `tipo` | `rotulo` | Preço |
| --- | --- | --- |
| `teto` | Teto do edital | valor orçado do escopo disputado ÷ meses; omita com orçamento sigiloso |
| `alvo` | Preço-alvo | `preco_mensal` do cenário-base |
| `equilibrio` | Zero a zero | custo ÷ (1 − tributos) |

Cada item: `{tipo, rotulo, preco_mensal, preco_global, desconto_teto_pct, lucro_mensal, margem_pct, nota_curta, explicacao}`. `desconto_teto_pct` é o percentual abaixo do teto (0 ou mais; omita sem teto ou com preço acima dele). `nota_curta` é opcional, com até 3 palavras (ex.: "cobre IPCA").

`explicacao` é obrigatória em toda faixa e aparece no ícone (?): 1 ou 2 frases curtas, até 220 caracteres (o que a faixa significa e o motivo). Não repita preço, lucro ou margem, que já estão nos campos. Rótulos nunca levam frase longa.
