"""Relatório v3: 24 seções, sem script, sem código interno, e o preço só quando a precificação existe."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

MANUTENCAO = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/analisar-edital-manutencao"
TITULOS = [
    "Leitura rápida", "Preço e margem", "Cenários", "Caixa", "Horas por mês", "Para dar certo, precisa ter",
    "O que pode dar errado", "Prazos depois da ordem de início", "Quem paga o quê", "Dados do serviço",
    "Deslocamento e gasolina", "Equipamentos", "Escopo e carga", "Equipe", "A equipe aguenta?", "O que foi considerado",
    "Peças e materiais", "Requisitos", "Pontos de atenção", "Termo e contrato, tema por tema", "Próximos passos",
    "Parâmetros usados", "Versões para refazer a análise", "Documentos lidos",
]
CODIGO_INTERNO = re.compile(r"\b[RPD]-\d{2}\b|\bhab-\d+\b")


def preco_exemplo():
    """Preço no formato de planilha-modelo.json (valores de um edital de teste)."""
    lance, trib, custo = 34979.86, 0.2007, 28689.5
    lucro = lance * (1 - trib) - custo
    caixa, acum = [], 0
    for mes in range(0, 15):
        entra = 0 if mes < 2 or mes > 13 else lance * (1 - trib)
        sai = 38000 if mes == 0 else (custo if mes <= 12 else 0)
        acum += entra - sai
        caixa.append([mes, entra, sai, entra - sai, acum])
    return {
        "versao": 1, "empresa": "realmak",
        "valores": {"lance": lance, "teto": lance, "meses": 12, "verba": 138735.59, "trib.pct": trib, "marg.min": 0.05,
                    "custo": custo, "lucro": lucro, "margem": lucro / lance, "zero": custo / (1 - trib),
                    "piso": custo / (1 - trib - 0.05), "cx.min": min(r[4] for r in caixa), "cx.mes": 1, "caixa": 0},
        "formacao": [{"parcela": "Equipe", "mensal": 11800.0, "parte": 0.337}, {"parcela": "Operação", "mensal": 14000.0, "parte": 0.4},
                     {"parcela": "Tributos", "mensal": lance * trib, "parte": trib}],
        "cenarios": [{"nome": "Difícil", "muda": "O dobro de corretivas", "lance": lance, "margem": -0.15, "resultado": -5000, "situacao": "✕ prejuízo"},
                     {"nome": "Como está", "muda": "Nada", "lance": lance, "margem": lucro / lance, "resultado": lucro, "situacao": "✕ prejuízo"}],
        "sensibilidade": [{"rotulo": "Gás em dobro", "margem": -0.109}, {"rotulo": "Ferramentas já existentes", "margem": 0.053}],
        "descontos": [{"desconto": 0.05, "lance": lance * 0.95, "margem": -0.07, "lucro": -2300}],
        "caixa": caixa,
        "parametros": [{"grupo": "Preventiva", "nome": "Mensal, bimestral e trimestral", "valor": "25", "unidade": "minutos por aparelho", "origem": "Ennio"}],
        "versoes": [{"o_que": "Skills de análise", "versao": "v0.45.0, registro abc1234", "situacao": "ok"},
                    {"o_que": "Instruções para a IA", "versao": None, "situacao": "ru"}],
        "verificacao": {"estado": "conferida", "formulas": 1000, "erros": 0},
    }


def gerar(dados, tmp_path, preco=None):
    entrada = tmp_path / "dados.json"
    entrada.write_text(json.dumps(dados), encoding="utf-8")
    saida = tmp_path / "saida"
    cmd = [sys.executable, str(MANUTENCAO / "scripts/gerar_analise.py"), str(entrada), str(saida)]
    if preco is not None:
        (tmp_path / "preco.json").write_text(json.dumps(preco), encoding="utf-8")
        cmd += ["--preco", str(tmp_path / "preco.json")]
    processo = subprocess.run(cmd, capture_output=True, text=True)
    assert processo.returncode == 0, processo.stderr
    return ((saida / "analise-manutencao-relatorio.html").read_text(encoding="utf-8"),
            (saida / "analise-manutencao.md").read_text(encoding="utf-8"))


def secoes(html):
    return re.findall(r'<section id="s\d+" class="sec"><h2><span>\d+</span>(.*?)</h2>', html)


@pytest.mark.parametrize("arquivo", ["exemplo-dados.json", "exemplo-dados-v3.json"])
def test_vinte_e_quatro_secoes_sem_script_e_sem_codigo_interno(tmp_path, arquivo):
    dados = json.loads((MANUTENCAO / "assets" / arquivo).read_text(encoding="utf-8"))
    html, md = gerar(dados, tmp_path, preco_exemplo())
    assert [t.replace("&#x27;", "'") for t in secoes(html)] == TITULOS
    assert "<script" not in html.lower()
    texto = re.sub(r"<[^>]+>", " ", html) + md
    assert not CODIGO_INTERNO.findall(texto)
    assert "custo de administração" not in texto.lower()
    assert len(html.encode()) < 4 * 1024 * 1024


def test_sem_preco_as_secoes_de_preco_dizem_que_falta_e_nada_quebra(tmp_path):
    dados = json.loads((MANUTENCAO / "assets/exemplo-dados.json").read_text(encoding="utf-8"))
    html, md = gerar(dados, tmp_path)
    assert len(secoes(html)) == 24
    assert html.count("Ainda sem preço") == 3  # preço, cenários e caixa
    assert "Menor lance com a margem mínima" not in html


def test_preco_aparece_com_decisao_caixa_e_versoes(tmp_path):
    dados = json.loads((MANUTENCAO / "assets/exemplo-dados-v3.json").read_text(encoding="utf-8"))
    html, md = gerar(dados, tmp_path, preco_exemplo())
    assert "Não disputar neste preço" in html
    assert "Menor lance com a margem mínima" not in html and "Piso com a margem mínima" not in html  # sem piso seguro (18/12/2026)
    assert "R$ 38.288" not in html
    assert "no mês 1" in html and "Antes do início" in html
    assert "sem registro" in html  # instruções sem número gravado
    assert "Planilha recalculada e conferida" in html
    assert "R$ 38.288" not in md


def test_campos_novos_do_v3_chegam_ao_relatorio(tmp_path):
    dados = json.loads((MANUTENCAO / "assets/exemplo-dados-v3.json").read_text(encoding="utf-8"))
    html, _ = gerar(dados, tmp_path, preco_exemplo())
    for esperado in ("Sinal de alerta", "Quem cuida", "Custo do controle", "Páginas lidas", "Citados e não publicados",
                     "Onde o edital se contradiz", "Santa Cruz", "O que a verba de um ano compra", "37 com preço"):
        assert esperado in html, esperado
    assert len(re.findall(r"<tr><th scope=\"row\" data-r=\"Tema\">", html)) == 14
