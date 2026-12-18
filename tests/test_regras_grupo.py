"""Margem mínima e pesos da nota vêm de `parametros` (painel do CRM, `fontes/instrucoes_ia.json`); sem eles, a reserva."""
import json
import runpy
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
SKILL = RAIZ / "plugins/realmak/skills/precificar-proposta-exequibilidade"
SCORE = runpy.run_path(str(RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"))

sys.path.insert(0, str(SKILL / "scripts"))
import aplicar_pedido as ap  # noqa: E402
import regras_grupo  # noqa: E402


def agente(tmp_path, arquivo=None):
    """Pasta do agente na licitação, com `fontes/instrucoes_ia.json` quando `arquivo` é dado."""
    if arquivo is not None:
        (tmp_path / "fontes").mkdir(parents=True)
        (tmp_path / "fontes/instrucoes_ia.json").write_text(json.dumps(arquivo), encoding="utf-8")
    return tmp_path


def v2(**parametros):
    return {"versao": 2, "triagem": [], "analise": [], "precificacao": [], "parametros": parametros,
            "empresas_disputam": ["realmak", "aforca", "nortfort", "una"]}


def margem_do_score(pasta):
    return SCORE["parametros"](RAIZ / "agentes/analisador-edital", pasta)[0]["precificacao"]["margem_minima_pct"]


def test_margem_minima_vem_do_parametro_e_a_versao_1_mantem_a_reserva(tmp_path):
    assert margem_do_score(agente(tmp_path / "v2", v2(margem_minima_pct=8))) == 8
    assert margem_do_score(agente(tmp_path / "v1", {"versao": 1, "triagem": []})) == 3
    assert margem_do_score(agente(tmp_path / "sem-arquivo")) == 3
    assert margem_do_score(agente(tmp_path / "invalida", v2(margem_minima_pct="alta"))) == 3
    # a reserva vale só para o parâmetro que faltou: os pesos do painel seguem valendo
    params = SCORE["parametros"](RAIZ / "agentes/analisador-edital",
                                 agente(tmp_path / "parcial", v2(pesos_nota={"triagem": 50, "lote": 20, "margem": 30})))[0]
    assert params["precificacao"]["margem_minima_pct"] == 3
    assert params["score"]["pontos"] == {"triagem": 50, "lote": 20, "margem": 30}


def test_margem_do_painel_muda_a_exequibilidade_no_score(tmp_path):
    prec = {"preco_global": 1_000_000, "margem_pct": 6}
    padrao = SCORE["parametros"](RAIZ / "agentes/analisador-edital", agente(tmp_path / "a"))[0]
    exigente = SCORE["parametros"](RAIZ / "agentes/analisador-edital", agente(tmp_path / "b", v2(margem_minima_pct=8)))[0]
    assert SCORE["classificar_preco"](prec, padrao) == "sim"
    assert SCORE["classificar_preco"](prec, exigente) == "no_limite"


def test_pesos_da_nota_do_painel_mudam_os_pontos(tmp_path):
    analise = tmp_path / "pasta/analise"
    analise.mkdir(parents=True)
    (analise / "tecnica.json").write_text(json.dumps({"conclusao": {"viavel": "sim"}}), encoding="utf-8")
    pasta = tmp_path / "pasta"
    padrao = SCORE["parametros"](RAIZ / "agentes/analisador-edital", pasta)[0]
    do_painel = SCORE["parametros"](RAIZ / "agentes/analisador-edital",
                                    agente(tmp_path / "pasta", v2(pesos_nota={"triagem": 10, "lote": 60, "margem": 30})))[0]
    pontos = lambda p: {t["rotulo"]: t["maximo"] for t in SCORE["calcular"](pasta, p)["termos"]}  # noqa: E731
    assert pontos(padrao)["Dá para executar?"] == 30
    assert pontos(do_painel)["Dá para executar?"] == 60


def test_pesos_que_nao_somam_100_voltam_para_a_reserva(tmp_path):
    painel = regras_grupo.ler_painel(agente(tmp_path, v2(pesos_nota={"triagem": 10, "lote": 10, "margem": 10})))
    assert "pesos_nota" not in painel


def test_pedido_de_precificacao_usa_a_margem_do_arquivo(tmp_path):
    atual = {"empresa_precificada": "realmak", "valor_estimado": 10_140_000.0, "custo_mensal": 100_000.0,
             "preco_mensal": 130_000.0, "preco_global": 7_800_000.0, "margem_pct": 0.0, "tributos_pct": 15.0,
             "exequivel": "sim", "resumo": "antigo",
             "vigencia_precificacao": {"meses_iniciais": 60, "recomendacao": "Vale para 60 meses iniciais."},
             "cenarios": [], "componentes": []}
    pedido = {"modo": "margem", "margem_pct": 10, "pedido_por": 7, "pedido_em": "2026-12-15T10:00:00",
              "atualizar_planilha": False, "gerar_proposta": False, "buscar_cotacoes": False}
    pasta = agente(tmp_path / "lic/agents/analisador-edital", v2(margem_minima_pct=12))
    (pasta / "analise").mkdir()
    (pasta / "analise/precificacao.json").write_text(json.dumps(atual), encoding="utf-8")
    (pasta / "pedido.json").write_text(json.dumps(pedido), encoding="utf-8")
    saida = pasta / "nova.json"
    cmd = [sys.executable, str(SKILL / "scripts/aplicar_pedido.py"), str(pasta / "analise/precificacao.json"),
           str(pasta / "pedido.json"), str(saida)]
    subprocess.run(cmd, check=True, capture_output=True)
    com_painel = json.loads(saida.read_text(encoding="utf-8"))
    assert com_painel["margem_minima_pct"] == 12 and com_painel["exequivel"] == "no_limite"  # 10% < 12%
    (pasta / "fontes/instrucoes_ia.json").unlink()
    subprocess.run(cmd, check=True, capture_output=True)
    reserva = json.loads(saida.read_text(encoding="utf-8"))
    assert reserva["margem_minima_pct"] == 3 and reserva["exequivel"] == "sim"
    assert ap.MARGEM_MINIMA_GRUPO == 3


def test_arquivo_ilegivel_nao_derruba_a_leitura(tmp_path):
    (tmp_path / "fontes").mkdir()
    (tmp_path / "fontes/instrucoes_ia.json").write_text("{ não é json", encoding="utf-8")
    assert regras_grupo.margem_minima(tmp_path) == 3


def test_arquivo_versao_3_traz_parametros_de_negocio_sem_perder_margem_do_painel(tmp_path):
    arquivo = {"versao": 3, "versoes": {"instrucoes": 2, "parametros": 1}, "triagem": [], "analise": [], "precificacao": [],
               "parametros": {"margem_minima_pct": 9, "parametros_negocio": [
                   {"chave": "corretiva.falha_mensal_pct", "rotulo": "x", "valor": 7, "unidade": "%", "tipo_servico": None},
                   {"chave": "Chave Inválida", "valor": 1}]}}
    pasta = agente(tmp_path, arquivo)
    assert regras_grupo.margem_minima(pasta) == 9  # a margem vem do painel, não da reserva
    negocio = regras_grupo.resolver("ar_condicionado_pequeno_medio", pasta)
    assert (negocio["corretiva.falha_mensal_pct"]["valor"], negocio["corretiva.falha_mensal_pct"]["origem"]) == (7, "grupo")
    assert negocio["corretiva.horas"]["origem"] == "reserva"  # o que o painel não traz vem da reserva, com aviso
    assert "Chave Inválida" not in negocio and regras_grupo.versoes(pasta) == {"instrucoes": 2, "parametros": 1}
