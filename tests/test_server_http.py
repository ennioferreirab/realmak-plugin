"""Servidor completo em memória (ASGI), com o Galeed v2 simulado por respx."""

from __future__ import annotations

import contextlib
import functools
import inspect
import json

import httpx
import respx

from mcp_realmak.server import build_app

from .helpers import call_tool, parse_body, rpc

GALEED = "https://galeed.test/v1"
GALEED_V2 = "https://galeed.test/v2"
FERRAMENTAS_V1_REMOVIDAS = {
    "cerebro_buscar",
    "cerebro_fatos",
    "cerebro_esquema",
    "cerebro_consulta",
    "cerebro_provas",
}


def com_servidor(fn):
    """Abre o app dentro da própria tarefa do teste (o lifespan do anyio exige isso)."""

    @functools.wraps(fn)
    async def wrapper(*args, monkeypatch, **kwargs):
        monkeypatch.setenv("GALEED_API_URL", GALEED)
        monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_servico")
        async with abrir_servidor() as servidor:
            return await fn(servidor, *args, **kwargs)

    params = [p for n, p in inspect.signature(fn).parameters.items() if n != "servidor"]
    params.append(inspect.Parameter("monkeypatch", inspect.Parameter.KEYWORD_ONLY))
    wrapper.__signature__ = inspect.Signature(params)  # type: ignore[attr-defined]
    del wrapper.__wrapped__
    return wrapper


@contextlib.asynccontextmanager
async def abrir_servidor():
    app = build_app()
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{GALEED_V2}/cerebro/entidades/buscar").mock(
            side_effect=lambda r: httpx.Response(
                200 if r.headers["authorization"] in ("Bearer gld_live_boa", "Bearer gld_live_outra") else 401,
                json={
                    "contrato_versao": "1.8",
                    "cerebro": "acervo",
                    "empresa": "todas",
                    "filtro": {"empresa": "todas", "empresas": ["REALMAK", "AFORCA", "NORTFORT", "SUBLIME", "UNA", "ALFA"]},
                    "total": 0,
                    "resultados": [],
                },
            )
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                c.galeed = mock  # type: ignore[attr-defined]
                yield c


