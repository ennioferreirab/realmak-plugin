---
name: score
description: Regras do score 0–100 e da nota 1–5, calculados só por `scripts/score.py` (T0) a partir de `analise/habilitacao.json`, `tecnica.json`, `precificacao.json` e do registro de preços em `edital.json`. O score responde "vale analisar?". Ler para entender ou mudar a conta.
---

# Score

## Execução
`python3 skills/score/scripts/score.py <licitacao_id>`; no fluxo, item `score`, com `--dados <pasta do agente>`. Grava só `relatorio/topo.json`, que o daemon lê para o Score IA do card.

## Conta
Três perguntas, com os pesos de `parametros.pesos_nota` do painel (AGENTS §2; reserva 30/30/40, a tela exige soma 100). Não precisa ser exato; falta de dado dá pontos parciais, nunca zero.

| Pergunta (chave) | Pontos |
|---|---|
| **Podemos participar?** (`triagem`) | Aderência da empresa-alvo em `habilitacao.json` (`precificacao.empresa_precificada` → `tecnica.empresa_avaliada` → `habilitacao.mais_aderente`): alta 100%, média 75%, baixa 40%, não atende 0. Sem habilitação: metade. |
| **Dá para executar?** (`lote`) | `tecnica.json.conclusao.viavel`: sim 100%, com ressalvas 2/3, não 0. Sem conclusão: 1/3. |
| **Dá lucro?** (`margem`) | De `precificacao.json`, primeiro o teto: preço acima do orçado do mesmo escopo é `nao` (0), com o motivo "Preço acima do valor orçado" (orçamento sigiloso ou sem orçado não tem teto). Depois o piso legal sobre o orçado do mesmo escopo: obra ou serviço de engenharia abaixo de 75% é `nao` (0), mesmo com margem boa. Bens e serviços em geral abaixo de 50% (indício), tipo de objeto desconhecido abaixo de 75% e disputa de parte do objeto sem o orçado dela só geram aviso. Sem disputa de preço não há piso ([contrato](../../referencias/card/CONTRATO.md); mesma função de `aplicar_pedido.py`). Depois a `margem_pct` contra a margem mínima do grupo: ≥ mínima (`sim`) 100%; entre 0 e a mínima (`no_limite`), metade; negativa (`nao`, inexequível) 0. O `exequivel` gravado não é lido: o script o regrava na precificação, no principal e nos cenários, pela mesma regra (com `--saida` não altera a análise; `--so-exequivel` faz só a regravação). Sem margem ou sem precificação: 1/4. |

## Nota 1–5
1. Trava (todas as empresas avaliadas `nao_atende`; análise técnica `nao`; preço acima do orçado, ou inexequível, isto é, abaixo do piso legal ou com margem negativa): score até 20, nota 1. A data da sessão não entra na conta (Ennio, 15/12/2026): sessão que já passou não é trava, motivo nem aviso; fica só em `edital.json.prazos`.
2. Sem margem calculada e com execução possível: nota 3, Inconclusivo. O score continua visível.
3. Senão, `score.faixas_nota`: 0–29 → 1 · 30–54 → 2 · 55–74 → 4 · 75–100 → 5.

Quando `tecnica.json` ou `precificacao.json` tiver `premissa_decisiva: true`, trate a respectiva dimensão como inconclusiva. O motivo no card é o `premissa_motivo` do mesmo arquivo (o que falta confirmar e o efeito, até 90 caracteres); sem ele, sai um texto genérico, e `--validar` acusa. A premissa isolada não aciona trava nem nota 1; outras travas sustentadas pelos dados continuam valendo. Exceção (Ennio, 15/12/2026): se o cenário de menor custo testado ainda der prejuízo cobrando o máximo que o órgão paga, a conclusão não depende da premissa: é trava, nota 1. Se algum cenário der lucro, continua Inconclusivo. Não vale com orçamento sigiloso, alíquota pendente ou sem cenário mais favorável que o principal.

Use `tributos_pct` e `margem_pct` da precificação quando disponíveis; sem alíquota, o padrão usado sai marcado como hipótese. A margem mínima é sempre a do grupo: `parametros.margem_minima_pct` de `fontes/instrucoes_ia.json` (versão 2, painel do CRM) e, sem ele, a reserva de `assets/parametros-grupo.json` da skill do plugin `precificar-proposta-exequibilidade` (`--instrucoes <arquivo>` aponta outro arquivo, por exemplo o JSON da ferramenta `regras_grupo`); o `margem_minima_pct` gravado na precificação é só registro e não muda a conta. O motivo da nota sai como "Margem X% (mínima Y%)". Quando `precificacao.json` trouxer `tributos_pendente: true`, acrescente o aviso em `avisos` (usando `tributos_pendente_motivo` ou texto padrão de confirmação contábil) e sinalize `alíquota pendente` em `hipotese_precificacao`.

## Saída
`relatorio/topo.json`: `score` (número), `nota`, `rotulo`, `termos[]` {`rotulo`, `pontos`, `maximo`, `motivo`}, `motivos_nota`, `registro_precos` (cópia de `edital.json.registro_precos.resumo`, ou `null`), `trava`, `avisos`, `hipotese_precificacao`, `tip_score`. Não é chance de vencer.

`motivos_nota` (3 a 5 itens `{sinal: "+"|"-", texto, ref?}`, texto até 90 caracteres; `ref` opcional é o `id` da pendência da habilitação citada, gravado quando há uma só pendência que inabilita e no motivo que vem de ressalva técnica `{texto, ref}`) é o "Por quê?" da nota no card. O script gera uma versão a cada execução, do estado atual da habilitação (usando a empresa-alvo da rodada quando `empresa_precificada` ou `empresa_avaliada` diferir de `mais_aderente`, registrando ressalva em `motivos_nota` e `avisos` se a empresa escolhida não fechar a habilitação, sem trocar de empresa), da técnica e do preço; o G3 do gestor a reescreve com os motivos finais (ver GESTOR). Sem códigos internos nem nomes de arquivo no texto. Registro de preços com adesão à ata permitida (`edital.json.registro_precos`: `e_registro_precos: true` e `adesao: "sim"`) entra como motivo a favor (`"Registro de preços com adesão à ata permitida a outros órgãos"`), sem mudar o score nem a nota; `--validar` acusa a falta dele. Quando a habilitação traz `nivel`, a linha da habilitação diz que há pendência que pode inabilitar a empresa-alvo, sem número (a tela conta com a regra dela), e não cita certidões e declarações de rotina. `python3 .../score.py --dados <pasta> --validar` confere `motivos_nota` e a conclusão de `tecnica.json` (sai com 1 se houver problema).

## Limites
- O script só calcula; não reavalia conteúdo. Nenhuma skill grava score.
- Mudança de pontos ou regra: DECISOES antes de valer.

Decisões: [referencias/DECISOES.md](referencias/DECISOES.md).
