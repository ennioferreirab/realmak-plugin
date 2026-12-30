"""Visão estratégica e texto objetivo no card (especificação v1, 10/12/2026)."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
VALIDAR = RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"
SCORE = ANALISADOR / "skills/score/scripts/score.py"
PARAMS = {
    "score": {"pontos": {"triagem": 30, "lote": 30, "margem": 40},
              "faixas_nota": {"baixa": 0, "media": 30, "oportunidade": 55, "alta": 75}},
    "precificacao": {"margem_minima_pct": 10, "tributos_pct": 15},
}


def _carregar(caminho: Path):
    spec = importlib.util.spec_from_file_location(caminho.stem, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vc = _carregar(VALIDAR)
score = _carregar(SCORE)

NOVO = "2026-12-10T12:00"

# Respostas esperadas no aceite do card 6811 (PE 32/2026, CAPES), conferidas no edital pelo Líder Realmak.
VISAO_6811 = [
    {"id": "registro_precos", "pergunta": "É registro de preços?", "situacao": "sem_alerta",
     "destaque": "Não.", "resposta": "Licitação comum.", "fonte": "Edital, preâmbulo e 1.1 (p. 1)", "exibir": True},
    {"id": "local_execucao", "pergunta": "Onde o serviço é executado?", "situacao": "sem_alerta",
     "destaque": "Brasília/DF.", "resposta": "2 prédios da CAPES.", "fonte": "TR 1.1 (p. 3)", "exibir": True},
    {"id": "preventiva_pecas", "pergunta": "A preventiva inclui peças?", "situacao": "atencao",
     "destaque": "Sim.", "resposta": "Peças e insumos devem estar no preço proposto.", "fonte": "TR 5.6 (p. 20)",
     "exibir": True},
    {"id": "pecas_caras", "pergunta": "Quem paga as peças de alto custo?",
     "situacao": "atencao", "destaque": "Indefinido.",
     "resposta": "O edital põe no preço, mas também prevê pagamento à parte.",
     "fonte": "TR 5.6 e 3.17; Anexo V 9.3", "exibir": True},
    {"id": "preco_gerador", "pergunta": "Quanto o edital paga pelos geradores?", "situacao": "sem_alerta",
     "destaque": "R$ 21,9 mil/mês (2 geradores).",
     "resposta": "Referência desejada: R$ 900/gerador (só a preventiva).",
     "fonte": "Anexo I(A), item 16.1 (p. 66)", "exibir": True,
     "comparacao": {"edital": {"valor": 21930.45, "unidade": "por mês, 2 geradores",
                               "inclui": "rotina mensal, revisão anual e reparos"},
                    "referencia": {"valor": 900, "unidade": "por gerador por mês", "inclui": "preventiva mensal"},
                    "mesma_base": False, "vezes": None}},
    {"id": "garantia_seguro", "pergunta": "A garantia exige seguro?", "situacao": "sem_alerta",
     "destaque": "Não.", "resposta": "A garantia aceita qualquer modalidade.", "fonte": "Edital 12.1",
     "exibir": False},
    {"id": "combustivel_gerador", "pergunta": "Quem paga o combustível do gerador?", "situacao": "atencao",
     "destaque": "O edital não diz.", "resposta": "A matriz de riscos atribui o abastecimento à CAPES.",
     "fonte": "Anexo da matriz de riscos", "exibir": True},
    {"id": "chiller", "pergunta": "Tem chiller no contrato?", "situacao": "atencao", "destaque": "Sim, 2 de 230 TR.",
     "resposta": "Exige autorização da fabricante (Trane) para dar manutenção.",
     "fonte": "TR 5.13; Anexo I(A) item 16.4", "exibir": True},
]


def _visao(**trocas):
    lista = copy.deepcopy(VISAO_6811)
    for ident, mudanca in trocas.items():
        item = next(i for i in lista if i["id"] == ident)
        item.update(mudanca)
    return lista


def test_visao_estrategica_do_6811_passa():
    assert vc.validar_visao_estrategica(VISAO_6811, obrigatoria=True) == []
    assert vc.validar_edital({"gerado_em": NOVO, "visao_estrategica": VISAO_6811}) == []


def test_destaque_se_le_sozinho_e_resposta_e_uma_linha_propria():
    # Texto real do card 6664 reprovado por Ennio (11/12/2026): a frase partida entre o destaque e a resposta.
    partida = _visao(local_execucao={"destaque": "Brasília/DF,", "resposta": "em 2 prédios da CAPES."})
    erros = vc.validar_visao_estrategica(partida, obrigatoria=True)
    assert any("terminada em ponto" in e for e in erros)
    assert any("começa em minúscula" in e for e in erros)
    solto = _visao(local_execucao={"destaque": "R$ 21,9 mil por mês"})
    assert any("terminada em ponto" in e for e in vc.validar_visao_estrategica(solto, obrigatoria=True))
    ponto_e_virgula = _visao(local_execucao={"resposta": "Sede; arquivo central."})
    assert any("ponto e vírgula" in e for e in vc.validar_visao_estrategica(ponto_e_virgula, obrigatoria=True))
    longa = _visao(local_execucao={"resposta": "A sede e o arquivo, que fica em um outro prédio na mesma cidade do órgão."})
    assert any("16 palavras" in e for e in vc.validar_visao_estrategica(longa, obrigatoria=True))
    for resposta in ("2 prédios: a sede e o Arquivo Central (Rádio Center).", "R$ 900 por gerador."):
        assert vc.validar_visao_estrategica(_visao(local_execucao={"resposta": resposta}), obrigatoria=True) == []


def test_valor_de_referencia_sempre_rotulado_como_referencia_desejada():
    # Adendo de Ennio (11/12/2026): sem o rótulo, parece que é o edital que paga o valor de referência.
    for resposta in ("Inclui reparos. Só a preventiva: R$ 900/gerador.", "Referência: R$ 900/gerador."):
        erros = vc.validar_visao_estrategica(_visao(preco_gerador={"resposta": resposta}), obrigatoria=True)
        assert any("Referência desejada: R$" in e for e in erros), resposta
    sem_valor = {"situacao": "nao_verificado", "destaque": "Sem valor divulgado.", "comparacao": None}
    solta = _visao(preco_gerador={**sem_valor, "resposta": "A referência é de R$ 900/gerador."})
    assert any("nunca só 'referência'" in e for e in vc.validar_visao_estrategica(solta, obrigatoria=True))
    termo = _visao(preco_gerador={**sem_valor, "resposta": "O termo de referência não traz preço."})
    assert vc.validar_visao_estrategica(termo, obrigatoria=True) == []


def test_pergunta_fixa_resposta_situacao_e_fonte():
    erros = vc.validar_visao_estrategica(_visao(chiller={"pergunta": "Chiller?"}), obrigatoria=True)
    assert any("texto fixo" in e for e in erros)
    erros = vc.validar_visao_estrategica(_visao(chiller={"fonte": ""}), obrigatoria=True)
    assert any("fonte obrigatório" in e for e in erros)
    erros = vc.validar_visao_estrategica(_visao(chiller={"resposta": ""}), obrigatoria=True)
    assert any("resposta obrigatório" in e for e in erros)
    erros = vc.validar_visao_estrategica(_visao(chiller={"situacao": None}), obrigatoria=True)
    assert any("situacao deve ser" in e for e in erros)
    erros = vc.validar_visao_estrategica(_visao(registro_precos={"situacao": "nao_se_aplica", "exibir": False}),
                                         obrigatoria=True)
    assert any("toda licitação" in e for e in erros)
    sem_local = [i for i in VISAO_6811 if i["id"] != "local_execucao"]
    assert any("Onde o serviço é executado?" in e for e in vc.validar_visao_estrategica(sem_local, obrigatoria=True))
    fora_de_ordem = [VISAO_6811[1], VISAO_6811[0], *VISAO_6811[2:]]
    assert any("ordem fixa" in e for e in vc.validar_visao_estrategica(fora_de_ordem, obrigatoria=True))


def test_resposta_sem_tarefa_sem_sigla_e_sem_clausula():
    tarefa = _visao(pecas_caras={"resposta": "Pedir esclarecimento ao órgão sobre quem paga."})
    assert any("sem tarefa" in e for e in vc.validar_visao_estrategica(tarefa, obrigatoria=True))
    clausula = _visao(pecas_caras={"resposta": "O TR 5.6 põe no preço e o Anexo V 9.3 prevê pagamento à parte."})
    assert any("cláusula" in e for e in vc.validar_visao_estrategica(clausula, obrigatoria=True))
    sigla = _visao(local_execucao={"resposta": "Reajuste pela CCT."})
    assert any("nome comum" in e for e in vc.validar_visao_estrategica(sigla, obrigatoria=True))
    longa = _visao(chiller={"resposta": "x " * 90})
    assert any("máximo 90" in e for e in vc.validar_visao_estrategica(longa, obrigatoria=True))


def test_preventiva_segue_a_clausula_geral_do_preco_e_nao_fica_indefinida():
    # Rodada real do 6811 com o 0.26.1: a divergência foi parar também na preventiva.
    indefinida = _visao(preventiva_pecas={"destaque": "Indefinido."})
    assert any("cláusula geral do preço" in e for e in vc.validar_visao_estrategica(indefinida, obrigatoria=True))
    assert vc.validar_visao_estrategica(_visao(pecas_caras={"destaque": "Indefinido."}), obrigatoria=True) == []


def test_comparacao_de_preco_mesma_unidade_e_sem_multiplicador_em_pacote():
    sem_unidade = _visao(preco_gerador={"comparacao": {"edital": {"valor": 21930.45},
                                                       "referencia": {"valor": 900, "unidade": "por gerador"},
                                                       "mesma_base": False, "vezes": None}})
    assert any("edital.unidade" in e for e in vc.validar_visao_estrategica(sem_unidade, obrigatoria=True))
    # O erro real: "12 vezes a referência" comparando o pacote dos 2 geradores com a preventiva de 1 gerador.
    vezes = _visao(preco_gerador={"resposta": "São 12 vezes a referência de R$ 900.",
                                  "comparacao": {**VISAO_6811[4]["comparacao"], "vezes": 12.2}})
    erros = vc.validar_visao_estrategica(vezes, obrigatoria=True)
    assert any("comparacao.vezes só com mesma_base" in e for e in erros)
    assert any("sem 'vezes'" in e for e in erros)
    um_valor = _visao(preco_gerador={"destaque": "R$ 21,9 mil/mês.", "resposta": "Com revisão anual e reparos."})
    assert any("os dois valores" in e for e in vc.validar_visao_estrategica(um_valor, obrigatoria=True))
    mesma = _visao(preco_gerador={"resposta": "Referência desejada: R$ 900/gerador (o edital paga 2 vezes).",
                                  "comparacao": {**VISAO_6811[4]["comparacao"], "mesma_base": True, "vezes": 2}})
    assert vc.validar_visao_estrategica(mesma, obrigatoria=True) == []


def test_analise_antiga_sem_campos_novos_continua_valida():
    antigo = {"gerado_em": "2026-11-20T10:00",
              "atencao": [{"titulo": "Credenciamento no CBMDF (NT 19)", "fonte": "TR 9.43"}],
              "habilitacao": [{"id": "hab-001", "rotulo": "Carta Socomec (3 UPS; item 16.2)"}]}
    assert vc.validar_edital(antigo) == []
    assert vc.validar_texto_habilitacao({"empresas": [{"empresa": "aforca", "exigencias": [
        {"id": "hab-001", "rotulo": "Carta Socomec (item 16.2)", "situacao": "verificar", "prova": "x"}]}]}) == []
    assert vc.validar_linhas_tecnica({"tipo": "manutencao", "conclusao": {"resumo": "x"}}) == []
    assert vc.validar_texto_precificacao({"resumo": "pela CCT", "cenarios": [{"nome": "item 16 +25%"}]}) == []
    novo = {**antigo, "gerado_em": NOVO}
    erros = vc.validar_edital(novo)
    assert any("visao_estrategica obrigatória" in e for e in erros)
    assert any("atencao[0].titulo" in e for e in erros)
    assert any("habilitacao[0].rotulo" in e for e in erros)


def test_objeto_em_blocos_de_valor():
    bons = [{"texto": "24 postos fixos", "valor_anual": 2981937.36, "fonte": "TR 5.1.13"},
            {"texto": "Materiais e serviços sob demanda", "valor_anual": 1500025.80, "ate": True, "fonte": "TR 5.5.3"}]
    assert vc.validar_objeto_blocos(bons) == []
    ruins = [{"texto": "Manutenção dos 3 UPS (item 16.2), sem BDI", "valor_anual": 140621.16}]
    erros = vc.validar_objeto_blocos(ruins)
    assert any("sem BDI" in e for e in erros) and any("cláusula" in e for e in erros)
    assert any("máximo 4" in e for e in vc.validar_objeto_blocos(bons * 3))


def test_conclusao_tecnica_em_linhas():
    tec = {"tipo": "manutencao", "gerado_em": NOVO, "conclusao": {
        "resumo": "x", "linhas": [
            {"rotulo": "Equipe", "texto": "24 postos fixos cobrem o serviço com folga (2,3 vezes a carga estimada)."},
            {"rotulo": "Fora da equipe fixa",
             "texto": "Materiais e serviços sob demanda (até R$ 1,5 mi por ano) pedem mão de obra à parte."},
            {"rotulo": "Depende de terceiros",
             "texto": "Plataforma de gestão em 90 dias, automação predial e análises de água e ar."}],
        "atencao": [{"titulo": "Prazos de atendimento de corretivas não constam do termo de referência",
                     "fonte": "TR 7.4.3"}]}}
    assert vc.validar_linhas_tecnica(tec) == []
    ruim = copy.deepcopy(tec)
    ruim["conclusao"]["linhas"][0]["rotulo"] = "Conclusão"
    ruim["conclusao"]["atencao"][0]["titulo"] = "Item 17 é pago só por demanda"
    erros = vc.validar_linhas_tecnica(ruim)
    assert any("rotulo deve ser" in e for e in erros) and any("atencao[0].titulo" in e for e in erros)
    sem = copy.deepcopy(tec)
    del sem["conclusao"]["linhas"]
    assert any("linhas obrigatória" in e for e in vc.validar_linhas_tecnica(sem))


def test_precificacao_vigencia_em_linhas_e_tres_cenarios_destacados():
    cen = [{"nome": n, "destaque": d} for n, d in (
        ("Base: teto, sem desconto", True), ("Lance 3% abaixo do teto", False),
        ("Lance 5% abaixo do teto (piso sugerido)", True), ("Lance 10% abaixo do teto", False),
        ("Crítico: serviços especializados +25%, materiais a 100% e mão de obra +5%", True))]
    prec = {"gerado_em": NOVO, "resumo": "Margem de 8,8% no teto, abaixo do mínimo de 10%.", "cenarios": cen,
            "vigencia_precificacao": {"linhas": [
                {"rotulo": "Vigência", "texto": "12 meses, prorrogável até 10 anos."},
                {"rotulo": "Reajuste", "texto": "Mão de obra pela convenção coletiva do DF (AForça: maio); "
                                                "insumos pelo INCC após 1 ano."},
                {"rotulo": "Efeito na margem", "destaque": "Sem perda nos primeiros 12 meses.",
                 "texto": "Atraso de 3 meses no repasse custa R$ 31,3 mil (0,6 ponto de margem)."}]}}
    assert vc.validar_texto_precificacao(prec) == []
    ruim = copy.deepcopy(prec)
    ruim["vigencia_precificacao"]["linhas"][1]["texto"] = "Mão de obra pela CCT do DF."
    ruim["cenarios"][1]["destaque"] = True
    ruim["cenarios"][4]["nome"] = "Crítico: item 16 +25%"
    erros = vc.validar_texto_precificacao(ruim)
    assert any("convenção coletiva" in e for e in erros)
    assert any("exatamente 3" in e for e in erros)
    assert any("cenarios[4].nome" in e for e in erros)


def test_habilitacao_parecer_prova_curta_entrega_e_tarefa():
    hab = {"gerado_em": NOVO, "empresas": [
        {"empresa": "aforca", "parecer": [
            {"rotulo": "Fecha", "texto": "Atestados do Grupamento de Apoio de Brasília e da Receita Federal cobrem a "
                                         "experiência exigida."},
            {"rotulo": "Decidem", "texto": "Ato societário atualizado e credenciamento no Corpo de Bombeiros do DF."}],
         "exigencias": [
             {"id": "hab-009", "rotulo": "Regularidade do FGTS", "situacao": "atende", "prova": "CRF nº 2026…",
              "prova_curta": "certidão do FGTS válida só até 10/12/2026, antes da sessão de 22/12",
              "acao": {"o_que": "Renovar a certidão do FGTS.", "quem": "Setor de licitações", "ate": "2026-12-21"},
              "entrega": "quando o pregoeiro pedir a habilitação"},
             {"id": "hab-020-01", "rotulo": "Carta de credenciamento Socomec (3 nobreaks de 160 kVA)",
              "situacao": "verificar", "prova": "", "entrega": "junto com a proposta",
              "acao": {"o_que": "Pedir a carta à Socomec ou subcontratar o fabricante.", "quem": "", "ate": ""}}]},
        {"empresa": "realmak", "parecer": [{"rotulo": "Barra", "texto": "sem atestado de barramento blindado."}],
         "exigencias": []}]}
    assert vc.validar_texto_habilitacao(hab) == []
    ruim = copy.deepcopy(hab)
    emp = ruim["empresas"][0]
    emp["parecer"][0]["texto"] = "AForça (CNPJ 03.325.530/0001-06): LG 3,99 e LC 6,10."
    emp["exigencias"][0]["prova_curta"] = "CRF nº 2026111101 (p.1, sicaf-6507d9f0.pdf), válido até 10/12/2026"
    emp["exigencias"][1]["acao"]["o_que"] = "Pedir a carta e esclarecer até 2026-12-17 se vale a do subcontratado (TR 4.2.2)"
    emp["exigencias"][1]["entrega"] = ""
    emp["exigencias"][1]["rotulo"] = "Carta Socomec (3 UPS 160 kVA; item 16.2)"
    erros = vc.validar_texto_habilitacao(ruim)
    for trecho in ("sem CNPJ", "índice contábil", "prova_curta: sem número", "acao.o_que: sem data",
                   "entrega obrigatória", "rotulo"):
        assert any(trecho in e for e in erros), trecho
    sem_parecer = copy.deepcopy(hab)
    del sem_parecer["empresas"][0]["parecer"]
    assert any("parecer obrigatório" in e for e in vc.validar_texto_habilitacao(sem_parecer))
    pulada = copy.deepcopy(hab)
    pulada["empresas"].append({"empresa": "una", "exigencias": [], "resumo": "Triagem: sem atestado."})
    assert any("empresas[2].parecer obrigatório" in e for e in vc.validar_texto_habilitacao(pulada))
    barra_e_fecha = copy.deepcopy(hab)
    barra_e_fecha["empresas"][1]["parecer"].append({"rotulo": "Fecha", "texto": "x"})
    assert any("só a linha Barra" in e for e in vc.validar_texto_habilitacao(barra_e_fecha))


def _pasta(tmp_path, edital, tec=None, prec=None):
    analise = tmp_path / "analise"
    analise.mkdir(parents=True)
    edital = {"prazos": [{"prazo": "Sessão pública", "data": "2099-01-10T09:00", "fonte": "Edital 1.1"}], **edital}
    (analise / "edital.json").write_text(json.dumps(edital), encoding="utf-8")
    for nome, dados in (("tecnica", tec), ("precificacao", prec)):
        if dados is not None:
            (analise / f"{nome}.json").write_text(json.dumps(dados), encoding="utf-8")
    return tmp_path


def test_score_copia_a_visao_completa_sem_mudar_score_nem_nota(tmp_path):
    pendente = _visao(preco_gerador={"situacao": "nao_verificado", "destaque": "Valor não conferido.",
                                     "resposta": "Depende da planilha da técnica.", "comparacao": None})
    completo = next(i for i in VISAO_6811 if i["id"] == "preco_gerador")
    com = score.calcular(_pasta(tmp_path / "a", {"visao_estrategica": pendente},
                                tec={"visao_estrategica": [completo]}), PARAMS)
    sem = score.calcular(_pasta(tmp_path / "b", {}), PARAMS)
    assert com["score"] == sem["score"] and com["nota"] == sem["nota"]
    assert sem["visao_estrategica"] is None
    final = {i["id"]: i for i in com["visao_estrategica"]}
    assert final["preco_gerador"]["situacao"] == "sem_alerta"
    assert [i["id"] for i in com["visao_estrategica"]] == [i["id"] for i in VISAO_6811]
    assert vc.validar_visao_estrategica(com["visao_estrategica"], obrigatoria=True) == []


def test_perguntas_iguais_no_validador_nas_diretrizes_no_contrato_e_na_skill():
    diretrizes = (ANALISADOR / "referencias/DIRETRIZES-DIRECAO.md").read_text(encoding="utf-8")
    contrato = (ANALISADOR / "referencias/card/CONTRATO.md").read_text(encoding="utf-8")
    skill = (RAIZ / "plugins/realmak/skills/analisar-edital/SKILL.md").read_text(encoding="utf-8")
    for ident, pergunta in vc.PERGUNTAS_VISAO.items():
        if ident == "preco_":
            continue
        assert f"| {ident} | {pergunta} |" in diretrizes, ident
        assert f"| `{ident}` | {pergunta} |" in contrato, ident
        assert f"| `{ident}` | {pergunta} |" in skill, ident
    exemplo = re.search(r"```json\n(\[\{\"id\": \"registro_precos\".*?)\n```", skill, re.S).group(1)
    assert vc.validar_visao_estrategica(json.loads(exemplo), obrigatoria=True) == []


def test_nome_antigo_fora_do_que_o_usuario_le():
    tec = (ANALISADOR / "skills/analise-tecnica/SKILL.md").read_text(encoding="utf-8")
    agents = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    assert '"Diretrizes da direção"' not in tec
    assert 'bloco `"Diretrizes da direção"`' not in agents
    for texto in (tec, agents):
        assert '"Visão estratégica"' in texto
    for nome in ("edital", "habilitacao", "tecnica", "precificacao"):
        exemplo = (ANALISADOR / f"referencias/card/exemplo/analise/{nome}.json").read_text(encoding="utf-8")
        assert "Diretrizes da direção" not in exemplo


# Rodada refeita do 6811 (tarefa 207, 0.26.1): o item `edital` gravou só a parte da Visão estratégica.
EDITAL_SO_VISAO_6811 = {
    "registro_precos": {"e_registro_precos": False, "fonte": "Edital, capa e 1.1 (p. 1)", "adesao": None,
                        "adesao_fonte": None, "limite_adesao": None, "limite_adesao_fonte": None,
                        "vigencia_ata": None, "vigencia_ata_fonte": None,
                        "resumo": "Não é registro de preços: licitação comum, contrato de 12 meses prorrogável."},
    "visao_estrategica": VISAO_6811,
    "objeto_blocos": [{"texto": "24 postos fixos", "valor_anual": 2980000, "ate": False, "fonte": "TR 1.1"}],
}


def test_edital_so_com_a_visao_e_recusado_porque_apaga_riscos_e_prazos(tmp_path):
    analise = tmp_path / "analise"
    analise.mkdir()
    (analise / "edital.json").write_text(json.dumps(EDITAL_SO_VISAO_6811, ensure_ascii=False), encoding="utf-8")
    erros = vc.validar_pasta(analise)["edital.json"]
    assert any("edital.json sem versao, gerado_em, cabecalho, atencao, prazos, habilitacao" in e for e in erros)
    assert vc.main([str(analise / "edital.json")]) != 0
    completo = {"versao": 1, "gerado_em": NOVO, "cabecalho": {"objeto": "manutenção predial"}, "atencao": [],
                "prazos": [], "habilitacao": [], **EDITAL_SO_VISAO_6811}
    assert vc.validar_edital_completo(completo) == []


def test_item_edital_sem_passos_que_limitem_a_rodada():
    # O daemon transforma `passos` em "Faça só esta parte da skill"; o item `edital` grava a análise inteira.
    fluxo = json.loads((ANALISADOR / "fluxo.json").read_text(encoding="utf-8"))
    edital = next(i for e in fluxo["etapas"] for i in e.get("itens", []) if i["id"] == "edital")
    assert "passos" not in edital


def test_pecas_pela_mesma_regra_em_toda_rodada():
    assert vc.validar_visao_estrategica(VISAO_6811, obrigatoria=True) == []
    # PE 217/2026 (card 7044): o termo põe peças no valor mensal e tira dele o rol de componentes caros.
    orgao = _visao(pecas_caras={"destaque": "O órgão.", "situacao": "sem_alerta",
                                "resposta": "Compressores, placas e motores são pagos à parte, por demanda."})
    assert vc.validar_visao_estrategica(orgao, obrigatoria=True) == []
    um_lado = _visao(pecas_caras={"resposta": "Compressores, placas e motores são pagos à parte, por demanda."})
    assert any("responda 'O órgão.'" in e for e in vc.validar_visao_estrategica(um_lado, obrigatoria=True))
    sem_como = _visao(pecas_caras={"destaque": "O órgão.", "resposta": "Compressores, placas e motores."})
    assert any("diga como o órgão paga" in e for e in vc.validar_visao_estrategica(sem_como, obrigatoria=True))
    sem_lados = _visao(pecas_caras={"resposta": "As cláusulas divergem."})
    assert any("os dois trechos" in e for e in vc.validar_visao_estrategica(sem_lados, obrigatoria=True))
    so_parte = _visao(preventiva_pecas={"destaque": "Não.", "resposta": "Peças saem da verba sob demanda."},
                      pecas_caras={"destaque": "O órgão.", "resposta": "Pela verba sob demanda, até R$ 1,5 mi/ano."})
    assert vc.validar_visao_estrategica(so_parte, obrigatoria=True) == []


def test_redacao_reprovada_por_ennio():
    chiller = _visao(chiller={"resposta": "Trane; manutenção só do fabricante ou de credenciada, com carta junto da proposta."})
    assert any("autorização da fabricante" in e for e in vc.validar_visao_estrategica(chiller, obrigatoria=True))
    tec = {"tipo": "manutencao", "gerado_em": NOVO, "conclusao": {"resumo": "x", "atencao": [
        {"titulo": "Chillers só podem ser mantidos pelo fabricante ou credenciada"}]}}
    assert any("autorização da fabricante" in e for e in vc.validar_linhas_tecnica(tec))
    for texto, troca in (("sem atestado de barramento blindado no Cérebro.", "no acervo da empresa"),
                         ("barramento blindado só em CAT de terceiro (2009).", "atestado em nome de terceiro")):
        erros = vc.texto_leitura(texto, "empresas[1].parecer[0].texto", 120)
        assert any(troca in e for e in erros), erros


def test_preco_sem_valor_e_recusado_quando_a_planilha_tem_a_linha(tmp_path):
    # Formato real do texto extraído do edital do 6811: descrição, unidade e valor em linhas separadas.
    extraidos = tmp_path / "extraidos"
    extraidos.mkdir()
    (extraidos / "edital.pdf.txt").write_text(
        "--- Página 65 ---\nMecânico de ar condicionado central\nOperador de ar condicionado central\n"
        "--- Página 66 ---\n1\nManutenção especializada em grupo motor \ngerador - GMG \nmês\n12\nMercado\n"
        " R$         21.930,45  R$              263.165,40 \n",
        encoding="utf-8",
    )
    sem_valor = {"id": "preco_gerador", "situacao": "nao_verificado", "destaque": "Sem valor próprio."}
    ar = {"id": "preco_ar_condicionado", "situacao": "nao_verificado", "destaque": "Sem valor por aparelho."}
    erros = vc.validar_preco_na_planilha({"visao_estrategica": [sem_valor, ar]}, extraidos)
    assert len(erros) == 1 and "R$ 21.930,45" in erros[0] and "p. 66" in erros[0]
    justificado = {**sem_valor, "preco_descartado": "A linha é de locação, não de manutenção."}
    assert vc.validar_preco_na_planilha({"visao_estrategica": [justificado]}, extraidos) == []
