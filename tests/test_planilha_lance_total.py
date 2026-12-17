"""Lance com a verba de peças dentro (TR 9.6 e 9.7 do 6817, números reduzidos e fictícios): o sistema do órgão recebe serviços + verba ÷ meses."""

import copy
import json
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

SKILL = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/precificar-proposta-exequibilidade"
sys.path.insert(0, str(SKILL / "scripts"))

import conferir_planilha  # noqa: E402
import preencher_planilha  # noqa: E402
from xl_calc import Calculo  # noqa: E402

OPERACAO = {chave: {"mensal": 0, "fonte": "Não se aplica: exemplo"} for chave in (
    "pecas", "cmms", "deslocamentos", "ferramentas", "ensaios", "epis", "garantias", "treinamentos", "residuos", "subcontratacao",
    "comunicacao", "mobilizacao", "capital_giro", "bases", "plantao", "consumiveis", "instalacao", "outro")}
SERVICOS, VERBA, CUSTO_PECAS, TRIB, TRIB_PECAS, MINIMA = 117337.03, 632564.51, 722460.0, 0.225, 0.2854, 0.05
LANCE_SISTEMA = 170050.74  # (serviços × 12 + verba) ÷ 12
V = VERBA / 12


def dados_6817(**mudancas):
    dados = {
        "premissas": {"vigencia_meses": 12, "preco_mensal": LANCE_SISTEMA, "teto_mensal": 199715.44, "tributos": TRIB, "margem_minima": MINIMA, "parque_total": 20,
                      "contratante": "Órgão de exemplo", "edital": "PE 10/2026", "uasg_orgao": "UASG 120039", "data_proposta": "2026-12-17",
                      "lance_inclui_pecas": True, "verba_pecas_sob_demanda": VERBA, "verba_pecas_custo": CUSTO_PECAS, "verba_pecas_tributos": TRIB_PECAS},
        "equipamentos": [["1", "Split", 20, 180, 1, "Horas", "Alta", "Equipamento"], ["1", "Split: anual", 20, 365, 2, "Horas", "Alta", "Rotina"]],
        "mao_de_obra": [["Técnico", 1, 64607.36, 0, 0, "Exemplo"]],
        "operacao": OPERACAO,
    }
    return {**dados, **mudancas}


def gerar(dados, tmp_path, nome="proposta-teste.xlsx"):
    resultado = preencher_planilha.preencher(dados, tmp_path / nome)
    return resultado, json.loads(resultado["modelo"].read_text(encoding="utf-8"))


def celula(modelo, nome):
    aba, cel = [x.strip("'") for x in modelo["nomes"][nome].replace("$", "").split("!")]
    return aba, cel


def test_lance_teto_e_margem_sao_os_do_sistema_e_servicos_ficam_de_detalhe(tmp_path):
    resultado, modelo = gerar(dados_6817(), tmp_path)
    v = modelo["valores"]
    assert modelo["inclui_pecas"] is True
    assert v["lance"] == pytest.approx(LANCE_SISTEMA) and v["teto"] == pytest.approx(199715.44)
    assert v["lance.srv"] == pytest.approx(SERVICOS, abs=0.01) and v["verba.m"] == pytest.approx(V)
    lucro_servicos = SERVICOS * (1 - TRIB) - 64607.36
    lucro_total = lucro_servicos + V * (1 - TRIB_PECAS) - CUSTO_PECAS / 12
    assert v["lucro.srv"] == pytest.approx(lucro_servicos, abs=0.05)
    assert v["lucro"] == pytest.approx(lucro_total, abs=0.05)
    assert v["margem"] == pytest.approx(lucro_total / LANCE_SISTEMA, abs=1e-5) and v["margem"] < MINIMA  # a margem do total, não a dos serviços
    assert v["margem.srv"] == pytest.approx(lucro_servicos / SERVICOS, abs=1e-4) and v["margem.srv"] > 0.2
    assert v["custo.sis"] == pytest.approx(64607.36 + CUSTO_PECAS / 12)
    assert v["trib.sis"] / v["lance"] == pytest.approx((SERVICOS * TRIB + V * TRIB_PECAS) / LANCE_SISTEMA, abs=1e-5)
    # um só limite de preço mínimo do edital, sobre o teto total
    assert v["lim.sis"] == pytest.approx(0.5 * 199715.44)
    assert modelo["valores"]["chk.erros"] == 0
    # a entrada do painel é o lance total
    assert next(e for e in modelo["entradas"] if e["nome"] == "lance.sis")["valor"] == pytest.approx(LANCE_SISTEMA)


