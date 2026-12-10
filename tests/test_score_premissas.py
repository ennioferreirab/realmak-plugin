import json
import runpy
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


def test_preco_abaixo_do_piso_legal_e_nao_com_trava_mesmo_com_margem_boa(tmp_path):
    prec = {"exequivel": "sim", "margem_pct": 7, "preco_global": 740_000, "valor_estimado": 1_000_000}
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"]) == "nao"
    result = calcular(tmp_path, tecnica={"conclusao": {"viavel": "sim"}}, precificacao=prec)
    assert result["termos"][-1]["pontos"] == 0
    assert result["termos"][-1]["motivo"] == "Preço abaixo de 75% do valor orçado (inexequível)"
    assert [t["fonte"] for t in result["trava"]] == ["precificacao.json"]
    assert result["nota"] == 1 and result["score"] <= 20
    assert {"sinal": "-", "texto": "Preço inexequível no valor estimado"} in result["motivos_nota"]
    assert not any(m["sinal"] == "+" and "Margem" in m["texto"] for m in result["motivos_nota"])


@pytest.mark.parametrize(("preco", "orcado", "margem", "classe"), [
    (750_000, 1_000_000, 7, "sim"),  # exatamente no piso não é abaixo
    (749_999, 1_000_000, None, "nao"),  # o piso vale mesmo sem margem
    (900_000, 1_000_000, 3, "no_limite"),
    (100_000, None, 7, "sim"),  # sem valor orçado só a margem decide
    (None, 1_000_000, 7, "sim"),
    (0, 1_000_000, 7, "sim"),
])
def test_piso_legal_vem_antes_da_margem(preco, orcado, margem, classe):
    prec = {"preco_global": preco, "valor_estimado": orcado, "margem_pct": margem}
    assert SCORE["classificar_preco"](prec, SCORE["PADRAO"]) == classe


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
    parametros = tmp_path / skills / SCORE["PARAMETROS_GRUPO"]
    parametros.parent.mkdir(parents=True)
    parametros.write_text('{"margem_minima_pct": 7}', encoding="utf-8")
    regra = tmp_path / skills / SCORE["APLICAR_PEDIDO"]
    regra.parent.mkdir(parents=True)
    regra.write_text((RAIZ / "plugins/realmak/skills" / SCORE["APLICAR_PEDIDO"]).read_text(encoding="utf-8"),
                     encoding="utf-8")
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
