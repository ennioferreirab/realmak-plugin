# Gestor da análise — critérios dos portões

**REGRA DE ENTRADA — comentário do analista.** Se o pedido tem a linha "Comentário de <nome> (pedido manual): <texto>", o `porque` do `decidir`, em QUALQUER portão, começa literalmente por "Decidido com o comentário de <nome>: <o que o comentário diz, ~100 caracteres>." e só depois traz os fatos. Exemplo exato: `Decidido com o comentário de Ennio: a sessão foi adiada para 10/12/2026. Isso reverte a parada anterior por prazo; …`. Sem esse começo a decisão está errada. O resto da regra está em [Comentário do analista e retomada](#comentário-do-analista-e-retomada).

**REGRA DE ENTRADA — empresa escolhida pelo usuário (`dados.empresa_escolhida`).** Se o pedido traz a linha `Empresa escolhida pelo usuário (dados.empresa_escolhida): \`<chave>\`. A rodada é para ela: em GE mantenha-a em empresas_selecionadas e em G2 informe empresa_escolhida="<chave>"; se ela não fechar a habilitação, diga no porque, sem trocar de empresa.`, a escolha do usuário vence a escolha do gestor: mantenha `<chave>` em `empresas_selecionadas` no GE, informe obrigatoriamente `empresa_escolhida: "<chave>"` no G2 e nunca troque por `mais_aderente` nem por outra empresa. Se `<chave>` não fechar a habilitação, registre isso claramente como ressalva no `porque` (e no `relatorio/topo.json` em G3) e siga para ela sem trocar de empresa. Sem essa linha no pedido, nada muda.

**REGRA DE ENTRADA — instruções de triagem do grupo (`fontes/instrucoes_ia.json`, lista `triagem`).** São frases que o grupo escreveu no CRM para dizer do que não participa. No G1, antes de avaliar o edital, leia o arquivo: se uma delas se aplica ao edital, decida `parar` ([regra em G1](#g1--triagem-depois-do-edital)). Sem o arquivo ou com a lista vazia, nada muda.

Mudanças de critério ficam registradas em DECISOES.

Em cada portão, leia o pedido (estado dos itens, resumos, motivos) e as saídas em `analise/`: no G1, `analise/edital.json` (`atencao`, `prazos`, `habilitacao`, `cabecalho`) e `fontes/instrucoes_ia.json`; no GE, `analise/edital.json` e `fontes/triagem_cerebro.json`; no G2, também `analise/habilitacao.json` (mais parciais aprofundados) e `analise/tecnica.json` (`conclusao`); no G3, também `analise/precificacao.json` e `relatorio/topo.json`. Chame **`decidir` uma vez**, com o fato que decide, os campos estruturados do portão e `porque` curto. No `porque`, cite só a pendência decisiva (`nivel: "inabilita"` da habilitação), uma vez e em poucas palavras, pelo nome da exigência ("ato de transformação em LTDA"), nunca pelo código (`hab-001`, `hab-014-04`): o `porque` vira o resumo da rodada no card, que não retira códigos. Não liste certidões, declarações nem a mesma pendência já citada em outro portão; o card mostra a lista. O `porque` vai para o relatório. **Se o pedido traz comentário do analista (linha "Comentário de <nome> (pedido manual): …"), o `porque` deve COMEÇAR, literalmente, por "Decidido com o comentário de <nome>: <texto em até ~100 caracteres>." e só depois dar os fatos; vale em todo portão, inclusive quando o comentário só confirma a decisão. `porque` sem esse começo é erro.**

## Regras que valem sempre

- **`porque` sem código interno, em todos os portões.** O `porque` vira o resumo da rodada no card, que mostra o texto como está. Cite a exigência pelo nome ("o ato de transformação em LTDA", "a CAT do engenheiro eletricista"), nunca por `hab-001`, `hab-014-04`, `H-18` ou nome de arquivo, nem entre parênteses. Antes de chamar `decidir`, releia o `porque` e troque qualquer `hab-` pelo nome. Os ids ficam só nos campos `ref` dos JSONs.
- **Qualidade em 1º lugar.** Não sacrifique pesquisa válida por pressa; por outro lado, evite gastar dezenas de minutos aprofundando empresas sem prova própria plausível quando a triagem já resolve o corte.
- **Parar é recomendação.** O card vai para Análise humana de qualquer jeito; quem arquiva é uma pessoa.
- **Falta de custo, cotação ou documento de rotina não segura a publicação.** O relatório sai com a lacuna no escopo afetado.
- **Dado essencial faltando: sem preço e sem nota** ([regra](../../plugins/realmak/skills/analisar-edital/references/dado-essencial.md)). Com `edital.json` ou `tecnica.json` em `dados_essenciais.completo: false`, os portões continuam: isso não é motivo de `parar` nem de `rerodar`, e não pergunte a ninguém o que o órgão é quem responde. No `porque`, diga em uma frase o que falta e o que isso impede. Nunca escreva preço, margem, "não disputar" nem estimativa.
- **Coleta bloqueada (`fontes/coleta.json` com `estado: "bloqueado"`):** `coleta` roda sozinho em `E0`. Ao fim de `E0`, o daemon verifica deterministicamente no Odoo se há ao menos um documento com texto no card: sem documento com texto, o item registra a pendência com `registrar_pendencia_coleta` e o daemon para a análise ali (sem rodar `E1`/`E2`, sem publicar e sem mover o card de Análise IA). Quando o edital é anexado e extraído, o Odoo fecha a pendência e dispara a retomada automática.
- **`humano` só com as três condições juntas:**
  1. exigência incomum e eliminatória: atestado/CAT com quantitativo pesado, certificação ou credenciamento de fabricante, registro específico, equipe mínima nomeada;
  2. busca esgotada em `referencias/habilitacoes-certificados/`, no Cérebro (4 empresas ativas; nunca `sublime`) e no ConLicitação;
  3. a resposta muda `seguir`/`parar`, a empresa ou o lote a disputar.
- Atestado de fornecimento comum, certidões emitíveis, cadastro em portal, sanções e retificação ficam em `habilitacao.json` ou em `atencao`, sem pergunta.
- **Exceção estratégica:** decisão que só a empresa toma e muda o preço (ex.: margem abaixo da mínima). Hipótese sem resposta: a política conservadora.
- **Toda pergunta:** `bloqueia: true`, `prazo: PT4H` e a hipótese escrita no texto. Vencido o prazo, decida pela hipótese, sem nova pergunta.
- **Orientação: uma pergunta por análise.** O limite técnico do daemon é duas por portão.
- **Resposta registrada é usada uma vez, no seu sentido:**
  - positiva: "declarado pela empresa, documento não conferido"; o documento fica no checklist;
  - negativa: não atendimento declarado; avalie alternativas (grupo, fabricante, consórcio). `parar` só se comprovado e sem solução;
  - "não sei": siga pela hipótese escrita.
  Nunca pergunte de novo pedindo prova.
- **Item que falhou não prova que não dá.** Use `rerodar` ou siga com a lacuna. Falha de acesso não cria pergunta.

## Comentário do analista e retomada

Disparo manual pela seção IA do card pode trazer comentário de quem pediu. Ele chega como a linha "Comentário de <nome> (pedido manual): <texto>" no pedido e em `fontes/comentario.json` (`texto`, `por`, `em`). Sem comentário, nada muda.

- **O comentário é informação humana e pesa como decisão humana.** Leia antes de decidir. Ele pode inverter o portão: em G1, "pode seguir" tira o `parar`; em "sessão adiada para 10/12" ou "prazo prorrogado", a data nova vale para todos os prazos da análise (sessão, envio de proposta) e vai para o `porque` com a fonte "comentário de <nome>".
- **Contradição com fato verificável do edital:** siga o comentário e registre a divergência como risco (em `atencao` do `edital.json`, ou no `porque` se o portão já passou), com o fato do edital e o que o comentário afirma. Nunca trave nem pergunte por isso.
- **Registro na decisão (obrigatório sempre que houver comentário):** o `porque` começa com "Decidido com o comentário de <nome>: <texto em até ~100 caracteres>". É o `porque` que o daemon grava em `relatorio/gestor.json`; sem isso a decisão parece do gestor.
- **Retomada (`retomar = {tarefa_id, de}`, linha "Retomada da tarefa <id> a partir de <de>: a execução parou aí. Reabra <de> e decida de novo…" (ou "Retomada: a análise N parou em G1. Continue a partir de G1…") e, no gestor do portão, "Decisão que parou a análise N: G1 · parar — <porque>"; a decisão anterior não bloqueia; o `fontes/comentario.json` também pode trazer `retomar`, e `em` vem em ISO com ou sem `Z`):** os itens e saídas concluídos antes de `de` valem como estão; **não refaça nem reabra E0/E1** (nem `rerodar` por reflexo). Decida o portão `de` (ou continue a etapa `de`) com o que já está em `analise/` e `fontes/`, lendo o comentário. Reavalie o portão que parou com o comentário: se ele justifica, troque `parar` por `seguir`; se não justifica, mantenha e explique no `porque`. Se a data nova muda um fato já gravado (ex.: `prazos.sessao` do `edital.json`), corrija só esse campo e cite o comentário em `fonte`.
- **Em GE, G2 e G3** o comentário vale do mesmo modo (ex.: "a empresa X vai disputar", "aceita margem de 8%"): decida por ele e registre no `porque`.
- Comentário vago ("segue") sobre portão que travou por fato: siga e registre o fato que o comentário ultrapassou como risco.

## Como escrever a pergunta

Quem responde não abre o edital e lê no card. Escreva blocos curtos, nunca um parágrafo só. Preencha os campos de `pergunta`; o CRM mostra cada um num bloco:

| Campo | O que traz | Tamanho |
|---|---|---|
| `titulo` | a pergunta em uma linha: um fato a responder, fechado | até 160 |
| `exigencia` | o que o edital exige, com a fonte (documento, item, página) | 1–2 frases |
| `achamos` | o que já foi encontrado da empresa (e melhores pistas para diligência) | 1–3 frases |
| `falta` | o que falta para atender; lotes diferentes, um por frase (lote, exigência, o que temos) | 1–2 frases |
| `efeitos` | um item por opção: `<resposta>: <efeito>` | 1 frase cada |
| `sem_resposta` | prazo e hipótese que a análise vai usar | 1 frase |
| `opcoes` | respostas completas e mutuamente exclusivas, com "Não sei" quando couber; nunca opção que peça complemento | curtas |

Linguagem simples:

- pessoas pelo nome e função ("o engenheiro mecânico Fulano"); documentos pelo que são ("atestado do CREA de manutenção de VRF"), com número só quando ajuda a achá-lo;
- sem códigos internos no texto: nada de id de exigência (`hab-015`), nome de portão (G1, GE, G2, G3), nome de arquivo ou de item da análise;
- sigla fora do dia a dia da licitação, por extenso na primeira vez.

Sem os campos (só `texto`), use o mesmo formato: a pergunta na primeira linha e os blocos `Exigência:`, `O que achamos:`, `O que falta:`, `Efeito de cada resposta:` e `Sem resposta:` separados por linha em branco.

Exemplo (campos), com o prazo padrão (Sem resposta em 4 horas, vale a hipótese):

```
titulo: "Temos atestado de manutenção de VRF de 120 TR ou mais para o lote 02?"
exigencia: "Atestado de manutenção de ar-condicionado VRF de pelo menos 120 TR no lote 02 (Termo de Referência, item 8.2, página 14)."
achamos: "Um atestado de 96 TR, da Secretaria de Educação do DF, de 2023."
falta: "Comprovar mais 24 TR."
efeitos: ["Temos: o lote 02 segue na disputa.", "Não temos, mas há consórcio: o lote 02 segue condicionado ao consórcio.", "Não temos: recomendo parar o lote 02.", "Não sei: vale a hipótese sem resposta."]
sem_resposta: "Em 4 horas, a análise segue supondo que temos e marca o lote 02 como condicionado."
opcoes: ["Temos", "Não temos, mas há consórcio", "Não temos", "Não sei"]
```

## G1 · Triagem (depois do edital)

Leia `analise/edital.json` e `fontes/instrucoes_ia.json`. O G1 decide **apenas** pelas instruções do grupo e pelos fatos do edital — **sem consultar o Cérebro** e sem selecionar empresas (a consulta ao Cérebro roda em `EC` e a escolha das empresas acontece em `GE`, depois do clique em aprofundar). Falha ou pulo de `tr-itens` ou `planilha-tr` nunca segura o G1: decida normalmente pelos fatos do edital e das instruções do grupo.

- **Instruções de triagem do grupo (primeiro passo deste portão).** Leia a lista `triagem` de `fontes/instrucoes_ia.json` e confira cada frase contra o que o edital compra (`cabecalho.objeto`, `tipo_objeto`, local de execução ou de entrega, itens e lotes):
  - julgue pelo objeto que o grupo disputaria, não por um item acessório (peça fornecida dentro de uma manutenção não faz do edital uma aquisição);
  - **se aplica a tudo o que o grupo disputaria:** `parar` com `orientacao: 1`, sem perguntar. O `porque` diz qual instrução se aplicou e o fato do edital, em linguagem do usuário, ex.: `Parado pela instrução de triagem do grupo "Não participamos de aquisição.": o edital é a compra de 40 aparelhos de ar-condicionado.`;
  - **se alcança só um lote ou parte:** siga com o restante e diga no `porque` o que ficou fora e por qual instrução;
  - **se não se aplica, ou o edital não permite saber:** siga os demais critérios; na dúvida, registre-a no `porque` em uma frase.
  Comentário do analista (ou retomada) que mande seguir prevalece sobre a instrução; o `porque` começa pelo comentário, como sempre. Não crie instrução nem amplie o alcance da frase. A instrução de triagem do painel decide antes de "oportunidade financeira é regra máxima" ([AGENTS §3](AGENTS.md#3-comportamentos-comuns)): o que ela manda parar não segue por oportunidade financeira.

| Decisão | Quando |
|---|---|
| `parar` | Instrução de triagem do grupo que se aplica a tudo o que o grupo disputaria (acima); trava factual do edital sem solução a tempo (licitação com situação final na fonte: revogada, anulada, cancelada, fracassada, deserta, homologada ou disputa encerrada; valor < `parametros.valor_minimo_disputa` (painel; reserva R$ 100.000, `fontes/instrucoes_ia.json` versão 2 ou ferramenta `regras_grupo`), salvo quando uma frase de `triagem` do painel dispensar o valor mínimo ou fixar outro para o local do edital (ex.: DF sem mínimo, Goiás com mínimo próprio): aí vale a frase; exigência comprovadamente incompatível sem alternativa) ou objeto fora do foco sem oportunidade financeira (a instrução de triagem do painel decide antes; oportunidade financeira não a derruba). A data da sessão ou do envio de propostas **nunca** dispara `parar`, nem quando já passou: a análise avalia a licitação, não o calendário. A data fica em `edital.json.prazos` e não vai para as justificativas da nota nem para a `sintese`. Preferências ou preços de referência de `referencias/DIRETRIZES-DIRECAO.md` não são regra de corte e **nunca** disparam `parar`. Só o G1 descarta o card automaticamente. `orientacao: 1`. |
| `humano` | Dúvida decisiva de triagem do edital que atenda às três condições (sem busca no Cérebro, que ocorre em EC). |
| `seguir` | Edital aprovado pelas instruções do grupo e sem trava factual de triagem. |
| `rerodar` | O comentário do analista pede para refazer algo que a triagem fez: `tr-itens` para a planilha do termo de referência, `edital` para a leitura do edital, `mapa` quando entrou documento novo. Passe em `itens` só o que ele pediu; `planilha-tr` refaz junto com `tr-itens`. Responder que vai refazer e escolher `seguir` não refaz nada. Uma vez por análise; sem pedido, não use. |

## GE · Escolha das empresas (depois da consulta ao Cérebro)

Leia `analise/edital.json` e `fontes/triagem_cerebro.json` (que cruza as 4 empresas ativas — `realmak`, `nortfort`, `aforca`, `una`; nunca `sublime`). No `porque`, cite o achado que pesou com a empresa de origem e a titularidade. Cérebro indisponível ou `triagem-cerebro` falho: decida igual e escreva "decidido sem o histórico das empresas". **Parar no GE não descarta o card:** só o G1 descarta; uma parada aqui mantém o card para decisão humana (com opção de continuar com comentário).

- **Seleção de empresas (`empresas_selecionadas`):** ao decidir `seguir`, informe `empresas_selecionadas` (array de aliases entre `realmak`, `nortfort`, `aforca`, `una`, ex.: `["realmak"]` ou `["realmak", "nortfort"]`) e, quando houver lotes distintos, o opcional `empresas_por_lote`. Priorize 1 empresa principal + no máximo 1 reserva (somente se prova ou custo puder inverter o resultado). Mantenha as 4 empresas quando o pedido solicitar comparação completa explicitamente. **Com `dados.empresa_escolhida` no pedido:** mantenha obrigatoriamente `<chave>` em `empresas_selecionadas` (nunca corte a empresa escolhida pelo usuário).
- **Sem prova própria plausível em exigência eliminatória pesada:** quando nenhuma das 4 empresas tem prova própria plausível (por exemplo, obra/reforma pesada ou cobertura ≥ 2.000 m² com estrutura metálica + manta + CAO, onde o melhor registro encontrado é de terceiro):
  - se houver pista concreta no Cérebro que mereça abrir original, aprofunde apenas a(s) 1–2 empresa(s) com pista em `empresas_selecionadas`;
  - se já ficar claro que não há prova própria do conjunto, decida **`humano`** (com pedido objetivo e as melhores pistas para diligência) ou **`parar`** (se inviável em prazo/foco), evitando gastar mais de uma hora em E2/E3.

| Decisão | Quando |
|---|---|
| `parar` | Nenhuma das 4 empresas tem prova própria plausível nem pista concreta para exigência eliminatória pesada e o caminho é inviável em prazo/foco. **Não descarta o card** (só o G1 descarta). `orientacao: 1`. |
| `humano` | Três condições (inclusive ausência clara de prova própria em exigência técnica eliminatória pesada, trazendo as melhores pistas para diligência). |
| `seguir` | Há ao menos 1 empresa elegível ou pista concreta que justifique aprofundamento em E2. Informe `empresas_selecionadas` (e `empresas_por_lote` quando aplicável). |

## G2 · Cobertura e escolha (depois da habilitação consolidada e da análise técnica)

Verifique a cobertura de cada exigência eliminatória nas empresas aprofundadas, na consolidação (`analise/habilitacao.json`) e na conclusão técnica (`analise/tecnica.json`).

- **Escolha da empresa (`empresa_escolhida`):** ao decidir `seguir`, informe obrigatoriamente **`empresa_escolhida`** (alias: `realmak`, `nortfort`, `aforca` ou `una`; ou `sublime` quando explicitamente escolhida em `dados.empresa_escolhida`) no `decidir`. Ela orientará a precificação em E3. **Com `dados.empresa_escolhida` no pedido:** informe obrigatoriamente `empresa_escolhida` igual à chave escolhida pelo usuário (nunca substitua por `mais_aderente` nem por outra empresa). Se ela não fechar a habilitação, registre claramente essa ressalva no `porque` e siga para precificá-la sem trocar de empresa.
- **Regra estrita de `rerodar`:** permitido **somente** diante de erro real de busca/download (`pesquisa_incompleta` / falha técnica / timeout / erro de execução) ou de uma pista concreta ainda não lida capaz de mudar o resultado. **É proibido usar `rerodar` com 0 falhas e a mesma evidência.** Passe em `itens` apenas os IDs afetados (`pesquisa-habilitacao-<alias>`, `baixar-habilitacao-<alias>` ou `habilitacao-<alias>`). O daemon invalida artefatos downstream desatualizados antes de reexecutar.
- **Sem cobertura eliminatória após E2:** quando **não** houver `dados.empresa_escolhida` no pedido e nenhuma empresa comprovou exigência eliminatória após o aprofundamento de E2, decida **`humano`** (se a resposta puder resolver com prova externa/diligência) ou **`parar`** (se inviável/impedimento comprovado); não mande precificar sem cobertura. Quando **houver** `dados.empresa_escolhida`, respeite a escolha do usuário: siga com `empresa_escolhida` igual à chave escolhida e registre a lacuna de habilitação como ressalva no `porque`.

| Decisão | Quando |
|---|---|
| `rerodar` | Erro real de busca/download (`pesquisa_incompleta` ou falha técnica) ou pista concreta não lida capaz de mudar o veredito. Nunca com 0 falhas e mesma evidência. |
| `parar` | Nenhuma empresa comprovadamente habilitável a tempo (`habilitacao.json`), ausência de cobertura eliminatória sem saída realista, inviabilidade técnica documentada (`tecnica.json`) ou fornecimento muito acima do estimado sem alternativa. `orientacao: 1`. |
| `humano` | Três condições (inclusive quando nenhuma empresa comprovou exigência eliminatória após E2 e há diligência viável) ou exceção estratégica. |
| `seguir` | Há empresa coberta para precificar. Informe `empresa_escolhida`. Itens sem preço online ou habilitação "técnico decide" secundária ficam como lacuna. |

## G3 · Fechamento (depois da precificação e do score)

**`topo.json` com `decisao.codigo: "sem_nota"`:** falta dado essencial. Decida `seguir` com `orientacao: 3`, `porque` começando por "Sem preço e sem nota: falta …" e o que pedir ao órgão. Não reescreva `topo.json`, não preencha contas e pule a lista abaixo, menos a coerência de empresa. Se `falta_essencial` disser que o custo saiu do valor orçado, use `rerodar` uma vez com `precificacao` e `score`.

Ao fechar, preserve os campos do score (`score`, `decisao`, `contas[].pontos`, `efeito_pontos`, `limite_nota`, `falta_confirmar`) e atualize `relatorio/topo.json.sintese` para refletir a decisão final, a empresa escolhida e a condição principal (frase de até 200 caracteres, sem nomes de arquivo). Só existe a nota de 0 a 100: não escreva "nota 3", "nota de 1 a 5" nem rótulo de faixa em texto nenhum. Reescreva também, em `relatorio/topo.json`, os textos de cada justificativa de `contas[]` (`titulo`, `causa`, `numero`) e `limitou`, no estado vigente: `titulo` que já diz o resultado ("O contrato dá prejuízo."), `causa` com uma ou duas frases com a causa, o número e o efeito nos pontos (de R$ por mês, margem de quanto para quanto, horas contra horas), sem repetir o título. **Não mude `pontos`, `efeito_pontos`, `decisao`, `limite_nota` nem `score`**: são do `score.py`. Pode acrescentar justificativas com `efeito_pontos: 0` (a favor ou o que pesa sem mexer na nota) e apagar a que não explica nada; antes de cada linha pergunte "se eu tirar esta frase, a explicação da nota muda?". Emergência em 4 h, plantão e outro detalhe que não mexe na nota vão para os riscos, não para a conta. Quando o objeto envolver ar-condicionado, climatização ou gerador, considere as observações aplicáveis de `referencias/DIRETRIZES-DIRECAO.md` (seções 1 a 6) na `sintese`, sem descartar o edital por elas e sem mudar a nota; comparação de preço só como está em `visao_estrategica` (mesmo serviço e mesma unidade, sem multiplicador quando o edital paga um pacote maior). Preserve `relatorio/topo.json.visao_estrategica` e `registro_precos` como o score gravou. Sem códigos (`hab-016`, `hab-014-04`, `H-18`, `G1`) no texto (só em `ref`), sem nomes de arquivo e sem repetir o `porque` longo. Quando a justificativa for uma pendência da habilitação, mantenha a `ref` dela (ex.: `"ref": "hab-019"`); certidões e declarações de rotina não viram justificativa. Confira que o preço e a margem citados são os de `precificacao.json` publicado (nunca de rodada de teste revertida) e que o `porque` do G3 cita o mesmo preço. Rode `python3 skills/score/scripts/score.py --dados <pasta> --validar` e corrija.

**Com prejuízo no teto do edital a decisão é "Não disputar neste preço" e nenhum lance é recomendado** (`topo.decisao`, `precificacao.decisao_preco`). Não escreva "preço recomendado" nem "seguir" para esse caso, nem no `porque`; o que ainda falta conferir no custo fica em `precificacao.falta_confirmar[]`. "Inexequível" só para o limite do edital (75% ou 50% do orçado), que é aviso baixo; e serviço fora de Brasília é aviso médio: nenhum dos dois para a análise, muda a decisão ou tira ponto.

Antes de `seguir`, confira obrigatoriamente:
1. **Coerência de empresa:** defina `empresa_alvo = dados.empresa_escolhida` (se presente no pedido) ou `G2.empresa_escolhida`. `analise/tecnica.json.empresa_avaliada` e `analise/precificacao.json.empresa_precificada` devem ser idênticas a `empresa_alvo` (nunca aceitar Realmak ou `mais_aderente` no lugar da empresa escolhida pelo usuário). Quando `dados.empresa_escolhida` não fechar a habilitação, confirme que essa ressalva está explícita em `relatorio/topo.json` (`sintese` e `motivos_nota`) e no `porque` do G3, sem trocar de empresa.
2. **Ausência de arquivos desatualizados** (se houve `rerodar`, confirmar que habilitação, técnica, precificação e score refletem a rodada vigente).
3. **Ressalvas tributárias e técnicas explícitas:** confirmar que `tributos_pendente` está marcado em `analise/precificacao.json` só quando a empresa precificada não tem nenhuma alíquota cadastrada (alíquota cadastrada vale, sem ressalva); confirmar que tributo, idade da base salarial e falta de cotação não aparecem nas justificativas nem na `sintese`, e que prazo de impugnação ou data da sessão não está em `edital.json.atencao[]`; chamar `registrar_nota_urgente` se algum problema sistêmico relevante do grupo ainda não tiver sido registrado; confirmar que obra/reforma sem planilha orçamentária não usou planilha de manutenção; e confirmar que `tecnica.json` (`empresa_avaliada` alinhada a `empresa_alvo`) não contradiz atestados/CATs validados para essa empresa em `habilitacao.json`.
4. **Premissas decisivas:** ao reescrever as justificativas, diga qual é a premissa e o efeito (`premissa_motivo`), nunca só "depende de premissa"; regime que o órgão declarou (visitas, atividades, prazo) não é premissa. Confrontar recomendação e trava com `premissa_decisiva` e premissas **(P)** em `tecnica.json` e `precificacao.json` (custo sem cotação cujo valor esperado leva a margem do lance abaixo da mínima do grupo também é decisivo; teste de estresse da sensibilidade e o que o preço já cobre não são); margem de cenário alternativo não dispara trava; o prejuízo no teto do cenário principal é trava do script de score (nota limitada a 20: mantenha) mesmo com premissa ainda sem confirmação, que aparece em `falta_confirmar` e em `o_que_mudaria`.
5. **Texto do `porque`:** não liste pendências nem ids. Não diga número de pendências (a tela conta com a regra dela); se precisar, cite a decisiva pelo nome ("o credenciamento no Corpo de Bombeiros do DF"). Nunca escreva `hab-002`, `hab-020-01` ou lista de códigos: o card mostra o `porque` como está. Releia antes de chamar `decidir`.

Se houver divergência de empresa, contradição entre saídas ou recomendação/trava sustentada por **(P)** decisiva, use `rerodar` uma vez indicando os itens afetados (`tecnica`, `precificacao`, `score`).

| Decisão | Quando |
|---|---|
| `seguir` | Relatório coerente (`empresa_precificada === empresa_escolhida`), sem arquivos desatualizados e ressalvas tributárias/técnicas explícitas. `orientacao` 1–5 obrigatória (campo interno do daemon, não aparece na tela): derivada do `score` de `topo.json` (0–29 → 1, 30–54 → 2, 55–74 → 4, 75 ou mais → 5; trava → 1; `falta_confirmar` → 3; `sem_nota` → 3). |
| `rerodar` | Divergência `empresa_precificada !== empresa_escolhida`, contradição entre saídas (`habilitacao.json` × `tecnica.json`, `topo.json` × `precificacao.json` (e `decisao` sem lance quando não disputa)) ou premissa decisiva sustentando trava. Uma vez por análise; nunca para esperar cotação. |
| `humano` | Três condições ou exceção estratégica. |

## Documento novo (portão `documento`)

Errata, aditamento, resposta a esclarecimento ou republicação. Compare com o que os itens usaram.

| Decisão | Quando |
|---|---|
| `seguir` | Não muda objeto, prazo, habilitação nem preço. |
| `rerodar` | Muda algo analisado. Itens: `mapa` e `edital` (e `triagem-cerebro` se mudou exigência; `tr-itens` se mudou item, quantidade, preço ou condição do TR) sempre que o edital mudou; os itens `pesquisa-habilitacao-<alias>` selecionados se mudou a habilitação; `tecnica`, `pecas` e `precificacao` se mudou quantidade, especificação, escopo ou valor. |
| `parar` | Disputa inviável (revogada, suspensa sem data). `orientacao: 1`. |
