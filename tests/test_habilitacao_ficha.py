"""Habilitação por ficha: chave desligada por padrão e contas de quantidade, validade e índices.

Só o que tem risco real: ligar o caminho novo sem querer, e conta errada de atestado (mínimo percentual,
mesmo contrato em atestado e CAT, quantidade não lida virando zero).
"""

import json
import runpy
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugins/realmak/skills/analisar-habilitacao"
MODO = runpy.run_path(str(SKILL / "scripts/modo_ficha.py"))
CALC = runpy.run_path(str(SKILL / "scripts/calcular_ficha.py"))


def test_padrao_do_repositorio_e_atual_e_nada_liga_sozinho(tmp_path):
    assert json.loads((SKILL / "modo-padrao.json").read_text())["modo"] == "atual"
    assert MODO["resolver"](tmp_path, {}) == {"modo": "atual", "origem": "padrao"}
    assert MODO["resolver"](None, {}) == {"modo": "atual", "origem": "padrao"}
    # valor inválido, JSON quebrado e padrão ausente valem "atual"
    (tmp_path / "habilitacao_modo.json").write_text("{quebrado")
    assert MODO["resolver"](tmp_path, {"REALMAK_HABILITACAO_MODO": "talvez"}, padrao=tmp_path / "nao-existe.json") == {
        "modo": "atual", "origem": "padrao_ausente"}
    (tmp_path / "habilitacao_modo.json").write_text(json.dumps({"modo": "FICHA"}))
    assert MODO["resolver"](tmp_path, {})["modo"] == "atual"


def test_chave_do_card_vale_mais_que_ambiente_e_ambiente_mais_que_padrao(tmp_path):
    assert MODO["resolver"](tmp_path, {"REALMAK_HABILITACAO_MODO": "ficha"}) == {"modo": "ficha", "origem": "ambiente"}
    (tmp_path / "habilitacao_modo.json").write_text(json.dumps({"modo": "ficha"}))
    assert MODO["resolver"](tmp_path, {}) == {"modo": "ficha", "origem": "card"}
    (tmp_path / "habilitacao_modo.json").write_text(json.dumps({"modo": "atual"}))
    assert MODO["resolver"](tmp_path, {"REALMAK_HABILITACAO_MODO": "ficha"}) == {"modo": "atual", "origem": "card"}


def linha(doc, tipo, qtd, contrato=None, status="verificado", unidade="un", periodo=None, **kw):
    return {"documento": doc, "contrato": contrato, "tipo": tipo, "quantidade": qtd, "unidade": unidade, "pagina": 1,
            "status": status, "periodo": periodo, **kw}


def calcular(exigencia, linhas):
    return CALC["quantidade"](exigencia, linhas)


def test_minimo_percentual_arredonda_para_cima_em_unidades():
    assert CALC["requerido"]({"percentual": 50, "base": 352, "unidade": "un"}) == 176
    assert CALC["requerido"]({"percentual": 50, "base": 27, "unidade": "un"}) == 14  # 13,5
    assert CALC["requerido"]({"percentual": 50, "base": 27, "unidade": "tr"}) == 13.5
    assert CALC["requerido"]({"minimo": 120, "percentual": 50, "base": 10}) == 120
    assert CALC["requerido"]({"tipos": ["split"]}) is None


def test_mesmo_contrato_em_atestado_e_cat_conta_uma_vez():
    ex = {"id": "x", "tipos": ["split", "janela"], "unidade": "un", "percentual": 50, "base": 352}
    r = calcular(ex, [linha("cat", "janela", 83, "INSS"), linha("cat", "split", 50, "INSS"),
                      linha("atestado", "split", 50, "INSS"), linha("a2", "split", 60, "OUTRO")])
    assert r["provado"] == 193 and r["requerido"] == 176 and r["resultado"] == "atende"
    assert len(r["descartadas"]) == 1 and "uma vez" in r["descartadas"][0]["motivo"]


