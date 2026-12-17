"""Score versão 2 (análise de edital v3, 17/12/2026): só o que tem risco real, sobre o resultado observável."""

import copy
import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
CARD = RAIZ / "agentes/analisador-edital/referencias/card"
SCORE_PY = RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"
VALIDAR_CARD = RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"
SCORE = runpy.run_path(str(SCORE_PY))


@pytest.fixture
def analise(tmp_path):
    """Cópia da análise de exemplo v3 (fictícia) para cada teste mexer à vontade."""
    destino = tmp_path / "agente"
    shutil.copytree(CARD / "exemplo-v3", destino)
    return destino


def ler(pasta, nome):
    return json.loads((pasta / "analise" / f"{nome}.json").read_text(encoding="utf-8"))


def gravar(pasta, nome, dados):
    (pasta / "analise" / f"{nome}.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def calcular(pasta):
    params, _ = SCORE["parametros"](SCORE["RAIZ"])
    return SCORE["calcular_v2"](pasta, params)


def conta(topo, chave):
    return next(c for c in topo["contas"] if c["chave"] == chave)


def test_exemplo_v3_passa_nos_dois_validadores(analise):
    saida = subprocess.run([sys.executable, str(SCORE_PY), "--dados", str(analise)], capture_output=True, text=True)
    assert saida.returncode == 0, saida.stderr
    for comando in ([str(SCORE_PY), "--dados", str(analise), "--validar"], [str(VALIDAR_CARD), str(analise / "analise")]):
        r = subprocess.run([sys.executable, *comando], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def test_prejuizo_no_teto_nao_disputa_neste_preco_e_nao_recomenda_lance(analise):
    topo = calcular(analise)
    assert topo["decisao"] == {"codigo": "nao_disputar_neste_preco", "rotulo": "Não disputar neste preço", "lance_recomendado": None}
    assert topo["score"] == 20 and topo["soma_contas"] == 52  # 0 + 22 + 30, limitado pela trava
    assert topo["limite_nota"]["causa"] == "prejuizo_no_teto"
    assert "nota" not in topo and "motivos_nota" not in topo
    # o que falta confirmar: com as ferramentas próprias a margem passa da mínima e a nota sobe
    assert topo["o_que_mudaria"]["score_depois"] == 92


def test_cada_conta_fecha_com_os_efeitos_das_justificativas(analise):
    topo = calcular(analise)
    for c in topo["contas"]:
        assert c["pontos"] == c["maximo"] + sum(j["efeito_pontos"] for j in c["justificativas"])
    assert SCORE["validar_topo_v2"](topo) == []


def test_so_o_que_depende_de_terceiro_tira_ponto(analise):
    hab = ler(analise, "habilitacao")
    exigencias = hab["empresas"][0]["exigencias"]
    assert conta(calcular(analise), "participar")["pontos"] == 22  # 1 terceiro: -8 de 30
    exigencias[1]["justificativa"].update(nivel_falta="emitir", efeito_pontos=0)
    gravar(analise, "habilitacao", hab)
    assert conta(calcular(analise), "participar")["pontos"] == 30  # só emitir ou juntar não tira ponto
    exigencias[1]["justificativa"].update(nivel_falta="sem_saida")
    gravar(analise, "habilitacao", hab)
    topo = calcular(analise)
    assert conta(topo, "participar")["pontos"] == 0
    assert topo["score"] <= 20


def test_sem_saida_de_habilitacao_trava_e_a_decisao_nao_e_de_preco(analise):
    prec = ler(analise, "precificacao")
    prec.update(margem_pct=12.0, exequivel="sim")
    gravar(analise, "precificacao", prec)
    hab = ler(analise, "habilitacao")
    hab["empresas"][0]["exigencias"][1]["justificativa"].update(nivel_falta="sem_saida", efeito_pontos=-30)
    gravar(analise, "habilitacao", hab)
    topo = calcular(analise)
    assert topo["decisao"]["codigo"] == "nao_disputar" and topo["decisao"]["lance_recomendado"] is None
    assert topo["limite_nota"]["causa"] == "sem_saida_habilitacao" and topo["score"] <= 20


def test_dificuldade_que_o_preco_ja_paga_nao_tira_ponto_de_novo(analise):
    tec = ler(analise, "tecnica")
    assert conta(calcular(analise), "executar")["pontos"] == 30
    tec["conclusao"]["no_preco"] = []
    tec["conclusao"]["ressalvas"] = ["Equipe própria em Natal, sem subcontratar"]
    gravar(analise, "tecnica", tec)
    assert conta(calcular(analise), "executar")["pontos"] == 20  # ressalva aberta tira ponto; a que o preço paga, não


def test_margem_positiva_disputa_com_lance_e_sem_trava(analise):
    prec = ler(analise, "precificacao")
    prec.update(margem_pct=12.0, exequivel="sim")
    gravar(analise, "precificacao", prec)
    hab = ler(analise, "habilitacao")
    hab["empresas"][0]["exigencias"][1]["justificativa"].update(nivel_falta="emitir", efeito_pontos=0)
    gravar(analise, "habilitacao", hab)
    topo = calcular(analise)
    assert topo["score"] == 100 and topo["limite_nota"] is None
    assert topo["decisao"]["codigo"] == "disputar" and topo["decisao"]["lance_recomendado"] == prec["preco_mensal"]


def test_validador_recusa_nota_de_1_a_5_e_lance_com_prejuizo(analise):
    topo = calcular(analise)
    ruim = copy.deepcopy(topo)
    ruim["nota"] = 1
    ruim["decisao"]["lance_recomendado"] = 34980
    ruim["contas"][0]["pontos"] = 10
    problemas = " | ".join(SCORE["validar_topo_v2"](ruim))
    assert "nota" in problemas and "nenhum lance" in problemas and "não bate" in problemas


def test_decisao_preco_na_precificacao_sem_lance(analise):
    params, _ = SCORE["parametros"](SCORE["RAIZ"])
    topo = SCORE["calcular_v2"](analise, params)
    decisao = SCORE["gravar_decisao_preco"](analise, params, topo)
    assert decisao["lance_recomendado"] is None and decisao["titulo"] == "Sem preço para recomendar"
    assert decisao["perda_mes_no_teto"] == 735 and "R$ 735 por mês" in decisao["texto"]
    assert ler(analise, "precificacao")["decisao_preco"] == decisao


def test_estimado_so_de_referencia_nao_e_teto(analise):
    edital = ler(analise, "edital")
    edital["cabecalho"]["valor_e_teto"]["e_limite"] = False
    gravar(analise, "edital", edital)
    prec = ler(analise, "precificacao")
    prec.pop("valor_estimado_disputado")
    gravar(analise, "precificacao", prec)
    topo = calcular(analise)
    assert conta(topo, "lucro")["justificativas"][0]["numero"] == "-2,1%"  # a margem do principal, sem inventar teto
