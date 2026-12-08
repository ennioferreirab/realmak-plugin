"""Contrato e validação de `dados.empresa_escolhida` (com e sem escolha, ressalvas e nomes de arquivos)."""

from __future__ import annotations

import importlib.util
import json
import runpy
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
SKILLS = RAIZ / "plugins/realmak/skills"

SCORE = runpy.run_path(str(ANALISADOR / "skills/score/scripts/score.py"))


def _carregar(caminho: Path):
    spec = importlib.util.spec_from_file_location(caminho.stem, caminho)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vc = _carregar(SKILLS / "analisar-edital/scripts/validar_card.py")


def _calcular_score(tmp_path: Path, **arquivos):
    analise = tmp_path / "analise"
    analise.mkdir(parents=True, exist_ok=True)
    for nome, dados in arquivos.items():
        (analise / f"{nome}.json").write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
    return SCORE["calcular"](tmp_path, SCORE["PADRAO"], hoje=date(2026, 12, 8))


# --- 1. Contrato e instruções nas skills, fluxo e gestor --------------------------------


def test_contrato_gestor_agents_e_skills_documentam_empresa_escolhida():
    contrato = (ANALISADOR / "referencias/card/CONTRATO.md").read_text(encoding="utf-8")
    for trecho in (
        "### Empresa escolhida pelo usuário (`dados.empresa_escolhida`)",
        "Empresa escolhida pelo usuário neste pedido (dados.empresa_escolhida):",
        "Empresa escolhida pelo usuário (dados.empresa_escolhida):",
        "mais_aderente",
        "empresa_avaliada",
        "empresa_precificada",
        "analise/analise-manutencao.html",
        "analise/analise-manutencao-relatorio.html",
        "analise/analise-fornecimento.html",
        "analise/proposta-<empresa>.xlsx",
        "Sem `dados.empresa_escolhida`, nada muda",
    ):
        assert trecho in contrato, f"CONTRATO.md sem {trecho!r}"

    gestor = (ANALISADOR / "GESTOR.md").read_text(encoding="utf-8")
    for trecho in (
        "REGRA DE ENTRADA — empresa escolhida pelo usuário (`dados.empresa_escolhida`)",
        "empresas_selecionadas",
        'empresa_escolhida="<chave>"',
        "sem trocar de empresa",
        "Sem essa linha no pedido, nada muda",
    ):
        assert trecho in gestor, f"GESTOR.md sem {trecho!r}"

    agents = (ANALISADOR / "AGENTS.md").read_text(encoding="utf-8")
    for trecho in (
        "dados.empresa_escolhida",
        "empresa_avaliada",
        "empresa_precificada",
        "proposta-<empresa>.xlsx",
        "nomes fixos de HTML",
    ):
        assert trecho in agents, f"AGENTS.md sem {trecho!r}"

    fluxo = json.loads((ANALISADOR / "fluxo.json").read_text(encoding="utf-8"))
    e2 = {i["id"]: i for etapa in fluxo["etapas"] if etapa["id"] == "E2" for i in etapa["itens"]}
    assert "dados.empresa_escolhida" in e2["habilitacao"]["passos"]
    assert "mais_aderente" in e2["habilitacao"]["passos"]
    assert "passos" not in e2["tecnica"]

    hab_skill = (SKILLS / "analisar-habilitacao/SKILL.md").read_text(encoding="utf-8")
    assert "dados.empresa_escolhida" in hab_skill
    assert "não force a empresa escolhida em `mais_aderente`" in hab_skill
    assert "sem trocar de empresa" in hab_skill

    tec_skill = (ANALISADOR / "skills/analise-tecnica/SKILL.md").read_text(encoding="utf-8")
    assert "dados.empresa_escolhida" in tec_skill
    assert "empresa_avaliada" in tec_skill
    assert "nunca troque de empresa" in tec_skill
    assert "nomes fixos" in tec_skill

    conferir_skill = (ANALISADOR / "skills/conferir-habilitacao/SKILL.md").read_text(encoding="utf-8")
    assert "dados.empresa_escolhida" in conferir_skill
    assert "sem trocar de empresa" in conferir_skill

    manut_skill = (SKILLS / "analisar-edital-manutencao/SKILL.md").read_text(encoding="utf-8")
    assert "dados.empresa_escolhida" in manut_skill
    assert "não troque de empresa" in manut_skill

    forn_skill = (SKILLS / "analisar-edital-fornecimento/SKILL.md").read_text(encoding="utf-8")
    assert "dados.empresa_escolhida" in forn_skill
    assert "não troque de empresa" in forn_skill

    prec_skill = (SKILLS / "precificar-proposta-exequibilidade/SKILL.md").read_text(encoding="utf-8")
    for trecho in (
        "dados.empresa_escolhida",
        "empresa_precificada",
        "proposta-<empresa>.xlsx",
        "precificacao.json.arquivos[]",
        "não troque de empresa",
    ):
        assert trecho in prec_skill, f"precificacao SKILL.md sem {trecho!r}"

    decisoes = (ANALISADOR / "DECISOES.md").read_text(encoding="utf-8")
    assert "| 16 | 2026-12-08 | Empresa escolhida pelo usuário (`dados.empresa_escolhida`)" in decisoes


