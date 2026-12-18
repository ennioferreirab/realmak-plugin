import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/cotar-pecas-materiais-licitacoes/scripts/cotacoes.py"
sys.path.insert(0, str(SCRIPT.parent))

import cotacoes  # noqa: E402

VC = runpy.run_path(str(Path(__file__).resolve().parents[1] / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"))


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


def peca(lojas, **extra):
    return cotacoes.normalizar({"pecas": [{"peca": "P", "tipo": "exata", "maximo_edital": 100, "lojas": lojas, **extra}]})["pecas"][0]


def test_custo_pela_mediana_de_3_media_de_2_ou_anuncio_unico_com_frete_e_perdas_fixos():
    # A mediana ignora o anúncio fora do comum (R$ 900), que fazia o custo saltar de uma rodada para outra.
    tres = peca([loja("A", 90), loja("B", 100), loja("C", 900)], maximo_edital=500)
    assert (tres["regra_custo"], tres["mediana"], tres["custo_posto"]) == ("mediana", 100, round(100 * (1 + cotacoes.FRETE_PERDAS_PCT / 100), 2))
    dois = peca([loja("A", 90), loja("B", 110)])
    assert (dois["regra_custo"], dois["mediana"]) == ("media_de_2", 100)
    um = peca([loja("A", 90)])
    assert (um["regra_custo"], um["mediana"]) == ("anuncio_unico", 90)
    assert peca([loja("A", 90)], frete=10)["custo_posto"] == 100  # frete cotado substitui o percentual
    with pytest.raises(ValueError, match="no máximo 3"):
        peca([loja("A", 1), loja("B", 2), loja("C", 3), loja("D", 4)])


def test_anuncio_de_outro_produto_fica_fora_da_mediana_e_sem_anuncio_tem_regra_unica():
    p = peca([loja("A", 90), loja("B", 100), loja("C", 450)])  # 450 passa de 2× o máximo (100) sem conferência
    assert p["mediana"] == 95 and p["anuncios_na_mediana"] == 2 and p["descartadas"][0]["loja"] == "C"
    assert [x["na_mediana"] for x in p["lojas"]] == [True, True, False]
    nenhum = peca([loja("C", 450)])  # sem anúncio que entre: o máximo do edital mais frete e perdas, sempre
    assert (nenhum["regra_custo"], nenhum["custo_posto"], nenhum["mediana"]) == ("sem_anuncio", 105.0, None)
    assert peca([])["regra_custo"] == "sem_anuncio" and cotacoes.custo_fora_da_lista(126512.9) == round(126512.9 * 1.05, 2)
    conferido = peca([loja("C", 450)], conferencia={"pesquisado_de_novo": True, "mesmo_produto": True, "mesma_unidade": True, "base": "mesmo modelo"})
    assert conferido["regra_custo"] == "anuncio_unico"


def anuncio(preco):
    return {"loja": "L", "preco": preco, "link": "https://l.com.br/produto/x"}


def item(**extra):
    base = {"grupo": "G", "item": "1", "nome": "Placa", "quantidade_anual": 10, "unidade": "un", "maximo_edital": 500, "origem": "anuncio", "custo_unitario": 262.5}
    return {**base, **extra}


def test_validar_card_recusa_peca_com_2_ou_mais_anuncios_sem_a_mediana_e_confere_a_conta():
    ok = item(anuncios=[anuncio(231), anuncio(250), anuncio(1292)], mediana=250, regra="mediana", maximo_edital=1000)
    assert VC["validar_mediana_da_peca"](ok, "x") == []
    sem = {k: v for k, v in ok.items() if k != "mediana"}
    assert any("nenhuma mediana registrada" in e for e in VC["validar_mediana_da_peca"](sem, "x"))
    assert any("a dos anúncios é R$ 250.00" in e for e in VC["validar_mediana_da_peca"](item(**{**ok, "mediana": 300}), "x"))
    # custo igual ao anúncio mais caro não parte da mediana
    assert any("não parte da mediana" in e for e in VC["validar_mediana_da_peca"](item(**{**ok, "custo_unitario": 1292}), "x"))
    # anúncio acima de 2× o máximo só com conferência
    caro = item(anuncios=[anuncio(231), anuncio(1292), anuncio(1300)], mediana=1292, custo_unitario=1356.6, maximo_edital=500)
    assert any("só entra na mediana" in e for e in VC["validar_mediana_da_peca"](caro, "x"))
    assert VC["validar_mediana_da_peca"](item(), "x") == []  # análise antiga, sem anuncios, continua válida


def test_validar_card_confere_peca_sem_anuncio_e_verba_fora_da_lista():
    assert VC["validar_mediana_da_peca"](item(regra="sem_anuncio", custo_unitario=525.0), "x") == []
    assert VC["validar_mediana_da_peca"](item(regra="sem_anuncio", custo_unitario=250.0), "x")  # os 50% de uma rodada não valem mais
    grupo = {"rotulo": "Peças fora da lista", "regra": "fora_da_lista", "maximo_anual": 126512.9, "valor_anual": 132838.55}
    assert VC["validar_verba_fora_da_lista"]({"pecas_grupos": [grupo]}) == []
    assert VC["validar_verba_fora_da_lista"]({"pecas_grupos": [{**grupo, "valor_anual": 143257.67}]})  # a proporção variável do 6817
    assert VC["FRETE_PERDAS_PCT"] == cotacoes.FRETE_PERDAS_PCT  # o script e o validador usam o mesmo percentual
