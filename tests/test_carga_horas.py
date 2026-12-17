"""Contas da carga de ar-condicionado (Análise de edital v3, frente A): os números de Ennio e do card 6822.

Só comportamento observável: dias, horas, função, mês mais pesado, origem dos parâmetros e viabilidade por local.
"""

import json
import runpy
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
SKILLS = RAIZ / "plugins/realmak/skills"
sys.path.insert(0, str(SKILLS / "analisar-edital-manutencao/scripts"))

import calculo  # noqa: E402
import carga  # noqa: E402

CIDADES = runpy.run_path(str(SKILLS / "precificar-proposta-exequibilidade/scripts/cidades_atendidas.py"))
REGRAS = runpy.run_path(str(SKILLS / "precificar-proposta-exequibilidade/scripts/regras_grupo.py"))


def dados(escopo, aparelhos, equipe):
    return {
        "escopo": escopo, "aparelhos": aparelhos, "equipe": equipe, "requisitos": [], "pecas": [], "pontos": [],
        "testes": {"ciclo": ["Mês 1", None, None], "sla": ["SLA", "", "", "Atende", ""]},
        "conclusao": "Atende", "calendario": {"inicio": "2027-01-04"},
        "equipe_edital": {"busca": "TR e anexos lidos: o edital não fixa equipe", "fixada": False},
    }


def card_6822(equipe=None):
    """237 cassetes (mensal, trimestral, semestral e anual) mais o que o card 6822 já tinha fora dos cassetes."""
    outras = [
        ["Preventiva", "Programada", "Condensadoras, mensal", "R-02", 12, 16, "condensadora", 2.0, "Técnico e ajudante (dupla)", ""],
        ["Preventiva", "Programada", "Condensadoras, trimestral", "R-02", 4, 16, "condensadora", 1.5, "Técnico", ""],
        ["Preventiva", "Programada", "Condensadoras, semestral", "R-02", 2, 16, "condensadora", 3.0, "Técnico e ajudante (dupla)", ""],
        ["Preventiva", "Programada", "Ventiladores Sicflux", "R-03", 12, 49, "ventilador", 0.5, "Ajudante", ""],
        ["Preventiva", "Programada", "Filtros G3", "R-03", 4, 42, "filtro", 0.5, "Ajudante", ""],
        ["Documentação", "Indireta", "Relatório mensal", "R-10", 12, 1, "relatório", 6.0, "Técnico", ""],
        ["Responsabilidade técnica", "Indireta", "Visita trimestral do responsável técnico", "R-05", 4, 1, "visita", 4.0, "Engenheiro", ""],
        ["Gestão", "Indireta", "Gestão do contrato", "R-20", 12, 1, "mês", 20.0, "Técnico", ""],
        ["Responsabilidade técnica", "Indireta", "PMOC, laudos e ART", "R-18", 1, 1, "ano", 24.0, "Engenheiro", ""],
        ["Mobilização", "Indireta", "Vistoria técnica inicial", "R-04", 1, 1, "vistoria", 60.0, "Técnico", ""],
        ["Mobilização", "Indireta", "Intervenções corretivas do relatório inicial", "R-04", 1, 1, "pacote", 80.0, "Técnico e ajudante (dupla)", ""],
    ]
    cassetes = {"grupo": "unidades internas", "quantidade": 237, "frequencias": ["mensal", "trimestral", "semestral", "anual"],
                "requisito": "R-01"}
    equipe = equipe or [["Técnico especializado em VRF", 2, 168, 25, ""], ["Ajudante", 1, 168, 25, ""],
                        ["Engenheiro mecânico", 1, 0, 0, "visita"]]
    return dados(outras, [cassetes], equipe)


def calcular(d, **kw):
    P, versoes = carga.resolver_parametros(d, **kw)
    return calculo.calcular(d, P, versoes)


def test_110_aparelhos_semestral_e_corretivas_do_exemplo_de_ennio():
    d = dados([], [{"grupo": "splits", "quantidade": 110, "frequencias": ["semestral"]}],
              [["Técnico", 1, 176, 0, ""], ["Ajudante", 1, 176, 0, ""]])
    c = calcular(d)
    familia = c["aparelhos"][0]
    assert familia["dias_equipe"]["semestral"] == pytest.approx(7.86, abs=0.01)  # 110 / (2 x 7)
    assert familia["visitas_ano"] == {"semestral": 2}
    assert familia["falhas_mes"] == 5.5 and familia["falhas_faixa"] == [5, 6]