def test_piso_do_sistema_atinge_a_margem_minima_e_um_centavo_abaixo_nao(tmp_path):
    _, modelo = gerar(dados_6817(), tmp_path)
    piso = modelo["valores"]["piso"]
    calc = Calculo(modelo["abas"])
    entrada = next(e for e in modelo["entradas"] if e["nome"] == "lance.sis")
    ref_margem = celula(modelo, "margem")
    calc.muda(entrada["aba"], entrada["celula"], piso)
    assert calc.valor(*ref_margem) >= MINIMA - 1e-7  # o preço dos serviços é em centavos
    calc.muda(entrada["aba"], entrada["celula"], round(piso - 0.01, 2))
    assert calc.valor(*ref_margem) < MINIMA
    assert piso > modelo["valores"]["zero"]


def test_cenario_pecas_mexe_na_margem_e_nao_dao_mais_o_mesmo_resultado(tmp_path):
    _, modelo = gerar(dados_6817(), tmp_path)
    margens = {c["nome"]: c["margem"] for c in modelo["cenarios"]}
    assert margens["Difícil"] < margens["Como está"] < margens["Favorável"]
    assert margens["Como está"] == pytest.approx(modelo["valores"]["margem"], abs=1e-9)
    assert all(c["lance"] == pytest.approx(LANCE_SISTEMA) for c in modelo["cenarios"])
    rotulos = [s["rotulo"] for s in modelo["sensibilidade"]]
    assert "Custo das peças da verba 20% mais caro" in rotulos and "Nenhuma peça da verba usada" in rotulos


def test_conferencia_compara_os_totais_do_card_e_recusa_card_so_de_servicos(tmp_path):
    resultado, modelo = gerar(dados_6817(), tmp_path)
    v = modelo["valores"]
    card = {"lance_inclui_pecas": True, "empresa_precificada": None, "preco_mensal": LANCE_SISTEMA, "custo_mensal": v["custo.sis"],
            "tributos_pct": v["trib.sis"] / v["lance"] * 100, "margem_pct": v["margem"] * 100, "piso_sugerido": v["piso"], "preco_global": round(v["lance"] * 12, 2),
            "servicos": {"preco_mensal": SERVICOS, "custo_mensal": 64607.36}, "pecas_no_lance": {"preco_mensal": round(V, 2), "custo_mensal": round(CUSTO_PECAS / 12, 2)}}
    r = conferir_planilha.conferir(resultado["planilha"], card, resultado["proposta"])
    assert r["estado"] in ("conferida", "pendente") and not [c for c in r["card"] if c["ok"] is False], r["card"]
    card_antigo = {**card, "preco_mensal": SERVICOS}  # o card ainda mostra só os serviços
    r = conferir_planilha.conferir(resultado["planilha"], card_antigo, resultado["proposta"])
    assert r["estado"] == "divergente" and any(c["campo"] == "preco_mensal" and c["ok"] is False for c in r["card"])


def test_sem_verba_o_modo_nao_liga(tmp_path):
    dados = dados_6817()
    del dados["premissas"]["verba_pecas_sob_demanda"]
    with pytest.raises(ValueError, match="verba_pecas_sob_demanda"):
        gerar(dados, tmp_path)


# ---------------------------------------------------------------- proposta para o órgão: todos os itens
def itens_edital():
    return [["1", "Preventiva e corretiva dos aparelhos", "mês", 12, None, SERVICOS, "lance"],
            ["2", "Verba de peças por demanda", "ano", 1, None, VERBA, "verba"]]


def test_proposta_do_orgao_lista_todos_os_itens_sem_uasg_repetida_nem_data_de_sistema(tmp_path):
    dados = dados_6817(itens_edital=itens_edital(), proposta={"observacoes": "Preço válido em 2026-12-17.", "preco": "Itens 1 e 2"})
    resultado, modelo = gerar(dados, tmp_path)
    ws = load_workbook(resultado["proposta"], data_only=True)["Proposta Comercial"]
    linhas = [[c.value for c in linha] for linha in ws.iter_rows()]
    texto = " | ".join(str(c) for linha in linhas for c in linha if c is not None)
    assert "UASG UASG" not in texto and "UASG 120039" in texto
    assert "17/12/2026" in texto and "2026-12-17" not in texto
    itens = [linha for linha in linhas if linha[0] and str(linha[0]).startswith(("1. ", "2. "))]
    assert len(itens) == 2 and itens[0][2] == pytest.approx(SERVICOS, abs=0.01) and itens[1][3] == pytest.approx(VERBA)
    total = next(linha for linha in linhas if linha[0] == "Total da proposta")
    assert total[3] == pytest.approx(LANCE_SISTEMA * 12, abs=0.1)
    assert modelo["valores"]["chk.erros"] == 0
    assert conferir_planilha.conferir_proposta(resultado["proposta"]) == []


def test_proposta_do_orgao_recusa_texto_de_estrategia(tmp_path):
    dados = dados_6817(proposta={"observacoes": "Desconto de 20% nos itens 1 a 34 (unitário arredondado para baixo)."})
    resultado, _ = gerar(copy.deepcopy(dados), tmp_path)
    achados = conferir_planilha.conferir_proposta(resultado["proposta"])
    assert achados and "dado interno" in achados[0]
