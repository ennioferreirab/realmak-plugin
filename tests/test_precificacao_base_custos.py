"""Base de custos da skill precificar-proposta-exequibilidade: ingestão e consulta.

A planilha usada aqui é sintética, no mesmo layout da planilha de funcionários do grupo.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).parents[1] / "plugins/realmak/skills/precificar-proposta-exequibilidade/scripts"
EXEMPLO = SCRIPTS.parent / "assets/base-custos-exemplo.json"


def carregar(nome):
    spec = importlib.util.spec_from_file_location(nome, SCRIPTS / f"{nome}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def aba_pessoa(wb, titulo, nome, empresa, funcao, setor, salario, peric, encargos, custo):
    ws = wb.create_sheet(titulo)
    ws["A2"], ws["B2"], ws["C2"], ws["D2"], ws["E2"] = nome, empresa, funcao, setor, "Mecânica"
    ws["A3"] = "II – Mão-de-obra (VALOR EM MOEDA CORRENTE)"
    ws["A5"], ws["B5"] = "1.1 – Salário/Mês/Ano", salario
    for r, rot, v in [(8, "a) Adicional Gratificação", 0), (9, "b) Adicional de Insalubridade", 0),
                      (10, "c) Adicional de Periculosidade", peric), (11, "d) Adicional de hora Extra", 0)]:
        ws.cell(r, 1, rot)
        ws.cell(r, 2, v)
    ws["A15"] = "1.3 – Subtotal"
    ws["A22"], ws["B22"] = "INSS", 0.09
    ws["A23"], ws["B23"] = "Vale Refeição", 25
    ws["A24"], ws["B24"] = "Vale Transportes", 11
    grupo_a = encargos - 0.2322 - 0.045 - 0.02
    for ini, tot, rot, v in [(32, 42, "3.1 – Grupo “A”", grupo_a), (44, 53, "3.2 – Grupo “B”", 0.2322),
                             (55, 60, "3.3 – Grupo “C”", 0.045), (62, 64, "3.4 – Grupo “D”", 0.02),
                             (66, 68, "3.5 – Grupo “E”", 0)]:
        ws.cell(ini, 1, rot)
        ws.cell(tot, 1, "TOTAL:")
        ws.cell(tot, 2, v)
    ws["A70"], ws["B70"] = "VALOR DOS ENCARGOS SOCIAIS", encargos
    ws["A74"] = "IV. INSUMOS"
    ws["H29"] = custo
    ws["A101"], ws["B101"] = "VII. PREÇO HOMEM/MÊS", custo
    ws["A104"], ws["B104"] = "HORAS DE TRABALHO", 176


def planilha_sintetica(destino: Path) -> Path:
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    seg = wb.active
    seg.title = "MECÂNICA"
    for c, v in enumerate(["CEM POR CENTO", "LUCRO", "IMPOSTOS", "ADCIONAIS", "INDICE", None, "COBTVEL",
                           "KM/DIA", "V. LT"], 1):
        seg.cell(1, c, v)
    for c, v in enumerate([1, 0.1, 0.18, 0, 0.72, None, "ROTA1", 30, 6], 1):
        seg.cell(2, c, v)
    seg["A4"], seg["B4"], seg["C4"], seg["D4"] = "DESCRIÇAO", "QUANT", "VALOR", "TOTAL"
    seg["A5"], seg["D5"] = "FUNCIONARIOS", 100000
    seg["A11"], seg["B11"], seg["C11"], seg["D11"] = "COMBUSTIVEL", 1, 5000, 5000
    seg["A12"], seg["B12"], seg["C12"], seg["D12"] = "ESCRITORIO", 1, 4000, 4000
    seg["A13"], seg["B13"], seg["C13"], seg["D13"] = "REALMAK CSLL", 1, 700, 700

    fat = wb.create_sheet("Faturamento")
    for c, v in enumerate(["Empresa", "Vendedor", "Segmento", "Estado", "Cliente", "Valor Bruto",
                           "Impostos Retido", "Imposto"], 1):
        fat.cell(1, c, v)
    for r, (emp, aliq) in enumerate([("Realmak", 0.15), ("Realmak", 0.15), ("Aforça", 0.12),
                                     ("NortFort", 0.06)], 2):
        fat.cell(r, 1, emp)
        fat.cell(r, 6, 10000)
        fat.cell(r, 7, 0.05)
        fat.cell(r, 8, aliq)

    aba_pessoa(wb, "P1", "Pessoa Um", "Realmak", "Técnico", "Execução", 2000, 0.3, 0.40, 5000)
    aba_pessoa(wb, "P2", "Pessoa Dois", "Realmak", "Técnico ", "Execução", 2200, 0.3, 0.40, 5600)
    aba_pessoa(wb, "P3", "Pessoa Três", "Realmak", "Aux Téc", "Execução", 1500, 0.3, 0.40, 3800)
    aba_pessoa(wb, "P4", "Pessoa Quatro", "Aforça", "Técnico", "Execução", 1900, 0.3, 0.70, 6000)
    aba_pessoa(wb, "P5", "Pessoa Cinco", "Prestador de Serviços", "Eng Mecânico", "Engenharia", 0, 0, 0, 2500)
    aba_pessoa(wb, "P6", "Pessoa Seis", "Realmak", "Aux Adm", "Administração", 1800, 0, 0.40, 3500)
    aba_pessoa(wb, "A Pagar Ajudante", "A Pagar Ajudante", "Realmak", "Ajudante Geral", "Proposta",
               1600, 0.3, 0.40, 3400)
    aba_pessoa(wb, "Vazia", "NOME 1", None, None, "Execução", None, 0, 0, 0)
    wb.save(destino)
    return destino


@pytest.fixture
def base(tmp_path):
    pytest.importorskip("openpyxl")  # ingerir_custos importa openpyxl no topo
    ingerir = carregar("ingerir_custos")
    return ingerir.ingerir(planilha_sintetica(tmp_path / "func.xlsx"), "2026-01")


def test_km_por_litro_nasce_em_12_e_nao_regrava_o_que_a_base_ja_tem(base, tmp_path):
    assert base["parametros"]["km_por_litro"] == 12
    ingerir = carregar("ingerir_custos")
    ajustado = ingerir.ingerir(tmp_path / "func.xlsx", "2026-01", km_por_litro=11)
    assert ajustado["parametros"]["km_por_litro"] == 11


def test_tributos_e_encargos_por_empresa(base):
    emp = base["empresas"]
    assert emp["realmak"]["tributos"]["aliquota"] == 0.15
    assert emp["realmak"]["tributos"]["retencao_tipica"] == 0.05
    assert emp["aforca"]["tributos"]["aliquota"] == 0.12
    assert emp["nortfort"]["tributos"]["aliquota"] == 0.06
    assert emp["una"]["tributos"]["aliquota"] is None
    assert emp["realmak"]["encargos_sociais"]["total"] == 0.4
    assert emp["aforca"]["encargos_sociais"]["total"] == 0.7
    # Nortfort não tem CLT de execução: herda o padrão do grupo e avisa.
    assert "padrão do grupo" in emp["nortfort"]["encargos_sociais"]["origem"]
    assert any("UNA" in a and "alíquota" in a for a in base["alertas"])


def test_cargos_do_grupo_sem_nome_nem_administrativo(base):
    cargos = {c["cargo"]: c for c in base["cargos"]}
    assert cargos["Técnico de manutenção"]["salario_base"] == 2000  # mediana de 1900, 2000 e 2200
    assert cargos["Técnico de manutenção"]["periculosidade"] is True
    assert cargos["Técnico especializado"]["salario_base"] is None
    assert "Ajudante geral" not in cargos  # só existe como modelo de proposta
    assert "Engenheiro mecânico" not in cargos  # prestador não é cargo
    honorario = next(m for m in base["modelos_proposta"] if m.get("vinculo") == "prestador")
    assert (honorario["cargo"], honorario["custo_mensal"]) == ("Engenheiro mecânico", 2500)
    texto = json.dumps(base, ensure_ascii=False)
    for nome in ("Pessoa Um", "Pessoa Dois", "Pessoa Quatro", "Pessoa Seis"):
        assert nome not in texto


def test_markup_e_despesas_do_segmento(base):
    assert base["markup_referencia"][0] == {
        "segmento": "Mecânica", "aplica_a": "mão de obra e serviço", "lucro": 0.1, "impostos": 0.18, "adicionais": 0.0,
    }
    tipos = {d["item"]: d["tipo"] for d in base["despesas_mensais_empresa"]}
    assert tipos == {"COMBUSTIVEL": "despesa", "ESCRITORIO": "despesa", "REALMAK CSLL": "tributo pago"}
    assert base["parametros"]["preco_litro"] == 6


def test_cli_grava_json_e_planilha(tmp_path):
    pytest.importorskip("openpyxl")
    planilha = planilha_sintetica(tmp_path / "TODOS_FUNCIONARIOS_2026_JAN.xlsx")
    saida = tmp_path / "base"
    r = subprocess.run([sys.executable, str(SCRIPTS / "ingerir_custos.py"), str(planilha), str(saida)],
                       capture_output=True, text=True, check=True)
    assert "competência 2026-01" in r.stdout
    base = json.loads((saida / "base-custos.json").read_text(encoding="utf-8"))
    assert (base["versao"], base["competencia"]) == (2, "2026-01")
    from openpyxl import load_workbook

    load_workbook(saida / "base-custos.xlsx")


def consultar(*args):
    r = subprocess.run([sys.executable, str(SCRIPTS / "consultar_base.py"), str(EXEMPLO), *args],
                       capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def test_exemplo_e_ficticio_e_consultavel():
    base = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    assert base["fonte"]["arquivo"].startswith("EXEMPLO")
    out = consultar("--listar")
    assert "realmak" in out["empresas"]
    sem_salario = consultar("--empresa", "una", "--cargo", "Técnico especializado")["custos_mo"]
    assert sem_salario["salario_base"] is None and sem_salario["condicao"]


@pytest.mark.parametrize(("vinculo", "esperado"), [("clt", 4990.0), ("pj", 2400.0)])
def test_custo_recalculado_segue_a_conta_da_plataforma(vinculo, esperado):
    """Conta do dinheiro quando o salário muda: (salário + adicionais) × (1 + encargos) + VR e VT sem o desconto do
    empregado + uniforme; PJ é o valor mensal."""
    base = {
        "padroes_grupo": {"vr_dia": 31.0, "vt_dia": 11.0, "dias_uteis_mes": 21, "uniforme_mes": 32.0,
                          "desconto_vr_mes": 4.0, "desconto_vt_pct": 6.0, "periculosidade_pct": 30.0},
        "cargos": [{"cargo": "Técnico de manutenção", "salario_base": 1500.0, "vinculo": vinculo, "horas_mes": 160,
                    "adicionais": {"deslocamento": 20.0 if vinculo == "clt" else 0.0},
                    "periculosidade": vinculo == "clt", "insalubridade_grau": 0}],
        "empresas": {"realmak": {"nome": "Realmak", "encargos_sociais": {"total": 0.4}}},
        "custos_cargos": [],
    }
    mo = carregar("consultar_base").linha_custos_mo(base, "realmak", "Técnico de manutenção",
                                                    salario_piso=2000.0 if vinculo == "clt" else 2400.0)
    assert mo["custo_mensal"] == esperado


@pytest.mark.parametrize("piso", [2500.0, 1800.0])
def test_piso_exigido_so_sobe_o_salario_cadastrado(piso):
    """Piso exigido pelo edital vale quando é maior que o cadastrado; menor, fica o da empresa."""
    base = json.loads(EXEMPLO.read_text(encoding="utf-8"))
    consultar = carregar("consultar_base")
    cargo = next(c for c in base["cargos"] if c.get("salario_base"))
    normal = consultar.linha_custos_mo(base, "realmak", cargo["cargo"])
    com_piso = consultar.linha_custos_mo(base, "realmak", cargo["cargo"], salario_piso=piso)
    assert normal["salario_base"] == cargo["salario_base"]
    assert com_piso["salario_base"] == max(piso, cargo["salario_base"])
    assert com_piso["salario_e_piso"] == (piso > cargo["salario_base"])
    assert com_piso["salario_cadastrado"] == cargo["salario_base"]
    assert "salario_e_premissa" not in com_piso
    assert (com_piso["custo_mensal"] > normal["custo_mensal"]) == (piso > cargo["salario_base"])