def test_quantidade_nao_lida_nunca_vira_zero_nem_atende():
    ex = {"id": "x", "tipos": ["chiller"], "unidade": "un", "minimo": 2}
    r = calcular(ex, [linha("a", "chiller", None, "C1", status="não lido"), linha("b", "chiller", 1, "C2")])
    assert r["provado"] == 1 and r["resultado"] == "indeterminado" and r["nao_lidos"][0]["documento"] == "a"
    assert calcular(ex, [linha("b", "chiller", 1, "C2")])["resultado"] == "parcial"
    assert calcular(ex, [])["resultado"] == "nao_provado"


def test_unidade_diferente_e_outro_titular_nao_contam():
    ex = {"id": "x", "tipos": ["split"], "unidade": "un", "minimo": 10}
    r = calcular(ex, [linha("a", "split", 200, "C1", unidade="btu"), linha("b", "split", 200, "C2", titular_ok=False)])
    assert r["provado"] == 0 and len(r["descartadas"]) == 2 and r["resultado"] == "nao_provado"


def test_periodos_sobrepostos_contam_uma_vez():
    ex = {"id": "x", "tipos": ["split"], "unidade": "un", "minimo": 1, "periodo_minimo_meses": 24}
    r = calcular(ex, [linha("a", "split", 5, "C1", periodo={"inicio": "2020-01-01", "fim": "2021-01-01"}),
                      linha("b", "split", 5, "C2", periodo={"inicio": "2020-06-01", "fim": "2021-03-01"})])
    assert r["meses"] < 15 and r["meses_ok"] is False and r["resultado"] == "parcial"
    r = calcular(ex, [linha("a", "split", 5, "C1", periodo={"inicio": "2020-01-01", "fim": "2021-01-01"}),
                      linha("b", "split", 5, "C2", periodo={"inicio": "2022-01-01", "fim": "2023-02-01"})])
    assert r["meses_ok"] is True and r["resultado"] == "atende"


def test_certidoes_na_data_da_sessao():
    saida = CALC["certidoes"]({"sessao": "2026-12-22", "linhas": [
        {"chave": "fgts", "validade": "2026-12-10", "emitivel_na_hora": True},
        {"chave": "cndt", "validade": "2027-01-10", "emitivel_na_hora": True},
        {"chave": "estadual", "validade": "2026-12-10", "emitivel_na_hora": False},
        {"chave": "falencia", "validade": None, "emitivel_na_hora": True}]})["linhas"]
    assert [(x["situacao"], x["acao"]) for x in saida] == [
        ("vence_antes_da_sessao", "emitir"), ("vigente", "nenhuma"), ("vencida_nao_emitivel_na_hora", "providenciar"),
        ("validade_nao_lida", "verificar")]


def test_indices_acima_de_1_nao_aceita_igual_a_1():
    b = {"exercicio": 2025, "ativo_circulante": 200, "passivo_circulante": 100, "realizavel_lp": 0, "exigivel_lp": 100, "ativo_total": 400}
    r = CALC["indices"]({"operador": ">", "balancos": [b]})["balancos"][0]
    assert r["indices"]["lc"]["valor"] == 2 and r["indices"]["lc"]["ok"] is True
    assert r["indices"]["lg"]["valor"] == 1 and r["indices"]["lg"]["ok"] is False  # LG = 200/200
    assert r["indices"]["sg"]["valor"] == 2 and r["indices_ok"] is False
    assert CALC["indices"]({"operador": ">=", "balancos": [b]})["balancos"][0]["indices_ok"] is True


