"""Cadastro prévio no portal da sessão: cálculo da data limite em dias úteis e recusa do validador.

Só o que tem risco real: prazo perdido por data errada ou por campo ausente (caso do card 6847, PE 10/2026 do RJ, SIGA).
"""

import copy
import json
import runpy
import subprocess
import sys
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SCRIPTS = RAIZ / "plugins/realmak/skills/analisar-edital/scripts"
VC = runpy.run_path(str(SCRIPTS / "validar_card.py"))
DU = runpy.run_path(str(SCRIPTS / "dias_uteis.py"))
EXEMPLO = RAIZ / "agentes/analisador-edital/referencias/card/exemplo-v3/analise"


def limite(partida, dias, **kw):
    return DU["calcular"](date.fromisoformat(partida), dias, kw.pop("sentido", -1), **kw)["data_limite"]


def test_6847_terceiro_dia_util_antes_das_propostas():
    assert limite("2026-12-18", 3) == "2026-12-15"
    saida = subprocess.run([sys.executable, str(SCRIPTS / "dias_uteis.py"), "--antes", "2026-12-18", "--dias", "3"],
                           capture_output=True, text=True, check=True)
    assert json.loads(saida.stdout)["data_limite"] == "2026-12-15"


def test_pula_fim_de_semana_e_feriado_nacional():
    assert limite("2026-12-14", 1) == "2026-12-11"  # segunda -> sexta anterior
    assert limite("2026-04-07", 3) == "2026-04-01"  # Sexta-feira Santa (3/4/2026) não conta
    assert limite("2026-11-23", 1) == "2026-11-19"  # 20/11 é feriado nacional desde 2024
    assert limite("2026-01-02", 1) == "2025-12-31"  # vira o ano pulando 1/1
    assert limite("2026-12-23", 2, sentido=1) == "2026-12-28"  # para frente: 24 (qui) e 28 (seg), sem 25/12 nem fim de semana


def test_feriado_local_e_facultativo_na_janela():
    assert limite("2026-12-18", 3, extras={date(2026, 12, 16)}) == "2026-12-14"
    assert limite("2026-12-18", 3, corridos=True) == "2026-12-15"
    carnaval = DU["calcular"](date(2027, 2, 10), 3, -1)
    assert carnaval["data_limite"] == "2027-02-05" and carnaval["facultativos_na_janela"] == ["2027-02-08", "2027-02-09"]


def edital_6847(**cad):
    edital = json.loads((EXEMPLO / "edital.json").read_text(encoding="utf-8"))
    edital["gerado_em"] = "2026-12-18T10:00"
    edital["cabecalho"]["portal_sessao"]["cadastro_previo"] = {
        "exige": True, "regra": "até o 3º dia útil anterior à data prevista para recebimento das propostas",
        "data_limite": "2026-12-15", "fonte": "Edital 2.1.1", "url_cadastro": "https://www.compras.rj.gov.br", **cad,
    }
    edital["prazos"].append({"prazo": "Cadastro no SIGA", "data": "2026-12-15", "fonte": "Edital 2.1.1", "observacao": "",
                             "grupo": "sessao", "momento": ""})
    edital["atencao"].append({"titulo": "Cadastro no SIGA até 15/12", "ponto": "Sem cadastro prévio no SIGA não participa.",
                              "gravidade": "alta", "fonte": "Edital 2.1.1", "o_que_fazer": "Conferir o cadastro da empresa no SIGA.",
                              "situacao": "aberto", "destino": {"tipo": "edital", "ref": ""}})
    return edital


def erros_cadastro(edital):
    return VC["validar_cadastro_previo"](edital)


def test_cadastro_exigido_completo_passa():
    assert erros_cadastro(edital_6847()) == []


def test_analise_nova_sem_cadastro_previo_e_recusada_e_antiga_segue_valida():
    nova = edital_6847()
    del nova["cabecalho"]["portal_sessao"]["cadastro_previo"]
    assert any("cadastro_previo obrigatório" in e for e in erros_cadastro(nova))
    antiga = copy.deepcopy(nova)
    antiga["gerado_em"] = "2026-12-17T21:00"
    assert erros_cadastro(antiga) == []


def test_data_limite_invalida_e_recusada_e_vazia_exige_explicacao():
    for ruim in ("15/12/2026", "2026-13-40", "20261215", "2026-12-15T10:00"):
        assert any("data_limite" in e for e in erros_cadastro(edital_6847(data_limite=ruim))), ruim
    assert erros_cadastro(edital_6847(data_limite="", regra="Edital não fixa a data das propostas")) == []
    assert any("regra" in e for e in erros_cadastro(edital_6847(data_limite="", regra="")))


def test_exige_true_pede_prazo_e_atencao_com_a_mesma_data():
    sem_prazo = edital_6847()
    sem_prazo["prazos"] = [p for p in sem_prazo["prazos"] if "Cadastro" not in p["prazo"]]
    assert any("prazos[]" in e for e in erros_cadastro(sem_prazo))
    outra_data = edital_6847(data_limite="2026-12-14")
    assert any("mesma data" in e for e in erros_cadastro(outra_data))
    sem_atencao = edital_6847()
    sem_atencao["atencao"] = [a for a in sem_atencao["atencao"] if "Cadastro" not in a["titulo"]]
    assert any("atencao[]" in e for e in erros_cadastro(sem_atencao))


def test_exige_false_e_url_invalida():
    nao = edital_6847(exige=False, data_limite="", regra="O edital não fixa prazo de cadastro.", url_cadastro="")
    assert erros_cadastro(nao) == []
    assert any("data_limite" in e for e in erros_cadastro(edital_6847(exige=False)))
    assert any("url_cadastro" in e for e in erros_cadastro(edital_6847(url_cadastro="javascript:alert(1)")))
    assert any("exige" in e for e in erros_cadastro(edital_6847(exige="sim")))


def test_exemplo_v3_continua_valido():
    edital = json.loads((EXEMPLO / "edital.json").read_text(encoding="utf-8"))
    assert VC["validar_edital_completo"](edital) + VC["validar_edital"](edital) == []
