"""Confere a definição distribuída e as saídas que o card consome."""

import json
import os
import re
import subprocess
import sys
from datetime import date
from graphlib import TopologicalSorter
from pathlib import Path

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[1]
AGENTES = RAIZ / "agentes"
ANALISADOR = AGENTES / "analisador-edital"
SKILLS = RAIZ / "plugins/realmak/skills"
EXEMPLO = ANALISADOR / "referencias/card/exemplo/analise"
EMPRESAS = ("aforca", "realmak", "una", "nortfort")


def ler_json(arquivo):
    return json.loads(arquivo.read_text(encoding="utf-8"))


def test_manifestos_e_contexto():
    for chave, titulo in (
        ("analisador-edital", "Analisador de Edital"),
        ("garimpo", "Garimpo"),
        ("montagem-proposta", "Montagem Proposta"),
        ("revisor", "Revisor"),
        ("ocr", "Leitor de imagens"),
    ):
        pasta = AGENTES / chave
        manifesto = ler_json(pasta / "agente.json")
        assert manifesto["acao"] == chave
        assert manifesto["titulo"] == titulo
        assert type(manifesto["chat"]) is bool
        assert type(manifesto["funil"]) is bool
        assert isinstance(manifesto["depende_de"], list)
        assert all(isinstance(f, str) for f in manifesto["ferramentas"])
        assert (pasta / "AGENTS.md").is_file()
    analisador = ler_json(ANALISADOR / "agente.json")
    assert (analisador["tipo"], analisador["tier"]) == ("gestor", "T2")
    assert {"buscar_web", "abrir_pagina", "baixar_documento", "preencher_card", "registrar_pendencia_coleta"} <= set(
        analisador["ferramentas"]
    )
    cerebro_v2_crm = {
        "cerebro_empresas",
        "cerebro_habilitacao",
        "cerebro_buscar_fichas",
        "cerebro_provar",
        "cerebro_mapa",
        "cerebro_buscar_texto",
        "cerebro_relacoes",
        "cerebro_rt_comprovado",
        "cerebro_documentos_da_entidade",
        "cerebro_documentos_ligados",
        "cerebro_buscar_entidades",
    }
    assert cerebro_v2_crm <= set(analisador["ferramentas"])
    assert not {f"cerebro_{acao}" for acao in ("buscar", "fatos", "esquema", "consulta", "provas")} & set(
        analisador["ferramentas"]
    )
    assert (ANALISADOR / "GESTOR.md").stat().st_size
    montagem = ler_json(AGENTES / "montagem-proposta/agente.json")
    assert montagem["depende_de"] == []
    assert montagem["funil"] is True and montagem["chat"] is True
    assert not montagem.get("chat_card") and "tipo" not in montagem
    assert {
        "dados_empresa",
        "disputa_documentos",
        "disputa_adicionar",
        "documentos_recorrentes",
        "registrar_recorrente",
        "emitir_certidoes_paralelo",
        "abrir_pagina",
        "baixar_documento",
        *cerebro_v2_crm,
    } <= set(montagem["ferramentas"])
    assert not {f"cerebro_{acao}" for acao in ("buscar", "fatos", "esquema", "consulta", "provas")} & set(
        montagem["ferramentas"]
    )
    revisor = ler_json(AGENTES / "revisor/agente.json")
    assert (revisor["tier"], revisor["ferramentas"], revisor["funil"]) == ("T3", ["registrar_erro_revisao"], False)
    ocr = ler_json(AGENTES / "ocr/agente.json")
    assert (ocr["tier"], ocr["funil"], ocr["chat"]) == ("T1", False, False)
    contexto = AGENTES / "contexto"
    assert set(EMPRESAS) <= ler_json(contexto / "empresas.json")["cerebros"].keys()
    for arquivo in ("prompt_empresa.md", "prompt_sistema.md"):
        assert (contexto / arquivo).stat().st_size


def test_skills_unicas_e_frontmatter():
    locais = {p.parent.name for p in (ANALISADOR / "skills").glob("*/SKILL.md")}
    assert locais == {
        "coletar-edital",
        "pasta-licitacao",
        "guia-leitura-edital",
        "planilha-tr",
        "analise-tecnica",
        "conferir-habilitacao",
        "cotacao-fornecedor",
        "score",
        "checar-suspensao",
    }
    assert not (ANALISADOR / ".agents/skills").exists()
    assert not (ANALISADOR / "skills-plugin.json").exists()
    assert locais.isdisjoint(p.parent.name for p in SKILLS.glob("*/SKILL.md"))
    for p in [*SKILLS.glob("*/SKILL.md"), *(p for p in AGENTES.rglob("SKILL.md") if p.parent.name != "templates")]:
        meta = yaml.safe_load(p.read_text(encoding="utf-8").split("---", 2)[1])
        assert meta["name"] == p.parent.name, p
        assert isinstance(meta["description"], str) and meta["description"].strip(), p


