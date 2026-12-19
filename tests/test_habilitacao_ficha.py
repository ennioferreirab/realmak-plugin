"""Habilitação por ficha: seleção do modo e contas de quantidade, validade e índices.

Só o que tem risco real: ignorar uma exceção de card, e conta errada de atestado (mínimo percentual,
mesmo contrato em atestado e CAT, quantidade não lida virando zero).
"""

import json
import runpy
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugins/realmak/skills/analisar-habilitacao"
MODO = runpy.run_path(str(SKILL / "scripts/modo_ficha.py"))
CALC = runpy.run_path(str(SKILL / "scripts/calcular_ficha.py"))


def test_ficha_por_padrao_e_recuo_sem_configuracao_valida(tmp_path):
    assert json.loads((SKILL / "modo-padrao.json").read_text())["modo"] == "ficha"
    assert MODO["resolver"](tmp_path, {}) == {"modo": "ficha", "origem": "padrao"}
    assert MODO["resolver"](None, {}) == {"modo": "ficha", "origem": "padrao"}
    # Sem configuração válida em nenhuma camada, recua para o caminho anterior.
    (tmp_path / "habilitacao_modo.json").write_text("{quebrado")
    assert MODO["resolver"](tmp_path, {"REALMAK_HABILITACAO_MODO": "talvez"}, padrao=tmp_path / "nao-existe.json") == {
        "modo": "atual", "origem": "padrao_ausente"}
    (tmp_path / "habilitacao_modo.json").write_text(json.dumps({"modo": "FICHA"}))
    assert MODO["resolver"](tmp_path, {}) == {"modo": "ficha", "origem": "padrao"}


def test_chave_do_card_vale_mais_que_ambiente_e_ambiente_mais_que_padrao(tmp_path):
    assert MODO["resolver"](tmp_path, {"REALMAK_HABILITACAO_MODO": "atual"}) == {"modo": "atual", "origem": "ambiente"}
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


# --- montagem da parcial pelo script e regra de cautela (ciclo 2) ---

MONTAR = runpy.run_path(str(SKILL / "scripts/montar_habilitacao.py"))
CAUTELA = runpy.run_path(str(SKILL / "scripts/cautela.py"))
COBERTURA = runpy.run_path(str(SKILL / "scripts/conferir_cobertura.py"))


def _pasta(tmp_path, linhas, calculos=None, revisao=None):
    edital = {"habilitacao": [
        {"id": "hab-001", "rotulo": "Certidão do FGTS", "grupo": "fiscal", "exigencia": "Certificado de regularidade do FGTS.",
         "fonte": "Edital Anexo II 1.3 (p. 83)"},
        {"id": "hab-002", "rotulo": "Sem registro no Cadin", "grupo": "juridica", "exigencia": "Comprovante de que não consta no Cadin.",
         "fonte": "Edital 9.7 (p. 30)"},
        {"id": "hab-003", "rotulo": "Atestado de refrigeração", "grupo": "tecnica", "exigencia": "Atestados com 94 aparelhos, com CAT ou ART.",
         "fonte": "TR 14.2.2.1 (p. 49)"},
        {"id": "hab-004", "rotulo": "Escritório a até 50 km", "grupo": "tecnica",
         "exigencia": "Declaração de que possui ou instalará escritório a até 50 km.", "fonte": "Edital 5.4.1 (p. 12)"},
        {"id": "hab-005", "rotulo": "Registro no CREA-SP", "grupo": "tecnica", "exigencia": "Registro da empresa no CREA-SP.",
         "fonte": "TR 8.5.1.3 (p. 40)"},
        {"id": "hab-006", "rotulo": "Cursos de NR", "grupo": "tecnica", "exigencia": "Certificados de NR-12 e NR-15 da equipe.",
         "fonte": "TR 9.3.1 (p. 44)"},
    ], "declaracoes": [{"declaracao": "Declaração do art. 7º da Constituição", "tipo": "padrao", "fonte": "Anexo V (p. 89)"}], "atencao": []}
    agente = tmp_path / "agente"
    (agente / "analise").mkdir(parents=True)
    (agente / "analise/edital.json").write_text(json.dumps(edital))
    dados = agente / "fontes/habilitacao/realmak"
    dados.mkdir(parents=True)
    (dados / "comparacao.json").write_text(json.dumps({"empresa": "realmak", "data": "2026-12-15", "linhas": linhas}))
    (dados / "calculos.json").write_text(json.dumps(calculos or {}))
    (dados / "downloads.json").write_text(json.dumps({"exigencias": [{"candidatos": [
        {"id": "doc-fgts", "url": "/brain/abrir/Realmak/aaa"}, {"id": "doc-at", "url": "/brain/abrir/Realmak/bbb"}]}]}))
    if revisao:
        (dados / "revisao.json").write_text(json.dumps(revisao))
    return agente


