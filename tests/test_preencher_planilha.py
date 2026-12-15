import hashlib
import json
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook

SKILL = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/precificar-proposta-exequibilidade"
SCRIPT = SKILL / "scripts/preencher_planilha.py"
MODELO = SKILL / "assets/Modelo_Proposta_Comercial_Exequibilidade_Manutencao.xlsx"


OPERACAO = {chave: {"mensal": 0, "fonte": "Não se aplica: exemplo"} for chave in (
    "cmms", "deslocamentos", "ferramentas", "ensaios", "epis", "garantias", "treinamentos", "residuos", "subcontratacao",
    "comunicacao", "mobilizacao", "capital_giro", "bases", "plantao", "consumiveis", "instalacao", "outro")}


def base(**mudancas):
    """Dois equipamentos de 10 unidades com duas visitas cada um, uma corretiva e dois itens de preço."""
    dados = {
        "premissas": {"vigencia_meses": 12, "preco_mensal": 1000, "parque_total": 20},
        "equipamentos": [
            ["1", "Split", 10, 180, 1, "Horas", "Alta", "Equipamento"],
            ["1", "Split: anual", 10, 365, 2, "Horas", "Alta", "Rotina"],
            ["2", "Chiller", 10, 30, 1, "Horas", "Alta", "Equipamento"],
            ["Corretivas", "Split", 7, 365, 3, "Horas", "Alta", "Serviço"],
        ],
        "operacao": {**OPERACAO, "pecas": {"mensal": 10, "fonte": "Cotação"}},
        "itens_edital": [["1", "Split", "un", 10, 700, 600], ["2", "Chiller", "un", 10, None, 600]],
    }
    return {**dados, **mudancas}


def executar(dados, tmp_path):
    entrada = tmp_path / "dados.json"
    saida = tmp_path / "proposta.xlsx"
    entrada.write_text(json.dumps(dados), encoding="utf-8")
    processo = subprocess.run([sys.executable, str(SCRIPT), str(entrada), str(saida)], capture_output=True, text=True)
    return processo, saida


def test_preenche_modelo_real_e_preserva_formulas(tmp_path):
    original = hashlib.sha256(MODELO.read_bytes()).hexdigest()
    proc, saida = executar({
        "premissas": {"edital": "PE 10/2026", "vigencia_meses": 12, "preco_mensal": 7200,
                      "tributos": {"valor": 0.15, "fonte": "Base fictícia"}, "parque_total": 10},
        "equipamentos": [["Item 1", "Bomba", 10, 90, 45, "Minutos", "Alta", "Equipamento"]],
        "mao_de_obra": [["Técnico", 0.5, 4500, 0.65, 650, "Rateio"]],
        "pecas": [["Kit preventivo", 4, 120, "Incluído", 1, "7 dias"]],
        "operacao": {**OPERACAO, "deslocamentos": {"mensal": 500, "fonte": "Premissa"}},
        "fontes": [["=documento", "Inventário", "p. 3", "Equipamentos", None, None]],
        "proposta": {"pecas": "Kit preventivo incluído"},
    }, tmp_path)
    assert proc.returncode == 0, proc.stderr
    assert hashlib.sha256(MODELO.read_bytes()).hexdigest() == original
    modelo, preenchido = load_workbook(MODELO), load_workbook(saida)
    assert preenchido.sheetnames == modelo.sheetnames
    for aba in modelo:
        for linha in aba.iter_rows():
            for celula in linha:
                if celula.data_type == "f":
                    assert preenchido[aba.title][celula.coordinate].value == celula.value
    assert preenchido["Premissas"]["B15"].value == 7200
    assert preenchido["Premissas"]["B17"].value == 0.15
    assert preenchido["Premissas"]["E17"].value == "Base fictícia"
    assert preenchido["Equipamentos"]["B5"].value == "Bomba"
    assert preenchido["Custos MO"]["C5"].value == 4500
    assert preenchido["Custos Operacionais"]["B5"].value == "='Peças Preventiva'!E56"
    assert preenchido["Custos Operacionais"]["B7"].value == 500
    assert preenchido["Proposta Comercial"]["B17"].value == "Kit preventivo incluído"
    assert preenchido["Fontes"]["A5"].value == "=documento"
    assert preenchido["Fontes"]["A5"].data_type == "s"
    assert preenchido.calculation.fullCalcOnLoad


def test_recusa_excedentes_sem_gerar_saida(tmp_path):
    proc, saida = executar({"equipamentos": [None] * 101}, tmp_path)
    assert proc.returncode == 2 and "até 100 linhas" in proc.stderr
    assert not saida.exists()


def test_recusa_dupla_contagem_de_pecas(tmp_path):
    proc, saida = executar({
        "pecas": [["Kit preventivo", 4, 120, "Incluído", 1, "7 dias"]],
        "operacao": {"pecas": {"mensal": 40}},
    }, tmp_path)
    assert proc.returncode == 2 and "custo mensal de peças vem da reserva" in proc.stderr
    assert not saida.exists()


def test_recusa_quantidade_custo_ou_item_que_nao_fecha_com_o_edital(tmp_path):
    assert executar(base(), tmp_path)[0].returncode == 0
    (tmp_path / "proposta.xlsx").unlink()
    dados = base()
    somado_por_rotina = [linha[:7] + ["Equipamento"] for linha in dados["equipamentos"]]
    sem_bases = {k: v for k, v in dados["operacao"].items() if k != "bases"}
    casos = {
        "item repetido como Equipamento": base(equipamentos=somado_por_rotina),
        "somam 10, mas o edital tem 20": base(equipamentos=dados["equipamentos"][:2]),
        "falta valor ou motivo em bases": base(operacao=sem_bases),
        "administração da empresa fica fora do preço": base(premissas={**dados["premissas"], "administracao": 0.1}),
        "acima do máximo": base(itens_edital=[["1", "Split", "un", 10, 700, 701], ["2", "Chiller", "un", 10, None, 499]]),
        "mas o valor global é 12000.00": base(itens_edital=dados["itens_edital"][:1]),
    }
    for mensagem, errado in casos.items():
        proc, saida = executar(errado, tmp_path)
        assert proc.returncode == 2 and mensagem in proc.stderr, (mensagem, proc.stderr)
        assert not saida.exists()