def test_fluxo_e_referencias():
    fluxo = ler_json(ANALISADOR / "fluxo.json")
    assert fluxo["versao"] == 9
    assert [e["id"] for e in fluxo["etapas"]] == ["E0", "E1", "G1", "EC", "GE", "E2", "G2", "E3", "G3"]
    ids = set()
    saidas = {}
    etapas = {}
    for etapa in fluxo["etapas"]:
        assert etapa["id"] not in ids and etapa["id"] != "documento"
        assert etapa["titulo"].strip()
        ids.add(etapa["id"])
        etapas[etapa["id"]] = etapa
        if etapa.get("portao"):
            decisoes = etapa["decisoes"]
            assert "seguir" in decisoes
            assert set(decisoes) <= {"seguir", "parar", "humano", "rerodar", "precos"}
            continue
        itens = etapa["itens"]
        deps = {i["id"]: set(i.get("depende_de", [])) for i in itens}
        assert all(d <= deps.keys() for d in deps.values())
        assert len(list(TopologicalSorter(deps).static_order())) == len(itens)
        for item in itens:
            assert item["id"] not in ids and item["id"] != "documento"
            ids.add(item["id"])
            assert 0 < len(item["titulo"]) <= 120
            assert len(item.get("passos", "")) <= 200
            if item.get("tolera_falha"):
                assert item.get("depende_de"), f"{item['id']}: tolera_falha exige depende_de"
            if "saida" in item:
                saida = item["saida"]
                assert not Path(saida).is_absolute() and ".." not in Path(saida).parts
                assert saida not in saidas
                saidas[saida] = item["id"]
            if item["modo"] == "skill":
                nome = item["skill"]
                assert item["tier"] in ("T1", "T2") and item["saida"]
                assert any((base / nome / "SKILL.md").is_file() for base in (ANALISADOR / "skills", SKILLS)), nome
            elif item["modo"] == "baixar":
                assert item["tier"] == "T0" and item["empresa"] in EMPRESAS
                assert "cmd" not in item and "skill" not in item
            else:
                assert (item["modo"], item["tier"], item["cmd"][0]) == ("script", "T0", "python3")
                cmd = item["cmd"]
                assert all(set(re.findall(r"\{[^}]+\}", p)) <= {
                    "{licitacao_id}", "{pasta_agente}", "{pasta_agente_def}", "{pasta_licitacao}",
                } for p in cmd)
                assert Path(cmd[1].replace("{pasta_agente_def}", str(ANALISADOR))).is_file()
    assert set(saidas) >= {f"analise/{p.name}" for p in EXEMPLO.glob("*.json")}
    e0 = {i["id"]: i for i in etapas["E0"]["itens"]}
    assert set(e0) == {"coleta"}
    coleta = e0["coleta"]
    assert (coleta["modo"], coleta["skill"], coleta["tier"], coleta["saida"]) == (
        "skill", "coletar-edital", "T2", "fontes/coleta.json",
    )
    e1 = {i["id"]: i for i in etapas["E1"]["itens"]}
    assert set(e1) == {"resumo", "mapa", "edital", "tr-itens", "planilha-tr"}
    assert not e1["resumo"].get("depende_de")
    assert not e1["mapa"].get("depende_de")
    assert set(e1["edital"]["depende_de"]) == {"resumo", "mapa"}
    tr_itens = e1["tr-itens"]
    assert (tr_itens["modo"], tr_itens["skill"], tr_itens["tier"]) == ("skill", "planilha-tr", "T1")
    assert tr_itens["depende_de"] == ["mapa"] and tr_itens["saida"] == "analise/tr.json"
    assert "passos" not in tr_itens and not tr_itens.get("sempre")
    planilha_tr = e1["planilha-tr"]
    assert (planilha_tr["modo"], planilha_tr["tier"]) == ("script", "T0")
    assert planilha_tr["depende_de"] == ["tr-itens"]
    assert planilha_tr["saida"] == "analise/termo-de-referencia.xlsx"
    assert not planilha_tr.get("sempre")
    assert etapas["G1"]["portao"] is True and etapas["G1"]["decisoes"] == ["seguir", "parar", "humano", "rerodar"]
    ec = {i["id"]: i for i in etapas["EC"]["itens"]}
    assert set(ec) == {"triagem-cerebro"}
    triagem = ec["triagem-cerebro"]
    assert (triagem["skill"], triagem["tier"]) == ("cerebro", "T2")
    assert not triagem.get("depende_de") and triagem["saida"] == "fontes/triagem_cerebro.json"
    assert etapas["GE"]["portao"] is True and etapas["GE"]["decisoes"] == ["seguir", "parar", "humano"]
    gestor = (ANALISADOR / "GESTOR.md").read_text(encoding="utf-8")
    secao_g1 = gestor.split("## G1 · ", 1)[1].split("\n## ", 1)[0]
    secao_ge = gestor.split("## GE · ", 1)[1].split("\n## ", 1)[0]
    assert "triagem_cerebro.json" not in secao_g1 and "empresas_selecionadas" not in secao_g1
    assert "triagem_cerebro.json" in secao_ge and "empresas_selecionadas" in secao_ge
    assert "Parar no GE não descarta o card" in secao_ge
    e2 = {i["id"]: i for i in etapas["E2"]["itens"]}
    assert "cerebro" not in e2
    parciais = {f"habilitacao-{empresa}" for empresa in EMPRESAS}
    for empresa in EMPRESAS:
        pesquisa = e2[f"pesquisa-habilitacao-{empresa}"]
        assert (pesquisa["skill"], pesquisa["tier"], pesquisa["empresa"]) == ("analisar-habilitacao", "T1", empresa)
        assert empresa in pesquisa["passos"] and not pesquisa.get("depende_de")
        assert not pesquisa.get("tolera_falha")
        assert pesquisa["saida"] == f"fontes/habilitacao/{empresa}/candidatos.json"
        baixar = e2[f"baixar-habilitacao-{empresa}"]
        assert (baixar["modo"], baixar["tier"], baixar["empresa"]) == ("baixar", "T0", empresa)
        assert baixar["depende_de"] == [pesquisa["id"]]
        assert baixar["entrada"] == pesquisa["saida"]
        assert baixar["saida"] == f"fontes/habilitacao/{empresa}/downloads.json"
        item = e2[f"habilitacao-{empresa}"]
        assert (item["skill"], item["tier"], item["empresa"]) == ("analisar-habilitacao", "T2", empresa)
        assert empresa in item["passos"] and item["depende_de"] == [baixar["id"]]
        assert item["tolera_falha"] is True
        assert item["saida"] == f"analise/habilitacao/{empresa}.json"
    final = e2["habilitacao"]
    assert set(final["depende_de"]) == parciais and final["tolera_falha"] is True
    assert final["saida"] == "analise/habilitacao.json" and final["tier"] == "T2"
    tecnica = e2["tecnica"]
    assert tecnica["depende_de"] == ["habilitacao"] and tecnica["tier"] == "T2"
    assert "passos" not in tecnica, "item tecnica não pode ter passos restritivo (faria o daemon pular o HTML da skill)"
    assert "rerodar" in etapas["G2"]["decisoes"]
    assert {nome for nome, etapa in e2.items() if etapa.get("cerebro_apoio")} == {"pecas", "tecnica"}
    pecas = e2["pecas"]
    assert pecas["tier"] == "T1" and pecas["skill"] == "cotar-pecas-materiais-licitacoes"
    assert not pecas.get("depende_de") and pecas["saida"] == "fontes/pecas.json"
    e3 = {i["id"]: i for i in etapas["E3"]["itens"]}
    assert set(e3) == {"precificacao", "score", "selo-preco"}
    # "Nova precificação" refaz só a precificação: a conferência do rótulo precisa rodar em toda rodada.
    assert e3["selo-preco"]["sempre"] is True and "--so-exequivel" in e3["selo-preco"]["cmd"]
    assert pecas["saida"] in e3["precificacao"]["passos"]
    assert e3["score"]["depende_de"] == ["precificacao"]


