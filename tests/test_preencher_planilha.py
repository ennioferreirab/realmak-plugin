import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import load_workbook

SKILL = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/precificar-proposta-exequibilidade"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import conferir_planilha  # noqa: E402
import preencher_planilha  # noqa: E402
from xl_calc import Calculo  # noqa: E402

OPERACAO = {chave: {"mensal": 0, "fonte": "Não se aplica: exemplo"} for chave in (
    "cmms", "deslocamentos", "ferramentas", "ensaios", "epis", "garantias", "treinamentos", "residuos", "subcontratacao",
    "comunicacao", "mobilizacao", "capital_giro", "bases", "plantao", "consumiveis", "instalacao", "outro")}


def base(**mudancas):
    """Duas dúzias de aparelhos: custo de R$ 100 por mês (uma pessoa de R$ 100), tributos de 10% e margem mínima de 8%."""
    dados = {
        "premissas": {"vigencia_meses": 12, "preco_mensal": 1000, "teto_mensal": 1200, "tributos": 0.10, "margem_minima": 0.08, "parque_total": 20,
                      "contratante": "Órgão de exemplo", "edital": "PE 10/2026"},
        "equipamentos": [
            ["1", "Split", 10, 180, 1, "Horas", "Alta", "Equipamento"],
            ["1", "Split: anual", 10, 365, 2, "Horas", "Alta", "Rotina"],
            ["2", "Chiller", 10, 30, 1, "Horas", "Alta", "Equipamento"],
            ["Corretivas", "Corretiva de split", 7, 365, 3, "Horas", "Alta", "Serviço"],
        ],
        "mao_de_obra": [["Técnico", 1, 100, 0, 0, "Exemplo"]],
        "operacao": {**OPERACAO, "pecas": {"mensal": 0, "fonte": "Não se aplica: exemplo"}},
        "itens_edital": [["1", "Split", "un", 10, 700, 600], ["2", "Chiller", "un", 10, None, 600]],
    }
    return {**dados, **mudancas}


def gerar(dados, tmp_path, nome="proposta-teste.xlsx"):
    resultado = preencher_planilha.preencher(dados, tmp_path / nome)
    modelo = json.loads(resultado["modelo"].read_text(encoding="utf-8"))
    return resultado, modelo


def test_gera_14_abas_com_valor_gravado_e_proposta_separada(tmp_path):
    resultado, modelo = gerar(base(), tmp_path)
    abas = load_workbook(resultado["planilha"]).sheetnames
    assert abas == ["Resumo Executivo", "Proposta Comercial", "Itens do Edital", "Premissas", "Tempo Parque e Carga", "Custos MO", "Custos Operacionais",
                    "BDI e Preço", "Exequibilidade", "Obrigações e SLA", "Peças Preventiva", "Equipamentos", "Fontes", "Checks"]
    formulas, valores = load_workbook(resultado["planilha"]), load_workbook(resultado["planilha"], data_only=True)
    sem_valor = [f"{a.title}!{c.coordinate}" for a in formulas for linha in a.iter_rows() for c in linha
                 if c.data_type == "f" and valores[a.title][c.coordinate].value is None]
    assert not sem_valor
    # a proposta do órgão é outro arquivo, só com valores e sem dado interno
    assert load_workbook(resultado["proposta"]).sheetnames == ["Proposta Comercial"]
    assert conferir_planilha.conferir_proposta(resultado["proposta"]) == []
    assert modelo["valores"]["lance"] == 1000


def test_piso_arredonda_para_cima_e_a_margem_nunca_fica_abaixo_da_minima(tmp_path):
    """Custo 100, tributo de 10% e margem de 8%: piso de R$ 121,96 (e não 121,95) e global de R$ 1.463,52."""
    _, modelo = gerar(base(), tmp_path)
    v = modelo["valores"]
    assert v["custo"] == pytest.approx(100)
    assert v["piso"] == 121.96
    assert round(121.96 * 12, 2) == 1463.52
    calc = Calculo(modelo["abas"])
    aba, cel = [x.strip("'") for x in modelo["nomes"]["lance"].replace("$", "").split("!")]
    calc.muda(aba, cel, v["piso"])
    margem = calc.valor(*[x.strip("'") for x in modelo["nomes"]["margem"].replace("$", "").split("!")])
    assert margem >= 0.08


