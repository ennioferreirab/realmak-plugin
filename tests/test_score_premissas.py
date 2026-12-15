import json
import runpy
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCORE = runpy.run_path(str(RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"))
BRT = timezone(timedelta(hours=-3))


def calcular(tmp_path, *, hoje=date(2026, 10, 15), agora=None, **arquivos):
    analise = tmp_path / "analise"
    analise.mkdir(parents=True)
    for nome, dados in arquivos.items():
        (analise / f"{nome}.json").write_text(json.dumps(dados), encoding="utf-8")
    return SCORE["calcular"](tmp_path, SCORE["PADRAO"], hoje=hoje if agora is None else None, agora=agora)


@pytest.mark.parametrize(("tecnica", "preco"), [(True, False), (False, True), (True, True)])
def test_premissa_decisiva_nao_e_trava(tmp_path, tecnica, preco):
    result = calcular(
        tmp_path,
        tecnica={"conclusao": {"viavel": "nao" if tecnica else "sim"}, "premissa_decisiva": tecnica},
        precificacao={"exequivel": "nao" if preco else "sim", "margem_pct": -16.1 if preco else 3.6,
                      "premissa_decisiva": preco},
    )
    assert result["trava"] is None and result["nota"] != 1
    assert any("premissa decisiva" in aviso for aviso in result["avisos"])


def test_preco_inexequivel_documentado_mantem_trava(tmp_path):
    result = calcular(
        tmp_path, tecnica={"conclusao": {"viavel": "sim"}, "premissa_decisiva": True},
        precificacao={"exequivel": "nao", "margem_pct": -16.1},
    )
    assert result["nota"] == 1
    assert [t["fonte"] for t in result["trava"]] == ["precificacao.json"]


@pytest.mark.parametrize(("melhor", "campos", "trava"), [
    ({"margem_pct": -7.96, "preco_global": 795000}, {}, True),
    ({"margem_pct": 2.0, "preco_global": 795000}, {}, False),
    ({"margem_pct": -10.0, "preco_global": 600000}, {}, False),  # com desconto perde; no teto daria lucro
    ({"margem_pct": -19.98, "preco_global": 795000}, {}, False),  # nenhum cenário mais favorável foi testado
    ({"margem_pct": -7.96, "preco_global": 795000}, {"tributos_pendente": True}, False),
])
def test_prejuizo_ate_no_melhor_cenario_da_nota_1_mesmo_com_premissa(tmp_path, melhor, campos, trava):
    """Ennio, 15/12/2026 (pregão da USP): -20% no teto e -8% no melhor cenário não é inconclusivo."""
    result = calcular(tmp_path, tecnica={"conclusao": {"viavel": "sim"}, "premissa_decisiva": True}, precificacao={
        "premissa_decisiva": True, "valor_estimado": 796992, "preco_global": 795000, "margem_pct": -19.98,
        "tributos_pct": 20.07, "cenarios": [{"nome": "Otimista", **melhor}], **campos})
    assert (result["nota"] == 1) is trava
    assert bool(result["trava"]) is trava
    if not trava:
        assert result["nota"] == 3


def test_cenario_alternativo_nao_substitui_base(tmp_path):
    result = calcular(tmp_path, precificacao={
        "exequivel": "no_limite", "margem_pct": 3.6, "premissa_decisiva": False,
        "cenarios": [{"nome": "Alternativo (P)", "exequivel": "nao", "margem_pct": -16.1}],
    })
    assert result["trava"] is None and result["nota"] != 1
    assert "3,6" in result["termos"][-1]["motivo"]


@pytest.mark.parametrize(("margem", "pontos", "motivo"), [
    (7.19, 40, "Margem 7,19% (mínima 5%)"),
    (5, 40, "Margem 5% (mínima 5%)"),
    (4.82, 20, "Margem 4,82%, abaixo da mínima de 5%"),
    (-0.99, 0, "Margem negativa (-0,99%)"),
])
def test_score_usa_a_minima_do_grupo_e_ignora_a_gravada_na_precificacao(tmp_path, margem, pontos, motivo):
    result = calcular(tmp_path, precificacao={"tributos_pct": 19.29, "margem_pct": margem, "margem_minima_pct": 10.0})
    termo = result["termos"][-1]
    assert (termo["pontos"], termo["motivo"]) == (pontos, motivo)
    assert result["hipotese_precificacao"].startswith("tributos 19,29%, hipótese do grupo: margem mínima 5%")


def test_analise_antiga_no_limite_com_margem_acima_da_minima_vira_sim(tmp_path):
    antiga = {"exequivel": "no_limite", "margem_pct": 5.1, "margem_minima_pct": 10.0, "premissa_decisiva": False}
    assert SCORE["classificar_preco"](antiga, SCORE["PADRAO"]) == "sim"
    result = calcular(tmp_path, precificacao=antiga)
    assert result["termos"][-1] == {"rotulo": "Dá lucro?", "pontos": 40, "maximo": 40, "motivo": "Margem 5,1% (mínima 5%)"}
    assert {"sinal": "+", "texto": "Margem de 5,1%, acima da mínima de 5%"} in result["motivos_nota"]
    assert not any("no limite" in m["texto"] for m in result["motivos_nota"])


@pytest.mark.parametrize(("gravado", "margem", "classe", "pontos", "trava"), [
    ("nao", 5, "sim", 40, False),
    ("sim", 4.99, "no_limite", 20, False),
    ("nao", 0, "no_limite", 20, False),
    ("sim", -0.01, "nao", 0, True),
    ("nao", None, None, 10, False),
])
def test_exequivel_gravado_nunca_decide(tmp_path, gravado, margem, classe, pontos, trava):
    prec = {"exequivel": gravado, "margem_pct": margem}
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"]) == classe
    result = calcular(tmp_path, precificacao=prec)
    assert result["termos"][-1]["pontos"] == pontos
    assert bool(result["trava"]) is trava


def _edital(tipo="manutencao", criterio="Menor preço global (item único)", modalidade="Pregão Eletrônico 1/2026"):
    return {"cabecalho": {"tipo_objeto": tipo, "criterio": criterio, "modalidade": modalidade}}


def _preco(preco_global, valor_estimado=1_000_000, margem=7, **extra):
    return {"exequivel": "sim", "margem_pct": margem, "preco_global": preco_global,
            "valor_estimado": valor_estimado, **extra}


def test_engenharia_abaixo_do_piso_no_mesmo_escopo_e_nao_com_trava(tmp_path):
    prec, edital = _preco(740_000), _edital()
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"], edital) == "nao"
    result = calcular(tmp_path, edital=edital, tecnica={"conclusao": {"viavel": "sim"}}, precificacao=prec)
    assert result["termos"][-1]["pontos"] == 0
    assert result["termos"][-1]["motivo"] == "Preço abaixo de 75% do valor orçado (inexequível)"
    assert [t["fonte"] for t in result["trava"]] == ["precificacao.json"]
    assert result["nota"] == 1 and result["score"] <= 20
    assert {"sinal": "-", "texto": "Preço inexequível no valor estimado"} in result["motivos_nota"]
    assert not any(m["sinal"] == "+" and "Margem" in m["texto"] for m in result["motivos_nota"])


def test_credenciamento_nao_tem_piso_caso_19637579(tmp_path):
    edital = _edital(
        "outro_servico",
        "Sem julgamento por preço: tabela de preços fixos por hora (Anexo I); credenciam-se todos os habilitados.",
        "Chamamento Público nº 02/2026 – Credenciamento (procedimento auxiliar, art. 79, I, Lei 14.133/2021)")
    prec = _preco(86_811.0, 347_244.0, 12.37)  # fatia de 1 entre 4 credenciados contra o teto total
    assert SCORE["piso_do_preco"](prec, edital) == (None, None)
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"], edital) == "sim"
    result = calcular(tmp_path, edital=edital, tecnica={"conclusao": {"viavel": "sim"}}, precificacao=prec)
    assert result["trava"] is None and result["termos"][-1]["pontos"] == 40


def test_disputa_por_item_sem_orcado_proprio_so_avisa_caso_19644116(tmp_path):
    edital = _edital("fornecimento", "menor preço por item (12 itens: 6 de ampla disputa e 6 de cota reservada ME/EPP)")
    prec = _preco(1_494_652.86, 4_660_386.16, -15.57)  # itens 5, 7, 9 e 11 contra os 12 itens
    situacao, texto = SCORE["piso_do_preco"](prec, edital)
    assert situacao == "aviso" and "parte do objeto" in texto
    result = calcular(tmp_path / "negativa", edital=edital, precificacao=prec)
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"], edital) == "nao"  # pela margem
    assert result["termos"][-1]["motivo"] == "Margem negativa (-15,57%)"
    assert texto in result["avisos"]
    com_margem = calcular(tmp_path / "positiva", edital=edital, precificacao={**prec, "margem_pct": 7})
    assert com_margem["trava"] is None and com_margem["termos"][-1]["pontos"] == 40


def test_disputa_por_lote_com_orcado_proprio_abaixo_do_piso_trava(tmp_path):
    edital = _edital(criterio="Menor preço por lote (3 lotes)")
    prec = _preco(200_000, 1_000_000, valor_estimado_disputado=300_000)  # 67% do lote disputado
    result = calcular(tmp_path / "abaixo", edital=edital, precificacao=prec)
    assert [t["fonte"] for t in result["trava"]] == ["precificacao.json"]
    acima = {**prec, "preco_global": 280_000}  # 93% do lote, 28% do total
    assert SCORE["piso_do_preco"](acima, edital) == (None, None)


@pytest.mark.parametrize(("criterio", "parcial"), [
    ("Menor preço por item (39 itens)", True),
    ("Menor preço, adjudicação por item (30 itens: cota ampla e cota reservada)", True),
    ("maior desconto por lote sobre os itens do orçamento de referência", True),
    ("Menor preço, por grupo; só o item 1.1 entra na disputa", True),
    ("Menor preço por lote único; lances sobre o valor global anual", False),
    ("Menor preço por item (item único; regime de empreitada por preço global)", False),
    ("menor preço por grupo de itens (grupo único: manutenção + PMOC)", False),
    ("Menor preço do grupo único (17 itens), proposta para todos os itens", False),
    ("Maior desconto (empreitada por preço unitário)", False),
])
def test_criterio_do_edital_diz_se_a_disputa_e_parcial(criterio, parcial):
    assert SCORE["piso_do_preco"](_preco(740_000), _edital(criterio=criterio))[0] == ("aviso" if parcial else "nao")


@pytest.mark.parametrize(("tipo", "preco", "situacao"), [
    ("manutencao", 749_999, "nao"),
    ("manutencao", 750_000, None),  # exatamente no piso não é abaixo
    ("fornecimento", 600_000, None),  # bens e serviços em geral: o indício começa abaixo de 50%
    ("fornecimento", 500_000, None),
    ("fornecimento", 499_999, "aviso"),  # indício só se confirma em diligência: não trava
    ("fornecimento", 1, "aviso"),
    ("outro_servico", 600_000, "aviso"),  # sem saber se é engenharia, não trava
    ("outro_servico", 499_999, "aviso"),
])
def test_percentual_do_piso_por_tipo_de_objeto(tipo, preco, situacao):
    assert SCORE["piso_do_preco"](_preco(preco), _edital(tipo))[0] == situacao


def test_bens_e_servicos_abaixo_de_50_por_cento_so_avisam(tmp_path):
    edital, prec = _edital("fornecimento"), _preco(400_000)
    texto = "Preço abaixo de 50% do valor orçado: indício de inexequibilidade, a confirmar em diligência"
    assert SCORE["piso_do_preco"](prec, edital) == ("aviso", texto)
    result = calcular(tmp_path, edital=edital, tecnica={"conclusao": {"viavel": "sim"}}, precificacao=prec)
    assert result["trava"] is None and result["nota"] != 1
    assert result["termos"][-1]["pontos"] == 40
    assert texto in result["avisos"]


def test_campos_da_precificacao_prevalecem_sobre_o_texto_do_edital():
    assert SCORE["piso_do_preco"](_preco(600_000, servico_engenharia=True), _edital("outro_servico"))[0] == "nao"
    assert SCORE["piso_do_preco"](_preco(600_000, servico_engenharia=False), _edital("manutencao"))[0] is None
    assert SCORE["piso_do_preco"](_preco(100_000, julgamento_por_preco=False), _edital())[0] is None
    assert SCORE["piso_do_preco"](_preco(100_000, escopo_parcial=True), _edital())[0] == "aviso"


def test_mao_de_obra_no_objeto_nao_conta_como_obra():
    edital = {"cabecalho": {"tipo_objeto": "outro_servico", "objeto": "Serviços de mão de obra por hora"}}
    assert SCORE["piso_do_preco"](_preco(600_000), edital)[0] == "aviso"
    edital["cabecalho"]["objeto"] = "Obra de reforma do prédio sede"
    assert SCORE["piso_do_preco"](_preco(600_000), edital)[0] == "nao"


@pytest.mark.parametrize(("preco", "orcado", "margem", "classe"), [
    (749_999, 1_000_000, None, "nao"),  # o piso vale mesmo sem margem
    (900_000, 1_000_000, 3, "no_limite"),
    (100_000, None, 7, "sim"),  # sem valor orçado só a margem decide
    (None, 1_000_000, 7, "sim"),
    (0, 1_000_000, 7, "sim"),
])
def test_piso_legal_vem_antes_da_margem(preco, orcado, margem, classe):
    prec = {"preco_global": preco, "valor_estimado": orcado, "margem_pct": margem}
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"], _edital()) == classe


@pytest.mark.parametrize("agente", [
    "repo/agentes/analisador-edital",  # checkout do repositório
    "var/lib/agentes/plugin/0.0.0-abc/agentes/analisador-edital",  # cópia fixada pelo daemon
])
def test_score_le_o_agents_md_do_agente(tmp_path, monkeypatch, agente):
    monkeypatch.setenv("SKILLS_DIR", str(RAIZ / "plugins/realmak/skills"))
    pasta = tmp_path / agente
    script = pasta / "skills/score/scripts/score.py"
    script.parent.mkdir(parents=True)
    script.write_text((RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py").read_text(encoding="utf-8"),
                      encoding="utf-8")
    (pasta / "AGENTS.md").write_text("```yaml\nprecificacao:\n  tributos_pct: 17\n```\n", encoding="utf-8")
    copia = runpy.run_path(str(script))
    assert copia["RAIZ"] == pasta.resolve()
    assert copia["parametros"](copia["RAIZ"])[0]["precificacao"]["tributos_pct"] == 17


def test_agents_md_do_repositorio_define_todos_os_parametros_sem_mudar_a_conta():
    params, fallbacks = SCORE["parametros"](SCORE["RAIZ"])
    assert fallbacks == []
    assert params["score"] == SCORE["PADRAO"]["score"]
    assert params["precificacao"] == SCORE["PADRAO"]["precificacao"]


def test_margem_minima_vem_so_do_arquivo_do_grupo(tmp_path):
    (tmp_path / "AGENTS.md").write_text("```yaml\nprecificacao:\n  margem_minima_pct: 10\n```\n", encoding="utf-8")
    params, fallbacks = SCORE["parametros"](tmp_path)
    assert params["precificacao"]["margem_minima_pct"] == 5
    assert "precificacao.margem_minima_pct" not in fallbacks


@pytest.mark.parametrize("skills", ["skills", "plugins/realmak/skills"])
def test_score_acha_o_arquivo_do_grupo_na_copia_fixada_e_no_checkout(tmp_path, monkeypatch, skills):
    monkeypatch.delenv("SKILLS_DIR", raising=False)
    script = tmp_path / "agentes/analisador-edital/skills/score/scripts/score.py"
    script.parent.mkdir(parents=True)
    script.write_text((RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py").read_text(encoding="utf-8"),
                      encoding="utf-8")
    origem = RAIZ / "plugins/realmak/skills/precificar-proposta-exequibilidade"
    destino = tmp_path / skills / "precificar-proposta-exequibilidade"
    (destino / "scripts").mkdir(parents=True)
    (destino / "assets").mkdir()
    for arquivo in ("scripts/aplicar_pedido.py", "scripts/regras_grupo.py"):
        (destino / arquivo).write_text((origem / arquivo).read_text(encoding="utf-8"), encoding="utf-8")
    reserva = json.loads((origem / "assets/parametros-grupo.json").read_text(encoding="utf-8"))
    (destino / "assets/parametros-grupo.json").write_text(json.dumps({**reserva, "margem_minima_pct": 7}), encoding="utf-8")
    assert runpy.run_path(str(script))["PADRAO"]["precificacao"]["margem_minima_pct"] == 7


def test_saida_antiga_deriva_tributos_do_componente_mensal(tmp_path):
    result = calcular(tmp_path, precificacao={
        "preco_mensal": 38633.33, "margem_pct": 4.82,
        "componentes": [{"componente": "tributos", "valor_mensal": 7452.37}],
    })
    assert result["hipotese_precificacao"] == "tributos 19,29%, hipótese do grupo: margem mínima 5%, margem calculada 4,82%"


def test_score_preserva_aliquota_zero_e_coloca_fallback_como_hipotese(tmp_path):
    result = calcular(tmp_path, precificacao={"tributos_pct": 0})
    assert result["hipotese_precificacao"] == "tributos 0%, hipótese do grupo: margem mínima 5%"


def test_score_sinaliza_tributos_pendente_com_motivo_e_padrao(tmp_path):
    com_motivo = calcular(tmp_path / "m1", precificacao={
        "tributos_pct": 12.68,
        "margem_pct": 8.5,
        "tributos_pendente": True,
        "tributos_pendente_motivo": "Alíquota da AForça baseada em apenas 1 NF; confirmar com contabilidade",
    })
    assert "Alíquota da AForça baseada em apenas 1 NF; confirmar com contabilidade" in com_motivo["avisos"]
    assert "alíquota pendente" in com_motivo["hipotese_precificacao"]

    sem_motivo = calcular(tmp_path / "m2", precificacao={
        "margem_pct": 8.5,
        "tributos_pendente": True,
    })
    assert "Alíquota tributária pendente de confirmação contábil" in sem_motivo["avisos"]
    assert "alíquota pendente" in sem_motivo["hipotese_precificacao"]


def test_score_nao_sinaliza_tributos_pendente_quando_falso_ou_ausente(tmp_path):
    falso = calcular(tmp_path / "f1", precificacao={
        "tributos_pct": 19.29,
        "margem_pct": 12.0,
        "tributos_pendente": False,
    })
    assert not any("pendente" in a.lower() for a in falso["avisos"])
    assert "alíquota pendente" not in falso["hipotese_precificacao"]

    ausente = calcular(tmp_path / "f2", precificacao={
        "tributos_pct": 19.29,
        "margem_pct": 12.0,
    })
    assert not any("pendente" in a.lower() for a in ausente["avisos"])
    assert "alíquota pendente" not in ausente["hipotese_precificacao"]


def test_score_nao_trava_sessao_aberta_hoje_ou_amanha(tmp_path):
    agora = datetime(2026, 11, 25, 13, 0, tzinfo=BRT)
    base = {
        "habilitacao": {"mais_aderente": "realmak", "empresas": [{"empresa": "realmak", "aderencia": "alta", "exigencias": [{}]}]},
        "tecnica": {"conclusao": {"viavel": "sim"}},
        "precificacao": {"exequivel": "sim", "margem_pct": 12.0},
    }
    amanha = calcular(
        tmp_path / "amanha",
        agora=agora,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-11-26T14:00", "fonte": "Edital 1.1"}]},
        **base,
    )
    assert amanha["trava"] is None and amanha["nota"] == 5

    hoje_aberta = calcular(
        tmp_path / "hoje_aberta",
        agora=agora,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-11-25T16:00", "fonte": "Edital 1.1"}]},
        **base,
    )
    assert hoje_aberta["trava"] is None and hoje_aberta["nota"] == 5

    so_data_hoje = calcular(
        tmp_path / "so_data_hoje",
        agora=agora,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-11-25", "fonte": "Edital 1.1"}]},
        **base,
    )
    assert so_data_hoje["trava"] is None and so_data_hoje["nota"] == 5


def test_score_trava_quando_prazo_ja_encerrado(tmp_path):
    agora = datetime(2026, 11, 25, 13, 0, tzinfo=BRT)
    base = {
        "habilitacao": {"mais_aderente": "realmak", "empresas": [{"empresa": "realmak", "aderencia": "alta", "exigencias": [{}]}]},
        "tecnica": {"conclusao": {"viavel": "sim"}},
        "precificacao": {"exequivel": "sim", "margem_pct": 12.0},
    }
    hoje_passou = calcular(
        tmp_path / "hoje_passou",
        agora=agora,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-11-25T10:00", "fonte": "Edital 1.1"}]},
        **base,
    )
    assert hoje_passou["nota"] == 1 and hoje_passou["score"] <= 20
    assert [t["fonte"] for t in hoje_passou["trava"]] == ["Edital 1.1"]

    ontem = calcular(
        tmp_path / "ontem",
        agora=agora,
        edital={"prazos": [{"prazo": "Envio de propostas", "data": "2026-11-24", "fonte": "Edital 1.2"}]},
        **base,
    )
    assert ontem["nota"] == 1 and ontem["score"] <= 20
    assert [t["fonte"] for t in ontem["trava"]] == ["Edital 1.2"]


# --- motivos_nota e ressalva técnica -------------------------------------------------

def _hab(aderencia="alta"):
    return {"mais_aderente": "realmak", "empresas": [{"empresa": "realmak", "aderencia": aderencia}]}


def test_motivos_nota_forma_e_estado_atual(tmp_path):
    result = calcular(
        tmp_path, habilitacao=_hab(),
        tecnica={"conclusao": {"viavel": "com_ressalvas", "ressalvas": [
            "Dimensionamento de carga e SLA pendentes: anexos I a XIII do TR fora do acervo"]}},
        precificacao={"exequivel": "no_limite", "margem_pct": 15, "margem_minima_pct": 10, "tributos_pendente": True},
    )
    motivos = result["motivos_nota"]
    assert SCORE["validar_motivos_nota"](motivos) == []
    assert 3 <= len(motivos) <= 5
    assert motivos[0] == {"sinal": "+", "texto": "Realmak atende bem à habilitação"}
    assert any(m["sinal"] == "-" and "Dimensionamento" in m["texto"] for m in motivos)
    assert any(m["sinal"] == "+" and "Margem de 15%" in m["texto"] for m in motivos)
    assert any("tributária" in m["texto"] for m in motivos)


def test_motivos_nota_sem_dados_continuam_validos(tmp_path):
    result = calcular(tmp_path)
    assert SCORE["validar_motivos_nota"](result["motivos_nota"]) == []
    assert len(result["motivos_nota"]) == 3


def test_motivos_nota_ressalva_com_codigo_ou_bastidor_nao_vira_motivo(tmp_path):
    result = calcular(tmp_path, tecnica={"conclusao": {"viavel": "com_ressalvas", "ressalvas": [
        "Rodada limitada à herança da habilitação (empresa_avaliada = realmak)", "Veja hab-016 em tecnica.json"]}})
    textos = " ".join(m["texto"] for m in result["motivos_nota"])
    assert "empresa_avaliada" not in textos and "hab-016" not in textos and "tecnica.json" not in textos
    assert SCORE["validar_motivos_nota"](result["motivos_nota"]) == []


def test_motivos_nota_trava_entra_na_lista(tmp_path):
    result = calcular(tmp_path, precificacao={"exequivel": "nao", "margem_pct": -16.1})
    assert any("inexequível" in m["texto"] for m in result["motivos_nota"])
    assert len(result["motivos_nota"]) <= 5


@pytest.mark.parametrize("motivos", [
    None, [], [{"sinal": "+", "texto": "a"}] * 2, [{"sinal": "+", "texto": "a"}] * 6,
    [{"sinal": "*", "texto": "a"}] * 3, [{"sinal": "+", "texto": ""}] * 3,
    [{"sinal": "+", "texto": "x" * 91}] * 3,
    [{"sinal": "-", "texto": "Falta hab-016 no edital"}] * 3,
    [{"sinal": "-", "texto": "Risco H-18 aberto"}] * 3,
    [{"sinal": "-", "texto": "Decidido no G1"}] * 3,
    [{"sinal": "-", "texto": "Ver habilitacao.json"}] * 3,
])
def test_validar_motivos_nota_rejeita(motivos):
    assert SCORE["validar_motivos_nota"](motivos)


def test_validar_ressalva_tecnica():
    validar = SCORE["validar_ressalva_tecnica"]
    assert validar({"conclusao": {"resumo": "Atende", "ressalvas": [
        "Dimensionamento de carga e SLA pendentes: anexos I a XIII do TR fora do acervo"]}}) == []
    assert validar({"conclusao": {"resumo": "Atende", "ressalvas": [
        {"texto": "Chiller de 120 TR acima do maior atestado (100 TR)",
         "o_que_fazer": "Conferir atestados no Cérebro ou somar atestados, se permitido",
         "fonte": "TR 6.3"}]}}) == []
    assert validar({"conclusao": {"ressalvas": ["Rodada limitada à herança da habilitação (empresa_avaliada = una)"]}})
    assert validar({"conclusao": {"ressalvas": [
        {"texto": "Rodada limitada à herança da habilitação", "o_que_fazer": "Ok", "fonte": "TR 1"}]}})
    assert validar({"conclusao": {"ressalvas": [
        {"texto": "Chiller acima do atestado", "o_que_fazer": "Ver hab-016 em tecnica.json", "fonte": "TR 6.3"}]}})
    assert validar({"conclusao": {"ressalvas": [
        {"texto": "Chiller acima do atestado", "o_que_fazer": "x" * 161, "fonte": "TR 6.3"}]}})
    assert validar({"conclusao": {"ressalvas": [{"o_que_fazer": "Confirmar", "fonte": "TR 6.3"}]}})
    assert validar({"conclusao": {"resumo": "Atende", "ressalvas": ["Chiller de 120 TR acima do atestado"], "atencao": [
        {"titulo": "Chiller de 120 TR acima do maior atestado (100 TR)",
         "o_que_fazer": "Conferir atestados no Cérebro ou somar atestados, se permitido",
         "fonte": "TR 6.3"}]}}) == []
    assert validar({"conclusao": {"atencao": [{"titulo": "a" * 121}]}})
    assert validar({"conclusao": {"atencao": [{"titulo": "Ok", "o_que_fazer": "b" * 201}]}})
    assert validar({"conclusao": {"atencao": [{"titulo": "Rodada limitada à herança"}]}})
    assert validar({"conclusao": {"atencao": [{"titulo": "Chiller", "o_que_fazer": "Ver hab-016 em tecnica.json"}]}})
    assert validar({"conclusao": {"atencao": [{"o_que_fazer": "Confirmar"}]}})
    assert validar({"conclusao": {"resumo": "Análise na rodada de G2"}})
    assert validar({"conclusao": {"ressalvas": ["x" * 201]}})
    assert validar(None) == []


def test_motivos_nota_aceita_ressalvas_como_objetos(tmp_path):
    result = calcular(
        tmp_path, habilitacao=_hab(),
        tecnica={"conclusao": {"viavel": "com_ressalvas", "ressalvas": [
            {"texto": "Chiller de 120 TR acima do maior atestado (100 TR)",
             "o_que_fazer": "Conferir atestados no Cérebro ou somar atestados",
             "fonte": "TR 6.3"},
            {"texto": "Rodada limitada à herança (empresa_avaliada = realmak)",
             "o_que_fazer": "Ignorar",
             "fonte": "TR 1.1"},
        ]}},
        precificacao={"exequivel": "sim", "margem_pct": 14, "margem_minima_pct": 10},
    )
    motivos = result["motivos_nota"]
    assert SCORE["validar_motivos_nota"](motivos) == []
    assert any(m["sinal"] == "-" and "Chiller de 120 TR" in m["texto"] for m in motivos)
    assert not any("empresa_avaliada" in m["texto"] for m in motivos)


def test_cli_validar(tmp_path, capsys):
    import subprocess
    import sys
    (tmp_path / "relatorio").mkdir()
    (tmp_path / "analise").mkdir()
    topo = {"motivos_nota": [{"sinal": "+", "texto": "Ok"}, {"sinal": "-", "texto": "Pendente"},
                             {"sinal": "-", "texto": "Outro"}]}
    (tmp_path / "relatorio" / "topo.json").write_text(json.dumps(topo), encoding="utf-8")
    script = Path(__file__).resolve().parents[1] / "agentes/analisador-edital/skills/score/scripts/score.py"
    ok = subprocess.run([sys.executable, str(script), "--dados", str(tmp_path), "--validar"], capture_output=True, text=True)
    assert ok.returncode == 0
    (tmp_path / "analise" / "tecnica.json").write_text(
        json.dumps({"conclusao": {"ressalvas": ["rodada limitada"]}}), encoding="utf-8")
    ruim = subprocess.run([sys.executable, str(script), "--dados", str(tmp_path), "--validar"], capture_output=True, text=True)
    assert ruim.returncode == 1


# Card 6604: o modelo gravou "no_limite" com margem negativa, e o card mostra o que está gravado.
PRECO_6604 = {
    "margem_pct": -5.87, "exequivel": "no_limite", "premissa_decisiva": True,
    "cenarios": [
        {"nome": "Teto", "margem_pct": -5.87, "exequivel": "no_limite"},
        {"nome": "Equipe menor", "margem_pct": 6.41, "exequivel": "no_limite"},
        {"nome": "Margem curta", "margem_pct": 3.0, "exequivel": "sim"},
        {"nome": "Sem margem", "exequivel": "no_limite"},
    ],
}


def rodar_score(pasta, *argumentos):
    script = RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"
    return subprocess.run([sys.executable, str(script), "--dados", str(pasta), *argumentos], capture_output=True, text=True)


def gravar_precificacao(pasta, dados):
    (pasta / "analise").mkdir(parents=True)
    arquivo = pasta / "analise" / "precificacao.json"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    return arquivo


@pytest.mark.parametrize("argumentos", [("--so-exequivel",), ()], ids=["conferencia", "score"])
def test_exequivel_gravado_e_corrigido_pela_regra(tmp_path, argumentos):
    arquivo = gravar_precificacao(tmp_path, PRECO_6604)
    processo = rodar_score(tmp_path, *argumentos)
    assert processo.returncode == 0, processo.stderr
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))
    assert gravado["exequivel"] == "nao"
    assert [c.get("exequivel") for c in gravado["cenarios"]] == ["nao", "sim", "no_limite", None]
    assert gravado["margem_pct"] == -5.87 and gravado["premissa_decisiva"] is True
    assert sorted(p.name for p in arquivo.parent.iterdir()) == ["precificacao.json"]


def test_exequivel_abaixo_do_piso_de_engenharia_e_nao_mesmo_com_margem_boa(tmp_path):
    arquivo = gravar_precificacao(tmp_path, {
        "valor_estimado": 1000000, "preco_global": 600000, "margem_pct": 12.0, "exequivel": "sim", "servico_engenharia": True,
        "cenarios": [{"nome": "No orçado", "preco_global": 1000000, "margem_pct": 12.0, "exequivel": "nao"}],
    })
    assert rodar_score(tmp_path, "--so-exequivel").returncode == 0
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))
    assert gravado["exequivel"] == "nao" and gravado["cenarios"][0]["exequivel"] == "sim"


