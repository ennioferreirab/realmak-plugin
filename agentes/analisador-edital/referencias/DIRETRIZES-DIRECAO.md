# Visão estratégica

Fonte: conversa de Ennio com o dono e o engenheiro responsável da Realmak. Texto aprovado por Ennio em 09/12/2026 (seções 1 a 6) e em 10/12/2026 (seções 7 e 8).

Seções 1 a 6: objeto com ar-condicionado, climatização ou gerador. Seções 7 e 8: toda licitação. No card e nos relatórios o bloco se chama "Visão estratégica".

## 1. Pontos de atenção no edital
- Analisar os locais de execução (alta prioridade). Quando a operação for distribuída por várias cidades, considerar a distância de cada local até a capital.
- Compressor de ar-condicionado tem valor considerável: atenção se a troca de peça ficar a cargo da empresa.
- Verificar a garantia, que pode exigir seguro.
- Verificar se a preventiva inclui peças.

## 2. Equipe de ar-condicionado
- 2 ajudantes lavam 10 aparelhos por dia (split e janela).
- Preventiva mensal: 1 dupla lava até 15 aparelhos.
- Corretiva: 1 ajudante e 1 técnico.
- Dimensionar com 21 dias de trabalho no mês.

## 3. Unidades de medida
- A capacidade do ar-condicionado aparece em três unidades: TR (tonelada de refrigeração), BTU e HP (horse power).
- Não há regra de qual usar. Em VRF, geralmente aparecem as três.
- São equivalentes: é só converter pela tabela. 1 TR = 12.000 BTU/h. Em VRF, 1 HP equivale a cerca de 9.500 BTU/h (0,8 TR).

## 4. Preços de referência
- Preventiva de ar-condicionado: R$ 120 por aparelho (valor baixo).
- Split ou VRF, preventiva: R$ 300 mensais.
- PMOC: pelo menos R$ 30 por TR. O valor pode variar.
- Gerador, preventiva mensal: R$ 900.
- Gerador, corretiva: homem-hora de R$ 250 a R$ 350.

## 5. Gerador
- Levantar quais são os insumos.
- Bateria é item crítico.
- Fornecimento de combustível: atenção, pode pesar no custo. O mesmo vale para o gás de um chiller.

## 6. Tipos de serviço
- Equipamento sigiloso: tende a dar margem melhor, e há muito.
- Chiller: não é tão interessante, só se o valor estiver bom.
- Instalação e desinstalação de ar-condicionado: pouco interessante (muitas horas, valor baixo).

## 7. Registro de preços
- Interesse alto quando a contratação for por sistema de registro de preços e o edital permitir adesão à ata por outros órgãos.

## 8. Perguntas da Visão estratégica
O item `edital` responde em `analise/edital.json.visao_estrategica`, na ordem e com o texto fixo abaixo, sem abreviar. A IA só responde: um destaque que é a resposta completa e curta ("Brasília/DF.") e um complemento de uma linha, com cerca de 12 palavras, sem tarefa, sem sigla e sem número de cláusula no texto (a cláusula vai em `fonte`). Formato e regras: `referencias/card/CONTRATO.md`, seção "Visão estratégica e texto objetivo".

| id | Pergunta | Quando entra |
|---|---|---|
| registro_precos | É registro de preços? | sempre; diz se permite adesão de outros órgãos e o limite |
| local_execucao | Onde o serviço é executado? | sempre; cidade/UF e quantos locais; fora da capital, a distância |
| preventiva_pecas | A preventiva inclui peças? | ar-condicionado, VRF, chiller ou gerador; "inclui", "não inclui" ou "o edital não diz", por equipamento se mudar |
| pecas_caras | Quem paga a troca de peças caras (compressor, bateria)? | ar-condicionado, VRF, chiller ou gerador |
| preco_<servico> | Quanto o edital paga por <serviço>? | quando a seção 4 tem preço de referência para o serviço |
| garantia_seguro | A garantia exige seguro? | ar-condicionado, VRF, chiller ou gerador; exibida só quando o seguro for obrigatório |
| combustivel_gerador | Quem paga o combustível do gerador? | gerador; insumos do gerador e gás do chiller na mesma lógica |
| chiller | Tem chiller no contrato? | quando houver |
| equipamento_sigiloso | Tem equipamento sigiloso? | quando houver |
| instalacao_desinstalacao | Tem instalação ou desinstalação? | quando houver |

- Situação de cada pergunta aplicável: sem alerta, atenção, não verificado ou não se aplica (não exibe).
- Comparação de preço só entre o mesmo serviço e a mesma unidade, sempre com o valor do edital e o de referência, cada um com a unidade. O de referência vem sempre rotulado "Referência desejada: R$ …". Quando o edital paga um pacote maior que a referência, diga o valor, o que inclui e a referência, sem multiplicador e sem veredito.
- Preços e preferências da direção são só comparação: não são regra de corte e não mudam score nem nota.