# --- 2. Score: com e sem empresa_escolhida (inclusive quando não fecha habilitação) -----


def _habilitacao_comparativo(realmak_aderencia: str) -> dict:
    return {
        "versao": 1,
        "mais_aderente": "aforca",
        "resultado": "AForça é a mais aderente; Realmak tem ressalvas na habilitação.",
        "empresas": [
            {"empresa": "aforca", "aderencia": "alta", "exigencias": [{"exigencia": "CAT", "situacao": "atende"}]},
            {"empresa": "realmak", "aderencia": realmak_aderencia, "exigencias": [{"exigencia": "CAT", "situacao": "nao_atende" if realmak_aderencia == "nao_atende" else "parcial"}]},
            {"empresa": "una", "aderencia": "baixa", "exigencias": [{"exigencia": "CAT", "situacao": "verificar"}]},
            {"empresa": "nortfort", "aderencia": "baixa", "exigencias": [{"exigencia": "CAT", "situacao": "verificar"}]},
        ],
    }


def test_score_sem_empresa_escolhida_mantem_mais_aderente(tmp_path):
    res = _calcular_score(
        tmp_path,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-12-20T10:00", "fonte": "Edital 1.1"}]},
        habilitacao=_habilitacao_comparativo("nao_atende"),
        tecnica={"tipo": "manutencao", "empresa_avaliada": "aforca", "conclusao": {"viavel": "sim"}},
        precificacao={"empresa_precificada": "aforca", "exequivel": "sim", "margem_pct": 14.0, "margem_minima_pct": 10.0},
    )
    assert res["termos"][0]["pontos"] == 30
    assert res["termos"][0]["motivo"] == "aforca: aderência alta"
    assert res["motivos_nota"][0] == {"sinal": "+", "texto": "Aforça atende bem à habilitação"}
    assert res["trava"] is None
    assert not any("Empresa escolhida" in a for a in res["avisos"])
    assert SCORE["validar_motivos_nota"](res["motivos_nota"]) == []


def test_score_com_empresa_escolhida_que_nao_fecha_habilitacao_registra_ressalva_sem_trocar(tmp_path):
    res = _calcular_score(
        tmp_path,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-12-20T10:00", "fonte": "Edital 1.1"}]},
        habilitacao=_habilitacao_comparativo("nao_atende"),
        tecnica={
            "tipo": "manutencao",
            "empresa_avaliada": "realmak",
            "conclusao": {
                "viavel": "com_ressalvas",
                "ressalvas": ["Realmak não comprova atestado técnico mínimo exigido"],
            },
        },
        precificacao={"empresa_precificada": "realmak", "exequivel": "sim", "margem_pct": 12.5, "margem_minima_pct": 10.0},
    )
    # Avalia a Realmak (escolhida), não troca para aforca (mais_aderente)
    assert res["termos"][0]["pontos"] == 0
    assert res["termos"][0]["motivo"] == "realmak: aderência nao_atende"
    # Motivo cita a escolhida (não diz falsamente que nenhuma empresa do grupo atende)
    assert res["motivos_nota"][0] == {"sinal": "-", "texto": "Realmak não atende à habilitação"}
    assert any("Empresa escolhida (Realmak) não atende à habilitação" in a for a in res["avisos"])
    # Não aciona trava global "Nenhuma empresa do grupo atende" porque AForça atende
    assert res["trava"] is None
    assert SCORE["validar_motivos_nota"](res["motivos_nota"]) == []