def test_simulacao_com_saida_nao_altera_a_precificacao(tmp_path):
    arquivo = gravar_precificacao(tmp_path, PRECO_6604)
    antes = arquivo.read_bytes()
    assert rodar_score(tmp_path, "--saida", str(tmp_path / "topo.json")).returncode == 0
    assert arquivo.read_bytes() == antes


def test_conferencia_sem_precificacao_nao_falha(tmp_path):
    processo = rodar_score(tmp_path, "--so-exequivel")
    assert processo.returncode == 0, processo.stderr
    assert not (tmp_path / "analise").exists()


ORCADO = 1_000_000


@pytest.mark.parametrize(("preco", "margem", "rotulo", "motivo"), [
    (1_100_000, 10.0, "nao", "acima do valor orçado"),
    (ORCADO, 10.0, "sim", None),
    (ORCADO + 0.48, 3.0, "no_limite", None),  # arredondamento do preço mensal
    (ORCADO + 2, 10.0, "nao", "acima do valor orçado"),
])
def test_cenario_acima_do_orcado_e_nao(tmp_path, preco, margem, rotulo, motivo):
    arquivo = gravar_precificacao(tmp_path, {
        "valor_estimado": ORCADO, "preco_global": 900_000, "margem_pct": 10.0,
        "cenarios": [{"nome": "Cenário", "preco_global": preco, "margem_pct": margem, "exequivel": "sim"}],
    })
    assert rodar_score(tmp_path, "--so-exequivel").returncode == 0
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))
    assert gravado["exequivel"] == "sim" and "exequivel_motivo" not in gravado
    assert gravado["cenarios"][0]["exequivel"] == rotulo
    assert gravado["cenarios"][0].get("exequivel_motivo") == motivo