def test_visao_fluxo_contrato_canvas():
    visao = ler_json(ANALISADOR / "visao.json")
    assert visao["versao"] == 1
    assert visao["gerado_de"]["plugin_versao"] == "0.57.11"
    destinos_validos = {"proxima", "parar", "humano", "rerodar", "precos"}
    itens_por_id = {}
    for etapa in visao["etapas"]:
        assert isinstance(etapa["objetivo"], str) and etapa["objetivo"].strip()
        assert isinstance(etapa["criterios"], list) and etapa["criterios"]
        if "portao" in etapa:
            portao = etapa["portao"]
            assert isinstance(portao["objetivo"], str) and portao["objetivo"].strip()
            for decisao in portao["decisoes"]:
                assert decisao["destino"] in destinos_validos
        for grupo in etapa["grupos"]:
            for item in grupo["itens"]:
                itens_por_id[item["id"]] = item
                assert isinstance(item["objetivo"], str) and item["objetivo"].strip()
                assert isinstance(item["criterios"], list)
                assert item["skill_origem"] in {"agente", "plugin", None}
                if item["skill"] is not None:
                    assert item["skill_origem"] in {"agente", "plugin"}
                    assert isinstance(item["skill_caminho"], str) and item["skill_caminho"].endswith("/SKILL.md")
                    assert "SKILL.md" in item["skill_arquivos"]
                else:
                    assert item["skill_origem"] is None and item["skill_caminho"] is None
                    assert item["skill_arquivos"] == []
    assert itens_por_id["tecnica"]["skill_origem"] == "agente"
    assert itens_por_id["tecnica"]["skill_caminho"] == "analisador-edital/skills/analise-tecnica/SKILL.md"
    assert itens_por_id["tr-itens"]["skill_origem"] == "agente"
    assert itens_por_id["tr-itens"]["skill_caminho"] == "analisador-edital/skills/planilha-tr/SKILL.md"
    assert itens_por_id["planilha-tr"]["skill_origem"] == "agente"
    assert itens_por_id["habilitacao"]["skill_origem"] == "plugin"
    assert itens_por_id["habilitacao"]["skill_caminho"] == "analisar-habilitacao/SKILL.md"