def test_faixa_de_capacidade_filtra_e_converte_tr_em_btu():
    ex = {"id": "x", "tipos": ["self_contained", "chiller"], "unidade": "un", "minimo": 2, "capacidade": {"min": 5, "max": 20, "unidade": "tr"}}
    r = calcular(ex, [
        linha("a", "self_contained", 13, "C1", capacidade={"valor": 120000, "unidade": "BTU/h"}),  # 10 TR: conta
        linha("b", "chiller", 5, "C2", capacidade={"valor": 85, "unidade": "TR"}),  # fora da faixa
        linha("c", "self_contained", 4, "C3"),  # sem capacidade lida: não confirma
    ])
    assert r["provado"] == 13 and r["resultado"] == "atende"
    assert r["descartadas"][0]["documento"] == "b" and "fora da faixa" in r["descartadas"][0]["motivo"]
    assert r["nao_lidos"][0]["documento"] == "c"


def test_status_ausente_com_numero_vale_verificado():
    ex = {"id": "x", "tipos": ["split"], "unidade": "un", "minimo": 5}
    sem_status = {k: v for k, v in linha("a", "split", 6, "C1").items() if k != "status"}
    assert calcular(ex, [sem_status])["resultado"] == "atende"


def test_capacidades_diferentes_do_mesmo_contrato_somam_e_a_copia_nao():
    ex = {"id": "x", "tipos": ["split"], "unidade": "un", "minimo": 100}
    cap = lambda v: {"valor": v, "unidade": "BTU/h"}  # noqa: E731
    r = calcular(ex, [linha("atestado", "split", 60, "C1", capacidade=cap(12000)), linha("atestado", "split", 40, "C1", capacidade=cap(18000)),
                      linha("cat", "split", 60, "C1", capacidade=cap(12000))])
    assert r["provado"] == 100 and r["resultado"] == "atende" and len(r["descartadas"]) == 1


def test_linha_de_equivalencia_duvidosa_nao_conta_e_deixa_parcial():
    """Caso 6822/Nortfort: 27 + 104 = 131 TR de VRF contra 132,35; só com o "split VRF" do DAPRON (91,66) passa de 222 TR."""
    ex = {"id": "hab-013", "tipos": ["vrf"], "unidade": "tr", "minimo": 132.35}
    linhas = [linha("dgp", "vrf", 27, "C1", unidade="tr"), linha("dgp", "vrf", 104, "C1", unidade="tr", capacidade={"valor": 104, "unidade": "TR"}),
              linha("dgp", "vrf", 91.66, "C1", unidade="tr", capacidade={"valor": 91.66, "unidade": "TR"}, duvida=True, motivo_duvida="split VRF")]
    r = calcular(ex, linhas)
    assert r["provado"] == 131 and r["resultado"] == "parcial" and r["fecha_so_com_duvida"] is True and r["com_duvida"][0]["quantidade"] == 91.66
    firme = [dict(x) for x in linhas]
    firme[2].pop("duvida")
    assert calcular(ex, firme)["resultado"] == "atende"


def test_cobertura_pede_linha_de_cada_exigencia_e_avisa_declaracao_sem_linha():
    cob = runpy.run_path(str(SKILL / "scripts/conferir_cobertura.py"))["conferir"]
    edital = {"habilitacao": [{"id": "hab-001", "rotulo": "Ato"}, {"id": "hab-002", "rotulo": "CNPJ"}, {"id": "hab-003", "rotulo": "FGTS"}],
              "declaracoes": [{"declaracao": "Declaração de ciência da LGPD (Anexo X)", "fonte": "Edital Anexo X (p. 115)"}]}
    parcial = {"empresas": [{"exigencias": [{"id": "hab-001-01", "rotulo": "Ato constitutivo"}, {"id": "hab-001-02", "rotulo": "Procuração"},
                                              {"id": "hab-003", "rotulo": "FGTS"}]}]}
    erros, avisos = cob(edital, parcial)
    assert len(erros) == 1 and "hab-002" in erros[0] and len(avisos) == 1 and "LGPD" in avisos[0]
    parcial["empresas"][0]["exigencias"] += [{"id": "hab-002", "rotulo": "CNPJ"},
                                             {"id": "hab-020", "rotulo": "Declaração de ciência da LGPD", "fonte": "Edital Anexo X (p. 115)"}]
    assert cob(edital, parcial) == ([], [])
