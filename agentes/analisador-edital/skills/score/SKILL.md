---
name: score
description: Regras do score 0–100 (a única nota), das justificativas por conta e da decisão que acompanha o preço, calculadas só por `scripts/score.py` (T0) a partir de `analise/habilitacao.json`, `tecnica.json`, `precificacao.json` e `edital.json`. O score responde "vale analisar?". Ler para entender ou mudar a conta.
---

# Score

## Execução
`python3 skills/score/scripts/score.py <licitacao_id>`; no fluxo, item `score`, com `--dados <pasta do agente>`. Grava só `relatorio/topo.json`, que o daemon lê para o Score IA do card.

## Conta (versão 2, 17/12/2026)

Só existe a nota de **0 a 100**. A nota de 1 a 5 e a lista curta de motivos saíram (Ennio, decisão D). Três contas, com os pesos de `parametros.pesos_nota` do painel (AGENTS §2; reserva 30/30/40, a tela exige soma 100). Cada conta é `maximo` menos o que as justificativas tiram: `pontos = maximo + soma(efeito_pontos)`. Falta de dado dá pontos parciais, nunca zero, e liga `falta_confirmar`.

**Sem dado essencial não há nota** (23/12/2026; [regra](../../../../plugins/realmak/skills/analisar-edital/references/dado-essencial.md)). Se `edital.json` ou `tecnica.json` diz que falta, se o custo gravado é porcentagem do valor orçado ou da tabela, ou se a equipe saiu de uma fração da demanda, o script grava `score: null`, `decisao.codigo: "sem_nota"`, `falta_essencial` e troca `precificacao.json` por uma versão sem números. Não depende do que a IA escreveu. Análise antiga, sem `dados_essenciais`, segue a conta de antes; análise nova sem a resposta fica sem nota.

| Conta (chave) | Pontos |
|---|---|
| **Dá lucro?** (`lucro`, 40) | Margem **do lance recomendado** (`precificacao.margem_pct`; com `lance_inclui_pecas`, o lance total com a verba de peças toda usada ao custo cotado) contra a margem mínima do grupo (`parametros.margem_minima_pct`): ≥ mínima 40; entre 0 e a mínima 20; negativa 0. Com `premissa_decisiva`, vale a pior entre a do lance e `margem_premissa_pct` (a margem com o dado não confirmado no valor esperado): premissa que derruba a margem abaixo da mínima tira pontos, mesmo que a margem do lance passe. Uma `margem_premissa_pct` igual à de um teste da `sensibilidade` é estresse, não premissa: o script a ignora como premissa (sem "Falta confirmar"). **Testes de estresse** (os da `sensibilidade` que pioram a margem do lance) só tiram parte dos pontos: com a margem do lance acima da mínima, tiram até 1/4 do peso (10 de 40), na proporção dos testes que ficam abaixo da mínima, e nunca zeram a conta. **Trava** (decisão C), pela margem **no teto do edital** (o que sobra se o órgão pagar o máximo; sem teto da parte disputada, a do principal): negativa zera e trava `prejuizo_no_teto`. Preço acima do orçado do mesmo escopo também zera e trava (`preco_acima_orcado`). Preço abaixo do limite de 75% ou 50% do orçado só gera aviso. Sem precificação ou sem margem: 10 e `falta_confirmar`. "Inexequível" só descreve o limite do edital; prejuízo é prejuízo. `valor_e_teto.e_limite: false` no edital tira o teto. |
| **Podemos participar?** (`participar`, 30) | Da empresa-alvo (`precificacao.empresa_precificada` → `tecnica.empresa_avaliada` → `habilitacao.mais_aderente`): cada exigência `justificativa.nivel_falta: "terceiro"` tira 1/4 do máximo (8 de 30), até 3; `"emitir"` não tira ponto (declaração que a própria empresa assina, como "possui ou instalará escritório", e garantia do contrato pedida só na assinatura contam como `emitir` mesmo quando o `nivel_falta` gravado é `terceiro`); `"sem_saida"` zera e trava (`sem_saida_habilitacao`). Habilitação sem os campos novos (análise antiga relida) usa a aderência: alta 100%, média 75%, baixa 40%, não atende 0. Sem habilitação: metade. |
| **Dá para executar?** (`executar`, 30) | `tecnica.json.conclusao.viavel`: `sim` 30, `com_ressalvas` 20, `nao` 0 e trava (`tecnica_nao_atende`). Dificuldade que o preço já paga (`conclusao.no_preco[]`) não tira ponto (decisão A). `premissa_decisiva` ou sem conclusão: 10 e `falta_confirmar`. |

## Trava, decisão e "Falta confirmar"

