# Dados da planilha de manutenção

Grave um JSON UTF-8. Campos desconhecidos são recusados. Use `null` para entrada sem dado e registre a causa em `fontes` ou na síntese. Valores monetários são números em reais. Percentuais são frações, por exemplo `0.15` para 15%.

Exemplo fictício, parcial:

```json
{
  "premissas": {
    "edital": "PE 10/2026",
    "objeto": "Manutenção de equipamentos",
    "vigencia_meses": 12,
    "teto_mensal": 8000,
    "preco_mensal": {"valor": 7200, "fonte": "Cenário-base, pendente de aprovação"},
    "tributos": {"valor": 0.15, "fonte": "Base de custos, competência do exemplo"},
    "dias_uteis": 21,
    "horas_jornada": 8,
    "parque_total": {"valor": 10, "fonte": "TR, relação de equipamentos"},
    "fator_produtivo": 0.75,
    "data_proposta": "2026-10-15"
  },
  "proposta": {"pecas": "Kit preventivo incluído. Corretivas conforme o TR."},
  "equipamentos": [
    ["Item 1", "Bomba: visita trimestral", 10, 90, 45, "Minutos", "Alta", "Equipamento"],
    ["Item 1", "Bomba: revisão anual", 10, 365, 2, "Horas", "Alta", "Rotina"],
    ["Corretivas", "Corretiva de bomba, estimada", 6, 365, 3, "Horas", "Alta", "Serviço"]
  ],
  "itens_edital": [
    ["1", "Manutenção de bomba", "equipamento", 10, 9000, 8100],
    ["2", "Corretiva de bomba", "serviço", 6, 1000, 900]
  ],
  "mao_de_obra": [["Técnico", 0.5, 4500, 0.65, 650, "Rateado conforme equipe dimensionada"]],
  "operacao": {"deslocamentos": {"mensal": 500, "fonte": "Premissa: 4 visitas"}},
  "pecas": [["Kit preventivo", 4, 120, "Incluído", 1, "7 dias"]],
  "obrigacoes": [["SLA", "Visita programada", "90 dias", "OS", "Mão de obra", "TR 3.2", "Médio"]],
  "fontes": [["TR.pdf", "Inventário", "p. 3", "Equipamentos", null, null]],
  "pendencias": [[1, "Confirmar cotação", "Analista", null, "Preço das peças", null]]
}
```

## Campos permitidos

- `premissas`: `edital`, `contratante`, `objeto`, `uasg_orgao`, `processo`, `local`, `data_proposta` (AAAA-MM-DD), `validade_dias`, `vigencia_meses`, `teto_mensal`, `preco_mensal`, `verba_pecas_sob_demanda`, `tributos`, `administracao`, `contingencia`, `margem_minima`, `dias_uteis`, `horas_jornada`, `fator_produtivo`, `reserva_horas`, `glosa_maxima`, `capital_giro_meses`, `primeiro_ciclo_dias`, `limite_desconto`, `proponente`, `cnpj`, `contato`, `representante_legal`, `responsavel_tecnico`, `parque_total` (equipamentos do edital, obrigatório com `equipamentos`), `primeiro_ciclo_horas` (toda a carga do primeiro prazo: primeira visita, inventário, plano, laudos) e `primeiro_ciclo_capacidade` (horas da equipe presente no prazo, com o reforço inteiro, sem diluir na vigência). Um valor pode vir com sua fonte, como no exemplo.
- `proposta`: `preco`, `pecas`, `atendimento`, `mobilizacao`, `reajuste`, `observacoes`.
- `operacao`: cada grupo aceita `mensal` e `fonte`. Grupos: `pecas`, `cmms`, `deslocamentos`, `ferramentas`, `ensaios`, `epis`, `garantias`, `treinamentos`, `residuos`, `subcontratacao`, `comunicacao`, `mobilizacao`, `capital_giro`, `bases` (base, escritório, oficina, depósito), `plantao` (sobreaviso e acionamento), `consumiveis` (material de consumo fora do kit de peças), `instalacao` (material e obra civil), `outro`. Com preço formado, **todo grupo é obrigatório**, com valor e fonte: se não se aplica, `mensal: 0` e `"Não se aplica: <motivo>"`; se falta cotação, valor estimado e `"Estimado: <base da estimativa>"`; se o custo está em outra linha, `mensal: 0` e diga em qual. Quando há peças detalhadas, a planilha calcula a reserva e a inclui uma vez no custo.
- `equipamentos` (até 100): item, família, quantidade, periodicidade em dias, tempo por evento, `Minutos` ou `Horas`, criticidade, tipo da linha:
  - `Equipamento`: uma linha por item do edital, com a quantidade dele. Só esta soma no parque. Inclua também o equipamento sem preventiva, com periodicidade e tempo `null`.
  - `Rotina`: outra visita do mesmo equipamento (semestral, anual). Soma visitas e horas, não aparelhos.
  - `Serviço`: corretiva, instalação, laudo, documento, inventário, deslocamento, gestão. Soma só horas.
- `itens_edital` (até 200): item, descrição, unidade, quantidade, valor máximo unitário (`null` se sigiloso), valor unitário proposto. Copie todos os itens da planilha de preços do edital. A soma fecha com `preco_mensal` × `vigencia_meses`.
- `mao_de_obra` (até 10): função, FTE, salário ou honorário, fração de encargos, benefícios, observação.
- `pecas` (até 50): descrição, quantidade anual, custo unitário, tratamento, estoque mínimo, prazo de reposição.
- `obrigacoes` (até 30): tema, obrigação, prazo/meta, evidência, custo previsto, referência, risco.
- `fontes` (até 20): arquivo ou URL, conteúdo usado, página/aba/item, aplicação, data-base, observação.
- `pendencias` (até 2): número, ação, responsável, prazo, impacto, evidência. Inclua itens adicionais na síntese.

O script recusa, com a causa: parque diferente do edital, aparelho contado duas vezes, horas de serviço repetidas em `reserva_horas`, custo sem valor nem motivo, item acima do máximo e itens que não fecham com o valor global. Corrija o dado; não ajuste `parque_total` para fazer a conta fechar.

Os limites vêm das áreas do modelo que alimentam as fórmulas. Se exceder, agrupe linhas só quando a equivalência preservar os totais e mantenha a lista detalhada na memória de cálculo. O script recusa excedentes para evitar corte silencioso. Abra a saída em um aplicativo que recalcule fórmulas para verificar a aba Checks.