def test_scripts_aceitam_chave_externa_e_rejeitam_caminho_inseguro(tmp_path):
    chave = "pncp-02292266000180-1-000164-2026"
    pasta = tmp_path / chave
    (pasta / "anexos/h1/envios/u1").mkdir(parents=True)
    (pasta / "anexos/h2/envios/u2").mkdir(parents=True)
    (pasta / "extraidos/anexos/h1/envios/u1").mkdir(parents=True)
    (pasta / "manifesto.json").write_text(json.dumps({"versao": 1, "chave": chave, "licitacao_id": None}), encoding="utf-8")
    (pasta / "anexos/h1/envios/u1/2-edital-no-47-2026.pdf").write_bytes(b"%PDF-1.4")
    (pasta / "anexos/h2/envios/u2/1-edital.pdf").write_bytes(b"%PDF-1.4")
    (pasta / "extraidos/anexos/h1/envios/u1/2-edital-no-47-2026.pdf.txt").write_text(
        "--- Página 1 ---\nEdital nº 47/2026\n--- Página 2 ---\nQualificação técnica e atestado de capacidade\n",
        encoding="utf-8",
    )
    env = {**os.environ, "PASTA_LICITACOES": str(tmp_path), "NOME_AGENTE": "analisador-edital"}

    resumo_py = str(ANALISADOR / "skills/pasta-licitacao/scripts/resumo_conlicitacao.py")
    localizar_py = str(ANALISADOR / "skills/guia-leitura-edital/scripts/localizar.py")
    score_py = str(ANALISADOR / "skills/score/scripts/score.py")

    r_resumo = subprocess.run([sys.executable, resumo_py, chave], env=env, capture_output=True, text=True, check=True)
    dados_resumo = json.loads(r_resumo.stdout)
    assert dados_resumo["situacao"] == "sem_resumo"
    assert dados_resumo["licitacao_id"] == chave
    assert "pendencia" not in dados_resumo

    # O resumo é só sugestão: sem arquivo e sem consulta ao site, o item conclui com pendência e não pula a leitura do edital.
    numerica = tmp_path / "123"
    numerica.mkdir()
    (numerica / "manifesto.json").write_text("{}", encoding="utf-8")
    env_sem_site = {k: v for k, v in env.items() if not k.startswith("CONLICITACAO_")} | {"HOME": str(tmp_path), "REALMAK_CRM_ENV": ""}
    r_falha = subprocess.run([sys.executable, resumo_py, "123"], env=env_sem_site, capture_output=True, text=True, check=True)
    assert "pendencia" in json.loads(r_falha.stdout)

    r_mapa = subprocess.run([sys.executable, localizar_py, chave], env=env, capture_output=True, text=True, check=True)
    assert "mapa:" in r_mapa.stdout
    mapa_json = ler_json(pasta / "agents/analisador-edital/fontes/mapa_leitura.json")
    assert mapa_json["licitacao_id"] == chave
    assert len(mapa_json["documentos"]) == 1
    assert mapa_json["documentos"][0]["arquivo"] == "2-edital-no-47-2026.pdf"
    assert mapa_json["documentos"][0]["paginas"] == 2
    assert any("1-edital.pdf" in a for a in mapa_json["avisos"])

    r_score = subprocess.run([sys.executable, score_py, chave], env=env, capture_output=True, text=True, check=True)
    assert json.loads(r_score.stdout)["score"] >= 0
    assert (pasta / "agents/analisador-edital/relatorio/topo.json").is_file()

    for invalida in ("../etc", "a/b", "..", ""):
        for script in (resumo_py, localizar_py, score_py):
            proc = subprocess.run([sys.executable, script, invalida], env=env, capture_output=True, text=True)
            assert proc.returncode != 0, f"{script} aceitou chave insegura {invalida!r}"