def test_preco_principal_acima_do_orcado_trava_com_o_motivo(tmp_path):
    result = calcular(tmp_path, precificacao={"valor_estimado": ORCADO, "preco_global": 1_100_000, "margem_pct": 10.0})
    assert [t["motivo"] for t in result["trava"]] == ["Preço acima do valor orçado"]
    assert result["termos"][-1]["pontos"] == 0 and result["termos"][-1]["motivo"] == "Preço acima do valor orçado"
    assert result["nota"] == 1


@pytest.mark.parametrize(("preco", "cabecalho", "campos", "rotulo"), [
    # Orçamento sigiloso: a regra não se aplica.
    (1_100_000, {"valor_sigiloso": True}, {}, "sim"),
    # Sem orçado nenhum.
    (1_100_000, {}, {"valor_estimado": None}, "sim"),
    # Disputa de parte sem o orçado dela nem o total do edital.
    (1_100_000, {"criterio": "menor preço por item"}, {}, "sim"),
    # `valor_estimado` é só dos itens disputados: um cenário com mais itens, dentro do total do edital, não passa.
    (1_100_000, {"criterio": "menor preço por item", "valor_estimado": 3_000_000}, {}, "sim"),
    # Acima do total do edital passa de qualquer parte (card 6604).
    (1_100_000, {"criterio": "menor preço por item", "valor_estimado": ORCADO}, {}, "nao"),
    # Com o orçado da parte disputada, é com ele que compara.
    (1_100_000, {"criterio": "menor preço por item", "valor_estimado": 3_000_000}, {"valor_estimado_disputado": ORCADO}, "nao"),
])
def test_teto_so_vale_com_orcado_do_escopo(tmp_path, preco, cabecalho, campos, rotulo):
    arquivo = gravar_precificacao(tmp_path, {"valor_estimado": ORCADO, "preco_global": preco, "margem_pct": 10.0, **campos})
    (arquivo.parent / "edital.json").write_text(json.dumps({"cabecalho": cabecalho}), encoding="utf-8")
    assert rodar_score(tmp_path, "--so-exequivel").returncode == 0
    assert json.loads(arquivo.read_text(encoding="utf-8"))["exequivel"] == rotulo
