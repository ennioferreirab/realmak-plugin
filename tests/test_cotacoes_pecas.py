import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/cotar-pecas-materiais-licitacoes/scripts/cotacoes.py"
sys.path.insert(0, str(SCRIPT.parent))

import cotacoes  # noqa: E402


def loja(nome, preco, url=None, como="página"):
    return {"loja": nome, "preco": preco, "url": url or f"https://{nome.lower()}.com.br/produto/abc", "como": como, "data": "2026-12-17"}


def test_menor_preco_estimativa_do_meio_e_custo_posto():
    r = cotacoes.normalizar({"data": "2026-12-17", "pecas": [
        {"peca": "Placa", "tipo": "exata", "quem_paga": "verba", "lojas": [loja("C", 300), loja("A", 100), loja("B", 200)],
         "unidades_pacote": 2, "impostos_pct": 0.1, "frete": 40},
        {"peca": "Filtro", "quem_paga": "mensalidade", "lojas": [], "estimativa_manual": {"valor": 80, "base": "faixa de 70 a 90 em filtro análogo"}},
        {"peca": "Contatora", "lojas": []},
    ]})
    placa, filtro, contatora = r["pecas"]
    assert [x["preco"] for x in placa["lojas"]] == [100, 200, 300] and placa["menor_preco"] == 100 and placa["estimativa"] == 200
    assert placa["custo_posto"] == round((200 * 1.1 + 40) / 2, 2)  # preço mais impostos e frete, dividido pela embalagem
    assert filtro["tipo"] == "a_cotar" and filtro["estimativa"] == 80 and filtro["custo_posto"] == 80
    assert contatora["estimativa"] is None  # sem cotação nem estimativa: fica a cotar, sem número inventado
    assert r["cobertura"] == {"total": 3, "com_oferta": 1, "com_estimativa": 1, "sem_referencia": 1, "exatas": 1, "lojas": 3}


def test_recusa_link_de_busca_e_peca_com_loja_sem_tipo():
    with pytest.raises(ValueError, match="busca ou categoria"):
        cotacoes.normalizar({"pecas": [{"peca": "P", "tipo": "exata", "lojas": [loja("A", 10, "https://a.com.br/busca?q=placa")]}]})
    with pytest.raises(ValueError, match="exata ou parecida"):
        cotacoes.normalizar({"pecas": [{"peca": "P", "lojas": [loja("A", 10)]}]})


def test_linha_de_comando_grava_no_fontes_sem_apagar_o_resto(tmp_path):
    pesquisa, saida, fontes = tmp_path / "p.json", tmp_path / "cotacoes.json", tmp_path / "pecas.json"
    pesquisa.write_text(json.dumps({"pecas": [{"peca": "P", "tipo": "parecida", "lojas": [loja("A", 10)]}]}), encoding="utf-8")
    fontes.write_text(json.dumps({"versao": 1, "estado": "parcial", "cotacoes_online": [{"item": "x"}]}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPT), str(pesquisa), str(saida), "--fontes", str(fontes)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    gravado = json.loads(fontes.read_text(encoding="utf-8"))
    assert gravado["estado"] == "parcial" and gravado["cotacoes_online"] == [{"item": "x"}] and gravado["pecas"][0]["menor_preco"] == 10
