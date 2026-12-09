"""Testes de estrutura e contrato da skill checar-suspensao."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

import yaml

RAIZ = Path(__file__).resolve().parents[1]
ANALISADOR = RAIZ / "agentes/analisador-edital"
SKILL_PATH = ANALISADOR / "skills/checar-suspensao/SKILL.md"
PLUGIN_SKILL_PATH = RAIZ / "plugins/realmak/skills/checar-suspensao/SKILL.md"

SITUACOES_VALIDAS = {"suspensa", "reaberta", "encerrada", "nao_conferido"}
SITUACOES_FONTE_ENCERRADA = {
    "Revogada",
    "Anulada",
    "Cancelada",
    "Deserta",
    "Fracassada",
    "Disputa encerrada",
    "Homologada",
    "Adjudicada",
    "Concluída",
}
FONTES_VALIDAS = {"conlicitacao", "pncp", "portal", "chat_pregoeiro"}
RE_NOVA_DATA = re.compile(r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}(:\d{2})?-03:00)?$")
RE_HTTP = re.compile(r"^https?://\S+$")


def _validar_saida_contrato(payload: dict) -> None:
    campos_obrigatorios = {"situacao", "nova_data", "fonte", "evidencia", "motivo", "conferido_em"}
    campos_permitidos = campos_obrigatorios | {"situacao_fonte"}
    assert campos_obrigatorios <= set(payload) <= campos_permitidos

    situacao = payload["situacao"]
    assert situacao in SITUACOES_VALIDAS

    situacao_fonte = payload.get("situacao_fonte")
    if situacao == "encerrada":
        assert situacao_fonte in SITUACOES_FONTE_ENCERRADA
    else:
        assert situacao_fonte is None

    nova_data = payload["nova_data"]
    if situacao in {"suspensa", "encerrada", "nao_conferido"}:
        assert nova_data is None
    elif nova_data is not None:
        assert isinstance(nova_data, str) and RE_NOVA_DATA.match(nova_data), nova_data

    fonte = payload["fonte"]
    if situacao in {"suspensa", "reaberta", "encerrada"}:
        assert fonte in FONTES_VALIDAS
    else:
        assert fonte is None

    evidencia = payload["evidencia"]
    assert isinstance(evidencia, dict) and set(evidencia) == {"link", "trecho"}
    link = evidencia["link"]
    trecho = evidencia["trecho"]
    if link is not None:
        assert isinstance(link, str) and RE_HTTP.match(link), link
    if trecho is not None:
        assert isinstance(trecho, str) and 0 < len(trecho) <= 500

    if situacao in {"reaberta", "encerrada"}:
        assert link is not None and trecho is not None

    motivo = payload["motivo"]
    assert isinstance(motivo, str) and 0 < len(motivo.strip()) <= 300

    conferido_em = payload["conferido_em"]
    assert isinstance(conferido_em, str) and conferido_em.endswith("Z")
    datetime.fromisoformat(conferido_em.replace("Z", "+00:00"))


def test_local_frontmatter_e_nao_duplicacao():
    assert SKILL_PATH.is_file()
    assert not PLUGIN_SKILL_PATH.exists()

    texto = SKILL_PATH.read_text(encoding="utf-8")
    partes = texto.split("---", 2)
    assert len(partes) == 3 and not partes[0].strip()
    meta = yaml.safe_load(partes[1])
    assert meta["name"] == "checar-suspensao"
    assert isinstance(meta["description"], str) and meta["description"].strip()


def test_manifesto_e_fluxo_sem_ferramentas_nem_etapas_extras():
    manifesto = json.loads((ANALISADOR / "agente.json").read_text(encoding="utf-8"))
    ferramentas = set(manifesto["ferramentas"])
    for nome in (
        "conlicitacao_detalhe_licitacao",
        "conlicitacao_pregoes_monitorados",
        "conlicitacao_mensagens_pregao",
        "pncp_consultar_contratacao_detalhe",
        "pncp_historico_contratacao",
        "pncp_pesquisar",
    ):
        assert nome not in ferramentas

    fluxo_texto = (ANALISADOR / "fluxo.json").read_text(encoding="utf-8")
    assert "checar-suspensao" not in fluxo_texto


def test_regras_obrigatorias_e_ordem_de_custo():
    texto = SKILL_PATH.read_text(encoding="utf-8")

    # Ordem de custo crescente
    idx_passo1 = texto.index("### Passo 1")
    idx_passo2 = texto.index("### Passo 2")
    idx_passo3 = texto.index("### Passo 3")
    assert idx_passo1 < idx_passo2 < idx_passo3

    # Ferramentas esperadas em cada etapa
    for ferramenta in (
        "conlicitacao_detalhe_licitacao",
        "pncp_consultar_contratacao_detalhe",
        "pncp_historico_contratacao",
        "pncp_pesquisar",
        "conlicitacao_pregoes_monitorados",
        "conlicitacao_mensagens_pregao",
        "abrir_pagina",
        "buscar_web",
    ):
        assert ferramenta in texto, ferramenta

    # Regras obrigatórias de saída e proibições
    assert "suspensao/resultado.json" in texto
    assert "pncp-<cnpj>-1-<sequencial>-<ano>" in texto
    assert '"reaberta"' in texto and '"suspensa"' in texto and '"encerrada"' in texto and '"nao_conferido"' in texto
    assert "situacao_fonte" in texto
    for rotulo in SITUACOES_FONTE_ENCERRADA:
        assert f'"{rotulo}"' in texto, rotulo
    assert "Encaminhado para adjudicação/homologação" in texto
    assert "≤500" in texto or "500 caracteres" in texto
    assert "≤300" in texto or "300 caracteres" in texto
    assert "http(s)://" in texto or "http://" in texto
    assert "baixe" in texto.lower() or "baixar" in texto.lower()
    assert "etapa do card" in texto.lower()
    assert "análise do edital" in texto.lower()
    assert "Divulgada no PNCP" in texto
    assert "chat indisponível (pregão não monitorado)" in texto.lower()
    passo2 = texto[idx_passo2:idx_passo3]
    assert passo2.index("conlicitacao_pregoes_monitorados") < passo2.index("conlicitacao_mensagens_pregao")


def test_exemplos_json_cumprem_contrato():
    texto = SKILL_PATH.read_text(encoding="utf-8")
    blocos = re.findall(r"```json\s*\n(.*?)\n```", texto, re.DOTALL)
    assert len(blocos) >= 4

    situacoes_vistas = set()
    for bloco in blocos:
        dados = json.loads(bloco)
        _validar_saida_contrato(dados)
        situacoes_vistas.add(dados["situacao"])

    assert situacoes_vistas == SITUACOES_VALIDAS
