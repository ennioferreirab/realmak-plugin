# B • Capacidade por competência e janela

## Construir o plano técnico

Para cada família registre identificação, sítio, quantidade conciliada, estado, garantia, criticidade, obrigação, periodicidade exata, tempo por operação, custo de indisponibilidade, perfil, simultaneidade, instrumentos, insumos, teste de retorno ao serviço e documento de aceite. Consulte manual da revisão aplicável, plano existente, registros de OS, contrato e normas vigentes. Faça distinção entre inspeção, preventiva, corretiva, calibração, qualificação e ensaio. Valide a atribuição do profissional e a necessidade de RT, ART, TRT ou outros registros segundo o objeto.

| Área | Dados decisivos para o esforço |
|---|---|
| Clínica e hospitalar | classe de risco, liberação assistencial, descontaminação, equipamento reserva, rastreabilidade metrológica, ensaios e certificado |
| Odontológica | número de conjuntos e periféricos, utilidades compartilhadas, acesso aos consultórios, kits e indisponibilidade |
| Elétrica e eletromecânica | potência, localização, criticidade, paradas autorizadas, permissões, composição da equipe e instrumentos |
| Climatização | tipo, capacidade, acesso, filtros, PMOC quando cabível, limpeza, atendimento de ambientes críticos e qualidade do ar |
| Mecânica e industrial | regime de operação, redundância, janela de parada, içamento, terceiros e sobressalentes |
| Predial, hidráulica e sanitária | área, quantidade de pontos, acesso, interferência com funcionamento, recomposição e resíduos |
| Automação, instrumentação e metrologia | canais, faixas, incerteza requerida, padrões, software, licenças, cópias e sequência de validação |

## Calcular a carga

1. Enumere vencimentos reais no horizonte. Para estimativa anual use quantidade × visitas por ano × (tempo técnico + indireto por evento). Se o ciclo for em dias e tiver data-base, conte datas inclusivas respeitando o texto. Não dilua a primeira rodada na média. Registre instalação e inventário separadamente.
2. Para corretivas use exposição em ativo-ano, número de falhas e tempo médio completo. Separe esperas passivas das horas ocupadas. Se não houver histórico comparável, faça cenários explícitos de ruptura, sem afirmar probabilidade. Em amostras pequenas informe variação e limitação. Inclua retornos e garantias uma vez.
3. Monte orçamento de horas por pessoa. Parta de dias escalados e jornada, exclua feriados, férias, capacitação, pausas e ausências pertinentes. Cada parcela deve aparecer em demanda **ou** indisponibilidade. Documente o denominador de produtividade. Uma equipe de dois profissionais por visita consome duas horas-pessoa por hora de relógio. Agende a dupla como recurso indivisível com custo dos dois.
4. Calcule FTE por perfil = demanda / disponibilidade unitária. Compare com mínimo, simultaneidade e escala. Teste o número inteiro inicial e aumente apenas o perfil limitante. Ao reduzir, confirme com nova agenda. Dimensione RT, reserva, sobreaviso e cobertura de férias sem supor que todo profissional pode substituir qualquer outro.
5. Para produtividade registre OS concluídas por hora líquida, ocupação, cobertura, folga por janela, atrasos, pendências e rota. Não use tempo médio como promessa de prazo máximo.

## Ensaio de mobilização

A rotina padrão usa turnos iguais iniciados às 08h locais, minutos líquidos contínuos por pessoa e semana informada. O SLA de resposta é medido até a chegada e o de solução até o término, em horas corridas. O deslocamento de ida integra a OS. Declare demais deslocamentos no tempo ocupado. O algoritmo reserva primeiro as OS por abertura e prazo, depois encaixa as visitas mais longas em janelas livres. O estoque projetado de horas corretivas usa o maior entre horas de OS conhecidas e expectativa proporcional do ciclo. A parcela esperada adicional é reserva agregada, sem horário atribuído. O ciclo conta visitas explicitamente devidas. O FTE não detecta sozinho visitas maiores que o turno.

Verifique se o edital mede ciência remota, atendimento presencial, diagnóstico, restauração provisória ou solução definitiva. Para pausas autorizadas, plantões, múltiplos turnos, rotas, restrições diárias, calendários de cada unidade ou recursos simultâneos, monte grade por profissional e recurso, com início, fim e motivo de indisponibilidade. Adapte a agenda antes de emitir parecer. Não declare inviabilidade definitiva só porque a heurística falhou. Teste nova ordem, reforço e terceirização permitida.

Use especiais.carteira para ensaiar lotes simultâneos e especiais.exposicao_sla para reamostrar blocos históricos representativos, com semente registrada. Informe o número de janelas de origem, sazonalidade, critério de alinhamento e quantas simulações falharam. Não converta poucos exemplos sintéticos em previsão estatística.
