"""Ferramentas do cérebro v2 (contrato 1.7): rotas, parâmetros, schemas, erros, visibilidade e instruções."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from mcp_realmak.cerebro.client import GaleedClient
from mcp_realmak.cerebro.tools import build_cerebro_server
from mcp_realmak.cerebro.v2 import V2_INSTRUCOES
from mcp_realmak.server import build_server

from .helpers import call_tool, parse_body, rpc
from .test_server_http import GALEED, abrir_servidor

V2 = "https://galeed.test/v2"

TODAS_V2 = {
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

CONTRATO_ESQUEMAS = {
    "cerebro_habilitacao": (["empresa", "data"], {"empresa", "data", "cerebro"}),
    "cerebro_buscar_fichas": (
        ["empresa"],
        {"empresa", "cerebro", "tipo", "servico", "capacidade_tr_min", "consulta", "situacao", "validade_em", "limite"},
    ),
    "cerebro_provar": (["empresa", "documento"], {"empresa", "documento", "cerebro", "campo", "consulta"}),
    "cerebro_mapa": (["empresa"], {"empresa", "cerebro"}),
    "cerebro_relacoes": (["empresa", "entidade"], {"empresa", "entidade", "cerebro", "data", "papel"}),
    "cerebro_rt_comprovado": (["empresa", "entidade", "data"], {"empresa", "entidade", "data", "cerebro"}),
    "cerebro_documentos_da_entidade": (["empresa", "entidade"], {"empresa", "entidade", "cerebro", "papel", "tipo"}),
    "cerebro_documentos_ligados": (["empresa", "documento"], {"empresa", "documento", "cerebro", "tipo"}),
    "cerebro_buscar_entidades": (
        ["empresa"],
        {"empresa", "cerebro", "tipo", "papel", "consulta", "limite", "deslocamento"},
    ),
}


@pytest.fixture
def modo_v2(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_servico")


async def _definicoes(cliente) -> dict[str, dict]:
    return {t["name"]: t for t in parse_body(await rpc(cliente, "tools/list"))["result"]["tools"]}


async def test_esquemas_e_annotations_das_8_ferramentas_v2(modo_v2):
    async with abrir_servidor() as c:
        defs = await _definicoes(c)

    for nome, (obrigatorios, propriedades) in CONTRATO_ESQUEMAS.items():
        assert nome in defs, f"ferramenta ausente: {nome}"
        t = defs[nome]
        schema = t["inputSchema"]
        props = schema["properties"]
        assert schema["required"] == obrigatorios, nome
        assert set(props) == propriedades, nome
        assert "default" not in props["empresa"], f"{nome}: empresa não pode ter default"
        assert t["annotations"]["readOnlyHint"] is True
        assert t["annotations"]["openWorldHint"] is False

    # Restrições específicas de cerebro_buscar_fichas e cerebro_buscar_entidades
    fichas_props = defs["cerebro_buscar_fichas"]["inputSchema"]["properties"]
    limite_int = next(o for o in fichas_props["limite"]["anyOf"] if o.get("type") == "integer")
    assert (limite_int["minimum"], limite_int["maximum"]) == (1, 200)
    cap_num = next(o for o in fichas_props["capacidade_tr_min"]["anyOf"] if o.get("type") == "number")
    assert cap_num["minimum"] == 0

    ent_props = defs["cerebro_buscar_entidades"]["inputSchema"]["properties"]
    ent_lim = next(o for o in ent_props["limite"]["anyOf"] if o.get("type") == "integer")
    assert (ent_lim["minimum"], ent_lim["maximum"]) == (1, 100)
    ent_desl = next(o for o in ent_props["deslocamento"]["anyOf"] if o.get("type") == "integer")
    assert ent_desl["minimum"] == 0


async def test_tags_cerebro_v2_e_ausencia_total_v1(modo_v2):
    mcp = build_cerebro_server()
    tools = {t.name: t for t in await mcp.list_tools()}
    assert set(tools) == TODAS_V2 | {"cerebro_empresas"}
    for nome in TODAS_V2 | {"cerebro_empresas"}:
        assert "cerebro_v2" in (tools[nome].tags or set())
        assert "cerebro" in (tools[nome].tags or set())
    for removida in (
        "cerebro_buscar",
        "cerebro_fatos",
        "cerebro_esquema",
        "cerebro_consulta",
        "cerebro_provas",
        "cerebro_enviar",
        "cerebro_envios",
        "cerebro_comentar",
        "cerebro_comentarios",
    ):
        assert removida not in tools


def test_instrucoes_somente_v2_citam_todas_as_ferramentas(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_servico")
    srv = build_server()
    inst = srv.instructions or ""
    assert V2_INSTRUCOES in inst
    for nome in TODAS_V2:
        assert nome in V2_INSTRUCOES
    assert "cerebro_empresas" in inst
    for removida in (
        "cerebro_buscar(",
        "cerebro_buscar ",
        "`cerebro_buscar`",
        "cerebro_fatos",
        "cerebro_esquema",
        "cerebro_consulta",
        "cerebro_provas",
        "cerebro_enviar",
        "cerebro_envios",
        "cerebro_comentar",
        "cerebro_comentarios",
    ):
        assert removida not in inst, f"instruções não devem citar {removida!r}"


async def test_todas_v2_visiveis_no_padrao_sem_chamar_v1(modo_v2):
    async with abrir_servidor() as c:
        nomes = set((await _definicoes(c)).keys())
        chamadas_v1 = [call.request.url.path for call in c.galeed.calls if call.request.url.path.startswith("/v1/")]
    assert nomes >= TODAS_V2 | {"cerebro_empresas"}
    assert not chamadas_v1
    assert not (
        {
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
        & nomes
    )


@pytest.mark.parametrize(
    ("ferramenta", "metodo", "caminho", "args", "esperado_query", "esperado_body"),
    [
        (
            "cerebro_habilitacao",
            "GET",
            "/cerebro/habilitacao",
            {"empresa": " AFORCA ", "data": "2026-11-30"},
            {"empresa": "AFORCA", "data": "2026-11-30"},
            None,
        ),
        (
            "cerebro_habilitacao",
            "GET",
            "/cerebro/habilitacao",
            {"empresa": "ALFA", "data": "2026-11-30", "cerebro": "acervo"},
            {"empresa": "ALFA", "data": "2026-11-30", "cerebro": "acervo"},
            None,
        ),
        (
            "cerebro_buscar_fichas",
            "POST",
            "/cerebro/fichas/buscar",
            {"empresa": "NORTFORT"},
            None,
            {"empresa": "NORTFORT"},
        ),
        (
            "cerebro_buscar_fichas",
            "POST",
            "/cerebro/fichas/buscar",
            {
                "empresa": "NORTFORT",
                "cerebro": "acervo",
                "tipo": "atestado",
                "servico": "chiller",
                "capacidade_tr_min": 300,
                "consulta": "hospital",
                "situacao": "versao:acumula",
                "validade_em": "2026-11-30",
                "limite": 10,
            },
            None,
            {
                "empresa": "NORTFORT",
                "cerebro": "acervo",
                "tipo": "atestado",
                "servico": "chiller",
                "capacidade_tr_min": 300,
                "consulta": "hospital",
                "situacao": "versao:acumula",
                "validade_em": "2026-11-30",
                "limite": 10,
            },
        ),
        (
            "cerebro_buscar_fichas",
            "POST",
            "/cerebro/fichas/buscar",
            {"empresa": "UNA", "capacidade_tr_min": 0},
            None,
            {"empresa": "UNA", "capacidade_tr_min": 0},
        ),
        (
            "cerebro_provar",
            "GET",
            "/cerebro/provar",
            {"empresa": "UNA", "documento": "DOC_1"},
            {"empresa": "UNA", "documento": "DOC_1"},
            None,
        ),
        (
            "cerebro_provar",
            "GET",
            "/cerebro/provar",
            {"empresa": "UNA", "documento": "DOC_1", "cerebro": "acervo", "campo": "capacidade_unitaria", "consulta": "Fan-coil"},
            {"empresa": "UNA", "documento": "DOC_1", "cerebro": "acervo", "campo": "capacidade_unitaria", "consulta": "Fan-coil"},
            None,
        ),
        (
            "cerebro_mapa",
            "GET",
            "/cerebro/mapa",
            {"empresa": "SUBLIME"},
            {"empresa": "SUBLIME"},
            None,
        ),
        (
            "cerebro_mapa",
            "GET",
            "/cerebro/mapa",
            {"empresa": "SUBLIME", "cerebro": "acervo"},
            {"empresa": "SUBLIME", "cerebro": "acervo"},
            None,
        ),
        (
            "cerebro_relacoes",
            "GET",
            "/cerebro/entidades/relacoes",
            {"empresa": "AFORCA", "entidade": "cnpj:03.325.530/0001-06"},
            {"empresa": "AFORCA", "entidade": "cnpj:03.325.530/0001-06"},
            None,
        ),
        (
            "cerebro_relacoes",
            "GET",
            "/cerebro/entidades/relacoes",
            {
                "empresa": "AFORCA",
                "entidade": "cnpj:03.325.530/0001-06",
                "cerebro": "acervo",
                "data": "2026-12-03",
                "papel": "responsavel_tecnico",
            },
            {
                "empresa": "AFORCA",
                "entidade": "cnpj:03.325.530/0001-06",
                "cerebro": "acervo",
                "data": "2026-12-03",
                "papel": "responsavel_tecnico",
            },
            None,
        ),
        (
            "cerebro_rt_comprovado",
            "GET",
            "/cerebro/entidades/rt",
            {"empresa": "AFORCA", "entidade": "cnpj:03.325.530/0001-06", "data": "2026-12-03"},
            {"empresa": "AFORCA", "entidade": "cnpj:03.325.530/0001-06", "data": "2026-12-03"},
            None,
        ),
        (
            "cerebro_rt_comprovado",
            "GET",
            "/cerebro/entidades/rt",
            {"empresa": "AFORCA", "entidade": "cnpj:03.325.530/0001-06", "data": "2026-12-03", "cerebro": "acervo"},
            {"empresa": "AFORCA", "entidade": "cnpj:03.325.530/0001-06", "data": "2026-12-03", "cerebro": "acervo"},
            None,
        ),
        (
            "cerebro_documentos_da_entidade",
            "GET",
            "/cerebro/entidades/documentos",
            {"empresa": "NORTFORT", "entidade": "contrato:11.222.333/0001-81|12/2023"},
            {"empresa": "NORTFORT", "entidade": "contrato:11.222.333/0001-81|12/2023"},
            None,
        ),
        (
            "cerebro_documentos_da_entidade",
            "GET",
            "/cerebro/entidades/documentos",
            {
                "empresa": "NORTFORT",
                "entidade": "contrato:11.222.333/0001-81|12/2023",
                "cerebro": "acervo",
                "papel": "aditivo",
                "tipo": "aditivo",
            },
            {
                "empresa": "NORTFORT",
                "entidade": "contrato:11.222.333/0001-81|12/2023",
                "cerebro": "acervo",
                "papel": "aditivo",
                "tipo": "aditivo",
            },
            None,
        ),
        (
            "cerebro_documentos_ligados",
            "GET",
            "/cerebro/documentos/ligados",
            {"empresa": "ALFA", "documento": "CAT_4321"},
            {"empresa": "ALFA", "documento": "CAT_4321"},
            None,
        ),
        (
            "cerebro_documentos_ligados",
            "GET",
            "/cerebro/documentos/ligados",
            {"empresa": "ALFA", "documento": "CAT_4321", "cerebro": "acervo", "tipo": "atestado"},
            {"empresa": "ALFA", "documento": "CAT_4321", "cerebro": "acervo", "tipo": "atestado"},
            None,
        ),
        (
            "cerebro_buscar_entidades",
            "GET",
            "/cerebro/entidades/buscar",
            {"empresa": " todas ", "tipo": "pessoa", "papel": "funcionario", "limite": 5},
            {"empresa": "todas", "tipo": "pessoa", "papel": "funcionario", "limite": "5"},
            None,
        ),
        (
            "cerebro_buscar_entidades",
            "GET",
            "/cerebro/entidades/buscar",
            {
                "empresa": "AFORCA",
                "cerebro": "acervo",
                "tipo": "pessoa",
                "papel": "rt",
                "consulta": " CREA-DF 12345/D ",
                "limite": 20,
                "deslocamento": 0,
            },
            {
                "empresa": "AFORCA",
                "cerebro": "acervo",
                "tipo": "pessoa",
                "papel": "rt",
                "consulta": "CREA-DF 12345/D",
                "limite": "20",
                "deslocamento": "0",
            },
            None,
        ),
    ],
)
async def test_traducao_parametros_e_rotas_v2(
    modo_v2, ferramenta, metodo, caminho, args, esperado_query, esperado_body
):
    payload_ok = {"contrato_versao": "1.8", "ok": True, "ferramenta": ferramenta}
    async with abrir_servidor() as c:
        if metodo == "GET" and caminho == "/cerebro/entidades/buscar":
            chamadas_tool: list[httpx.Request] = []

            def _ent_handler(req: httpx.Request) -> httpx.Response:
                if dict(req.url.params) == {"empresa": "todas", "tipo": "ata", "limite": "1"}:
                    return httpx.Response(200, json={"filtro": {"empresa": "todas", "empresas": ["REALMAK", "AFORCA"]}})
                chamadas_tool.append(req)
                return httpx.Response(200, json=payload_ok)

            rota = c.galeed.get(f"{V2}{caminho}").mock(side_effect=_ent_handler)
        elif metodo == "GET":
            chamadas_tool = []
            rota = c.galeed.get(f"{V2}{caminho}").mock(return_value=httpx.Response(200, json=payload_ok))
        else:
            chamadas_tool = []
            rota = c.galeed.post(f"{V2}{caminho}").mock(return_value=httpx.Response(200, json=payload_ok))
        r = await call_tool(c, ferramenta, args, "gld_live_outra")

    assert not r.get("isError"), r
    assert rota.called
    req = chamadas_tool[0] if chamadas_tool else rota.calls[0].request
    assert req.headers["authorization"] == "Bearer gld_live_outra"
    if esperado_query is not None:
        assert dict(req.url.params) == esperado_query
    if esperado_body is not None:
        assert json.loads(req.content) == esperado_body
    assert json.loads(r["content"][0]["text"]) == payload_ok


@pytest.mark.parametrize(
    ("ferramenta", "args_invalidos"),
    [
        ("cerebro_habilitacao", {"empresa": "AFORCA"}),
        ("cerebro_habilitacao", {"data": "2026-11-30"}),
        ("cerebro_buscar_fichas", {"tipo": "atestado"}),
        ("cerebro_buscar_fichas", {"empresa": "AFORCA", "limite": 0}),
        ("cerebro_buscar_fichas", {"empresa": "AFORCA", "limite": 201}),
        ("cerebro_buscar_fichas", {"empresa": "AFORCA", "capacidade_tr_min": -5}),
        ("cerebro_buscar_fichas", {"empresa": "AFORCA", "cerebro": "restrito"}),
        ("cerebro_provar", {"empresa": "AFORCA"}),
        ("cerebro_provar", {"documento": "DOC_1"}),
        ("cerebro_mapa", {}),
        ("cerebro_relacoes", {"empresa": "AFORCA"}),
        ("cerebro_relacoes", {"entidade": "ent-1"}),
        ("cerebro_rt_comprovado", {"empresa": "AFORCA", "entidade": "ent-1"}),
        ("cerebro_rt_comprovado", {"empresa": "AFORCA", "data": "2026-12-03"}),
        ("cerebro_documentos_da_entidade", {"empresa": "AFORCA"}),
        ("cerebro_documentos_ligados", {"empresa": "AFORCA"}),
        ("cerebro_documentos_ligados", {"documento": "DOC_1"}),
        ("cerebro_buscar_entidades", {}),
        ("cerebro_buscar_entidades", {"papel": "funcionario"}),
        ("cerebro_buscar_entidades", {"empresa": "AFORCA", "limite": 0}),
        ("cerebro_buscar_entidades", {"empresa": "AFORCA", "limite": 101}),
        ("cerebro_buscar_entidades", {"empresa": "AFORCA", "deslocamento": -1}),
        ("cerebro_buscar_entidades", {"empresa": "AFORCA", "cerebro": "restrito"}),
    ],
)
async def test_validacao_local_impede_chamada_invalida(modo_v2, ferramenta, args_invalidos):
    async with abrir_servidor() as c:
        rota_any = c.galeed.route(url__startswith=V2).mock(return_value=httpx.Response(200, json={}))
        resp = await rpc(c, "tools/call", {"name": ferramenta, "arguments": args_invalidos})
        corpo = parse_body(resp)
    assert "error" in corpo or corpo["result"].get("isError"), (ferramenta, args_invalidos)
    assert not rota_any.called


@pytest.mark.parametrize(
    ("ferramenta", "metodo", "caminho", "args", "status", "codigo", "trecho"),
    [
        ("cerebro_habilitacao", "GET", "/cerebro/habilitacao", {"empresa": "AFORCA", "data": "30/11/2026"}, 400, "data_invalida", "pedido inválido"),
        ("cerebro_buscar_fichas", "POST", "/cerebro/fichas/buscar", {"empresa": "ACME"}, 400, "empresa_invalida", "empresa desconhecida"),
        ("cerebro_buscar_fichas", "POST", "/cerebro/fichas/buscar", {"empresa": "AFORCA"}, 410, "cerebro_restrito_extinto", "Restrito não existe mais"),
        ("cerebro_provar", "GET", "/cerebro/provar", {"empresa": "AFORCA", "documento": "X"}, 404, "documento_nao_encontrado", "documento não encontrado"),
        ("cerebro_provar", "GET", "/cerebro/provar", {"empresa": "AFORCA", "documento": "X", "campo": "y"}, 404, "campo_nao_encontrado", "campo não encontrado"),
        ("cerebro_mapa", "GET", "/cerebro/mapa", {"empresa": "AFORCA"}, 403, "empresa_sem_acesso", "não consulte outra empresa"),
        ("cerebro_relacoes", "GET", "/cerebro/entidades/relacoes", {"empresa": "AFORCA", "entidade": "ent-x"}, 404, "entidade_nao_encontrada", "entidade não encontrada"),
        ("cerebro_rt_comprovado", "GET", "/cerebro/entidades/rt", {"empresa": "AFORCA", "entidade": "ent-x", "data": "2026-12-03"}, 403, "acervo_sem_acesso", "Acervo"),
        ("cerebro_documentos_da_entidade", "GET", "/cerebro/entidades/documentos", {"empresa": "AFORCA", "entidade": "ent-x", "papel": "invalido"}, 400, "filtro_invalido", "pedido inválido"),
        ("cerebro_documentos_ligados", "GET", "/cerebro/documentos/ligados", {"empresa": "AFORCA", "documento": "X"}, 401, "", "chave inválida ou revogada"),
        ("cerebro_buscar_entidades", "GET", "/cerebro/entidades/buscar", {"empresa": "AFORCA", "papel": "preposto"}, 400, "filtro_invalido", "pedido inválido"),
        ("cerebro_buscar_entidades", "GET", "/cerebro/entidades/buscar", {"empresa": "ACME"}, 400, "empresa_invalida", "empresa desconhecida"),
        ("cerebro_buscar_entidades", "GET", "/cerebro/entidades/buscar", {"empresa": "AFORCA"}, 403, "empresa_sem_acesso", "não consulte outra empresa"),
    ],
)
async def test_repasse_de_erros_v2_nas_8_ferramentas(
    modo_v2, ferramenta, metodo, caminho, args, status, codigo, trecho
):
    payload_erro = {"error": "detalhe do servidor"}
    if codigo:
        payload_erro["codigo"] = codigo
    async with abrir_servidor() as c:
        if metodo == "GET" and caminho == "/cerebro/entidades/buscar":
            def _ent_erro(req: httpx.Request) -> httpx.Response:
                if dict(req.url.params) == {"empresa": "todas", "tipo": "ata", "limite": "1"}:
                    return httpx.Response(200, json={"filtro": {"empresa": "todas", "empresas": ["REALMAK", "AFORCA"]}})
                return httpx.Response(status, json=payload_erro)

            c.galeed.get(f"{V2}{caminho}").mock(side_effect=_ent_erro)
        elif metodo == "GET":
            c.galeed.get(f"{V2}{caminho}").mock(return_value=httpx.Response(status, json=payload_erro))
        else:
            c.galeed.post(f"{V2}{caminho}").mock(return_value=httpx.Response(status, json=payload_erro))
        r = await call_tool(c, ferramenta, args)
    assert r["isError"]
    texto = r["content"][0]["text"]
    assert trecho in texto
    assert "gld_live_boa" not in texto


@respx.mock
async def test_galeed_client_metodos_v2():
    r_hab = respx.get(f"{V2}/cerebro/habilitacao").mock(return_value=httpx.Response(200, json={"ok": 1}))
    r_fic = respx.post(f"{V2}/cerebro/fichas/buscar").mock(return_value=httpx.Response(200, json={"ok": 2}))
    r_prv = respx.get(f"{V2}/cerebro/provar").mock(return_value=httpx.Response(200, json={"ok": 3}))
    r_map = respx.get(f"{V2}/cerebro/mapa").mock(return_value=httpx.Response(200, json={"ok": 4}))
    r_rel = respx.get(f"{V2}/cerebro/entidades/relacoes").mock(return_value=httpx.Response(200, json={"ok": 5}))
    r_rt = respx.get(f"{V2}/cerebro/entidades/rt").mock(return_value=httpx.Response(200, json={"ok": 6}))
    r_ent = respx.get(f"{V2}/cerebro/entidades/documentos").mock(return_value=httpx.Response(200, json={"ok": 7}))
    r_lig = respx.get(f"{V2}/cerebro/documentos/ligados").mock(return_value=httpx.Response(200, json={"ok": 8}))
    r_bus = respx.get(f"{V2}/cerebro/entidades/buscar").mock(return_value=httpx.Response(200, json={"ok": 9}))

    c = GaleedClient(V2, "gld_live_v2", act_as="pessoa@grupo.com.br")
    assert await c.habilitacao({"empresa": "AFORCA", "data": "2026-11-30"}) == {"ok": 1}
    assert await c.buscar_fichas({"empresa": "AFORCA", "tipo": "atestado"}) == {"ok": 2}
    assert await c.provar({"empresa": "AFORCA", "documento": "D1"}) == {"ok": 3}
    assert await c.mapa({"empresa": "AFORCA"}) == {"ok": 4}
    assert await c.relacoes({"empresa": "AFORCA", "entidade": "ent-1"}) == {"ok": 5}
    assert await c.rt_comprovado({"empresa": "AFORCA", "entidade": "ent-1", "data": "2026-12-03"}) == {"ok": 6}
    assert await c.documentos_da_entidade({"empresa": "AFORCA", "entidade": "ent-1"}) == {"ok": 7}
    assert await c.documentos_ligados({"empresa": "AFORCA", "documento": "D1"}) == {"ok": 8}
    assert await c.buscar_entidades({"empresa": "todas", "tipo": "pessoa", "papel": "funcionario"}) == {"ok": 9}

    for rota in (r_hab, r_fic, r_prv, r_map, r_rel, r_rt, r_ent, r_lig, r_bus):
        req = rota.calls[0].request
        assert req.headers["authorization"] == "Bearer gld_live_v2"
        assert req.headers["x-galeed-act-as"] == "pessoa@grupo.com.br"


RAIZ = Path(__file__).resolve().parents[1]


def test_versao_plugin_0_18_0_consistente():
    claude = json.loads((RAIZ / "plugins/realmak/.claude-plugin/plugin.json").read_text(encoding="utf-8"))
    codex = json.loads((RAIZ / "plugins/realmak/.codex-plugin/plugin.json").read_text(encoding="utf-8"))
    assert claude["version"] == "0.19.0"
    assert codex["version"] == "0.19.0"
    for visao_path in sorted((RAIZ / "agentes").glob("*/visao.json")):
        visao = json.loads(visao_path.read_text(encoding="utf-8"))
        assert visao["gerado_de"]["plugin_versao"] == "0.19.0", visao_path


async def test_padrao_sem_mcp_cerebro_modo_e_v2_sem_ferramentas_v1(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_servico")
    monkeypatch.delenv("MCP_CEREBRO_MODO", raising=False)
    srv = build_server()
    assert V2_INSTRUCOES in (srv.instructions or "")
    async with abrir_servidor() as c:
        nomes = set((await _definicoes(c)).keys())
    assert nomes >= TODAS_V2
    assert "cerebro_empresas" in nomes
    assert not ({"cerebro_buscar", "cerebro_fatos", "cerebro_enviar", "cerebro_comentar"} & nomes)

    for valor in ("v1", "desconhecido"):
        monkeypatch.setenv("MCP_CEREBRO_MODO", valor)
        async with abrir_servidor() as c:
            nomes_alt = set((await _definicoes(c)).keys())
        assert nomes_alt >= TODAS_V2
        assert not ({"cerebro_buscar", "cerebro_fatos", "cerebro_enviar", "cerebro_comentar"} & nomes_alt)


def test_skills_usam_somente_v2_sem_ferramentas_v1():
    import re

    skill_cerebro = (RAIZ / "plugins/realmak/skills/cerebro/SKILL.md").read_text(encoding="utf-8")
    assert "## Via única de leitura: Cérebro v2" in skill_cerebro
    for ferramenta in TODAS_V2:
        assert ferramenta in skill_cerebro, f"skill cerebro sem {ferramenta}"
    assert "cerebro_buscar_entidades" in skill_cerebro
    assert "nunca assuma `realmak` por padrão" in skill_cerebro

    padrao_v1 = re.compile(
        r"\b(?:cerebro_buscar|cerebro_fatos|cerebro_esquema|cerebro_consulta|cerebro_provas|"
        r"cerebro_enviar|cerebro_envios|cerebro_comentar|cerebro_comentarios)\b"
    )
    skills_v2_obrigatorias = (
        ("plugins/realmak/skills/cerebro/SKILL.md", ("cerebro_buscar_entidades", "cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_provar")),
        ("plugins/realmak/skills/analisar-edital/SKILL.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_provar")),
        ("plugins/realmak/skills/licitacao/SKILL.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_provar")),
        ("plugins/realmak/skills/redigir-declaracoes/SKILL.md", ("cerebro_rt_comprovado", "cerebro_buscar_entidades", "cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_provar")),
        ("plugins/realmak/skills/descricao-empresa/SKILL.md", ("cerebro_mapa", "cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_entidades", "cerebro_provar")),
        ("plugins/realmak/skills/analisar-habilitacao/SKILL.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_rt_comprovado", "cerebro_provar")),
        ("plugins/realmak/skills/montar-documentacao-disputa/SKILL.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_provar")),
        ("plugins/realmak/skills/cotar-pecas-materiais-licitacoes/SKILL.md", ("cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_provar")),
        ("plugins/realmak/skills/analisar-edital-manutencao/SKILL.md", ("cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_provar")),
        ("agentes/analisador-edital/skills/conferir-habilitacao/SKILL.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_provar")),
        ("agentes/analisador-edital/referencias/cerebro.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_provar")),
        ("agentes/montagem-proposta/AGENTS.md", ("cerebro_habilitacao", "cerebro_buscar_fichas", "cerebro_buscar_texto", "cerebro_buscar_entidades", "cerebro_provar")),
    )
    for rel, ferramentas in skills_v2_obrigatorias:
        texto = (RAIZ / rel).read_text(encoding="utf-8")
        for f in ferramentas:
            assert f in texto, f"{rel} deve orientar o uso de {f}"
        assert not padrao_v1.search(texto), f"{rel} não deve citar ferramentas v1 removidas"
        assert "empresa" in texto.lower(), f"{rel} deve reforçar empresa explícita"


def test_agente_json_lista_ferramentas_v2_sem_leitura_v1():
    leitura_v1 = {"cerebro_buscar", "cerebro_fatos", "cerebro_esquema", "cerebro_consulta", "cerebro_provas"}
    agentes_com_cerebro = {"analisador-edital", "montagem-proposta"}
    for manifesto_path in sorted((RAIZ / "agentes").glob("*/agente.json")):
        manifesto = json.loads(manifesto_path.read_text(encoding="utf-8"))
        ferramentas = set(manifesto.get("ferramentas", []))
        assert not (leitura_v1 & ferramentas), f"{manifesto_path} não deve listar ferramentas de leitura v1"
        if manifesto.get("acao") in agentes_com_cerebro:
            assert ferramentas >= TODAS_V2, f"{manifesto_path} deve listar todas as 10 ferramentas v2"
            assert "cerebro_empresas" in ferramentas