LINHAS = [
    {"id": "hab-001", "resultado": "so_emitir", "documento": "doc-fgts", "pagina": 1, "validade": "2026-12-09",
     "valor": "FGTS vence em 09/12/2026, antes da sessão; emite pela internet.", "documento_nome": "Certificado do FGTS"},
    {"id": "hab-002", "resultado": "so_emitir", "valor": "Sanções regulares em 22/09/2026; Cadin a consultar antes da assinatura.",
     "pendencia": {"tipo": "consultar", "o_que": "Consultar o Cadin antes da assinatura.", "onde": "Banco Central"}},
    {"id": "hab-003", "resultado": "atende", "documento": "doc-at", "pagina": 1, "valor": "Atestados com CAT somam 21 aparelhos.", "abrir": True},
    {"id": "hab-004", "resultado": "so_emitir", "valor": "Sem escritório no Rio; a declaração promete instalar em até 60 dias da vigência."},
    {"id": "hab-005", "resultado": "so_emitir", "documento": "doc-at", "pagina": 2,
     "valor": "Registro só no CREA-DF; o visto do CREA-SP é pedido depois da assinatura, em 60 dias."},
    {"id": "hab-006", "resultado": "nao_responde", "valor": "Certificados de NR-12 e NR-15 não aparecem na ficha."},
    {"id": "decl-01", "resultado": "declaracao", "valor": "Modelo do edital; a empresa assina."},
]
CALCULOS = {"quantidades": {"calculos": [{"id": "hab-003", "unidade": "un", "requerido": 94, "provado": 21, "resultado": "parcial"}]}}


def test_montagem_uma_linha_por_linha_da_pesquisa_e_cautela_nos_casos_reais(tmp_path):
    agente = _pasta(tmp_path, LINHAS, CALCULOS)
    parcial, _, erros, _ = MONTAR["montar"](agente, "realmak")
    por_id = {x["id"]: x for x in parcial["empresas"][0]["exigencias"]}
    assert list(por_id) == [lin["id"] for lin in LINHAS]  # nenhuma linha some nem se funde
    # certidão que vence antes da sessão: emitir pela internet, continua atende (rotina)
    assert por_id["hab-001"]["situacao"] == "atende" and por_id["hab-001"]["nivel"] == "rotina"
    assert por_id["hab-001"]["acao"]["tipo"] == "emitir" and "Certificado do FGTS /brain/abrir/Realmak/aaa" in por_id["hab-001"]["prova"]
    # Cadin a consultar (6817 hab-017): a consulta ainda não foi feita
    assert por_id["hab-002"]["situacao"] == "verificar"
    # quantidade vem do script: 21 de 94 nunca é atende e nesta técnica inabilita
    assert por_id["hab-003"]["situacao"] == "parcial" and por_id["hab-003"]["nivel"] == "inabilita"
    assert "21 de 94" in por_id["hab-003"]["motivo"]
    # declaração que promete escritório depois (6817 hab-013) e visto do CREA-SP depois da assinatura (7724 hab-023)
    assert por_id["hab-004"]["situacao"] == "parcial"
    assert por_id["hab-005"]["situacao"] == "parcial" and "visto" in por_id["hab-005"]["motivo"].lower()
    # a ficha não responde (NR-12 e NR-15, 6817 hab-021): nunca atende
    assert por_id["hab-006"]["situacao"] == "verificar"
    # declaração-modelo a assinar segue atende com rotina
    assert por_id["decl-01"]["situacao"] == "atende" and por_id["decl-01"]["grupo_aviso"] == "declaracoes"
    assert not [e for e in erros if "cautela" in e or "sumiu" in e or "falta a linha" in e]


def test_revisao_so_restringe_e_subir_nao_responde_exige_prova_do_original(tmp_path):
    revisao = {"linhas": {"hab-003": {"situacao": "atende"}, "hab-006": {"situacao": "atende"},
                          "hab-002": {"situacao": "atende"}}}
    agente = _pasta(tmp_path, LINHAS, CALCULOS, revisao)
    parcial, *_ = MONTAR["montar"](agente, "realmak")
    por_id = {x["id"]: x["situacao"] for x in parcial["empresas"][0]["exigencias"]}
    assert por_id["hab-003"] == "parcial" and por_id["hab-006"] == "verificar" and por_id["hab-002"] == "verificar"
    revisao["linhas"]["hab-006"]["prova_original"] = {"documento": "doc-at", "pagina": 3}
    agente = _pasta(tmp_path / "b", LINHAS, CALCULOS, revisao)
    parcial, *_ = MONTAR["montar"](agente, "realmak")
    assert {x["id"]: x["situacao"] for x in parcial["empresas"][0]["exigencias"]}["hab-006"] == "atende"
    # revisão que restringe vale
    agente = _pasta(tmp_path / "c", LINHAS, CALCULOS, {"linhas": {"hab-001": {"situacao": "parcial", "motivo": "Conferir a validade."}}})
    parcial, *_ = MONTAR["montar"](agente, "realmak")
    assert {x["id"]: x["situacao"] for x in parcial["empresas"][0]["exigencias"]}["hab-001"] == "parcial"