@pytest.mark.parametrize(("arquivo", "objetos", "listas"), [
    ("edital", ("cabecalho",), ("atencao", "prazos", "habilitacao", "declaracoes", "proposta", "impugnacao",
                                "perguntas_tecnico", "avisos", "nao_lido", "documentos")),
    ("habilitacao", (), ("empresas", "cobertura", "emitiveis", "perguntas_tecnico")),
    ("tecnica", ("conclusao",), ("itens", "cotacoes_online", "escopo", "equipe", "sla", "arquivos")),
    ("precificacao", (), ("cenarios", "componentes", "cotacoes_online", "arquivos")),
])
def test_contrato_do_card(arquivo, objetos, listas):
    exemplo = ler_json(EXEMPLO / f"{arquivo}.json")
    assert exemplo["versao"] == 1 and isinstance(exemplo["gerado_em"], str)
    for campo in objetos:
        assert isinstance(exemplo[campo], dict)
    for campo in listas:
        assert isinstance(exemplo[campo], list)
    if arquivo == "edital":
        assert "portal_sessao" in exemplo["cabecalho"]
        _validar_portal_sessao(exemplo["cabecalho"]["portal_sessao"])
        _validar_valor_estimado_cabecalho(exemplo["cabecalho"])
        assert "vigencia" in exemplo
        _validar_vigencia(exemplo["vigencia"])
    if arquivo == "tecnica":
        for ressalva in exemplo["conclusao"]["ressalvas"]:
            assert isinstance(ressalva, str) and ressalva.strip()
        for ponto in exemplo["conclusao"]["atencao"]:
            assert isinstance(ponto, dict)
            assert {"titulo", "o_que_fazer", "fonte"} <= ponto.keys()
            assert all(isinstance(ponto[k], str) and ponto[k].strip() for k in ("titulo", "o_que_fazer", "fonte"))
        assert isinstance(exemplo["entrega"].get("vigencia"), str) and exemplo["entrega"]["vigencia"].strip()
        assert isinstance(exemplo["entrega"].get("vigencia_fonte"), str) and exemplo["entrega"]["vigencia_fonte"].strip()
    if arquivo == "precificacao":
        assert "vigencia_precificacao" in exemplo
        _validar_vigencia_precificacao(exemplo["vigencia_precificacao"])
    if arquivo == "habilitacao":
        assert exemplo["mais_aderente"] in (*EMPRESAS, None)
        assert {e["empresa"] for e in exemplo["empresas"]} == set(EMPRESAS)
        linhas = {(c["empresa"], c["exigencia"], c["fonte"]): c for c in exemplo["cobertura"]}
        grupos = {linha["fonte"]: linha["grupo"] for linha in ler_json(EXEMPLO / "edital.json")["habilitacao"]}
        for empresa in exemplo["empresas"]:
            assert empresa["aderencia"] in {"alta", "media", "baixa", "nao_atende"}
            for exigencia in empresa["exigencias"]:
                assert exigencia["situacao"] in {"atende", "parcial", "nao_atende", "verificar"}
                assert {"exigencia", "fonte", "situacao", "prova", "validade"} <= exigencia.keys()
                registro = linhas[empresa["empresa"], exigencia["exigencia"], exigencia["fonte"]]
                assert type(registro["eliminatoria"]) is bool
                assert registro["estado"] in {"prova_lida", "vias_esgotadas", "falha", "pendente"}
                assert all({"via", "consulta", "resultado"} <= t.keys() for t in registro["tentativas"])

                if "grupo" in exigencia:
                    assert exigencia["grupo"] == grupos[exigencia["fonte"]]
                if "motivo" in exigencia:
                    assert exigencia["situacao"] != "atende" and 0 < len(exigencia["motivo"]) <= 120
                if "acao" in exigencia:
                    acao = exigencia["acao"]
                    assert acao["o_que"] and acao["quem"]
                    assert acao["ate"] == "" or date.fromisoformat(acao["ate"]).isoformat() == acao["ate"]
        if "pesquisa_incompleta" in exemplo:
            assert isinstance(exemplo["pesquisa_incompleta"], list)
            aliases = set()
            for alerta in exemplo["pesquisa_incompleta"]:
                assert alerta["empresa"] in EMPRESAS and alerta["empresa"] not in aliases
                aliases.add(alerta["empresa"])
                assert alerta["motivo"]
            assert {linha["empresa"] for linha in linhas.values() if linha["estado"] == "falha"} <= aliases


