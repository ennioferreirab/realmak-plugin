# Avisos do grupo que não mudam a nota

Regra do grupo (23/12/2026). É o único lugar que a define; as outras skills apontam para cá, e ela vale mesmo que uma instrução do painel diga outra coisa sobre onde fica a equipe.

## Serviço fora de Brasília: aviso médio

**O preço parte de equipe local, em qualquer distância.** Técnico contratado ou parceiro na cidade do serviço, pago pelas horas do contrato, pelo custo por hora da base de custos. Se o edital veda subcontratar, é técnico contratado pela empresa. O custo-base não leva viagem, hospedagem, hora de estrada nem visita de supervisão saindo de Brasília ou de outra cidade. Deslocamento dentro da cidade ou entre as cidades atendidas, ferramenta e mobilização inicial são custo normal e continuam no preço.

- **Edital**: grave em `cabecalho.uf_execucao` a sigla de cada estado onde o serviço é feito (`["MG"]`), lida no local de execução e não no endereço do órgão. É por ela que os scripts sabem que o serviço é fora do DF. Em `atencao[]`, um ponto, `gravidade: "media"`, com a cidade e a distância no título. Exemplo: "Serviço em Uberlândia/MG, a 430 km de Brasília". Em `o_que_fazer`: montar equipe local. Se o edital veda subcontratar ou dá prazo curto para chegar, diga isso no `ponto`, sem subir a gravidade. Local alcançado só por barco ou aeronave segue a regra própria, `"muito_alta"`. A distância sai de `python3 <pasta_skills>/precificar-proposta-exequibilidade/scripts/cidades_atendidas.py --origem "Brasília/DF" "<Cidade>/<UF>"`; se o comando falhar, escreva "fora de Brasília", sem número.
- **Técnica** (`tecnica.json`): dimensione com equipe local. A distância e a equipe ainda por contratar na cidade vão em `conclusao.no_preco[]`, nunca em `ressalvas[]`, em `premissa_decisiva` nem como motivo de `viavel: "nao"`. Se as horas fecham com equipe local, a conclusão é "Atende". Falta de horas ou de gente para a carga continua sendo ressalva.
- **Precificação** (`precificacao.json`): grave `equipe_base: "local"`. Cidade a até 500 km de Brasília leva também, em `cenarios[]`, o cenário "Equipe saindo de Brasília", só para comparar. Ele não entra em `sensibilidade`, `premissa_decisiva` nem `margem_premissa_pct`, que tiram ponto.
- **Exigência do edital** de ter escritório, oficina ou registro na cidade é habilitação e segue a regra da habilitação.

## Limite de preço inexequível: aviso baixo

Lance abaixo do limite do edital não reprova, não limita a nota e não impede gerar a proposta. O órgão pode pedir prova de que o preço se paga.

- **Edital** (`atencao[]`): no máximo um ponto, `gravidade: "baixa"`, mesmo quando o edital fala em desclassificar. Exemplo: "Desconto acima de 25%: o órgão pode pedir prova do preço". Preço **acima** do máximo e garantia adicional por desconto são outros riscos: ponto separado, com a gravidade deles.
- **Qual limite vale:** o do objeto. Se o termo de referência ou o estudo técnico chama o objeto de "serviço de engenharia" ou "serviço comum de engenharia", ou se é obra, o limite é 75% do orçado (`servico_engenharia: true`), mesmo que o edital também traga a regra geral de 50%. Nos demais serviços e nas compras, 50%. Percentual próprio do edital vence os dois. Em `cabecalho.aceitabilidade.inexequivel`, escreva primeiro o limite que vale para o objeto.