def test_card_6822_cassetes_dao_376_horas_por_mes_com_tres_pessoas():
    c = calcular(card_6822())
    assert c["num"]["req"] == pytest.approx(376.1, abs=0.05)
    assert c["num"]["disp"] == pytest.approx(429.0)  # 2 técnicos e 1 ajudante, 143 h cada
    cassetes = c["aparelhos"][0]
    assert cassetes["visitas_ano"] == {"mensal": 8, "trimestral": 2, "semestral": 1, "anual": 1}  # 12 por aparelho
    assert sum(cassetes["visitas_ano"].values()) == 12
    funcoes = {f["funcao"]: f for f in c["por_funcao"]}
    assert funcoes["Técnico"]["status"] == funcoes["Ajudante"]["status"] == "OK"
    assert funcoes["Técnico"]["demanda_h_mes"] + funcoes["Ajudante"]["demanda_h_mes"] + funcoes["Engenheiro"]["demanda_h_mes"] == pytest.approx(376.1, abs=0.1)
    assert funcoes["Engenheiro"]["status"] == "fora da capacidade"  # visita e laudo, sem horas na conta das duplas


def test_visitas_sem_mes_fixo_no_edital_sao_escalonadas_e_o_mes_pesado_vem_da_distribuicao():
    """6817: o edital não fixa o mês de cada aparelho; anual, semestral e trimestral de todos no mês 12 não é o plano."""
    c = calcular(card_6822())
    horas = [m["horas"] for m in c["meses"]]
    assert max(horas) < 1.01 * c["num"]["req"] and c["mes_pesado"]["cabe"]  # cada mês fica na média
    assert horas[0] == min(horas)  # o primeiro mês, com plano e inventário, recebe o mês mais leve
    assert sum(horas) == pytest.approx(12 * c["num"]["req"], abs=0.5)  # o total do ano não muda
    assert c["aparelhos"][0]["visitas_ano"] == {"mensal": 8, "trimestral": 2, "semestral": 1, "anual": 1}
    assert sum(sum(v.values()) for v in c["aparelhos"][0]["visitas_mes"]) == 237 * 12  # cada aparelho é visitado todo mês
    assert c["mes_pesado"]["se_concentrado"]["mes"] == 12 and not c["mes_pesado"]["se_concentrado"]["cabe"]
    assert ("Mês mais pesado acima da capacidade da equipe (1 = não cabe)", 0, "OK") in c["checks"]


def test_poucos_aparelhos_da_visita_anual_caem_em_meses_diferentes():
    c = calcular(dados([], [{"grupo": "self", "quantidade": 4, "frequencias": ["mensal", "anual"]}],
                       [["Técnico", 1, 176, 0, ""], ["Ajudante", 1, 176, 0, ""]]))
    anuais = [m.get("anual", 0) for m in c["aparelhos"][0]["visitas_mes"]]
    assert sorted(anuais) == [0] * 8 + [1] * 4


def test_so_concentra_quando_o_edital_manda_o_mes_pesado_testa_a_visita_anual_de_todos_no_mesmo_mes():
    d = card_6822()
    d["aparelhos"][0].update(concentrar_visitas=True, concentrar_fonte="TR 5.3: todas as visitas anuais em dezembro")
    c = calcular(d)
    pesado = c["mes_pesado"]
    assert pesado["mes"] == 12 and pesado["visitas"] == ["anual"] and "se_concentrado" not in pesado
    assert pesado["horas"] == pytest.approx(689.3, abs=0.1)  # 237 x 2 h + o resto do mês
    assert not pesado["cabe"]
    assert ("Mês mais pesado acima da capacidade da equipe (1 = não cabe)", 1, "ALERTA") in c["checks"]
    assert c["primeiro_ciclo"]["carga"] < c["primeiro_ciclo"]["capacidade"]  # o mês 1 só tem a mensal


def test_concentrar_sem_a_clausula_do_edital_e_recusado():
    sys.path.insert(0, str(SKILLS / "analisar-edital-manutencao/scripts"))
    import entrada  # noqa: PLC0415

    dados_ok = json.loads((SKILLS / "analisar-edital-manutencao/assets/exemplo-dados-v3.json").read_text(encoding="utf-8"))
    dados_ok["aparelhos"][0]["concentrar_visitas"] = True
    with pytest.raises(ValueError, match="concentrar_fonte"):
        entrada.validar(dados_ok)


def test_visita_maior_soma_quando_o_parametro_manda():
    base = calcular(card_6822())["num"]["req"]
    d = card_6822()
    d["parametros_card"] = {"preventiva.visita_maior_substitui_mensal": "nao"}
    assert calcular(d)["num"]["req"] > base + 30  # somar as visitas custa dezenas de horas por mês