def test_contas_acompanham_o_lance_e_o_caixa_fecha_com_o_lucro(tmp_path):
    _, modelo = gerar(base(), tmp_path)
    calc = Calculo(modelo["abas"])
    ref = {n: [x.strip("'") for x in modelo["nomes"][n].replace("$", "").split("!")] for n in ("lance", "lucro", "margem", "chk.erros", "cx.fim", "meses")}
    for lance in (0, 90, 150, 1000):
        calc.muda(*ref["lance"], lance)
        lucro = calc.valor(*ref["lucro"])
        assert lucro == pytest.approx(lance * 0.9 - 100)
        assert calc.valor(*ref["cx.fim"]) == pytest.approx(lucro * calc.valor(*ref["meses"]))
        assert calc.valor(*ref["chk.erros"]) == 0


def test_ferramenta_que_a_empresa_ja_tem_sai_do_custo(tmp_path):
    dados = base(ferramentas={"compra": 12000})
    dados["operacao"]["ferramentas"] = {"mensal": 0, "fonte": "Compra da lista, em Ferramentas"}
    _, modelo = gerar(dados, tmp_path)
    calc = Calculo(modelo["abas"])
    custo = [x.strip("'") for x in modelo["nomes"]["custo"].replace("$", "").split("!")]
    q = next(e for e in modelo["entradas"] if e["nome"] == "q.ferr")
    sem = calc.valor(*custo)
    calc.muda(q["aba"], q["celula"], "Sim")
    assert sem - calc.valor(*custo) == pytest.approx(12000 / 12)  # a compra dividida pelos 12 meses, sem contingência (0%)


def test_administracao_nao_entra_e_texto_com_igual_nao_vira_formula(tmp_path):
    dados = base()
    dados["premissas"]["administracao"] = {"valor": 0.2, "fonte": "antigo"}
    dados["fontes"] = [["=cmd|' /C calc'!A0", "Inventário", "p. 3", "Equipamentos", None, None]]
    resultado, modelo = gerar(dados, tmp_path)
    wb = load_workbook(resultado["planilha"])
    textos = [str(c.value) for ws in wb for linha in ws.iter_rows() for c in linha if c.value is not None]
    assert not any("administra" in t.lower() and "custo de administra" in t.lower() for t in textos)
    assert wb["Fontes"]["A30"].value != "=cmd|' /C calc'!A0"
    achado = [c for ws in wb for linha in ws.iter_rows() for c in linha if isinstance(c.value, str) and "cmd|" in c.value]
    assert achado and all(c.data_type != "f" and c.value.startswith("'") for c in achado)
    assert modelo["valores"]["custo"] == pytest.approx(100)  # nenhum valor de administração entrou na conta


def test_conferencia_acha_erro_de_conta_e_diverge_do_card(tmp_path):
    resultado, modelo = gerar(base(), tmp_path)
    card = {"empresa_precificada": "realmak", "preco_mensal": 1000, "custo_mensal": 100, "preco_global": 12000, "margem_pct": 80.0, "piso_sugerido": 121.96}
    ok = conferir_planilha.conferir(resultado["planilha"], card, resultado["proposta"])
    assert ok["estado"] in ("conferida", "pendente") and not ok["erros"] and ok["card"][0]["ok"] is not False
    # custo do card diferente do da planilha: erro de conta, corrige antes de publicar
    errado = conferir_planilha.conferir(resultado["planilha"], {**card, "custo_mensal": 150}, resultado["proposta"])
    assert errado["estado"] == "divergente" and any(c["campo"] == "custo_mensal" and c["ok"] is False for c in errado["card"])
    # fórmula com erro (divisão por zero) numa cópia
    quebrada = tmp_path / "quebrada.xlsx"
    wb = load_workbook(resultado["planilha"])
    wb["Resumo Executivo"]["B20"].value = "=1/0"
    wb.save(quebrada)
    r = conferir_planilha.conferir(quebrada, card)
    assert r["estado"] == "divergente" and (r["erros"] or r["formulas_sem_valor"] or r["diferencas"])