def test_cautela_acha_atende_com_pendencia_no_arquivo_final_e_nao_pega_certidao_nem_prazo_de_experiencia():
    casos = {
        "sem escritório; instalará em até 60 dias da vigência": "condicionada",
        "Cadin a consultar na assinatura": "consultar",
        "visto do CREA-SP a pedir após a assinatura": "visto",
        "ART só depois da assinatura": "condicionada",
        "só dá para assinar depois de receber os projetos": "condicionada",
    }
    for texto, tipo in casos.items():
        assert tipo in {a["tipo"] for a in CAUTELA["detectar"](texto)}, texto
    for texto in ("FGTS vence antes da sessão; emitir pela internet", "experiência de 71 meses em contrato contínuo",
                  "Atestado de 24 meses de contrato", "sanções consultadas e regulares em 22/09/2026"):
        assert CAUTELA["detectar"](texto) == [], texto
    parcial = {"empresas": [{"exigencias": [
        {"id": "hab-013", "rotulo": "Escritório", "situacao": "atende", "motivo": "Declaração a assinar; instalará em 60 dias da vigência"},
        {"id": "hab-001", "rotulo": "FGTS", "situacao": "atende", "motivo": "", "acao": {"o_que": "Emitir a certidão pela internet."}}]}]}
    erros = CAUTELA["linhas_fora_da_regra"](parcial)
    assert len(erros) == 1 and "hab-013" in erros[0]


def test_cobertura_acusa_linha_da_pesquisa_fundida_e_atende_com_pendencia(tmp_path, capsys):
    agente = _pasta(tmp_path, LINHAS, CALCULOS)
    parcial, *_ = MONTAR["montar"](agente, "realmak")
    parcial["empresas"][0]["exigencias"] = [x for x in parcial["empresas"][0]["exigencias"] if x["id"] != "hab-005"]
    parcial["empresas"][0]["exigencias"][3]["situacao"] = "atende"  # hab-004 solto à mão
    (agente / "analise/habilitacao").mkdir(parents=True)
    (agente / "analise/habilitacao/realmak.json").write_text(json.dumps(parcial))
    assert COBERTURA["main"](["x", str(agente / "analise"), "realmak"]) == 1
    saida = capsys.readouterr().out
    assert "hab-005 da pesquisa sumiu" in saida and "cautela: hab-004" in saida


def test_base_comum_nao_aceita_inventario_nem_minimo_da_empresa(tmp_path):
    pasta = _pasta(tmp_path, LINHAS)
    arquivo = pasta / "analise/edital.json"
    edital = json.loads(arquivo.read_text())
    edital["habilitacao"][2]["exigencia"] = "Atestado de manutenção de 50% do licitado"
    arquivo.write_text(json.dumps(edital))
    entrada = {"exigencias": [{"id": "hab-003", "minimo": 16, "base": 31}],
               "linhas": [linha("atestado", "self_contained", 14, capacidade={"valor": 10, "unidade": "TR"})]}
    with pytest.raises(SystemExit, match="sem base comum"):
        CALC["calcular_quantidades"](entrada, pasta)

    regra = {"fonte": "Anexo XIII, item 14 e TR 9 a 12", "percentual": 50,
             "tipos": ["self_contained", "splitao", "chiller", "fancoil"],
             "capacidade": {"min": 5, "max": 20, "unidade": "TR"},
             "itens": [{"item": i, "quantidade": q, "min": a, "max": b}
                       for i, q, a, b in [(9, 4, 5, 10), (10, 15, 15, 20), (11, 6, 15, 20), (12, 2, 10, 20)]],
             "itens_em_duvida": [{"item": 26, "quantidade": 2, "min": 10, "max": 20}],
             "divergencia": "Confirmar a inclusão dos dois fan coils da corretiva."}
    legado = pasta / "fontes/bases_habilitacao.json"
    legado.write_text(json.dumps({"hab-003": regra}))
    conta = CALC["calcular_quantidades"](entrada, pasta)
    c = conta["calculos"][0]
    assert (c["requerido"], c["referencia_edital"]["base"], c["resultado"]) == (14, 27, "indeterminado")
    assert c["referencia_edital"]["minimo_alternativo"] == 15
    dados = pasta / "fontes/habilitacao/realmak/calculos.json"
    dados.write_text(json.dumps({"quantidades": conta}))
    parcial, *_ = MONTAR["montar"](pasta, "realmak")
    item = parcial["empresas"][0]["exigencias"][2]
    assert item["situacao"] == "verificar" and "14 ou 15" in item["motivo"]
    c["requerido"] = 16
    dados.write_text(json.dumps({"quantidades": conta}))
    with pytest.raises(SystemExit, match="diferente do edital"):
        MONTAR["montar"](pasta, "realmak")

    edital["bases_habilitacao"] = {"hab-003": regra}
    regra["itens"].append({"item": "inventário", "quantidade": 2, "min": 30, "max": 30})
    arquivo.write_text(json.dumps(edital))
    with pytest.raises(SystemExit, match="faixa"):
        CALC["calcular_quantidades"](entrada, pasta)
