# Base de custos do grupo: esquema (versão 2)

`base-custos.json` é gerado por `scripts/ingerir_custos.py` a partir da planilha de pessoal do grupo (formato "TODOS_FUNCIONARIOS"), junto com `base-custos.xlsx`. Na plataforma, a tela Cadastros › Custos edita os valores e o agente recebe a mesma forma. Os nomes das abas e os cabeçalhos da planilha são lidos pela plataforma.

## Planilha de origem

| Aba | O que a ingestão lê |
| --- | --- |
| Uma aba por pessoa (composição de custo) | Empresa, função, setor, salário, adicionais, VR, VT, encargos por grupo, custo mensal (linha "VII. Preço homem/mês") e horas/mês |
| Abas "A Pagar …" | Composições montadas para proposta; viram `modelos_proposta` |
| Faturamento | Alíquota de imposto e retenção de cada nota, por empresa |
| Abas de segmento (começam com "CEM POR CENTO") | Lucro, impostos e adicionais usados no preço; despesas mensais fixas da empresa; preço do litro da rota |

Abas sem empresa, sem função ou sem custo ficam fora e aparecem em `alertas`. Cargos administrativos e sócios não entram.

## Campos

| Campo | Conteúdo |
| --- | --- |
| `versao`, `competencia`, `gerado_em` | `2`, mês da folha (AAAA-MM) e data da ingestão |
| `fonte` | Nome do arquivo de origem e quantas abas foram lidas |
| `parametros` | Horas/mês, dias úteis, km por litro (padrão 12; `--base-atual` na ingestão mantém o valor que a base já tem), dias de rota e preço do litro |
| `padroes_grupo` | `vr_dia`, `vt_dia`, `desconto_vr_mes` (R$), `desconto_vt_pct` (% do salário base), `uniforme_mes`, `dias_uteis_mes`, `horas_mes`, `salario_minimo`, `periculosidade_pct` (pontos percentuais) |
| `cargos[]` | Lista única do grupo: `cargo`, `salario_base` (no PJ, o valor mensal; `null` = sem salário definido), `vinculo` (`clt` ou `pj`), `horas_mes`, `adicionais` (`gratificacao`, `hora_extra`, `deslocamento`, `assiduidade`, `dsr`, em % do salário), `periculosidade`, `insalubridade_grau` (% do salário mínimo) |
| `custos_cargos[]` | Uma linha por cargo e empresa, calculada pela plataforma: `cargo`, `empresa`, `vinculo`, `remuneracao`, `encargos_pct`, `encargos`, `vr`, `vr_desconto`, `vt`, `vt_desconto`, `uniforme`, `beneficios`, `custo_mensal`, `custo_hora` |
| `empresas.<slug>.regime_tributario` | `simples_nacional`, `lucro_presumido` ou `lucro_real` |
| `empresas.<slug>.tributos` | `aliquota` (sobre o faturamento), `aliquotas_vistas`, `retencao_tipica`, `notas`; `pendente` quando não há alíquota |
| `empresas.<slug>.encargos_sociais` | `itens` (cada encargo), `grupos` (A a E, soma dos itens) e `total` sobre a remuneração; `origem` diz se veio da empresa ou do padrão do grupo |
| `modelos_proposta[]` | Referências: composições das abas "A Pagar" (cargo, empresa, salário, periculosidade, encargos, custo mensal e custo-hora) e honorários de prestadores (`vinculo: "prestador"`, `empresa: null`, `custo_mensal` e `custo_hora` medianos) |
| `markup_referencia[]` | `segmento`, `aplica_a` (serviço ou peças), `lucro`, `impostos`, `adicionais` |
| `alertas[]` | O que falta ou precisa de confirmação |

Slugs de empresa: `realmak`, `aforca`, `nortfort`, `una` e `alfa`.

A ingestão da folha antiga não gera `custos_cargos`, `vinculo`, `adicionais` nem `itens`: quem completa é a plataforma, depois do envio.

## Conta do custo mensal de um cargo

A plataforma entrega a conta pronta em `custos_cargos`. Ela é:

- **CLT:** `(salário + periculosidade + insalubridade + adicionais) × (1 + encargos) + VR + VT + uniforme`, com VR = dias úteis × VR/dia − `desconto_vr_mes` e VT = dias úteis × VT/dia − `desconto_vt_pct` do salário base (nunca abaixo de zero).
- **PJ:** o valor mensal, sem encargos nem benefícios; valor por hora = mensal ÷ `horas_mes`.

Sem lucro, sem tributo, sem dissídio e sem custo de administração da empresa. `consultar_base.py` só refaz a conta quando o salário muda (piso do edital ou premissa).

## Cargos padrão

A função escrita na planilha vira um cargo padrão, para juntar a mesma função escrita de jeitos diferentes:

| Função na planilha | Cargo |
| --- | --- |
| Técnico, Tec. de Manutenção | Técnico de manutenção |
| Aux Técnico, Aux Téc, Auxiliar Técnico | Auxiliar técnico |
| Eletrotécnico | Eletrotécnico |
| Ajudante Geral | Ajudante geral |
| Meio Oficial, Oficial | Meio oficial, Oficial |
| Eng Mecânico, Eng Elétrico, Eng Civil | Engenheiro mecânico, eletricista, civil |
| Vidraceiro | Vidraceiro |

"Técnico especializado" entra sem salário na ingestão da folha; a empresa o preenche em Cadastros › Custos. Sem engenheiro CLT na execução, o engenheiro vem da composição de proposta. Função de execução fora dessa lista aparece em `alertas`; para incluir uma nova, acrescente o padrão em `CARGOS` no script.