def test_score_com_empresa_escolhida_aderencia_media_avalia_escolhida(tmp_path):
    res = _calcular_score(
        tmp_path,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-12-20T10:00", "fonte": "Edital 1.1"}]},
        habilitacao=_habilitacao_comparativo("media"),
        tecnica={"tipo": "manutencao", "empresa_avaliada": "realmak", "conclusao": {"viavel": "sim"}},
        precificacao={"empresa_precificada": "realmak", "exequivel": "sim", "margem_pct": 15.0, "margem_minima_pct": 10.0},
    )
    assert res["termos"][0]["pontos"] == round(30 * 0.75)
    assert res["termos"][0]["motivo"] == "realmak: aderência media"
    assert res["motivos_nota"][0] == {
        "sinal": "-",
        "texto": "Realmak atende parte da habilitação; há documentos a conferir",
    }
    assert SCORE["validar_motivos_nota"](res["motivos_nota"]) == []


def test_score_todas_empresas_nao_atendem_mantem_trava_global(tmp_path):
    hab = {
        "versao": 1,
        "mais_aderente": None,
        "empresas": [
            {"empresa": "aforca", "aderencia": "nao_atende", "exigencias": [{"exigencia": "CAT", "situacao": "nao_atende"}]},
            {"empresa": "realmak", "aderencia": "nao_atende", "exigencias": [{"exigencia": "CAT", "situacao": "nao_atende"}]},
        ],
    }
    res = _calcular_score(
        tmp_path,
        edital={"prazos": [{"prazo": "Sessão pública", "data": "2026-12-20T10:00", "fonte": "Edital 1.1"}]},
        habilitacao=hab,
        tecnica={"tipo": "manutencao", "empresa_avaliada": "realmak", "conclusao": {"viavel": "sim"}},
        precificacao={"empresa_precificada": "realmak", "exequivel": "sim", "margem_pct": 12.0},
    )
    assert res["nota"] == 1
    assert any(t["fonte"] == "habilitacao.json" for t in (res["trava"] or []))


# --- 3. validar_card.py: campos obrigatórios e nomes de arquivos HTML/planilha ----------


@pytest.mark.parametrize("empresa", ["realmak", "aforca", "nortfort", "una", "sublime"])
def test_validar_card_aceita_empresas_validas_em_tecnica_e_precificacao(tmp_path, empresa):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    (analise / "analise-manutencao.html").write_text("<html>Painel</html>", encoding="utf-8")
    (analise / "analise-manutencao-relatorio.html").write_text("<html>Relatório</html>", encoding="utf-8")
    (analise / f"proposta-{empresa}.xlsx").write_bytes(b"PK\x03\x04conteudo-xlsx")

    tec = {
        "versao": 1,
        "tipo": "manutencao",
        "empresa_avaliada": empresa,
        "arquivos": [
            {"rotulo": "Painel da análise de manutenção", "caminho": "analise/analise-manutencao.html"},
            {"rotulo": "Relatório para impressão", "caminho": "analise/analise-manutencao-relatorio.html"},
        ],
    }
    prec = {
        "versao": 1,
        "empresa_precificada": empresa,
        "arquivos": [
            {"rotulo": f"Planilha de proposta ({empresa})", "caminho": f"analise/proposta-{empresa}.xlsx"},
        ],
    }
    assert vc.validar_tecnica(tec, pasta_agente=pasta_agente) == []
    assert vc.validar_precificacao(prec, pasta_agente=pasta_agente) == []


@pytest.mark.parametrize("invalida", [None, "", "alfa", "REALMAK", "outra"])
def test_validar_card_rejeita_empresa_ausente_ou_invalida(tmp_path, invalida):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    (analise / "analise-fornecimento.html").write_text("<html>Ok</html>", encoding="utf-8")

    tec = {
        "tipo": "fornecimento",
        "arquivos": [{"rotulo": "HTML", "caminho": "analise/analise-fornecimento.html"}],
    }
    prec = {"arquivos": []}
    if invalida is not None:
        tec["empresa_avaliada"] = invalida
        prec["empresa_precificada"] = invalida

    assert any("empresa_avaliada obrigatória" in e for e in vc.validar_tecnica(tec, pasta_agente=pasta_agente))
    assert any("empresa_precificada obrigatória" in e for e in vc.validar_precificacao(prec, pasta_agente=pasta_agente))


