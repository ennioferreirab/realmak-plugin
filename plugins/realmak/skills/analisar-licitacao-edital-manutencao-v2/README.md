# Licitações de manutenção 2.0.0

Skill independente com acionamento explícito por `$analisar-licitacao-edital-manutencao-v2`. Leia SKILL.md. A raiz do ZIP contém SKILL.md e agents/openai.yaml. Não substitua a pasta da versão anterior. O guia de dados está em references/dados.md.

## Reprodução

Python 3.10 ou superior, jsonschema 4 e ReportLab para PDF. O Excel usa o runtime Codex com Node, @oai/artifact-tool, variáveis CODEX_PRIMARY_RUNTIME_NODE e CODEX_PRIMARY_RUNTIME_NODE_MODULES e soffice disponível no PATH. A conferência da interface de demonstração usa PyMuPDF, Playwright e Chromium em /usr/bin/chromium. O painel pronto funciona offline sem instalar bibliotecas.

A partir da raiz desta skill, use diretórios de saída novos.

```sh
python -B tests/regressao.py
python -B scripts/executar.py tests/caso.json /tmp/manutencao-demonstracao
python -B tests/interface.py /tmp/manutencao-demonstracao
python -B scripts/executar.py /caminho/processo.json /caminho/revisao01 --modos calculo html pdf
```

Sem --modos, gera todos os formatos. Para execução econômica completa sem renderização use --modos calculo. Para escolher arquivos use excel, html ou pdf, separados por espaços. Cada saída inclui memória e hashes. Use as funções isoladas para pedidos parciais. A planilha em assets é uma demonstração com fórmulas. Gere uma revisão para quantidades reais, sem sobrescrever a demonstração.

## Escopo

A leitura técnica, a verificação de vigência legal, a seleção de preços reais, o enquadramento tributário e as minutas específicas são atividades orientadas pelo agente. A automação calcula casos estruturados e não substitui parecer especializado. As entradas de tests/caso.json são fictícias e intencionalmente expõem falta de caixa. Nunca as reutilize como dados do usuário. Não há chamadas a serviços externos nos cálculos. Não publique documentos do processo no repositório da skill.