def test_ordem_edital_card_tipo_grupo_reserva(tmp_path):
    painel = tmp_path / "instrucoes_ia.json"
    item = lambda valor, tipo: {"chave": "preventiva.semestral_dia_pessoa", "rotulo": "x", "valor": valor,  # noqa: E731
                                "unidade": "u", "tipo_servico": tipo}
    painel.write_text(json.dumps({"versao": 3, "versoes": {"instrucoes": 4, "parametros": 9}, "parametros": {"parametros_negocio": [
        item(6, "ar_condicionado_pequeno_medio"), item(5, None)]}}), encoding="utf-8")
    origem = lambda **kw: REGRAS["resolver"]("ar_condicionado_pequeno_medio", painel, **kw)["preventiva.semestral_dia_pessoa"]  # noqa: E731
    assert (origem()["valor"], origem()["origem"]) == (6, "tipo_servico")
    assert origem(card={"preventiva.semestral_dia_pessoa": 8})["origem"] == "card"
    edital = origem(card={"preventiva.semestral_dia_pessoa": 8}, edital={"preventiva.semestral_dia_pessoa": {"valor": 9, "fonte": "TR 5.2"}})
    assert (edital["valor"], edital["origem"], edital["fonte"]) == (9, "edital", "TR 5.2")
    assert REGRAS["resolver"]("outro_tipo", painel)["preventiva.semestral_dia_pessoa"]["origem"] == "grupo"
    assert REGRAS["versoes"](painel) == {"instrucoes": 4, "parametros": 9}
    sem_painel = REGRAS["resolver"]("ar_condicionado_pequeno_medio", tmp_path / "nao-existe.json")
    assert sem_painel["preventiva.semestral_dia_pessoa"]["origem"] == "reserva"
    assert sem_painel["preventiva.semestral_dia_pessoa"]["valor"] == 7 and "aviso" in sem_painel["preventiva.semestral_dia_pessoa"]


def test_tempo_do_edital_substitui_o_ritmo_do_painel():
    d = card_6822()
    d["parametros_edital"] = {"preventiva.mensal_min": {"valor": 60, "fonte": "TR 5.1"}}
    familia = calcular(d)["aparelhos"][0]
    assert familia["horas_visita"]["mensal"] == 1.0 and familia["base"]["mensal"] == "minutos"  # 60 min, sem folga
    assert familia["base"]["semestral"] == "dia"


def test_duracao_desconhecida_nao_vira_zero_nem_atende():
    d = card_6822()
    d["escopo"][5][7] = None  # relatório mensal sem duração
    d["escopo"][6][7] = "4"  # número gravado como texto vale como número
    c = calcular(d)
    assert c["parcial"]["atividades_sem_duracao"] == ["Relatório mensal"]
    assert c["num"]["parcial"] is True
    assert ("Atividades sem duração (horas parciais)", 1, "ALERTA") in c["checks"]
    assert calculo.num("8") == 8 and calculo.num("1,5") == 1.5 and calculo.num("") is None and calculo.num(True) is None
    legado = json.loads((SKILLS / "analisar-edital-manutencao/assets/exemplo-dados.json").read_text(encoding="utf-8"))
    legado["testes"]["ciclo"][1], legado["testes"]["ciclo"][2] = "8", "1"
    assert calculo.calcular(legado)["ciclo"] == "Não atende"  # antes saía "Atende": texto valia zero dos dois lados
    legado["testes"]["ciclo"][1] = None
    assert calculo.calcular(legado)["ciclo"] == "Indeterminado"


def test_equipe_minima_do_edital_vale_mais_que_a_estimativa():
    d = card_6822([["Técnico", 1, 168, 25, ""], ["Ajudante", 1, 168, 25, ""]])
    d["equipe_edital"] = {"busca": "TR 9.4: equipe mínima", "fixada": True, "minimo": {"Técnico": 3, "Ajudante": 1}, "fonte": "TR 9.4"}
    c = calcular(d)
    tecnico = next(f for f in c["por_funcao"] if f["funcao"] == "Técnico")
    assert tecnico["pessoas_equipe"] == 1 and tecnico["pessoas_usadas"] == 3 and tecnico["status"] == "REVER"
    assert c["num"]["disp"] == pytest.approx(3 * 143 + 143)  # a oferta usa o mínimo do edital
    d["equipe_edital"] = {"fixada": False}
    assert ("Busca da equipe mínima do edital não registrada (1 = falta)", 1, "ALERTA") in calcular(d)["checks"]


def test_exigencia_de_execucao_sem_atividade_aparece():
    d = card_6822()
    d["requisitos"] = [["R-01", "Execução", "Preventiva mensal", "TR 1", 237, "un", "Mensal", "Mão de obra", "Médio", "—"],
                       ["R-30", "Execução", "Relatório fotográfico por visita", "TR 9", None, "", "", "Mão de obra", "Baixo", "—"]]
    c = calcular(d)
    assert [x["id"] for x in c["exigencias"] if x["situacao"] == "sem atividade"] == ["R-30"]
    d["exigencias_sem_atividade"] = {"R-30": "Já está nas horas da visita"}
    assert next(x for x in calcular(d)["exigencias"] if x["id"] == "R-30")["situacao"] == "justificada"