def test_validar_card_rejeita_html_com_sufixo_e_valida_planilha_com_sufixo_no_cli(tmp_path):
    pasta_agente = tmp_path / "agents/analisador-edital"
    analise = pasta_agente / "analise"
    analise.mkdir(parents=True)
    # HTML com sufixo (inválido: daemon exige nomes fixos)
    (analise / "analise-fornecimento-realmak.html").write_text("<html>Ok</html>", encoding="utf-8")
    tec_sufixo = {
        "tipo": "fornecimento",
        "empresa_avaliada": "realmak",
        "arquivos": [{"rotulo": "Fornecimento", "caminho": "analise/analise-fornecimento-realmak.html"}],
    }
    erros_tec = vc.validar_tecnica(tec_sufixo, pasta_agente=pasta_agente)
    assert any("analise/analise-fornecimento.html" in e for e in erros_tec)

    # Pasta completa válida com HTML fixo e planilha com sufixo da empresa
    (analise / "analise-fornecimento.html").write_text("<html>Ok</html>", encoding="utf-8")
    (analise / "proposta-aforca.xlsx").write_bytes(b"PK\x03\x04planilha")
    (analise / "tecnica.json").write_text(
        json.dumps(
            {
                "tipo": "fornecimento",
                "empresa_avaliada": "aforca",
                "arquivos": [{"rotulo": "Fornecimento", "caminho": "analise/analise-fornecimento.html"}],
            }
        ),
        encoding="utf-8",
    )
    (analise / "precificacao.json").write_text(
        json.dumps(
            {
                "empresa_precificada": "aforca",
                "arquivos": [{"rotulo": "Proposta AForça", "caminho": "analise/proposta-aforca.xlsx"}],
            }
        ),
        encoding="utf-8",
    )
    script = str(SKILLS / "analisar-edital/scripts/validar_card.py")
    ok = subprocess.run([sys.executable, script, str(analise)], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "tecnica.json: OK" in ok.stdout
    assert "precificacao.json: OK" in ok.stdout

    # Planilha listada em precificacao.json mas ausente no disco falha no CLI
    (analise / "proposta-aforca.xlsx").unlink()
    falha = subprocess.run([sys.executable, script, str(analise)], capture_output=True, text=True)
    assert falha.returncode == 1
    assert "não existe no disco" in falha.stdout


# --- 4. Geradores HTML/planilha: com e sem empresa no conteúdo, nomes fixos nos HTMLs ---


def test_gerar_fornecimento_com_e_sem_empresa_mantem_nomes_fixos(tmp_path):
    script = str(SKILLS / "analisar-edital-fornecimento/scripts/gerar_fornecimento.py")
    base = {
        "ident": {
            "orgao": "Órgão Teste",
            "edital": "PE 10/2026",
            "objeto": "Aquisição de climatizadores",
            "criterio": "Menor preço",
            "registro_precos": "Não",
            "data": "2026-12-08",
        },
        "conclusao": "Atende com condições",
        "justificativa": "Atende mediante confirmação técnica.",
        "itens": [{"lote": "1", "item": "1", "descricao": "Split 24000 BTU", "unidade": "UN", "quantidade": 2}],
    }

    # Sem empresa: não mostra linha "Empresa avaliada"
    dir_sem = tmp_path / "sem"
    dir_sem.mkdir()
    arq_sem = dir_sem / "dados.json"
    arq_sem.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    p_sem = subprocess.run([sys.executable, script, str(arq_sem), str(dir_sem)], capture_output=True, text=True)
    assert p_sem.returncode == 0, p_sem.stderr
    html_sem = (dir_sem / "analise-fornecimento.html").read_text(encoding="utf-8")
    assert "Empresa avaliada" not in html_sem

    # Com empresa escolhida: mostra linha "Empresa avaliada" e mantém nome fixo do HTML
    dir_com = tmp_path / "com"
    dir_com.mkdir()
    dados_com = {**base, "ident": {**base["ident"], "empresa": "AForça (aforca)"}}
    arq_com = dir_com / "dados.json"
    arq_com.write_text(json.dumps(dados_com, ensure_ascii=False), encoding="utf-8")
    p_com = subprocess.run([sys.executable, script, str(arq_com), str(dir_com)], capture_output=True, text=True)
    assert p_com.returncode == 0, p_com.stderr
    html_com = (dir_com / "analise-fornecimento.html").read_text(encoding="utf-8")
    assert "<th>Empresa avaliada</th><td>AForça (aforca)</td>" in html_com
    assert (dir_com / "analise-fornecimento.xlsx").is_file()
