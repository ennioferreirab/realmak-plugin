"""Níveis e agrupamento das pendências da habilitação (CONTRATO.md, 10/12/2026): validação, contagem e score."""

from __future__ import annotations

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
VALIDAR = RAIZ / "plugins/realmak/skills/analisar-edital/scripts/validar_card.py"
SCORE = RAIZ / "agentes/analisador-edital/skills/score/scripts/score.py"


def _carregar(caminho: Path):
    spec = importlib.util.spec_from_file_location(caminho.stem, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vc = _carregar(VALIDAR)
score = _carregar(SCORE)
PARAMS = {"precificacao": {"margem_minima_pct": 10, "tributos_pct": 15}}


def _exig(ident, rotulo, situacao="atende", acao=True, **extra):
    item = {"id": ident, "rotulo": rotulo, "exigencia": rotulo, "fonte": "TR 9.1", "situacao": situacao}
    if acao:
        item["acao"] = {"tipo": "emitir", "o_que": f"Providenciar {rotulo}", "quem": "Analista", "ate": ""}
    if extra.get("nivel") in ("inabilita", "atencao"):
        extra.setdefault("motivo", f"Falta {rotulo}")
    item.update(extra)
    return item


def hab_nova() -> dict:
    """Caso do 6664 (CAPES): CBMDF inabilita, CREA a conferir, certidões e declarações agrupadas."""
    return {
        "versao": 1,
        "empresas": [
            {
                "empresa": "aforca",
                "aderencia": "media",
                "resumo": "Falta o credenciamento no CBMDF.",
                "exigencias": [
                    _exig("hab-005", "FGTS", nivel="rotina", grupo_aviso="certidoes_rotina", ordem_edital=5),
                    _exig("hab-009", "Certidão de falência", nivel="rotina", grupo_aviso="certidoes_rotina", ordem_edital=9),
                    _exig("hab-011", "Declaração do contador", nivel="rotina", grupo_aviso="declaracoes", ordem_edital=11),
                    _exig("hab-014", "Registro da empresa no CREA", nivel="atencao", ordem_edital=14),
                    _exig("hab-015", "Atestados técnico-operacionais", acao=False, ordem_edital=15),
                    _exig("hab-019", "Credenciamento no CBMDF (NT 19)", situacao="verificar", nivel="inabilita", ordem_edital=19),
                ],
                "pendencias": [{"ref": "hab-019"}, {"ref": "hab-014"}],
            }
        ],
    }


def test_habilitacao_com_niveis_valida():
    assert vc.validar_habilitacao(hab_nova()) == []


def test_analise_antiga_sem_nivel_continua_valida():
    hab = hab_nova()
    for x in hab["empresas"][0]["exigencias"]:
        x.pop("nivel", None)
        x.pop("grupo_aviso", None)
    assert vc.validar_habilitacao(hab) == []


def test_pendencia_sem_nivel_em_analise_nova_e_recusada():
    hab = hab_nova()
    del hab["empresas"][0]["exigencias"][0]["nivel"]
    del hab["empresas"][0]["exigencias"][0]["grupo_aviso"]
    erros = vc.validar_habilitacao(hab)
    assert any("FGTS" in e and "sem nivel" in e for e in erros)


def test_exigencia_comprovada_sem_acao_dispensa_nivel():
    hab = hab_nova()
    assert "nivel" not in hab["empresas"][0]["exigencias"][4]
    assert vc.validar_habilitacao(hab) == []


def test_valores_e_grupo_so_com_rotina():
    hab = hab_nova()
    hab["empresas"][0]["exigencias"][0]["nivel"] = "baixa"
    hab["empresas"][0]["exigencias"][3]["grupo_aviso"] = "certidoes_rotina"
    hab["empresas"][0]["exigencias"][1]["grupo_aviso"] = "outros"
    erros = vc.validar_habilitacao(hab)
    assert any("nivel deve ser um de" in e for e in erros)
    assert any("grupo_aviso só vale com nivel 'rotina'" in e for e in erros)
    assert any("grupo_aviso deve ser um de" in e for e in erros)


def test_rotina_exige_grupo():
    hab = hab_nova()
    del hab["empresas"][0]["exigencias"][0]["grupo_aviso"]
    assert any("exige grupo_aviso" in e for e in vc.validar_habilitacao(hab))


def test_credenciamento_cbmdf_nunca_e_rotina():
    hab = hab_nova()
    cbmdf = hab["empresas"][0]["exigencias"][5]
    cbmdf.update(nivel="rotina", grupo_aviso="certidoes_rotina")
    erros = vc.validar_habilitacao(hab)
    assert any("CBMDF" in e and "não é rotina" in e for e in erros)


def test_decisivas_nunca_rotina_mas_declaracao_sobre_elas_pode():
    for rotulo in ("Atestado de capacidade técnica", "CAT do engenheiro", "Registro no CREA", "Contrato social",
                   "Balanço e índices", "Carta do fabricante Trane", "Patrimônio líquido mínimo"):
        hab = hab_nova()
        hab["empresas"][0]["exigencias"][0].update(rotulo=rotulo, exigencia=rotulo)
        assert any("não é rotina" in e for e in vc.validar_habilitacao(hab)), rotulo
    hab = hab_nova()
    hab["empresas"][0]["exigencias"][2].update(rotulo="Declaração de indicação do responsável técnico")
    assert vc.validar_habilitacao(hab) == []
    hab["empresas"][0]["exigencias"][0].update(rotulo="Cadastro no SICAF", exigencia="Credenciamento no SICAF")
    assert vc.validar_habilitacao(hab) == []


def test_grupo_declaracoes_so_para_declaracao():
    hab = hab_nova()
    hab["empresas"][0]["exigencias"][0]["grupo_aviso"] = "declaracoes"
    assert any("grupo 'declaracoes'" in e for e in vc.validar_habilitacao(hab))


def test_id_repetido_na_empresa_e_rotulo_divergente_entre_empresas():
    hab = hab_nova()
    exigs = hab["empresas"][0]["exigencias"]
    exigs.append(copy.deepcopy(exigs[5]))
    assert any("repetido" in e for e in vc.validar_habilitacao(hab))
    hab = hab_nova()
    outra = copy.deepcopy(hab["empresas"][0])
    outra["empresa"] = "realmak"
    outra["exigencias"][5]["rotulo"] = "Corpo de Bombeiros"
    hab["empresas"].append(outra)
    assert any("rotulo diferente entre empresas" in e for e in vc.validar_habilitacao(hab))


def test_resumo_agrupa_rotina_e_poe_graves_primeiro():
    (emp,) = vc.resumo_pendencias(hab_nova())
    assert emp["a_fazer"] == 5
    assert emp["por_nivel"] == {"inabilita": 1, "atencao": 1, "rotina": 3}
    assert emp["linhas"] == [
        "[inabilita] hab-019 Credenciamento no CBMDF (NT 19)",
        "[atencao] hab-014 Registro da empresa no CREA",
        "Certidões de rotina: 2 a emitir/renovar",
        "Declarações a gerar (1)",
    ]
    assert emp["inabilita"] == ["hab-019"] and emp["nivel_estimado"] is False


def test_resumo_estima_analise_antiga_sem_descartar():
    hab = hab_nova()
    for x in hab["empresas"][0]["exigencias"]:
        x.pop("nivel", None)
        x.pop("grupo_aviso", None)
    (emp,) = vc.resumo_pendencias(hab)
    assert emp["nivel_estimado"] is True
    assert sum(emp["por_nivel"].values()) == emp["a_fazer"] == 5
    assert emp["inabilita"] == ["hab-019"]
    assert emp["grupos"]["certidoes_rotina"] == ["FGTS", "Certidão de falência"]


def test_resumo_pula_empresa_nao_aprofundada():
    hab = hab_nova()
    hab["empresas"].append({"empresa": "una", "resumo": "Não aprofundada nesta licitação.", "exigencias": [
        _exig("hab-019", "Credenciamento no CBMDF (NT 19)", situacao="verificar")]})
    assert [e["empresa"] for e in vc.resumo_pendencias(hab)] == ["aforca"]


def test_cli_pendencias(tmp_path):
    (tmp_path / "habilitacao.json").write_text(json.dumps(hab_nova()), encoding="utf-8")
    r = subprocess.run([sys.executable, str(VALIDAR), "--pendencias", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0
    assert json.loads(r.stdout)["empresas"][0]["por_nivel"]["inabilita"] == 1


def test_ref_em_atencao_tecnica():
    tec = {"conclusao": {"atencao": [{"titulo": "Credenciamento exigido", "ref": "hab-019"}]}}
    assert vc._validar_conclusao_tecnica(tec) == []
    tec["conclusao"]["atencao"][0]["ref"] = "CBMDF"
    assert any(".ref deve ser" in e for e in vc._validar_conclusao_tecnica(tec))


def test_score_conta_so_o_que_inabilita_e_liga_pela_ref():
    motivos = score.motivos_nota(hab_nova(), {}, {}, PARAMS)
    assert motivos[0] == {"sinal": "-", "texto": "Aforça: há pendência que pode inabilitar", "ref": "hab-019"}
    assert score.validar_motivos_nota([{"sinal": "-", "texto": "Aforça: 6 pendências que podem inabilitar"}] * 3)
    assert score.validar_motivos_nota(motivos + [{"sinal": "+", "texto": "Margem boa"}]) == []
    assert score.validar_motivos_nota([{"sinal": "-", "texto": "x", "ref": "CBMDF"}] * 3)


def test_score_sem_nivel_mantem_texto_antigo():
    hab = hab_nova()
    for x in hab["empresas"][0]["exigencias"]:
        x.pop("nivel", None)
    assert score.motivos_nota(hab, {}, {}, PARAMS)[0]["texto"].endswith("há documentos a conferir")


def test_codigo_interno_fora_do_texto_em_analise_nova():
    hab = hab_nova()
    hab["empresas"][0]["pendencias"] = [{"ref": None, "texto": "Cadastro no CAUFESP (hab-099)", "nivel": "atencao"}]
    hab["empresas"][0]["resumo"] = "Decisivo em aberto: CBMDF (hab-019)."
    erros = vc.validar_habilitacao(hab)
    assert sum("código interno" in e for e in erros) == 2
    for x in hab["empresas"][0]["exigencias"]:
        x.pop("nivel", None)
        x.pop("grupo_aviso", None)
    assert vc.validar_habilitacao(hab) == []


def test_pendencias_por_referencia():
    hab = hab_nova()
    assert vc.validar_habilitacao(hab) == []
    hab["empresas"][0]["pendencias"] = ["Credenciamento no CBMDF não localizado"]
    assert any("em análise nova use" in e for e in vc.validar_habilitacao(hab))
    hab["empresas"][0]["pendencias"] = [{"ref": "hab-019"}, {"ref": "hab-019"}, {"ref": "hab-777"},
                                       {"ref": None, "texto": ""}]
    erros = vc.validar_habilitacao(hab)
    assert any("repetida" in e for e in erros)
    assert any("'hab-777'" in e for e in erros)
    assert any("precisa de texto" in e for e in erros) and any("precisa de nivel" in e for e in erros)


def test_pendencias_em_texto_continuam_validas_em_analise_antiga():
    hab = hab_nova()
    for x in hab["empresas"][0]["exigencias"]:
        x.pop("nivel", None)
        x.pop("grupo_aviso", None)
    hab["empresas"][0]["pendencias"] = ["Credenciamento no CBMDF não localizado"]
    assert vc.validar_habilitacao(hab) == []


def test_ainda_pendentes_ref():
    hab = hab_nova()
    hab["ultima_conferencia"] = {"ainda_pendentes_ref": ["hab-019", "hab-014"], "resumo": "1 inabilita, 1 de atenção"}
    assert vc.validar_habilitacao(hab) == []
    hab["ultima_conferencia"]["ainda_pendentes_ref"] = ["CBMDF"]
    assert any("ainda_pendentes_ref" in e for e in vc.validar_habilitacao(hab))


def test_ressalva_com_ref_vai_para_o_motivo():
    tec = {"conclusao": {"viavel": "com_ressalvas", "ressalvas": [
        {"texto": "Sem credenciamento no Corpo de Bombeiros do DF", "ref": "hab-015"},
        "Plataforma de gestão em 90 dias"],
        "atencao": [{"titulo": "Plataforma de gestão em 90 dias"}]}}
    motivos = score.motivos_nota({}, tec, {}, PARAMS)
    assert {"sinal": "-", "texto": "Sem credenciamento no Corpo de Bombeiros do DF", "ref": "hab-015"} in motivos
    assert score.validar_ressalva_tecnica(tec) == []
    assert score.validar_motivos_nota(motivos, tec) == []
    sem_ref = [{k: v for k, v in m.items() if k != "ref"} for m in motivos]
    assert any("hab-015" in p for p in score.validar_motivos_nota(sem_ref, tec))


def test_ressalva_em_string_herda_ref_do_ponto_de_atencao():
    tec = {"conclusao": {"viavel": "com_ressalvas", "ressalvas": ["CAT do engenheiro sem vínculo"],
                         "atencao": [{"titulo": "CAT do engenheiro sem vínculo", "ref": "hab-014"}]}}
    assert score.motivos_nota({}, tec, {}, PARAMS)[1].get("ref") == "hab-014"
    erros = vc._validar_conclusao_tecnica(tec)
    assert any("hab-014" in e for e in erros)


def test_ressalva_objeto_no_validador_do_card(tmp_path):
    tec = {"conclusao": {"ressalvas": [{"texto": "Sem credenciamento no CBMDF", "ref": "hab-015"},
                                       {"texto": "x", "ref": "hab-015"}, {"texto": "y", "ref": "CBMDF"},
                                       {"texto": "z", "ref": "hab-016", "fonte": "TR"}]}}
    erros = vc._validar_conclusao_tecnica(tec)
    assert any("repetida" in e for e in erros)
    assert any("ressalvas[2].ref" in e for e in erros)
    assert any("sobrou fonte" in e for e in erros)
    (tmp_path / "analise").mkdir()
    (tmp_path / "analise" / "habilitacao.json").write_text(json.dumps(
        {"empresas": [{"exigencias": [{"id": "hab-015"}]}]}), encoding="utf-8")
    erros = vc._validar_refs_tecnica(tec, tmp_path)
    assert erros == ["conclusao.ressalvas[3].ref 'hab-016' não existe em habilitacao.json"]


def test_ponto_de_atencao_com_ref_exige_ressalva_com_ref():
    tec = {"conclusao": {"ressalvas": ["Plantão 24x7 exige base local", "Técnicos sem certificados DEIF"],
                         "atencao": [{"titulo": "Base em São Paulo"},
                                     {"titulo": "Certificados DEIF dos técnicos", "ref": "hab-016"}]}}
    erros = vc._validar_conclusao_tecnica(tec)
    assert any("atencao[1] aponta hab-016" in e for e in erros)
    tec["conclusao"]["ressalvas"][1] = {"texto": "Técnicos sem certificados DEIF", "ref": "hab-016"}
    assert vc._validar_conclusao_tecnica(tec) == []
    motivos = score.motivos_nota({}, {**tec, "conclusao": {**tec["conclusao"], "viavel": "com_ressalvas"}}, {}, PARAMS)
    assert {"sinal": "-", "texto": "Técnicos sem certificados DEIF", "ref": "hab-016"} in motivos


def _pasta_com_hab(tmp_path, exigencias):
    (tmp_path / "analise").mkdir(parents=True, exist_ok=True)
    (tmp_path / "analise" / "habilitacao.json").write_text(json.dumps(
        {"empresas": [{"empresa": "aforca", "exigencias": exigencias}]}), encoding="utf-8")
    return tmp_path


def test_texto_corrido_nao_repete_pendencia(tmp_path):
    pasta = _pasta_com_hab(tmp_path, [
        _exig("hab-015", "Credenciamento da empresa no CBMDF (NT 19)", "nao_atende", nivel="inabilita"),
        _exig("hab-019", "Carta do fabricante: Socomec (3 nobreaks UPS)", "nao_atende", nivel="inabilita"),
        _exig("hab-020", "Carta sindical e CCT usada na proposta", "nao_atende", nivel="atencao"),
    ])
    prec = {"empresa_precificada": "aforca", "resumo": "Margem de 1%. Ressalva de habilitação: falta o CBMDF.",
            "condicoes": [{"id": "c1", "texto": "Cotar baterias de UPS e serviços da Socomec."},
                          {"id": "c2", "texto": "Conferir a CCT dos cargos."},
                          {"id": "c3", "texto": "O preço só vale com as pendências que inabilitam resolvidas; ver Plano."},
                          {"id": "c4", "texto": "Habilitação depende de hab-015."}]}
    erros = vc.validar_precificacao(prec, pasta)
    assert any(e.startswith("resumo: repete") for e in erros)
    assert any("condicoes[3].texto: tire o código" in e for e in erros)
    assert not any("condicoes[0]" in e or "condicoes[1]" in e or "condicoes[2]" in e for e in erros)
    tec = {"conclusao": {"resumo": "Equipe cobre a carga. Faltam o CBMDF e a carta da Socomec. Baterias de UPS sem dono.",
                         "atencao": [{"titulo": "Credenciamento no CBMDF", "ref": "hab-015"}],
                         "ressalvas": [{"texto": "Sem credenciamento no CBMDF", "ref": "hab-015"}]}}
    erros = vc._checar_pendencia_repetida([("conclusao.resumo", tec["conclusao"]["resumo"])], pasta, {"hab-015"})
    assert len(erros) == 1 and "Faltam o CBMDF" in erros[0]


def test_risco_do_edital_x_nivel():
    edital = {"atencao": [{"titulo": "Vistoria ou declaração do RT: sem isso, inabilita",
                           "destino": {"tipo": "exigencia", "ref": "hab-016"}}]}
    assert any("tire \"inabilita\"" in e for e in vc.validar_edital(edital))
    hab = {"empresas": [{"empresa": "aforca", "exigencias": [
        _exig("hab-016", "Declaração de vistoria ou do RT", "nao_atende", nivel="rotina", grupo_aviso="declaracoes")]}]}
    assert any("não é rotina" in e for e in vc.validar_risco_x_nivel(edital, hab))
    hab["empresas"][0]["exigencias"][0].update(nivel="atencao")
    hab["empresas"][0]["exigencias"][0].pop("grupo_aviso")
    assert vc.validar_risco_x_nivel(edital, hab) == []


def test_codigo_fora_do_texto_em_precificacao_topo_e_nota_do_cerebro(tmp_path):
    prec = {"empresa_precificada": "aforca", "resumo": "Margem de 12%.",
            "cenarios": [{"rotulo": "Base", "nota": "vale se hab-001 for resolvido"}],
            "condicoes": [{"id": "c1", "texto": "o preço só vale se hab-010-02 for resolvido"}]}
    erros = vc.validar_precificacao(prec, tmp_path)
    assert any(e.startswith("cenarios[0].nota") for e in erros)
    assert any(e.startswith("condicoes[0].texto") for e in erros)
    assert vc.textos_com_codigo({"motivos_nota": [{"texto": "Sem CBMDF", "ref": "hab-015"}], "sintese": "ok"}) == []
    assert vc.textos_com_codigo({"sintese": "Falta hab-001"})
    hab = {"pesquisa_incompleta": [{"empresa": "realmak", "motivo": "A busca por disjuntor devolveu 102 documentos; hab-010"}]}
    erros = vc._validar_pesquisa_incompleta(hab)
    assert any("código interno" in e for e in erros) and any("bastidor" in e for e in erros)
    hab["pesquisa_incompleta"][0]["motivo"] = "Atestados de disjuntor conferidos só em parte no Cérebro; pode haver prova não lida."
    assert vc._validar_pesquisa_incompleta(hab) == []
    (tmp_path / "analise").mkdir()
    (tmp_path / "relatorio").mkdir()
    (tmp_path / "relatorio" / "topo.json").write_text(json.dumps({"sintese": "Falta hab-001"}), encoding="utf-8")
    assert vc.validar_pasta(tmp_path / "analise")["relatorio/topo.json"]


def test_prosa_sem_numero_e_ato_societario():
    hab = {"resultado": "Mais aderente: AForça, com 6 pendências.", "empresas": [{"empresa": "aforca",
           "resumo": "Pendências a fazer: 6 inabilitam, 5 de atenção, 9 de rotina.", "resultado": "Condicionada ao CBMDF.",
           "exigencias": [_exig("hab-002", "Ato constitutivo e administradores", "nao_atende", nivel="inabilita",
                                motivo="Ato mais recente achado é de EIRELI; falta o ato da transformação.")]}]}
    erros = vc.validar_habilitacao(hab)
    assert any(e.startswith("resultado: tire o número") for e in erros)
    assert any(e.startswith("empresas[0].resumo: tire o número") for e in erros)
    assert not any(e.startswith("empresas[0].resultado:") for e in erros)
    assert any("ato societário" in e for e in erros)
    hab["empresas"][0]["exigencias"][0]["motivo"] = "A transformação em LTDA não está registrada na Junta."
    assert not any("ato societário" in e for e in vc.validar_habilitacao(hab))
    hab["empresas"][0]["exigencias"][0].update(nivel="atencao", motivo="Falta a cópia do ato de transformação.")
    assert not any("ato societário" in e for e in vc.validar_habilitacao(hab))


def test_cat_fora_do_quadro_e_motivo_com_nivel():
    prova = "CAT CREA-MG 2995058/2023 de Ladislau, eng. eletricista; Moisés e Ladislau não constam como RT na certidão."
    cat = _exig("hab-018", "CAT do engenheiro eletricista", "atende", nivel="atencao", motivo="")
    cat.update(prova=prova, acao={"o_que": "Indicar o eletricista que participará", "quem": "RT", "ate": ""})
    hab = {"resultado": "Mais aderente: AForça.", "empresas": [{"empresa": "aforca", "resumo": "", "exigencias": [cat]}]}
    erros = vc.validar_habilitacao(hab)
    assert any("exige motivo" in e for e in erros)
    assert any("não é RT atual nem do quadro" in e for e in erros)
    cat.update(situacao="parcial", motivo="Ladislau e Moisés não são RT atual; o TR 9.41.1 aceita membro da equipe: falta o compromisso")
    erros = vc.validar_habilitacao(hab)
    assert not any("exige motivo" in e or "nem do quadro" in e for e in erros)
    cat.update(situacao="atende", prova="CAT de William Souza Rodrigues, RT atual no CREA-DF.", motivo="")
    cat.pop("acao")
    assert not any("nem do quadro" in e or "exige motivo" in e for e in vc.validar_habilitacao(hab))


def test_contagem_por_extenso_na_prosa():
    erros = vc.contagem_na_prosa([("porque", "Ainda inabilitam: CAT e CBMDF (quatro pendências)"),
                                  ("resumo", "Três inabilitam e duas de atenção."),
                                  ("ok", "Há pendência que pode inabilitar; uma empresa atende.")])
    assert [e.split(":")[0] for e in erros] == ["porque", "resumo"]
    assert score.CONTAGEM_PENDENCIAS.search("Ainda inabilitam: CAT (quatro pendências)")
    assert not score.CONTAGEM_PENDENCIAS.search("AForça: há pendências que podem inabilitar")


def test_prova_em_topicos():
    hab = hab_nova()
    hab["gerado_em"] = "2026-12-14T19:30"
    item = hab["empresas"][0]["exigencias"][-1]
    item["prova_curta"] = "atestado de 2023 sem grupo gerador"
    item["prova"] = "Atestado lido no acervo sem o equipamento pedido. " * 8 + "\nCópias: a.pdf /brain/abrir/aforca/x"

    def erros(h):
        return [e for e in vc.validar_habilitacao(h) if "prova_itens" in e or "Exigido" in e]

    assert any("parágrafo" in e for e in erros(hab))

    antiga = copy.deepcopy(hab)
    antiga["gerado_em"] = "2026-12-14T17:00"
    assert erros(antiga) == []

    linhas = copy.deepcopy(hab)
    linhas["empresas"][0]["exigencias"][-1]["prova"] = "- Comprovado: " + "a" * 200 + "\n- O que falta: " + "b" * 100
    assert erros(linhas) == []

    item["prova_itens"] = [{"rotulo": "Comprovado", "texto": "Um atestado."}, {"rotulo": "O que falta", "texto": "Gerador."}]
    assert erros(hab) == []
    item["prova_itens"] = [{"rotulo": "Só um", "texto": "Um atestado."}]
    assert any("de 2 a 4" in e for e in erros(hab))
    item["prova_itens"] = [{"rotulo": "Comprovado", "texto": "Exigido: gerador."}, {"rotulo": "Falta", "texto": "Gerador."}]
    assert any("Exigido" in e for e in erros(hab))


def test_prova_sem_bastidor():
    hab = hab_nova()
    hab["gerado_em"] = "2026-12-14T20:00"
    item = hab["empresas"][0]["exigencias"][-1]
    copias = "\nCópias: atestado - 2015-10-09 - CMB - 16bf8faa.pdf /brain/abrir/aforca/x"
    item["prova"] = "- Comprovado: atestado do Colégio Militar de Brasília (09/10/2015), p. 1." + copias

    def erros(h):
        return [e for e in vc.validar_habilitacao(h) if "linguagem natural" in e]

    assert erros(hab) == []

    for campo, texto in (
        ("prova", "atestado - 2015-10-09 - CMB - 16bf8faa.pdf, p. 1" + copias),
        ("prova", "p. 1 (OCR conferido contra a imagem da página)" + copias),
        ("prova", "atestado conferido (/brain/abrir/aforca/x)" + copias),
        ("prova", "Cópias: a.pdf /brain/abrir/aforca/x\ne ainda falta o gerador"),
        ("motivo", "Leitura visual: falta o gerador"),
    ):
        ruim = copy.deepcopy(hab)
        ruim["empresas"][0]["exigencias"][-1][campo] = texto
        assert erros(ruim), texto

    ruim["empresas"][0]["exigencias"][-1]["prova_itens"] = [{"rotulo": "Comprovado", "texto": "Visto no texto indexado."}]
    assert any("prova_itens[0].texto" in e for e in erros(ruim))
    ruim["gerado_em"] = "2026-12-14T19:00"
    assert erros(ruim) == []