def test_agenda_parte_servico_de_mais_de_um_dia_e_nao_encurta_o_expediente():
    c = calcular(card_6822())
    vistoria = next(t for t in c["agenda"]["tarefas"] if "Vistoria" in t["descricao"])
    assert vistoria["dias"] > 1 and vistoria["pendente_h"] == 0  # 60 h não cabem num dia: partido, sem "sem vaga"
    assert all(e["horas"] <= 8 + 1e-9 for e in c["agenda"]["eventos"])  # jornada inteira, nunca mais que ela
    assert c["agenda"]["eventos"][0]["inicio"] == "08:00"
    assert c["agenda"]["dias_uteis"] == 22  # 4/1 a 2/2/2027, sem fim de semana


def test_viabilidade_de_um_local_usa_12_km_por_litro():
    locais = [{"nome": "Natal/RN", "horas_mes": 376.1, "pessoas": 3, "km_mes": 660,
               "aparelhos": [{"tipo": "cassete", "quantidade": 237, "capacidade_tr_total": 441}]}]
    r = CIDADES["viabilidade"](locais, {"preco_litro": 6.02})
    local = r["locais"][0]
    assert r["parametros"]["km_por_litro"] == 12 and r["parametros"]["km_por_litro_fonte"] == "padrão do grupo"
    assert (local["litros_mes"], local["gasolina_mes"]) == (55.0, 331.1)
    assert local["capacidade_tr"] == 441.0 and local["horas_estrada_mes"] == 9.4
    # a base manda no consumo; pedágio e diária entram quando houver
    locais[0].update(pedagio_viagem=40, viagens_mes=2, diaria_dia=150, dias_diaria_mes=4)
    r = CIDADES["viabilidade"](locais, {"preco_litro": 6.02, "km_por_litro": 10})
    assert r["locais"][0]["litros_mes"] == 66.0 and r["locais"][0]["pedagio_mes"] == 80 and r["locais"][0]["diaria_mes"] == 600


def test_viabilidade_mede_a_rota_do_local_a_partir_da_capital():
    def rota(caminho):  # 150 km por estrada até o destino; sem serviço de rotas de verdade
        n = caminho.count(";")
        return {"code": "Ok", "distances": [[0] + [150_000] * n], "destinations": [{"distance": 10}] * (n + 1)}
    r = CIDADES["viabilidade"]([{"nome": "Mossoró/RN", "aparelhos": [{"tipo": "split", "quantidade": 10}]}],
                               {"preco_litro": 6.0}, uf="RN", consulta=rota)
    assert r["locais"][0]["km_ida"] == 150 and r["locais"][0]["km_mes"] == 300  # ida e volta, uma viagem por mês
    assert r["locais"][0]["litros_mes"] == 25.0


def test_divisor_de_aparelhos_por_dia_que_nao_bate_com_as_horas_gera_alerta():
    """A-86: dias da equipe, pessoas e unidade de tempo conferem com as horas da visita."""
    d = card_6822()
    assert calcular(d)["divisores"] == []
    d = card_6822()
    d["aparelhos"][0]["pessoas"] = 3
    d["aparelhos"][0]["perfil"] = "Técnico e ajudante (dupla)"  # a conta diz dupla e usa três pessoas
    c = calcular(d)
    assert any("dupla" in x for x in c["divisores"])
    assert ("Divisor de aparelhos por dia, pessoas ou unidade de tempo que não batem com as horas", 1, "ALERTA") in c["checks"]


def test_exigencia_de_execucao_sem_linha_de_custo_so_aparece_quando_a_precificacao_ligou_os_custos():
    """A-87: o sentido inverso (exigência sem custo) só vale depois que a precificação informou `custo_ref`."""
    d = card_6822()
    d["requisitos"] = [["R-01", "Execução", "Preventiva dos cassetes", "Termo, 4.1", "", "", "mensal", "Mão de obra", "Alto", ""],
                       ["R-02", "Execução", "Vistoria inicial", "Termo, 5.1", "", "", "início", "Mão de obra", "Médio", ""],
                       ["R-03", "Qualificação técnica", "Atestado de VRF", "Edital, 9", "", "", "habilitação", "—", "Médio", ""]]
    antes = {x["id"]: x for x in calcular(d)["exigencias"]}
    assert not any(x["sem_custo"] for x in antes.values())
    d["custo_ref"] = {"R-01": ["Equipe"]}
    depois = {x["id"]: x for x in calcular(d)["exigencias"]}
    assert depois["R-01"]["custos"] == ["Equipe"] and not depois["R-01"]["sem_custo"]
    assert depois["R-02"]["sem_custo"]  # execução sem linha de custo
    assert not depois["R-03"]["sem_custo"]  # habilitação não precisa de linha de custo