def test_montagem_proposta_e_assinaturas():
    visao = ler_json(AGENTES / "montagem-proposta/visao.json")
    assert visao["agente"] == "montagem-proposta"
    assert visao["gerado_de"]["plugin_versao"] == "0.57.11"
    for rel in (
        "plugins/realmak/skills/redigir-declaracoes/SKILL.md",
        "plugins/realmak/skills/montar-documentacao-disputa/SKILL.md",
        "agentes/montagem-proposta/AGENTS.md",
    ):
        texto = (RAIZ / rel).read_text(encoding="utf-8")
        assert "disputa_adicionar" in texto and "assinaturas" in texto
    conferir = (ANALISADOR / "skills/conferir-habilitacao/SKILL.md").read_text(encoding="utf-8")
    assert "assinatura_motivo" in conferir and "assinaturas_pdf.py" in conferir
    assert "MINUTA" in conferir and "indice-envio.json" in conferir
    assert "etapa_envio" in conferir and "ordem_edital" in conferir and "item_edital" in conferir
    assert "bloqueia" in conferir and "momento" in conferir and "risco_inabilitacao" in conferir
    assert "motivo_bloqueio" in conferir and "conferencia" in conferir
    for rel in (
        "plugins/realmak/skills/montar-documentacao-disputa/SKILL.md",
        "agentes/montagem-proposta/AGENTS.md",
    ):
        texto = (RAIZ / rel).read_text(encoding="utf-8")
        assert "pendente: true" in texto and "motivo" in texto and "indice-envio.json" in texto
        assert "etapa_envio" in texto and "ordem_edital" in texto and "item_edital" in texto and "nao_enviar" in texto
        assert "bloqueia" in texto and "momento" in texto and "risco_inabilitacao" in texto
        assert "motivo_bloqueio" in texto and "como_assinar" in texto
        assert "IA/INTERMEDIÁRIOS/montagem-proposta/" in texto and "Entregas da IA" in texto
        assert "emitir-certidoes" in texto and "emitir_certidoes_paralelo" in texto
    emitir_dir = SKILLS / "emitir-certidoes"
    assert (emitir_dir / "SKILL.md").is_file()
    assert (emitir_dir / "references/emissores.md").is_file()
    assert (emitir_dir / "scripts/emitir_certidao.py").is_file()
    contrato = (ANALISADOR / "referencias/card/CONTRATO.md").read_text(encoding="utf-8")
    assert "Critério de bloqueio da disputa (fonte única)" in contrato
    assert "risco_inabilitacao" in contrato and "ate_convocacao" in contrato
    edital_skill = (SKILLS / "analisar-edital/SKILL.md").read_text(encoding="utf-8")
    assert "prazos[].grupo" in edital_skill and "motivo_bloqueio" not in edital_skill
    hab_skill = (SKILLS / "analisar-habilitacao/SKILL.md").read_text(encoding="utf-8")
    assert "bloqueia" in hab_skill and "momento" in hab_skill and "risco_inabilitacao" in hab_skill
    assert "puladas de propósito na escolha de empresas (GE)" in hab_skill and "pesquisa_incompleta" in hab_skill
    red_skill = (SKILLS / "redigir-declaracoes/SKILL.md").read_text(encoding="utf-8")
    assert "como_assinar" in red_skill and "pagina" in red_skill and "local" in red_skill


def test_coletar_edital_preencher_card_sobrescrever():
    skill = (ANALISADOR / "skills/coletar-edital/SKILL.md").read_text(encoding="utf-8")
    assert "nunca sobrescreve" not in skill.lower()
    for termo in ("sobrescrever", "fonte", "valores_atuais", "situacao", "resumo IA"):
        assert termo in skill


def _validar_valor_estimado_cabecalho(cabecalho):
    if "valor_estimado_fonte" in cabecalho:
        fonte = cabecalho["valor_estimado_fonte"]
        assert fonte is None or (isinstance(fonte, str) and fonte.strip())
    if "valor_estimado_escopo" in cabecalho:
        assert cabecalho["valor_estimado_escopo"] in {"global", "lote", "item", None}


def test_contrato_valor_estimado_edital():
    skill = (SKILLS / "analisar-edital/SKILL.md").read_text(encoding="utf-8")
    for termo in (
        "valor_estimado_fonte",
        "valor_estimado_escopo",
        '"global"',
        '"lote"',
        '"item"',
        "soma dos lotes",
    ):
        assert termo in skill

    _validar_valor_estimado_cabecalho({
        "valor_estimado": 10200000.0,
        "valor_sigiloso": False,
        "valor_estimado_fonte": "Edital 2.1; TR anexo I p. 4",
        "valor_estimado_escopo": "global",
    })
    _validar_valor_estimado_cabecalho({
        "valor_estimado": None,
        "valor_sigiloso": True,
        "valor_estimado_fonte": "Edital 4.3 (orçamento sigiloso)",
        "valor_estimado_escopo": None,
    })
    _validar_valor_estimado_cabecalho({"valor_estimado": 50000.0, "valor_sigiloso": False})

    with pytest.raises(AssertionError):
        _validar_valor_estimado_cabecalho({"valor_estimado_escopo": "total"})
    with pytest.raises(AssertionError):
        _validar_valor_estimado_cabecalho({"valor_estimado_fonte": "   "})


