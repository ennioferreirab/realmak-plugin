"""Horas por função, mês mais pesado, agenda por profissional, aparelhos por tipo de visita e base da análise, no painel e no relatório."""

import json
import re
import subprocess
import sys
from pathlib import Path

MANUTENCAO = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/analisar-edital-manutencao"
GERAR = MANUTENCAO / "scripts/gerar_analise.py"
EXEMPLO = MANUTENCAO / "assets/exemplo-dados-v3.json"


def gerar(tmp_path, dados):
    arq = tmp_path / "dados.json"
    arq.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    saida = tmp_path / "analise"
    proc = subprocess.run([sys.executable, str(GERAR), str(arq), str(saida)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return {n: (saida / n).read_text(encoding="utf-8") for n in ("analise-manutencao.html", "analise-manutencao-relatorio.html", "analise-manutencao.md")}, saida


def test_marcadores_de_carga_chegam_ao_painel_ao_relatorio_e_ao_md(tmp_path):
    dados = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    saidas, pasta = gerar(tmp_path, dados)
    for nome, html in saidas.items():
        for esperado in ("Mês a mês", "Mês mais pesado: mês 12", "Agenda por profissional", "Técnico 1", "Aparelhos por família",
                         "Horas por tipo de visita", "Corretiva por falha", "Base desta análise", "Mudou desde a rodada anterior"):
            assert esperado in html, f"{nome}: {esperado}"
    painel = saidas["analise-manutencao.html"]
    assert "Pessoas que a carga pede" in painel and "Na conta?" in painel and "sem atividade, com motivo" in painel
    # criticidade da família e horas por ano da corretiva (237 aparelhos x 5% x 12 x 8 h)
    assert "Alta" in painel and "1.138" in painel
    # o que a precificação lê sai junto
    carga = json.loads((pasta / "carga.json").read_text(encoding="utf-8"))
    assert carga["por_funcao"][0]["funcao"] == "Técnico" and len(carga["meses"]) == 12 and carga["base_analise"]["versao_plugin"]


def test_sem_aparelhos_nem_calendario_nada_quebra_e_a_base_da_analise_continua(tmp_path):
    dados = json.loads((MANUTENCAO / "assets/exemplo-dados.json").read_text(encoding="utf-8"))
    saidas, _ = gerar(tmp_path, dados)
    assert "Base desta análise" in saidas["analise-manutencao-relatorio.html"]
    assert "Mês a mês" not in saidas["analise-manutencao.html"]  # sem calendário de visitas não há quadro de meses


def test_texto_do_painel_nao_traz_codigo_interno_nas_secoes_novas(tmp_path):
    dados = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    saidas, _ = gerar(tmp_path, dados)
    visivel = re.sub(r"<script.*?</script>", "", saidas["analise-manutencao.html"], flags=re.S)
    assert not re.search(r"\bhab-\d+|\bR-\d{2}\b|\bA-\d{2}\b", re.sub("<[^>]+>", " ", visivel))