1. **Trava** (qualquer causa acima): `score = min(soma, 20)`, `limite_nota` com a causa e `limitou` ("As três contas somam 52, mas prejuízo no teto do edital limita a nota a 20."). A data da sessão não entra na conta (Ennio, 15/12/2026). Prejuízo no teto é trava **mesmo com premissa a confirmar**: o que falta confirmar fica em `precificacao.falta_confirmar[]` e em `o_que_mudaria` (decisão C, Ennio 17/12/2026; substitui a exceção da decisão #22).
2. **Decisão** (`decisao`): trava de preço → `nao_disputar_neste_preco` ("Não disputar neste preço") e **nenhum lance recomendado** (`lance_recomendado: null`; `precificacao.decisao_preco` explica); outra trava → `nao_disputar`; sem trava, `disputar` com `score` ≥ `faixas_nota.oportunidade` (55) e `avaliar` abaixo. Em `disputar`, se a margem do lance ou a da premissa decisiva fica abaixo da mínima, o `rotulo` é "Disputar com ressalva" (`com_ressalva: true`, `ressalva`), e o lance recomendado continua o `preco_mensal` (o total do sistema do órgão). O selo "Seguir" do gestor não aparece mais.
3. **`falta_confirmar`**: sem trava, premissa decisiva ou dado que falta (habilitação, conclusão técnica, margem) liga o aviso "Falta confirmar" ao lado da nota. Substitui a nota 3 "Inconclusivo". A conta de pontos continua visível.
4. **`o_que_mudaria`**: sai de `precificacao.falta_confirmar_juntas` ("Cortar R$ 6,3 mil do custo mensal leva a margem a 5% e a nota de 20 para 92"), só quando a nota subiria.
5. `orientacao` do gestor (1 a 5, exigência do daemon) é derivada do score e interna: 0–29 → 1, 30–54 → 2, 55–74 → 4, 75+ → 5, `falta_confirmar` → 3, trava → 1.

**Serviço fora de Brasília e limite de preço inexequível são avisos e não tiram ponto** ([regra do grupo](../../../../plugins/realmak/skills/analisar-edital/references/avisos-do-grupo.md)). Fora do DF, o script tira das três contas a ressalva, a premissa e o teste de estresse que são só distância.

Use `tributos_pct` e `margem_pct` da precificação quando disponíveis; sem alíquota, o padrão usado sai marcado como hipótese. A margem mínima é sempre a do grupo: `parametros.margem_minima_pct` de `fontes/instrucoes_ia.json` (versão 2, painel do CRM) e, sem ele, a reserva de `assets/parametros-grupo.json` da skill do plugin `precificar-proposta-exequibilidade` (`--instrucoes <arquivo>` aponta outro arquivo, por exemplo o JSON da ferramenta `regras_grupo`); o `margem_minima_pct` gravado na precificação é só registro. O `exequivel` gravado na precificação é regravado pelo script, no principal e nos cenários, pela mesma regra (com `--saida` não altera a análise; `--so-exequivel` faz só a regravação). O script também grava `precificacao.json.decisao_preco`.

## Saída

`relatorio/topo.json` versão 2 (campos e regras em [CONTRATO.md](../../referencias/card/CONTRATO.md), seção "Análise de edital v3"): `versao`, `score`, `soma_contas`, `decisao`, `falta_confirmar`, `falta_confirmar_motivo`, `limite_nota`, `limitou`, `contas[]` com `justificativas[]` (título, causa, número, efeito em pontos), `o_que_mudaria`, `sintese`, `registro_precos`, `visao_estrategica`, `trava`, `avisos`, `hipotese_precificacao`, `tip_score`. Não é chance de vencer.

O script gera uma versão determinística a cada execução (inclusive na nova precificação). O G3 do gestor reescreve `titulo`, `causa` e `numero` com a leitura final, pode acrescentar justificativas com `efeito_pontos: 0` e **não muda `pontos`, `efeito_pontos` nem `decisao`**. Cada justificativa responde "se eu tirar esta frase, a explicação da nota muda?": se não muda, não entra (a emergência em 4 h, por exemplo, vai para os riscos). Título que já diz o resultado ("O contrato dá prejuízo."), causa com o número e o efeito, sem código interno, sem nome de arquivo e sem contagem de pendências. Registro de preços com adesão não é motivo da nota (fica na Visão estratégica).

`python3 .../score.py --dados <pasta> --validar` confere o `topo.json` (soma dos pontos, textos, decisão sem lance quando não disputa) e a conclusão de `tecnica.json` (sai com 1 se houver problema). `--v1` reproduz a conta antiga (nota de 1 a 5) só para comparar com análise de antes de 17/12/2026.

## Limites
- O script só calcula; não reavalia conteúdo. Nenhuma skill grava score.
- Mudança de pontos ou regra: DECISOES antes de valer.

Decisões: [referencias/DECISOES.md](referencias/DECISOES.md).