def _validar_portal_sessao(portal_sessao):
    if portal_sessao is None:
        return
    assert isinstance(portal_sessao, dict)
    assert set(portal_sessao) - {"cadastro_previo"} == {"nome", "url", "id_no_portal", "fonte"}
    assert isinstance(portal_sessao["nome"], str) and portal_sessao["nome"].strip()
    url = portal_sessao["url"]
    assert url is None or (isinstance(url, str) and url.startswith(("http://", "https://")))
    id_no_portal = portal_sessao["id_no_portal"]
    assert id_no_portal is None or (isinstance(id_no_portal, str) and id_no_portal.strip())
    assert isinstance(portal_sessao["fonte"], str) and portal_sessao["fonte"].strip()


def test_contrato_portal_sessao_edital():
    skill = (SKILLS / "analisar-edital/SKILL.md").read_text(encoding="utf-8")
    for termo in (
        "portal_sessao",
        "Compras.gov.br",
        "SISLOG",
        "BLL",
        "Licitações-e",
        "usuarioNome",
        "numeroCompra",
    ):
        assert termo in skill
    assert "acompanhamento-compra?compra=" not in skill

    card_6623_sislog = {
        "nome": "SISLOG",
        "url": "https://sislog.go.gov.br/",
        "id_no_portal": "124137",
        "fonte": "Edital 2.3; Aviso PNCP/DJE",
    }
    _validar_portal_sessao(card_6623_sislog)

    # Edital sem portal no texto: resolvido pelos metadados do PNCP (usuarioNome + numeroCompra)
    pncp_sem_portal_no_edital = {
        "nome": "SISLOG",
        "url": "https://sislog.go.gov.br/",
        "id_no_portal": "124137",
        "fonte": "PNCP",
    }
    _validar_portal_sessao(pncp_sem_portal_no_edital)

    pncp_url_nula = {
        "nome": "Compras.gov.br",
        "url": None,
        "id_no_portal": "90012/2026",
        "fonte": "PNCP",
    }
    _validar_portal_sessao(pncp_url_nula)
    _validar_portal_sessao(None)

    with pytest.raises(AssertionError):
        _validar_portal_sessao({
            "nome": "SISLOG",
            "url": "javascript:alert(1)",
            "id_no_portal": "124137",
            "fonte": "Edital 2.3",
        })


def _validar_vigencia(vigencia):
    if vigencia is None:
        return
    assert isinstance(vigencia, dict)
    obrigatorios = {"tipo", "meses", "prorrogavel_ate_meses", "conta_a_partir_de", "texto", "fonte"}
    opcionais = {"mecanismo_correcao", "indice", "data_base_orcamento"}
    assert obrigatorios <= set(vigencia) <= (obrigatorios | opcionais)
    assert vigencia["tipo"] in {"contrato", "ata"}
    for campo_int in ("meses", "prorrogavel_ate_meses"):
        valor = vigencia[campo_int]
        assert valor is None or (type(valor) is int and valor > 0)
    conta = vigencia["conta_a_partir_de"]
    assert conta is None or isinstance(conta, str)
    assert isinstance(vigencia["texto"], str) and vigencia["texto"].strip()
    assert isinstance(vigencia["fonte"], str) and vigencia["fonte"].strip()
    if "mecanismo_correcao" in vigencia:
        assert vigencia["mecanismo_correcao"] in {"reajuste_indice", "repactuacao", "ambos", "omisso", "vedado", None}
    for campo_texto_opt in ("indice", "data_base_orcamento"):
        if campo_texto_opt in vigencia:
            valor = vigencia[campo_texto_opt]
            assert valor is None or (isinstance(valor, str) and valor.strip())


