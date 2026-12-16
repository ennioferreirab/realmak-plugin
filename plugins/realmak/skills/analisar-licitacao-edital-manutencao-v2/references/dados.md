# F • Contrato dos dados e execução

Comece com a estrutura de [caso.json](../tests/caso.json), substitua todos os dados de exemplo e valide contra [o esquema](../schemas/processo.json). Os textos e preços demonstrativos não são fontes de mercado. Trabalhe em cópia, fora da instalação. Um arquivo por lote e revisão. Use UTF-8, números sem milhar, ponto decimal e taxas em fração. Exemplo de 8% = 0.08. Datas locais ISO sem fuso nos cálculos. Mantenha o fuso no registro documental.

## Campos

processo identifica certame, objeto e lote. proponente identifica a empresa. inicio é AAAA-MM-DD. meses é vigência garantida. teto e lance são mensais em reais. margem incide sobre receita, adm sobre folha + operação. recebimento conta meses de defasagem. caixa é liquidez livre. dias é o prazo corrido do primeiro ciclo inclusive a data inicial. semana é lista de dias ativos de 0 (segunda) a 6 (domingo). feriados contém datas ISO sem expediente de toda a janela projetada. pendencias é lista de condicionantes textuais. Registre aqui qualquer requisito sem cobertura comprovada, ausência de apuração fiscal ou falta de dado material. Uma lista vazia só após conferência.

fontes mapeia IDs para descrição com tipo de dado, arquivo, hash, versão, página, célula, URL e data conforme a origem. base é o ID que remete ao memorial dos campos globais, com a origem individual de cada valor. Quando a linha usar fontes distintas, utilize um ID composto que remeta às origens por campo na matriz. O último valor de cada linha é sempre uma chave de fontes.

| Lista | Ordem dos campos antes da fonte |
|---|---|
| requisitos | ID, obrigação, destino, estado (Confirmado quando conferido) |
| equipe | perfil único, pessoas inteiras, jornada h/dia, fator líquido entre 0 e 1, salário mensal, benefícios mensais por pessoa, mínimo simultâneo |
| encargos | perfil, rubrica, taxa equivalente sobre salário |
| ativos | ID de grupo, local, perfil, quantidade, visitas anuais por unidade, horas por visita, horas indiretas por visita, falhas anuais por unidade, horas completas por falha, visitas devidas no primeiro ciclo |
| chamados | ID exclusivo de OS, perfil, abertura AAAA-MM-DDThh:mm, horas de serviço, horas até chegada após partida, SLA resposta h, SLA solução h |
| itens | identificador, classe, quantidade no período, custo por unidade, período |
| cotacoes | identificador do item, fornecedor, unidade, unidades no pacote, preço do pacote, frete do pacote, data, URL, correspondência (exata para vínculo automático) |
| tributos | incidência, taxa efetiva mensal sobre receita |
| riscos | evento, probabilidade mensal, perda condicional em reais, mitigação |
| cenarios | nome, multiplicador de corretivas, multiplicador do preço de peças, multiplicador de produtividade, meses adicionais até receber |
| auditoria | ID de requisito, prova, achado, efeito, explicação alternativa, diligência |

Classes aceitas: peça, direto, indireto, logística, instrumento, mobilização, estoque, financeiro e outro. Períodos: mês, ano (valor dividido por 12), início (desembolso em zero amortizado na vigência), caução (recuperada integralmente). A primeira cotação exata compatível com o custo unitário, a menos de meio centavo, alimenta Recursos. Garanta uma única referência selecionada por item, mantendo alternativas no histórico. Quantidades de peças derivam do plano documentado. Quando o plano mudar recalcule o consumo antes de regerar.

Cenários na ordem Conservador, Provável, Otimista. Provável usa 1, 1, 1, 0. Produtividade limitada a 100%. Não inclua uma OS em dois perfis sem desdobrar IDs e compatibilizar horários. O caso deve representar um preço uniforme por mês. Para lotes heterogêneos, descontos sobre tabela, franquias, escalonamento de pessoal, faturamento por produção, datas parciais, reajustes ou impostos variáveis, aplique o método específico e ajuste os produtos antes de usar o resultado. Não dilua obrigação firme em quantidade estimada sem validar o volume garantido.

## Executar apenas uma parte

Com scripts no PYTHONPATH, importe operacao.capacidade(d) para agenda e horas com apenas inicio, dias, semana, feriados, equipe, ativos e chamados. Retorna agregados por perfil, agenda, teste conjunto e dias úteis do ano móvel. economia.calcular(d, pecas=1, atraso=0, lance=None) recebe os campos financeiros, equipe, encargos, itens, riscos e tributos. economia.sensibilidade(d) usa o conjunto operacional e econômico. executar.analisar(d) valida o esquema integral. Para dados parciais valide os campos utilizados pelas mesmas regras antes de chamar funções isoladas.

Em especiais.py há métodos independentes. caixa_datado recebe linhas de data, descrição, valor assinado e fonte. piso_faixas recebe custo, margem e linhas de limite inferior, superior exclusivo, taxa, dedução e fonte. exposicao_sla recebe o caso, janelas históricas completas de chamados alinhados às datas da simulação, repetições e semente. carteira recebe casos com mesmo calendário, quadro compartilhado e linhas de recurso, demanda simultânea, quantidade disponível e fonte. Estes métodos não substituem automaticamente o cenário mensal nos arquivos. Incorpore os resultados em anexo reconciliado e identifique a base prevalente.

## Entregar

Execute conforme README. O HTML é autocontido e inclui a memória interna. O Excel permite simular preço, descontos e composição corrente. Agenda, dados do primeiro ciclo, cenários, sensibilidade e pendências refletem a revisão gerada. Para tornar alterações definitivas, altere a base, regenere saídas em nova pasta e confira. Não há sincronização automática entre arquivos. Adapte a minuta ao modelo oficial, inclusive itens, unidade de lance, cadastro e declarações. Se necessário gere uma pasta de trabalho comercial isolada, só com dados públicos. Não entregue a planilha interna ocultando abas.