def test_conferencia_pela_linha_de_comando_grava_validacao_e_sai_com_codigo(tmp_path):
    resultado, _ = gerar(base(), tmp_path)
    card = tmp_path / "precificacao.json"
    card.write_text(json.dumps({"preco_mensal": 1000, "custo_mensal": 100}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPTS / "conferir_planilha.py"), str(resultado["planilha"]), "--card", str(card)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    validacao = json.loads((tmp_path / "validacao.json").read_text(encoding="utf-8"))
    assert validacao["estado"] in ("conferida", "pendente") and validacao["formulas"] > 300
    card.write_text(json.dumps({"preco_mensal": 999}), encoding="utf-8")
    proc = subprocess.run([sys.executable, str(SCRIPTS / "conferir_planilha.py"), str(resultado["planilha"]), "--card", str(card)], capture_output=True, text=True)
    assert proc.returncode == 1 and "divergem em preco_mensal" in proc.stdout


def test_recusa_dupla_contagem_de_pecas(tmp_path):
    dados = base(pecas=[["Kit preventivo", 4, 120, "Incluído", 1, "7 dias"]])
    dados["operacao"]["pecas"] = {"mensal": 40}
    with pytest.raises(ValueError, match="custo mensal de peças vem da reserva"):
        gerar(dados, tmp_path)
    assert not (tmp_path / "proposta-teste.xlsx").exists()


def test_recusa_quantidade_custo_ou_item_que_nao_fecha_com_o_edital(tmp_path):
    gerar(base(), tmp_path)
    dados = base()
    somado_por_rotina = [linha[:7] + ["Equipamento"] for linha in dados["equipamentos"]]
    sem_bases = {k: v for k, v in dados["operacao"].items() if k != "bases"}
    casos = {
        "item repetido como Equipamento": base(equipamentos=somado_por_rotina),
        "somam 10, mas o edital tem 20": base(equipamentos=dados["equipamentos"][:2]),
        "falta valor ou motivo em bases": base(operacao=sem_bases),
        "acima do máximo": base(itens_edital=[["1", "Split", "un", 10, 700, 701], ["2", "Chiller", "un", 10, None, 499]]),
        "mas o valor global é 12000.00": base(itens_edital=dados["itens_edital"][:1]),
    }
    for mensagem, errado in casos.items():
        with pytest.raises(ValueError, match=mensagem):
            gerar(copy.deepcopy(errado), tmp_path, "recusada.xlsx")
        assert not (tmp_path / "recusada.xlsx").exists()


def test_exemplo_do_repositorio_gera_conferido(tmp_path):
    dados = json.loads((SKILL / "assets/exemplo-planilha-dados.json").read_text(encoding="utf-8"))
    resultado, modelo = gerar(dados, tmp_path, "proposta-realmak.xlsx")
    assert modelo["valores"]["margem"] == pytest.approx(-0.0211, abs=1e-4)  # prejuízo de 2,1% no teto, como na análise
    assert modelo["valores"]["piso"] == pytest.approx(37301.24, abs=0.01)  # só conferência, com a margem mínima de 3%
    visivel = json.dumps({k: v for k, v in modelo["abas"].items() if k != "Checks"}, ensure_ascii=False)
    assert "iso com a margem" not in visivel and "Menor lance com a margem" not in visivel  # sem piso seguro (18/12/2026)
    r = conferir_planilha.conferir(resultado["planilha"], {"empresa_precificada": "realmak", "preco_mensal": 34979.86}, resultado["proposta"])
    assert r["estado"] in ("conferida", "pendente") and not r["erros"]


def test_composicao_de_custos_sai_so_com_valores_e_acompanha_o_lance(tmp_path):
    import xl_composicao

    resultado, modelo = gerar(base(), tmp_path)
    wb = load_workbook(resultado["composicao"])
    assert wb.sheetnames == ["Custos MO", "Custos Operacionais", "BDI e Preço"]
    textos = " ".join(str(c.value).lower() for ws in wb for linha in ws.iter_rows() for c in linha if c.value is not None)
    assert not any(t in textos for t in ("piso", "margem mínima", "lances", "=")) and "administra" not in textos
    destino = tmp_path / "novo.xlsx"
    valores = xl_composicao.gravar(modelo, destino, "teste", lance=800)
    aba, cel = modelo["nomes"]["lucro"].replace("$", "").split("!")
    assert valores[aba.strip("'")][cel] == pytest.approx(800 * 0.9 - 100)
    bdi = load_workbook(destino)["BDI e Preço"]
    assert any(c.value == 800 for linha in bdi.iter_rows() for c in linha)


# ---------------------------------------------------------------- carga da análise na planilha (B-74 a B-82, A-48, A-87, A-90)
CARGA = json.loads((SKILL / "assets/exemplo-carga.json").read_text(encoding="utf-8"))


def exemplo_com_carga(**mudancas):
    dados = json.loads((SKILL / "assets/exemplo-planilha-dados.json").read_text(encoding="utf-8"))
    dados["carga"] = copy.deepcopy(CARGA)
    dados.update(mudancas)
    return dados


def textos(arquivo, aba):
    return [str(c.value) for linha in load_workbook(arquivo, data_only=True)[aba].iter_rows() for c in linha if c.value is not None]


def test_carga_vira_capacidade_por_funcao_mes_a_mes_e_elo_exigencia_custo(tmp_path):
    resultado, modelo = gerar(exemplo_com_carga(), tmp_path, "proposta-realmak.xlsx")
    tempo = " | ".join(textos(resultado["planilha"], "Tempo Parque e Carga"))
    assert "Equipe por função: jornada, produtividade e pessoas que a carga pede" in tempo
    assert "Horas mês a mês" in tempo and "Horas do mês mais pesado" in tempo
    assert "689.3" in tempo  # o mês 12 (visita anual de todos os aparelhos) passa das 429 h da equipe
    obrig = " | ".join(textos(resultado["planilha"], "Obrigações e SLA"))
    assert "✓ tem linha de custo" in obrig and "✕ sem linha de custo" not in obrig
    assert modelo["elo"]["custo_ligado"] and not modelo["elo"]["sem_custo"]
    # o preço não muda por trazer a carga
    assert modelo["valores"]["margem"] == pytest.approx(-0.0211, abs=1e-4)


def test_exigencia_sem_linha_de_custo_aparece_no_elo_no_check_e_na_conferencia(tmp_path):
    custo_ref = json.loads((SKILL / "assets/exemplo-planilha-dados.json").read_text(encoding="utf-8"))["custo_ref"]
    custo_ref["R-14"] = []
    resultado, modelo = gerar(exemplo_com_carga(custo_ref=custo_ref), tmp_path, "proposta-realmak.xlsx")
    assert modelo["elo"]["sem_custo"] == ["R-14"]
    assert "✕ sem linha de custo" in " | ".join(textos(resultado["planilha"], "Obrigações e SLA"))
    checks = textos(resultado["planilha"], "Checks")
    assert "Exigências sem linha de custo" in checks
    r = conferir_planilha.conferir(resultado["planilha"])
    cobertura = r["cobertura_das_exigencias"]
    assert cobertura["estado"] == "lacunas" and cobertura["sem_custo"] == ["R-14"]
    assert r["estado"] != "divergente"  # lacuna de cobertura avisa, não é erro de conta


def test_exigencia_sem_atividade_nao_passa_como_coberta_so_porque_a_margem_e_positiva(tmp_path):
    carga = copy.deepcopy(CARGA)
    carga["exigencias"][0]["situacao"] = "sem atividade"
    dados = exemplo_com_carga(carga=carga)
    for x in dados["mao_de_obra"]:
        x[2] = round(x[2] / 4, 2)  # equipe mais barata: margem positiva no teto
    resultado, modelo = gerar(dados, tmp_path, "proposta-realmak.xlsx")
    assert modelo["valores"]["margem"] > 0
    cobertura = conferir_planilha.conferir(resultado["planilha"])["cobertura_das_exigencias"]
    assert cobertura["estado"] == "lacunas" and cobertura["sem_atividade"] == [carga["exigencias"][0]["id"]]
    assert "margem positiva não prova" in cobertura["aviso"]


def test_extra_e_jornada_propria_entram_nas_horas_e_na_capacidade(tmp_path):
    _, base0 = gerar(exemplo_com_carga(), tmp_path, "proposta-sem.xlsx")
    dados = exemplo_com_carga()
    for linha in dados["equipamentos"]:
        if linha[1] == "Preventiva mensal":
            linha += [None] * (14 - len(linha))
            linha[13] = 0.25  # extra de acesso por aparelho, além do tempo que o ritmo por dia dá
    _, com_extra = gerar(dados, tmp_path, "proposta-com.xlsx")
    assert com_extra["valores"]["h.tot"] == pytest.approx(base0["valores"]["h.tot"] + 237 * 8 * 0.25 / 12, abs=0.01)
    dados = exemplo_com_carga()
    dados["mao_de_obra"][0] = [*dados["mao_de_obra"][0], "campo", 7.0, 0.9]  # técnico com jornada de 7 h e 90% de aproveitamento
    _, jornada = gerar(dados, tmp_path, "proposta-jornada.xlsx")
    assert jornada["valores"]["h.tem"] < base0["valores"]["h.tem"]  # a jornada própria reduz as horas dos dois técnicos