def test_contrato_vigencia_edital():
    skill = (SKILLS / "analisar-edital/SKILL.md").read_text(encoding="utf-8")
    for termo in (
        "vigencia",
        "prorrogavel_ate_meses",
        "conta_a_partir_de",
        "minuta de contrato",
        "mecanismo_correcao",
        "indice",
        "data_base_orcamento",
    ):
        assert termo in skill

    _validar_vigencia({
        "tipo": "contrato",
        "meses": 12,
        "prorrogavel_ate_meses": 60,
        "conta_a_partir_de": "assinatura",
        "texto": "Vigência de 12 meses contados da assinatura, prorrogável até 60 meses.",
        "fonte": "TR 5.1 (p. 14)",
        "mecanismo_correcao": "reajuste_indice",
        "indice": "IPCA",
        "data_base_orcamento": "2026-10-15",
    })
    _validar_vigencia({
        "tipo": "ata",
        "meses": 12,
        "prorrogavel_ate_meses": 24,
        "conta_a_partir_de": "publicação do extrato",
        "texto": "Ata válida por 1 ano, prorrogável por igual período.",
        "fonte": "Edital 12.1 (p. 19)",
        "mecanismo_correcao": "omisso",
        "indice": None,
        "data_base_orcamento": None,
    })
    _validar_vigencia({
        "tipo": "contrato",
        "meses": None,
        "prorrogavel_ate_meses": None,
        "conta_a_partir_de": "ordem de serviço",
        "texto": "Prazo de execução e vigência de 150 dias corridos a partir da ordem de serviço.",
        "fonte": "Minuta de Contrato 3.1 (p. 42)",
    })
    _validar_vigencia(None)

    with pytest.raises(AssertionError):
        _validar_vigencia({
            "tipo": "outro",
            "meses": 12,
            "prorrogavel_ate_meses": None,
            "conta_a_partir_de": "assinatura",
            "texto": "12 meses",
            "fonte": "TR 5.1",
        })
    with pytest.raises(AssertionError):
        _validar_vigencia({
            "tipo": "contrato",
            "meses": "12",
            "prorrogavel_ate_meses": None,
            "conta_a_partir_de": "assinatura",
            "texto": "12 meses",
            "fonte": "TR 5.1",
        })
    with pytest.raises(AssertionError):
        _validar_vigencia({
            "tipo": "contrato",
            "meses": 12,
            "prorrogavel_ate_meses": None,
            "conta_a_partir_de": "assinatura",
            "texto": "12 meses",
            "fonte": "TR 5.1",
            "mecanismo_correcao": "livre",
        })


def _validar_vigencia_precificacao(vp):
    if vp is None:
        return
    assert isinstance(vp, dict)
    chaves = {
        "meses_iniciais",
        "prorrogavel_ate_meses",
        "mecanismo",
        "indice_ou_cct",
        "data_base",
        "clausula",
        "base_fechamento",
        "recomendacao",
    }
    assert set(vp) - {"linhas"} == chaves
    for campo_int in ("meses_iniciais", "prorrogavel_ate_meses"):
        valor = vp[campo_int]
        assert valor is None or (type(valor) is int and valor > 0)
    assert vp["mecanismo"] in {"reajuste_indice", "repactuacao", "ambos", "omisso", "vedado", None}
    for campo_str in ("indice_ou_cct", "data_base", "clausula", "base_fechamento", "recomendacao"):
        valor = vp[campo_str]
        assert valor is None or isinstance(valor, str)


def test_contrato_vigencia_precificacao():
    skill = (SKILLS / "precificar-proposta-exequibilidade/SKILL.md").read_text(encoding="utf-8")
    for termo in (
        "vigencia_precificacao",
        "art. 107",
        "art. 106",
        "art. 135",
        "art. 84",
        "Decreto 11.462/2023",
        "premissas.vigencia_meses",
        "proposta.reajuste",
        "vigencia_precificacao.linhas",
        "mecanismo_correcao",
        "base_fechamento",
        "não garante volume",
    ):
        assert termo in skill

    _validar_vigencia_precificacao({
        "meses_iniciais": 30,
        "prorrogavel_ate_meses": 60,
        "mecanismo": "repactuacao",
        "indice_ou_cct": "CCT + IPCA",
        "data_base": "2026-05-01",
        "clausula": "Minuta 7.2 (p. 38)",
        "base_fechamento": "vigência inicial de 30 meses",
        "recomendacao": "Não embutir prorrogação no preço.",
    })
    _validar_vigencia_precificacao({
        "meses_iniciais": 12,
        "prorrogavel_ate_meses": 60,
        "mecanismo": "reajuste_indice",
        "indice_ou_cct": "IPCA",
        "data_base": "2026-05-01",
        "clausula": "TR 5.1",
        "base_fechamento": "vigência inicial de 12 meses, valor mensal",
        "recomendacao": "Reajuste anual pelo IPCA.",
    })
    _validar_vigencia_precificacao(None)

    with pytest.raises(AssertionError):
        _validar_vigencia_precificacao({
            "meses_iniciais": 12,
            "prorrogavel_ate_meses": 60,
            "mecanismo": "invalido",
            "indice_ou_cct": "IPCA",
            "data_base": "2026-10-15",
            "clausula": "TR 5.1",
            "base_fechamento": "12 meses",
            "recomendacao": "ok",
        })