@com_servidor
async def test_healthz_sem_chave(servidor):
    r = await servidor.get("/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@com_servidor
async def test_sem_token_devolve_401_sem_descoberta_oauth(servidor):
    r = await rpc(servidor, "tools/list", token=None)
    assert r.status_code == 401
    assert "resource_metadata" not in r.headers.get("www-authenticate", "")
    for caminho in ("/.well-known/oauth-protected-resource", "/.well-known/oauth-authorization-server"):
        assert (await servidor.get(caminho)).status_code == 404


@com_servidor
async def test_chave_recusada_pelo_galeed_devolve_401(servidor):
    r = await rpc(servidor, "tools/list", token="gld_live_ruim")
    assert r.status_code == 401


@com_servidor
async def test_galeed_fora_do_ar_devolve_503_claro(servidor):
    servidor.galeed.get(f"{GALEED_V2}/cerebro/entidades/buscar").mock(side_effect=httpx.ConnectError("sem rota"))
    r = await rpc(servidor, "tools/list", token="gld_live_nova")
    assert r.status_code == 503
    assert "cérebro não respondeu" in r.json()["message"]


@com_servidor
async def test_header_estatico_funciona_sem_fluxo_oauth(servidor):
    r = await rpc(servidor, "tools/list")
    assert r.status_code == 200
    nomes = {t["name"] for t in parse_body(r)["result"]["tools"]}
    assert {"pncp_buscar_contratacoes", "dadosabertos_buscar_licitacoes"} <= nomes or any(
        n.startswith("dadosabertos_") for n in nomes
    )
    assert any(n.startswith("contratosgovbr_") for n in nomes)
    assert {"conlicitacao_buscar_licitacao", "conlicitacao_ler_boletim", "cerebro_empresas", "cerebro_buscar_texto", "cerebro_provar"} <= nomes
    assert not (FERRAMENTAS_V1_REMOVIDAS & nomes)


@com_servidor
async def test_cada_chamada_usa_a_chave_do_proprio_usuario(servidor):
    rota = servidor.galeed.post(f"{GALEED_V2}/cerebro/texto/buscar").mock(
        return_value=httpx.Response(200, json={"total": 1, "resultados": []})
    )
    await call_tool(servidor, "cerebro_buscar_texto", {"consulta": "atestado", "empresa": "realmak"}, "gld_live_boa")
    await call_tool(servidor, "cerebro_buscar_texto", {"consulta": "atestado", "empresa": "realmak"}, "gld_live_outra")
    chaves = [c.request.headers["authorization"] for c in rota.calls]
    assert chaves == ["Bearer gld_live_boa", "Bearer gld_live_outra"]
    # Nenhuma rota /v1/ foi chamada durante a autenticação nem durante a busca.
    assert not any(c.request.url.path.startswith("/v1/") for c in servidor.galeed.calls)


@com_servidor
async def test_resultado_enorme_e_cortado_no_teto(servidor):
    grande = {"total": 300, "resultados": [{"trecho": "a" * 1000} for _ in range(300)]}
    servidor.galeed.post(f"{GALEED_V2}/cerebro/texto/buscar").mock(return_value=httpx.Response(200, json=grande))
    r = await call_tool(servidor, "cerebro_buscar_texto", {"consulta": "x", "empresa": "realmak"})
    texto = r["content"][0]["text"]
    assert len(texto) < 100_000 + 300
    assert "Resultado cortado" in texto


@com_servidor
async def test_mcp_corpos_auth_e_validacao(servidor):
    sha = "a" * 64
    assert (await servidor.post("/mcp/corpos", json={"empresa": "realmak", "shas": [sha]})).status_code == 401
    assert (
        await servidor.post(
            "/mcp/corpos",
            headers={"Authorization": "Bearer gld_live_ruim"},
            json={"empresa": "realmak", "shas": [sha]},
        )
    ).status_code == 401
    headers = {"Authorization": "Bearer gld_live_boa"}
    assert (await servidor.post("/mcp/corpos", headers=headers, json={"empresa": "invalida", "shas": [sha]})).status_code == 400
    assert (await servidor.post("/mcp/corpos", headers=headers, json={"empresa": "realmak", "shas": []})).status_code == 400
    assert (await servidor.post("/mcp/corpos", headers=headers, json={"empresa": "realmak", "shas": ["curto"]})).status_code == 400
    assert (await servidor.post("/mcp/corpos", headers=headers, json={"empresa": "realmak", "shas": [sha] * 101})).status_code == 400


@com_servidor
async def test_mcp_corpos_repassa_e_preserva_texto_grande(servidor):
    sha = "a" * 64
    texto_grande = "[PÁGINA 1]\nMétodo desta unidade: texto\n" + ("x" * 60_000)
    rota = servidor.galeed.post(f"{GALEED_V2}/cerebro/corpos").mock(
        return_value=httpx.Response(
            200,
            json={
                "contrato_versao": "1.10",
                "fonte": "cerebro",
                "cerebro": "acervo",
                "empresa": "REALMAK",
                "brain": "Realmak",
                "corpos": {sha: {"corpo": texto_grande, "body_sha": "b" * 64}},
                "ausentes": [],
                "adiados": [],
            },
        )
    )
    r = await servidor.post(
        "/mcp/corpos",
        headers={"Authorization": "Bearer gld_live_boa"},
        json={"empresa": "Realmak", "shas": [sha.upper(), sha]},
    )
    assert r.status_code == 200
    assert r.headers.get("cache-control") == "private, no-store"
    dados = r.json()
    assert dados["brain"] == "Realmak"
    assert dados["empresa"] == "REALMAK"
    assert len(dados["corpos"][sha]["corpo"]) == len(texto_grande)
    assert rota.calls[0].request.headers["authorization"] == "Bearer gld_live_boa"
    assert "x-galeed-act-as" not in rota.calls[0].request.headers
    assert json.loads(rota.calls[0].request.content) == {"empresa": "REALMAK", "shas": [sha]}
    assert not any(c.request.url.path.startswith("/v1/") for c in servidor.galeed.calls)


@com_servidor
async def test_mcp_corpos_aceita_alfa_v2(servidor):
    sha = "9" * 64
    rota = servidor.galeed.post(f"{GALEED_V2}/cerebro/corpos").mock(
        return_value=httpx.Response(
            200,
            json={
                "contrato_versao": "1.10",
                "fonte": "cerebro",
                "cerebro": "acervo",
                "empresa": "ALFA",
                "brain": "alfa",
                "corpos": {sha: {"corpo": "[PÁGINA 1]\nMétodo desta unidade: ocr\nAlfa ok", "body_sha": "d" * 64}},
                "ausentes": [],
                "adiados": [],
            },
        )
    )
    r = await servidor.post(
        "/mcp/corpos",
        headers={"Authorization": "Bearer gld_live_boa"},
        json={"empresa": "alfa", "shas": [sha]},
    )
    assert r.status_code == 200
    assert r.json()["brain"] == "alfa"
    assert json.loads(rota.calls[0].request.content) == {"empresa": "ALFA", "shas": [sha]}
    assert not any(c.request.url.path.startswith("/v1/") for c in servidor.galeed.calls)


async def test_mcp_corpos_oauth_repassa_chave_v2_e_act_as(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_srv_v2")
    monkeypatch.setenv("MCP_REALMAK_PUBLIC_URL", "https://mcp.test")
    monkeypatch.setenv("MCP_REALMAK_OAUTH_SECRET", "segredo-de-teste-com-32-caracteres-ok")
    monkeypatch.setenv("GALEED_LOGIN_URL", "https://painel.galeed.test")

    from mcp_realmak.oauth import ACCESS_PREFIX, OAuthServer
    from mcp_realmak.server import build_server

    srv = build_server()
    oauth: OAuthServer = srv.auth.oauth  # type: ignore[union-attr]
    token = ACCESS_PREFIX + oauth.seal("at", {"e": "analista@realmak.test"}, ttl=3600)
    app = srv.http_app(path="/mcp", stateless_http=True)

    sha = "4" * 64
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{GALEED_V2}/cerebro/entidades/buscar").mock(
            return_value=httpx.Response(
                200,
                json={"filtro": {"empresa": "todas", "empresas": ["REALMAK"]}, "total": 0, "resultados": []},
            )
        )
        corpos_mock = mock.post(f"{GALEED_V2}/cerebro/corpos").mock(
            return_value=httpx.Response(
                200,
                json={
                    "contrato_versao": "1.10",
                    "fonte": "cerebro",
                    "cerebro": "acervo",
                    "empresa": "REALMAK",
                    "brain": "Realmak",
                    "corpos": {sha: {"corpo": "[PÁGINA 1]\nMétodo desta unidade: texto\nok", "body_sha": "c" * 64}},
                    "ausentes": [],
                    "adiados": [],
                },
            )
        )
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
                ok = await c.post(
                    "/mcp/corpos",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"empresa": "realmak", "shas": [sha]},
                )
                assert ok.status_code == 200
                assert corpos_mock.calls[0].request.headers["authorization"] == "Bearer gld_srv_v2"
                assert corpos_mock.calls[0].request.headers["x-galeed-act-as"] == "analista@realmak.test"
                assert json.loads(corpos_mock.calls[0].request.content) == {"empresa": "REALMAK", "shas": [sha]}
                negado = await c.post(
                    "/mcp/corpos",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"empresa": "nortfort", "shas": [sha]},
                )
                assert negado.status_code == 403
        assert not any(call.request.url.path.startswith("/v1/") for call in mock.calls)
