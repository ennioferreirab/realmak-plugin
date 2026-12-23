"""Sem saber o que será atendido e quanto, não sai preço nem nota (23/12/2026)."""

import json
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SCORE_PY = RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"
SCRIPTS = RAIZ / "plugins/realmak/skills/analisar-edital/scripts"
ESSENCIAL = runpy.run_path(str(SCRIPTS / "dado_essencial.py"))
FALTA = {"completo": False, "faltam": [{
    "documento": "Estudo Técnico Preliminar", "dado": "quantidade e capacidade das câmaras", "fonte": "TR 4.3",
    "impede": "calcular horas, peças e preço", "pedir": "o estudo e a relação de câmaras por unidade", "procurado": "pasta e PNCP"}]}
COMPLETO = {"completo": True, "base": "TR 1.1, p. 3: 22 aparelhos", "faltam": []}


@pytest.fixture
def analise(tmp_path):
    destino = tmp_path / "agente"
    shutil.copytree(RAIZ / "agentes/analisador-edital/referencias/card/exemplo-v3", destino)
    return destino


def mexer(pasta, nome, **campos):
    arquivo = pasta / "analise" / f"{nome}.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8")) | campos
    arquivo.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")


def rodar(script, *args):
    r = subprocess.run([sys.executable, str(script), *map(str, args)], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr


def pontuar(pasta):
    codigo, saida = rodar(SCORE_PY, "--dados", pasta)
    assert codigo == 0, saida
    return json.loads((pasta / "relatorio/topo.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("arquivo", ["edital", "tecnica"])
def test_dado_faltando_nao_da_nota_mesmo_com_preco_gravado(analise, arquivo):
    (analise / "analise/proposta-empresa.xlsx").write_bytes(b"preco velho")
    (analise / "analise/termo-de-referencia.xlsx").write_bytes(b"tr")
    mexer(analise, "edital", dados_essenciais=COMPLETO)
    mexer(analise, arquivo, dados_essenciais=FALTA)
    topo = pontuar(analise)
    assert topo["score"] is None and topo["contas"] == [] and topo["decisao"]["codigo"] == "sem_nota"
    assert topo["falta_essencial"]["titulo"] == "falta Estudo Técnico Preliminar"
    preco = json.loads((analise / "analise/precificacao.json").read_text(encoding="utf-8"))
    assert preco["sem_preco"] and preco["preco_mensal"] is None and preco["cenarios"] == [] and preco["componentes"] == []
    assert not (analise / "analise/proposta-empresa.xlsx").exists()  # a planilha de preço sai da vista
    assert (analise / "analise/termo-de-referencia.xlsx").exists()
    assert rodar(SCORE_PY, "--dados", analise, "--validar")[0] == 0


def test_dado_completo_e_analise_antiga_continuam_com_nota(analise):
    antiga = pontuar(analise)["score"]
    mexer(analise, "edital", dados_essenciais=COMPLETO)
    assert isinstance(antiga, int) and pontuar(analise)["score"] == antiga


@pytest.mark.parametrize("campo", [None, {"completo": True, "faltam": []}])
def test_leitura_nova_que_nao_responde_fica_sem_nota(analise, campo):
    mexer(analise, "edital", gerado_em="2026-12-23T10:00", **({"dados_essenciais": campo} if campo else {}))
    topo = pontuar(analise)
    assert topo["score"] is None and topo["falta_essencial"]["titulo"] == "falta conferir a quantidade no edital"


def test_custo_tirado_do_orcado_nao_da_nota(analise):
    mexer(analise, "edital", dados_essenciais=COMPLETO)
    mexer(analise, "precificacao", componentes=[
        {"componente": "pecas", "valor_mensal": 1000, "fonte": "Estimado", "resumo": "Cerca de 47% do orçado em peça e gás."}])
    topo = pontuar(analise)
    assert topo["score"] is None and "custo" in topo["falta_essencial"]["titulo"]


@pytest.mark.parametrize(("texto", "suposicao"), [
    ("Estimado pelo orçado de cada serviço", True), ("(P) 58% do preço sem BDI", True), ("a 90% do referencial do órgão", True),
    ("50% do custo direto do orçamento do órgão", True), ("terceiros a 70% a 95% do orçado", True),
    ("mediana de até 3 anúncios; sem anúncio, o máximo do edital mais 5%", False), ("a 99% da referência SINAPI", False),
    ("Materiais e equipamentos a 80% da tabela, sem cotação", True), ("mão de obra a 40% do valor da OS", True),
    ("oferta de R$ 82,00 (82% da tabela)", False), ("preço do insumo na tabela oficial", False),
    ("contingência de 3% dos custos diretos", False), ("administração de 4% do preço", False), ("verba a 105% do máximo", False),
])
def test_porcentagem_do_orcado_contra_base_legitima(texto, suposicao):
    prec = {"componentes": [{"componente": "pecas", "fonte": texto}]}
    assert bool(ESSENCIAL["custo_por_porcentagem"](prec)) is suposicao
    tributo = {"componentes": [{"componente": "tributos", "fonte": "22,5% do orçado"}]}
    assert ESSENCIAL["custo_por_porcentagem"](tributo) == []


def test_precificacao_encerra_sem_numeros_quando_falta(analise):
    mexer(analise, "edital", dados_essenciais=COMPLETO)
    antes = (analise / "analise/precificacao.json").read_text(encoding="utf-8")
    assert rodar(SCRIPTS / "dado_essencial.py", analise / "analise", "--sem-preco", "una")[0] == 0
    assert (analise / "analise/precificacao.json").read_text(encoding="utf-8") == antes
    mexer(analise, "edital", dados_essenciais=FALTA)
    assert rodar(SCRIPTS / "dado_essencial.py", analise / "analise", "--sem-preco", "una")[0] == 3
    preco = json.loads((analise / "analise/precificacao.json").read_text(encoding="utf-8"))
    assert preco["empresa_precificada"] == "una" and preco["sem_preco"]


def test_validador_cobra_o_campo_e_recusa_dimensionamento_sem_dado(analise):
    validar = SCRIPTS / "validar_card.py"
    mexer(analise, "edital", gerado_em="2026-12-24T10:00")
    assert "dados_essenciais obrigatório" in rodar(validar, analise / "analise/edital.json")[1]
    mexer(analise, "edital", dados_essenciais={"completo": False, "faltam": []})
    assert "ao menos um item" in rodar(validar, analise / "analise/edital.json")[1]
    mexer(analise, "edital", dados_essenciais={"completo": True, "faltam": []})
    assert "pede base" in rodar(validar, analise / "analise/edital.json")[1]
    mexer(analise, "edital", dados_essenciais=FALTA)
    mexer(analise, "tecnica", equipe=[{"funcao": "Técnico", "quantidade": 2}])
    saida = rodar(validar, analise / "analise")[1]
    assert "equipe: deixe vazio" in saida and "não grave preço" in saida
    mexer(analise, "tecnica", equipe=[], dimensionamento=None, arquivos=[], conclusao={
        "viavel": None, "resumo": "Falta o estudo que diz quantas câmaras há.",
        "linhas": [{"rotulo": "Equipe", "texto": "Não dá para dimensionar sem a quantidade de câmaras."}]})
    pontuar(analise)
    saida = rodar(validar, analise / "analise")[1]
    assert "tecnica.json: OK" in saida and "precificacao.json: OK" in saida, saida


@pytest.mark.parametrize(("nome", "suposicao"), [
    ("Desconto de 15% (85% do orçado), custo a 60% do orçado", True), ("Desconto de 25% com custo real a 55% da tabela", True),
    ("Peças a 70% do valor de mercado", False), ("Desconto de 25%, o limite do edital", False), ("Teto do edital: sem desconto", False), ("Mão de obra +20%", False),
])
def test_cenario_com_custo_suposto(nome, suposicao):
    assert bool(ESSENCIAL["custo_por_porcentagem"]({"cenarios": [{"nome": nome}]})) is suposicao


@pytest.mark.parametrize(("fonte", "suposicao"), [
    ("Cenário-base de 20% do valor da capital", True), ("25% do estimado do grupo", True),
    ("Orçamento analítico, item 1.1: 2.360 m² a 0,8038 h", False), ("TR 5.2: 2 técnicos, 20% de periculosidade", False),
])
def test_equipe_de_fracao_da_demanda_nao_da_nota(analise, fonte, suposicao):
    mexer(analise, "edital", dados_essenciais=COMPLETO)
    mexer(analise, "tecnica", gerado_em="2026-12-24T10:00", equipe=[{"funcao": "Pedreiro", "quantidade": 28, "fonte": fonte}])
    assert (pontuar(analise)["score"] is None) is suposicao
    assert ("fração da demanda" in rodar(SCRIPTS / "validar_card.py", analise / "analise/tecnica.json")[1]) is suposicao


@pytest.mark.parametrize(("nao_lido", "aceita"), [
    ({"arquivo": "Edital completo", "motivo": "só veio a capa"}, False),
    ({"arquivo": "Termo de Referência e anexos", "motivo": "não veio"}, False),
    ({"arquivo": "Termo de referência", "paginas": "40-41", "motivo": "imagem"}, True),
    ({"arquivo": "Termo de referência da versão anterior", "motivo": "superado"}, True),
    ({"arquivo": "Termo de referência (complemento), página 35", "motivo": "sem texto"}, True),
    ({"arquivo": "Avisos do portal", "motivo": "não abriu"}, True),
])
def test_termo_nao_lido_nao_e_dado_completo(nao_lido, aceita):
    assert (ESSENCIAL["validar"]({"dados_essenciais": COMPLETO, "nao_lido": [nao_lido]}, True) == []) is aceita
