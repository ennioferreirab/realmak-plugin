"""Descoberta de empresas via Cérebro v2, cache, falha fechada e isolamento."""

from __future__ import annotations

import contextlib
import json

import httpx
import pytest
import respx
from fastmcp.server.auth import AccessToken

from mcp_realmak.auth import GaleedTokenVerifier, GaleedUnavailableError, token_hash
from mcp_realmak.cerebro import empresas as empresas_mod
from mcp_realmak.cerebro.empresas import Empresas
from mcp_realmak.config import EMPRESAS, load_settings
from mcp_realmak.oauth import OAuthServer
from mcp_realmak.server import build_app

from .helpers import call_tool, parse_body, rpc

URL = "https://galeed.test/v1"
V2 = "https://galeed.test/v2"
EMAIL = "analista@example.test"
V2_KEY = "gld_live_v2_srv"
BOT = "gld_live_bot_acervo"


def resposta_v2(empresas_nomes: list[str]) -> dict:
    return {
        "contrato_versao": "1.8",
        "cerebro": "acervo",
        "empresa": "todas",
        "filtro": {"empresa": "todas", "empresas": empresas_nomes, "tipo": "ata"},
        "total": 0,
        "resultados": [],
    }


def pessoa() -> AccessToken:
    return AccessToken(token="rmk_person", client_id="person", scopes=[], claims={"email": EMAIL})


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", URL)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", V2_KEY)
    return load_settings()


def test_config_multichave_e_sem_segredos(monkeypatch, caplog):
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_old_secret")
    assert load_settings().service_keys == {"realmak": "gld_live_old_secret"}
    monkeypatch.setenv("GALEED_SERVICE_KEYS", " realmak=gld_live_new_secret, aforca=, desconhecida=gld_live_bad_secret,, una=gld_live_una_secret")
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_secret")
    s = load_settings()
    assert s.galeed_service_keys == {"realmak": "gld_live_new_secret", "una": "gld_live_una_secret"}
    assert "aforca" in caplog.text
    assert "gld_live_" not in caplog.text + repr(s)
    assert "desconhecida" not in caplog.text


def test_config_nova_invalida_nao_retorna_chave_legada(monkeypatch):
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_old")
    monkeypatch.setenv("GALEED_SERVICE_KEYS", "una=,desconhecida=gld_live_other")
    assert load_settings().service_keys == {}


def test_oauth_configurado_com_chave_v2(monkeypatch, settings):
    monkeypatch.setenv("MCP_REALMAK_PUBLIC_URL", "https://mcp.test")
    monkeypatch.setenv("MCP_REALMAK_OAUTH_SECRET", "s" * 40)
    monkeypatch.setenv("GALEED_LOGIN_URL", "https://login.test")
    assert load_settings().oauth_configured
    monkeypatch.delenv("GALEED_V2_SERVICE_KEY")
    assert not load_settings().oauth_configured


async def test_descoberta_v2_cache_so_definitivos(settings):
    calls = 0

    def handler(req):
        nonlocal calls
        calls += 1
        assert req.url.path == "/v2/cerebro/entidades/buscar"
        assert req.headers["authorization"] == f"Bearer {V2_KEY}"
        assert req.headers["x-galeed-act-as"] == EMAIL
        return httpx.Response(200, json=resposta_v2(["REALMAK", "AFORCA", "UNA", "ALFA"]))

    directory = Empresas(settings, httpx.MockTransport(handler))
    first = (await directory.descobrir(pessoa())).publico()
    assert [e["empresa"] for e in first["empresas"]] == ["realmak", "aforca", "una", "alfa"]
    assert [e["nome"] for e in first["empresas"]] == ["Realmak", "AForça", "UNA", "Alfa"]
    assert first["indisponiveis"] == [] and first["padrao"] is None
    assert (await directory.descobrir(pessoa())).publico() == first
    assert calls == 1
    assert list(directory._cache) == [token_hash(EMAIL)]
    assert V2_KEY not in repr(directory._cache)


