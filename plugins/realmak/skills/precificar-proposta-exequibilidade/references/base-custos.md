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
| `parametros` | Horas/mês, dias úteis, km por litro, dias de rota e preço do litro |
| `padroes_grupo` | `vr_dia`, `vt_dia`, `uniforme_mes`, `dias_uteis_mes`, `periculosidade_pct`, `insalubridade_pct` (pontos percentuais). Em branco (`null`), não entra na conta |
| `cargos[]` | Lista única do grupo: `cargo`, `salario_base` (mediana CLT; `null` = sem salário definido), `periculosidade`, `insalubridade` (marcações) |
| `empresas.<slug>.regime_tributario` | `simples_nacional`, `lucro_presumido` ou `lucro_real` |
| `empresas.<slug>.tributos` | `aliquota` (sobre o faturamento), `aliquotas_vistas`, `retencao_tipica`, `notas`; `pendente` quando não há alíquota |
| `empresas.<slug>.encargos_sociais` | `total` e `grupos` (A a E) sobre a remuneração; `origem` diz se veio da empresa ou do padrão do grupo |
| `modelos_proposta[]` | Referências: composições das abas "A Pagar" (cargo, empresa, salário, periculosidade, encargos, custo mensal e custo-hora) e honorários de prestadores (`vinculo: "prestador"`, `empresa: null`, `custo_mensal` e `custo_hora` medianos) |
| `markup_referencia[]` | `segmento`, `aplica_a` (serviço ou peças), `lucro`, `impostos`, `adicionais` |
| `despesas_mensais_empresa[]` | `segmento`, `item`, `valor_mensal`, `tipo` (`despesa` ou `tributo pago`) |
| `alertas[]` | O que falta ou precisa de confirmação |

Slugs de empresa: `realmak`, `aforca`, `nortfort` e `una`.

## Conta do custo mensal de um cargo

`(salário + adicional) × (1 + encargos da empresa) + (VR + VT) × dias úteis + uniforme`

Adicional = salário × percentual do grupo, só no cargo marcado. Com os dois marcados entra o maior (CLT, art. 193, § 2º). Sem lucro e sem tributo. Dissídio e administração central não entram.

Exemplo (números fictícios): salário R$ 2.000,00, VR 30, VT 10, 20 dias. Com encargos de 40%: R$ 3.600,00 (com periculosidade de 30%, R$ 4.440,00). Com 70%: R$ 4.200,00 (R$ 5.220,00).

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
