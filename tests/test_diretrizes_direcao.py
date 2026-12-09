"""Testes das diretrizes da direção (ar-condicionado e gerador) no analisador-edital."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
DIRETRIZES = ANALISADOR / "referencias/DIRETRIZES-DIRECAO.md"
GERAR_ANALISE = RAIZ / "plugins/realmak/skills/analisar-edital-manutencao/scripts/gerar_analise.py"
EXEMPLO_MANUT = RAIZ / "plugins/realmak/skills/analisar-edital-manutencao/assets/exemplo-dados.json"


def test_arquivo_diretrizes_direcao_existe_e_tem_conteudo_completo():
    assert DIRETRIZES.is_file()
    texto = DIRETRIZES.read_text(encoding="utf-8")
    for trecho in (
        "# Diretrizes da direção: ar-condicionado e gerador",
        "08/12/2026",
        'Itens marcados "interpretação" ainda não foram confirmados pela direção.',
        "## 1. Verificar no edital (prioridade alta)",
        "Locais de execução",
        "compressor de ar-condicionado",
        "seguro-garantia",
        "Combustível do gerador e gás de chiller",
        "bateria é item crítico",
        "## 2. Equipe e produtividade de ar-condicionado",
        "2 ajudantes lavam 10 aparelhos por dia",
        "1 dupla faz até 15 aparelhos por dia",
        "1 técnico e 1 ajudante",
        "21 dias",
        "tática 8 da Luciene",
        "## 3. Preços de referência (comparar com o valor máximo do edital)",
        "R$ 120 por aparelho por mês",
        "R$ 300 por equipamento por mês",
        "R$ 30 por TR",
        "1 TR = 12.000 BTU/h",
        "Período (mensal ou por visita) a confirmar; trate como mensal e sinalize.",
        "R$ 900",
        "R$ 250 a R$ 350 por hora de trabalho",
        "## 4. Interesse por tipo de serviço",
        "Equipamento sigiloso",
        "Chiller: só interessa se o valor for bom",
        "Instalação e desinstalação de ar-condicionado",
        "Registre isso como observação na nota da análise; não descarte o edital por esses pontos.",
    ):
        assert trecho in texto, f"DIRETRIZES-DIRECAO.md sem {trecho!r}"


def test_referencias_e_instrucoes_no_analisador_edital():
    agents = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    linhas_mapa = agents.splitlines()
    idx_luciene = next(i for i, ln in enumerate(linhas_mapa) if "TATICAS-LUCIENE.md" in ln)
    idx_direcao = next(i for i, ln in enumerate(linhas_mapa) if "DIRETRIZES-DIRECAO.md" in ln)
    assert idx_direcao == idx_luciene + 1, "DIRETRIZES-DIRECAO.md deve ficar ao lado de TATICAS-LUCIENE.md na tabela"

    for trecho in (
        "referencias/DIRETRIZES-DIRECAO.md",
        'Bloco "Diretrizes da direção"',
        "atende",
        "não atende",
        "não informado no edital",
        "página ou trecho",
        "comparar com o valor máximo do edital" if False else "valor máximo do edital",
        "nunca",
        "base-custos.json",
        "relatorio/topo.json",
    ):
        assert trecho in agents, f"AGENTS.md sem {trecho!r}"

    tec_skill = (ANALISADOR / "skills/analise-tecnica/SKILL.md").read_text(encoding="utf-8")
    for trecho in (
        "referencias/DIRETRIZES-DIRECAO.md",
        "ar-condicionado, climatização ou gerador",
        'bloco **"Diretrizes da direção"**',
        "dados_servico",
        "leitura_rapida",
        "`atende`",
        "`não atende`",
        "`não informado no edital`",
        "página ou trecho",
        "nunca para formar preço",
        'viavel = "nao"',
    ):
        assert trecho in tec_skill, f"analise-tecnica/SKILL.md sem {trecho!r}"

    fluxo = json.loads((ANALISADOR / "fluxo.json").read_text(encoding="utf-8"))
    e2 = {i["id"]: i for etapa in fluxo["etapas"] if etapa["id"] == "E2" for i in etapa["itens"]}
    e3 = {i["id"]: i for etapa in fluxo["etapas"] if etapa["id"] == "E3" for i in etapa["itens"]}
    assert "passos" not in e2["tecnica"]
    assert "DIRETRIZES-DIRECAO.md" in e3["precificacao"]["passos"]
    assert len(e3["precificacao"]["passos"]) <= 200

    gestor = (ANALISADOR / "GESTOR.md").read_text(encoding="utf-8")
    assert "referencias/DIRETRIZES-DIRECAO.md" in gestor
    assert "sem descartar o edital" in gestor

    decisoes = (ANALISADOR / "DECISOES.md").read_text(encoding="utf-8")
    assert "referencias/DIRETRIZES-DIRECAO.md" in decisoes
    assert "| 17 |" in decisoes

    visao = json.loads((ANALISADOR / "visao.json").read_text(encoding="utf-8"))
    itens = {
        item["id"]: item
        for etapa in visao["etapas"]
        for grupo in etapa["grupos"]
        for item in grupo["itens"]
    }
    assert any("DIRETRIZES-DIRECAO.md" in c for c in itens["tecnica"]["criterios"])
    assert any("DIRETRIZES-DIRECAO.md" in c for c in itens["precificacao"]["criterios"])


def test_bloco_diretrizes_direcao_renderiza_nos_htmls_e_md_de_manutencao(tmp_path):
    dados = json.loads(EXEMPLO_MANUT.read_text(encoding="utf-8"))
    dados["leitura_rapida"].append(
        [
            "Diretrizes da direção",
            "Locais distribuídos (7 cidades); peças e baterias incluídas até o teto; garantia de 3%.",
        ]
    )
    dados["dados_servico"].extend(
        [
            "E. Diretrizes da direção",
            [
                "Locais de execução",
                "não atende — 7 municípios em Goiás, até Campos Belos (~600 km de Goiânia).",
                "TR 4.1.1 (p. 12)",
            ],
            [
                "Peças",
                "não atende — peças e baterias incluídas no preço mensal até o teto anual.",
                "TR 3.5 e 4.3 (p. 9)",
            ],
            [
                "Garantia",
                "atende — exige garantia contratual de 3% (~R$ 10.565,44).",
                "TR 8.17 (p. 21)",
            ],
            [
                "Combustível do gerador e gás de chiller",
                "não informado no edital — TR não atribui expressamente o diesel dos testes.",
                "TR 4.4 (p. 14)",
            ],
            [
                "Insumos do gerador (bateria)",
                "não atende — baterias incluídas no teto de R$ 83 mil/ano (item 2).",
                "TR 4.3.1 (p. 13)",
            ],
        ]
    )
    arq_dados = tmp_path / "dados-analise.json"
    arq_dados.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, str(GERAR_ANALISE), str(arq_dados), str(tmp_path)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr

    for nome in ("analise-manutencao.html", "analise-manutencao-relatorio.html", "analise-manutencao.md"):
        conteudo = (tmp_path / nome).read_text(encoding="utf-8")
        assert "Diretrizes da direção" in conteudo, f"{nome} não trouxe o bloco Diretrizes da direção"
        assert "atende —" in conteudo, f"{nome} não trouxe marcação 'atende'"
        assert "não atende —" in conteudo, f"{nome} não trouxe marcação 'não atende'"
        assert "não informado no edital —" in conteudo, f"{nome} não trouxe marcação 'não informado no edital'"
        assert "TR 4.1.1 (p. 12)" in conteudo, f"{nome} não trouxe página/trecho"