async def test_cache_nao_renova_ttl_e_revogacao_falha_fechada(settings, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(empresas_mod.time, "monotonic", lambda: now[0])
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(200, json=resposta_v2(["REALMAK", "AFORCA"])) if now[0] < 1300 else httpx.Response(403)

    directory = Empresas(settings, httpx.MockTransport(handler))
    assert len((await directory.descobrir(pessoa())).empresas) == 2
    now[0] = 1299
    assert len((await directory.descobrir(pessoa())).empresas) == 2
    assert len(calls) == 1
    now[0] = 1301
    assert not (await directory.descobrir(pessoa())).empresas
    assert len(calls) == 2


@pytest.mark.parametrize(
    ("allowed", "padrao"),
    [
        (["REALMAK", "AFORCA"], None),
        (["REALMAK"], "realmak"),
        (["UNA", "AFORCA"], None),
        (["UNA"], "una"),
        ([], None),
    ],
)
async def test_padrao_so_quando_ha_uma_unica_empresa(settings, allowed, padrao):
    result = await Empresas(
        settings, httpx.MockTransport(lambda req: httpx.Response(200, json=resposta_v2(allowed)))
    ).descobrir(pessoa())
    assert result.publico()["padrao"] == padrao


@pytest.mark.parametrize("response", [httpx.Response(200, text="não é JSON"), httpx.Response(200, json={}), httpx.Response(500)])
async def test_resposta_invalida_ou_500_falha_fechada_sem_cache(settings, response):
    calls = 0

    def handler(req):
        nonlocal calls
        calls += 1
        return response

    directory = Empresas(settings, httpx.MockTransport(handler))
    for _ in range(2):
        result = await directory.descobrir(pessoa())
        assert result.empresas == [] and result.indisponiveis == list(EMPRESAS)
        assert not directory._cache
    assert calls == 2


async def test_auth_pessoa_v2_aceita_e_falha_fechada(settings):
    status = [200]

    def handler(req):
        assert req.url.path == "/v2/cerebro/entidades/buscar"
        assert req.headers["authorization"] == f"Bearer {V2_KEY}"
        assert req.headers["x-galeed-act-as"] == EMAIL
        return httpx.Response(status[0], json=resposta_v2(["UNA"]) if status[0] == 200 else {"error": "erro"})

    verifier = GaleedTokenVerifier(URL, v2_service_key=V2_KEY, transport=httpx.MockTransport(handler))
    assert await verifier.check_cerebro_person(EMAIL)
    empresas_mod._instances.clear()
    status[0] = 403
    assert not await verifier.check_cerebro_person(EMAIL)
    empresas_mod._instances.clear()
    status[0] = 500
    with pytest.raises(GaleedUnavailableError):
        await verifier.check_cerebro_person(EMAIL)
    empresas_mod._instances.clear()
    status[0] = 401
    with pytest.raises(GaleedUnavailableError, match="chave de serviço recusada"):
        await verifier.check_cerebro_person(EMAIL)


@contextlib.asynccontextmanager
async def servidor(monkeypatch, allowed=None):
    monkeypatch.setenv("GALEED_API_URL", URL)
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", V2_KEY)
    monkeypatch.setenv("MCP_REALMAK_PUBLIC_URL", "https://mcp.test")
    monkeypatch.setenv("MCP_REALMAK_OAUTH_SECRET", "s" * 40)
    monkeypatch.setenv("GALEED_LOGIN_URL", "https://login.test")
    empresas_lista = ["REALMAK", "AFORCA", "NORTFORT", "SUBLIME", "UNA", "ALFA"] if allowed is None else list(allowed)
    app = build_app()
    oauth = OAuthServer("https://mcp.test", "s" * 40, verify_person=lambda e: True)
    token = oauth.issue_tokens(EMAIL, "rc_test")["access_token"]

    def handler(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        if key == BOT and not req.headers.get("x-galeed-act-as"):
            return httpx.Response(200, json=resposta_v2(empresas_lista))
        if key == V2_KEY and req.headers.get("x-galeed-act-as") == EMAIL:
            return httpx.Response(200, json=resposta_v2(empresas_lista))
        return httpx.Response(401, json={"error": "inválido"})

    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{V2}/cerebro/entidades/buscar").mock(side_effect=handler)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://mcp.test") as client:
                yield client, mock, token


def result_data(result):
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


async def test_mcp_v2_bot_e_pessoa_chamam_cerebro_empresas_e_v2_sem_rotas_v1(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        v2_busca = mock.post(f"{V2}/cerebro/texto/buscar").mock(
            return_value=httpx.Response(200, json={"contrato_versao": "1.8", "empresa": "REALMAK", "total": 1, "resultados": []})
        )

        # Bot vê cerebro_empresas e todas as 10 v2 no tools/list, sem licitacao_* nem v1.
        lista_bot = parse_body(await rpc(c, "tools/list", token=BOT))["result"]["tools"]
        nomes_bot = {t["name"] for t in lista_bot}
        assert {"cerebro_empresas", "cerebro_buscar_texto", "cerebro_buscar_fichas", "cerebro_provar", "cerebro_enviar", "cerebro_envios", "cerebro_comentar", "cerebro_comentarios"} <= nomes_bot
        assert not any(n.startswith("licitacao_") for n in nomes_bot)
        assert not ({"cerebro_buscar", "cerebro_fatos", "cerebro_esquema", "cerebro_consulta", "cerebro_provas"} & nomes_bot)

        # Bot chama cerebro_empresas e cerebro_buscar_texto (enviando a própria chave sem act-as).
        emp_bot = result_data(await call_tool(c, "cerebro_empresas", {}, BOT))
        assert [e["empresa"] for e in emp_bot["empresas"]] == ["realmak", "aforca", "nortfort", "sublime", "una", "alfa"]
        assert emp_bot["padrao"] is None and emp_bot["indisponiveis"] == []

        busca_bot = result_data(await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "chiller"}, BOT))
        assert busca_bot["empresa"] == "REALMAK" and busca_bot["total"] == 1
        req_bot = v2_busca.calls[-1].request
        assert req_bot.headers["authorization"] == f"Bearer {BOT}"
        assert "x-galeed-act-as" not in req_bot.headers

        # Pessoa (OAuth) usa GALEED_V2_SERVICE_KEY + X-Galeed-Act-As.
        emp_pessoa = result_data(await call_tool(c, "cerebro_empresas", {}, token))
        assert len(emp_pessoa["empresas"]) == 6
        busca_pessoa = result_data(await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "chiller"}, token))
        assert busca_pessoa["empresa"] == "REALMAK"
        req_pessoa = v2_busca.calls[-1].request
        assert req_pessoa.headers["authorization"] == f"Bearer {V2_KEY}"
        assert req_pessoa.headers["x-galeed-act-as"] == EMAIL

        # Zero chamadas a qualquer rota /v1/ em todo o fluxo.
        assert not any(call.request.url.path.startswith("/v1/") for call in mock.calls)


async def test_chaves_nao_vazam_em_erro_ou_retorno(monkeypatch, caplog):
    async with servidor(monkeypatch) as (c, mock, token):
        mock.post(f"{V2}/cerebro/texto/buscar").mock(
            return_value=httpx.Response(500, json={"error": f"recusou {V2_KEY}"})
        )
        result = await call_tool(c, "cerebro_buscar_texto", {"consulta": "obra", "empresa": "realmak"}, token)
        assert result["isError"]
        assert V2_KEY not in json.dumps(result) + caplog.text
