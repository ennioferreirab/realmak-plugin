"""Serviço fora do DF (aviso médio) e limite de preço inexequível (aviso baixo) não mudam a nota (23/12/2026)."""

from __future__ import annotations

import copy
import json
import runpy
import shutil
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
AVISOS = runpy.run_path(str(RAIZ / "plugins/realmak/skills/analisar-edital/scripts/avisos_grupo.py"))
SCORE = runpy.run_path(str(RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"))
EXEMPLO = RAIZ / "agentes/analisador-edital/referencias/card/exemplo-v3"
NOVA = "2026-12-24T10:00"


def _edital(ufs=("MG",), atencao=(), **cabecalho):
    return {"gerado_em": NOVA, "cabecalho": {"tipo_objeto": "manutencao", "uf_execucao": list(ufs), **cabecalho}, "atencao": list(atencao)}


def _ponto(titulo, gravidade):
    return {"titulo": titulo, "gravidade": gravidade, "situacao": "aberto"}


@pytest.mark.parametrize(("ufs", "tipo", "fora"), [
    (["MG"], "manutencao", True), (["GO", "MT"], "outro_servico", True), (["DF"], "manutencao", False),
    (["DF", "GO"], "manutencao", False), (["MG"], "fornecimento", False), ([], "manutencao", False),
])
def test_servico_fora_do_df(ufs, tipo, fora):
    assert AVISOS["servico_fora_do_df"](_edital(ufs, tipo_objeto=tipo)) is fora


def test_estado_do_servico_e_obrigatorio_na_analise_nova():
    aviso = [_ponto("Serviço a 430 km de Brasília", "media")]
    for ufs in ([], ["Minas"], [None]):
        assert any("uf_execucao" in e for e in AVISOS["validar_edital"](_edital(ufs, aviso)))
    assert AVISOS["validar_edital"]({"gerado_em": NOVA, "cabecalho": None})
    assert AVISOS["validar_edital"](_edital(["DF"])) == []


@pytest.mark.parametrize(("texto", "so"), [
    ("Chegar em 24 h sem subcontratar, a cerca de 430 km de Brasília", True),
    ("Sem sede nem equipe em Uberlândia: execução por parceiro local", True),
    ("Subcontratação vedada e execução em Recife/PE, longe de Brasília", True),
    ("Equipe vem de Brasília: a margem fica negativa", True),
    ("Equipe a 430 km de Brasília: faltam dois técnicos", False),
    ("Equipe local pode ser 22, não 14: a margem cai a -5,2%", False),
    ("Contratar mais dois técnicos em Natal: a equipe entrega 300 das 420 h", False),
    ("Parceiro local a confirmar, sem cotação: a margem cai a 1%", False),
    ("Montar segunda dupla em Recife para o prazo de 48 h", False),
    ("Unidades fora da sede sem lista de aparelhos", False),
    ("Acesso a Brasília de Minas por estrada de terra, a 40 km de Brasília de Minas", False),
    ("Registro no conselho do DF em nome antigo e sem visto na Bahia", False),
    ("Salário do operador sem base: a margem cai a 2,7%", False),
])
def test_o_que_e_so_distancia(texto, so):
    assert AVISOS["so_distancia"](texto) is so


def _analise(tmp_path, nome, ufs, tecnica=None, precificacao=None):
    pasta = tmp_path / nome
    shutil.copytree(EXEMPLO, pasta)
    for arquivo, muda in (("edital", {}), ("tecnica", tecnica or {}), ("precificacao", precificacao or {})):
        caminho = pasta / "analise" / f"{arquivo}.json"
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        dados.update(copy.deepcopy(muda))
        if arquivo == "edital":
            dados["cabecalho"]["uf_execucao"] = ufs
        caminho.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    params, _ = SCORE["parametros"](SCORE["RAIZ"], pasta)
    return {c["chave"]: c for c in SCORE["calcular_v2"](pasta, params)["contas"]}


def test_distancia_nao_tira_ponto_de_execucao(tmp_path):
    tec = {"premissa_decisiva": False, "conclusao": {"viavel": "com_ressalvas", "ressalvas": ["Equipe a 430 km de Brasília"],
                                                    "atencao": [{"titulo": "Serviço em altura exige NR-35"}]}}
    assert _analise(tmp_path, "fora", ["MG"], tec)["executar"]["pontos"] == 30
    assert _analise(tmp_path, "df", ["DF"], tec)["executar"]["pontos"] == 20
    tec["conclusao"]["ressalvas"] += ["Prazo de urgência não definido no termo", 7]  # item malformado não derruba a nota
    assert _analise(tmp_path, "outra", ["MG"], tec)["executar"]["pontos"] == 20


def test_equipe_local_nao_vira_premissa_nem_estresse(tmp_path):
    bom = {"premissa_decisiva": False, "sensibilidade": [{"rotulo": "Peças 20% mais caras", "margem_pct": 6.0}],
           "margem_pct": 8.0, "margem_premissa_pct": None}
    ruim = {**bom, "premissa_decisiva": True, "premissa_motivo": "Equipe saindo de Brasília: a margem é negativa",
            "margem_premissa_pct": -50.0, "sensibilidade": [*bom["sensibilidade"], {"rotulo": "Equipe saindo de Brasília", "margem_pct": -90.0}]}
    assert _analise(tmp_path, "ruim", ["RN"], None, ruim)["lucro"] == _analise(tmp_path, "bom", ["RN"], None, bom)["lucro"]


@pytest.mark.parametrize(("titulo", "gravidade", "erra"), [
    ("Desconto acima de 25% pode ser tratado como proposta inexequível", "alta", True),
    ("Proposta e lance: desconto acima do limite de 25% é inexequível", "alta", True),
    ("Lance abaixo de 75% do teto é inexequível e desclassifica", "alta", True),
    ("Proposta abaixo de 85% do orçado exige garantia adicional da diferença", "alta", False),
    ("Itens com preço inexequível na planilha do órgão: 14 abaixo do custo", "alta", False),
    ("Desconto maior em um item obriga o mesmo desconto em todos", "alta", False),
    ("Desconto acima de 25%: o órgão pode pedir prova do preço", "baixa", False),
    ("Proposta e lance: preço acima do máximo ou inexequível desclassifica a proposta", "alta", False),
])
def test_limite_de_preco_inexequivel_e_risco_baixo(titulo, gravidade, erra):
    erros = AVISOS["validar_edital"](_edital(["DF"], [_ponto(titulo, gravidade)]))
    assert bool(erros) is erra


@pytest.mark.parametrize(("atencao", "trecho"), [
    ([_ponto("Serviço em Uberlândia/MG, a 430 km de Brasília", "media")], None),
    ([_ponto("Serviço em Uberlândia/MG, fora de Brasília", "media"),
      _ponto("Exige oficina em Uberlândia, longe de Brasília, já na habilitação", "alta")], None),
    ([_ponto("Subcontratação vedada e execução longe de Brasília", "alta")], "'media'"),
    ([], "leva um ponto"),
    ([_ponto("Manaus só se alcança por avião ou barco", "muito_alta")], None),
    ([_ponto("Polos atendidos só por lancha ou balsa", "muito_alta")], None),
    ([_ponto("Equipamento sem peça no mercado", "muito_alta")], "leva um ponto"),
    ([_ponto("Escolas a até 80 km da sede do município", "alta")], "leva um ponto"),
])
def test_servico_fora_de_brasilia_e_risco_medio(atencao, trecho):
    erros = AVISOS["validar_edital"](_edital(atencao=atencao))
    assert (not erros) if trecho is None else any(trecho in e for e in erros)


def test_compra_e_analise_antiga_nao_pedem_o_aviso():
    assert AVISOS["validar_edital"](_edital(tipo_objeto="fornecimento")) == []
    assert AVISOS["validar_edital"]({**_edital(), "gerado_em": "2026-12-20T10:00"}) == []


def test_tecnica_nao_trata_distancia_como_ressalva():
    validar, edital = AVISOS["validar_tecnica"], _edital()
    tec = {"gerado_em": NOVA, "conclusao": {"viavel": "nao", "ressalvas": ["A 430 km de Brasília não dá para chegar em 24 h"]}}
    assert len(validar(tec, edital)) == 2 and validar(tec, _edital(["DF"])) == []
    tec["conclusao"]["ressalvas"] = ["Equipe local não cobre a carga", {"texto": "Oficina longe de Brasília", "ref": "hab-012"}]
    assert validar(tec, edital) == []
    assert validar({"gerado_em": NOVA, "premissa_decisiva": True, "premissa_motivo": "Equipe saindo de Brasília dá prejuízo"}, edital)


def test_distancia_ate_brasilia_sai_com_uma_cidade_so():
    cidades = runpy.run_path(str(RAIZ / "plugins/realmak/skills/precificar-proposta-exequibilidade/scripts/cidades_atendidas.py"))

    def consulta(*_):
        raise AssertionError("sem origem, uma cidade só não consulta a rota")

    assert cidades["montar"](["Uberlândia/MG"], consulta=consulta)[0] is None
    cidades["montar"].__globals__["distancias"] = lambda partida, destinos, _c: ([430], [])
    saida, _ = cidades["montar"](["Uberlândia/MG"], origem="Brasília/DF")
    assert saida["origem"] == "Brasília" and saida["itens"] == [{"cidade": "Uberlândia", "uf": "MG", "km": 430}]


def test_preco_fora_do_df_parte_de_equipe_local():
    validar, edital = AVISOS["validar_precificacao"], _edital()
    prec = {"gerado_em": NOVA, "equipe_base": "local", "sensibilidade": [{"rotulo": "Peças em dobro", "margem_pct": 1}]}
    assert validar(prec, edital) == []
    assert validar({**prec, "equipe_base": "brasilia"}, edital) and validar({"gerado_em": NOVA}, edital)
    for rotulo, erra in (("Equipe saindo de Brasília", True), ("Dupla viajando de Brasília, com hospedagem", True),
                         ("Frete das peças saindo de Brasília 20% mais caro", False), ("Salário pela convenção do DF", False)):
        assert bool(validar({**prec, "sensibilidade": [{"rotulo": rotulo, "margem_pct": -90}]}, edital)) is erra
    assert validar({"gerado_em": NOVA}, _edital(["DF"])) == []
    assert validar({"gerado_em": NOVA, "pedido": {"modo": "preco"}}, edital) == []  # a pessoa informou o preço
