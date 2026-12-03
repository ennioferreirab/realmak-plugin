"""Garante neutralidade multi-empresa no servidor MCP, instruções, schemas e skills."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import respx

from mcp_realmak.cerebro.empresas import EMPRESA_DESC
from mcp_realmak.cerebro.tools import INSTRUCOES as CEREBRO_INSTRUCOES
from mcp_realmak.cerebro.tools import INSTRUCOES_ADMIN_V2 as CEREBRO_INSTRUCOES_V2
from mcp_realmak.cerebro.tools import OS_DESC
from mcp_realmak.cerebro.v2 import V2_INSTRUCOES
from mcp_realmak.compras.server import mcp as compras_mcp
from mcp_realmak.licitacao.tools import INSTRUCOES as LICITACAO_INSTRUCOES
from mcp_realmak.server import INSTRUCOES as SERVER_INSTRUCOES
from mcp_realmak.server import INSTRUCOES_V2 as SERVER_INSTRUCOES_V2
from mcp_realmak.server import build_server

from .helpers import call_tool, parse_body, rpc

RAIZ = Path(__file__).resolve().parents[1]
GALEED = "https://galeed.test/v1"

FERRAMENTAS_CEREBRO_COM_EMPRESA = {
    "cerebro_buscar",
    "cerebro_fatos",
    "cerebro_esquema",
    "cerebro_consulta",
    "cerebro_provas",
    "cerebro_enviar",
    "cerebro_envios",
    "cerebro_comentar",
    "cerebro_comentarios",
}


FERRAMENTAS_CEREBRO_V2 = {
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


def test_nome_servidor_mcp_neutro(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_servico")
    srv = build_server()
    assert srv.name == "licitacoes-grupo"
    assert compras_mcp.name == "licitacoes-grupo-compras"


def test_instrucoes_sem_vies_realmak():
    combinado = "\n".join(
        [SERVER_INSTRUCOES, SERVER_INSTRUCOES_V2, CEREBRO_INSTRUCOES, CEREBRO_INSTRUCOES_V2, V2_INSTRUCOES, LICITACAO_INSTRUCOES, EMPRESA_DESC, OS_DESC]
    )
    proibidos = [
        "Servidor de licitações da Realmak",
        "ConLicitação da Realmak",
        "licitações da Realmak",
        "Licitações da Realmak",
        "plataforma da Realmak",
        "analistas da Realmak",
        "Padrão realmak",
        "use realmak e diga na resposta",
    ]
    for trecho in proibidos:
        assert trecho not in combinado, f"Trecho enviesado encontrado: {trecho!r}"
    assert "nenhuma ferramenta assume Realmak como padrão" in SERVER_INSTRUCOES
    assert "nunca assuma `realmak` por padrão" in CEREBRO_INSTRUCOES


async def test_tools_list_sem_default_realmak_e_descricoes_neutras(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_SERVICE_KEYS", "realmak=gld_live_rk,aforca=gld_live_af")
    monkeypatch.setenv("ODOO_MCP_URL", "https://odoo.test")
    monkeypatch.setenv("ODOO_MCP_SECRET", "segredo-odoo")
    srv = build_server()
    app = srv.http_app(path="/mcp", stateless_http=True)

    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{GALEED}/facts").mock(return_value=httpx.Response(200, json={"facts": []}))
        mock.get(f"{GALEED}/acesso").mock(
            return_value=httpx.Response(200, json={"brain": "Realmak", "nivel": "total", "areas": ["*"], "registros": True})
        )
        mock.post("https://odoo.test/realmak_mcp/v1/acesso").mock(return_value=httpx.Response(200, json={"ok": True}))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                resp = await rpc(c, "tools/list", token="gld_live_rk")
                assert resp.status_code == 200
                tools = parse_body(resp)["result"]["tools"]
                by_name = {t["name"]: t for t in tools}

                for nome in FERRAMENTAS_CEREBRO_COM_EMPRESA:
                    assert nome in by_name, f"Ferramenta ausente: {nome}"
                    schema = by_name[nome]["inputSchema"]
                    prop = schema["properties"]["empresa"]
                    assert "default" not in prop, f"{nome} não deve ter default em empresa"
                    assert "empresa" in schema.get("required", []), f"{nome} deve exigir empresa"
                    assert "Padrão realmak" not in prop.get("description", "")

                for tool in tools:
                    desc = tool.get("description") or ""
                    for proibido in (
                        "da Realmak",
                        "pela Realmak",
                        "Padrão realmak",
                        "cérebro da Realmak",
                    ):
                        assert proibido not in desc, f"Viés em {tool['name']}: {proibido!r}"

                # Chamar cerebro_* sem empresa deve falhar na validação do schema
                for nome, args in (
                    ("cerebro_buscar", {"query": "atestado"}),
                    ("cerebro_fatos", {}),
                    ("cerebro_esquema", {}),
                    ("cerebro_consulta", {"sql": "SELECT 1"}),
                    ("cerebro_provas", {"ids": ["id1"]}),
                    ("cerebro_enviar", {"nome": "a.txt", "conteudo_texto": "ok"}),
                    ("cerebro_envios", {}),
                    ("cerebro_comentar", {"texto": "nota", "sha256": "a" * 64}),
                    ("cerebro_comentarios", {"sha256": "a" * 64}),
                ):
                    res = await call_tool(c, nome, args, token="gld_live_rk")
                    assert res.get("isError"), f"{nome} deveria exigir empresa"


async def test_tools_list_v2_sem_default_realmak_e_descricoes_neutras(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_SERVICE_KEYS", "realmak=gld_live_rk,aforca=gld_live_af")
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v2")
    srv = build_server()
    app = srv.http_app(path="/mcp", stateless_http=True)

    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{GALEED}/facts").mock(return_value=httpx.Response(200, json={"facts": []}))
        mock.get(f"{GALEED}/acesso").mock(
            return_value=httpx.Response(200, json={"brain": "Realmak", "nivel": "total", "areas": ["*"], "registros": True})
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                resp = await rpc(c, "tools/list", token="gld_live_rk")
                assert resp.status_code == 200
                tools = parse_body(resp)["result"]["tools"]
                by_name = {t["name"]: t for t in tools}

                for nome in FERRAMENTAS_CEREBRO_V2:
                    assert nome in by_name, f"Ferramenta v2 ausente: {nome}"
                    schema = by_name[nome]["inputSchema"]
                    prop = schema["properties"]["empresa"]
                    assert "default" not in prop, f"{nome} não deve ter default em empresa"
                    assert "empresa" in schema.get("required", []), f"{nome} deve exigir empresa"
                    assert "Padrão realmak" not in prop.get("description", "")
                    desc = by_name[nome].get("description") or ""
                    for proibido in (
                        "da Realmak",
                        "pela Realmak",
                        "Padrão realmak",
                        "cérebro da Realmak",
                    ):
                        assert proibido not in desc, f"Viés em {nome}: {proibido!r}"

                for nome, args in (
                    ("cerebro_habilitacao", {"data": "2026-11-30"}),
                    ("cerebro_buscar_fichas", {"tipo": "atestado"}),
                    ("cerebro_provar", {"documento": "DOC_1"}),
                    ("cerebro_mapa", {}),
                    ("cerebro_buscar_texto", {"consulta": "chiller"}),
                    ("cerebro_relacoes", {"entidade": "cnpj:03.325.530/0001-06"}),
                    ("cerebro_rt_comprovado", {"entidade": "cnpj:03.325.530/0001-06", "data": "2026-12-03"}),
                    ("cerebro_documentos_da_entidade", {"entidade": "ent-1"}),
                    ("cerebro_documentos_ligados", {"documento": "DOC_1"}),
                    ("cerebro_buscar_entidades", {"tipo": "pessoa", "papel": "funcionario"}),
                ):
                    res = await call_tool(c, nome, args, token="gld_live_rk")
                    assert res.get("isError"), f"{nome} deveria exigir empresa"


def test_manifestos_e_skills_sem_vies_realmak():
    for rel in (
        "plugins/realmak/.claude-plugin/plugin.json",
        "plugins/realmak/.codex-plugin/plugin.json",
        ".claude-plugin/marketplace.json",
    ):
        dados = json.loads((RAIZ / rel).read_text(encoding="utf-8"))
        texto = json.dumps(dados, ensure_ascii=False)
        assert "servidor MCP da Realmak" not in texto
        assert "conector MCP da Realmak" not in texto
        assert "equipe da Realmak" not in texto

    skill_cerebro = (RAIZ / "plugins/realmak/skills/cerebro/SKILL.md").read_text(encoding="utf-8")
    assert "use `realmak` e diga que a resposta se refere à Realmak" not in skill_cerebro
    assert "nunca assuma `realmak` por padrão" in skill_cerebro

    agents_analisador = (RAIZ / "agentes/analisador-edital/AGENTS.md").read_text(encoding="utf-8")
    assert "REALMAK só se a linha faltar" not in agents_analisador
