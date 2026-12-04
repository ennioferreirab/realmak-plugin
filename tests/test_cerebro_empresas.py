"""Isolamento entre empresas, falha fechada e autorização MCP com HTTP simulado."""

from __future__ import annotations

import contextlib
import json
import time
from collections import Counter
from urllib.parse import urlsplit

import httpx
import pytest
import respx
from fastmcp.server.auth import AccessToken

from mcp_realmak.auth import GaleedTokenVerifier, GaleedUnavailableError, token_hash
from mcp_realmak.cerebro import empresas as empresas_mod
from mcp_realmak.cerebro.client import GaleedApiError
from mcp_realmak.cerebro.empresas import Empresas
from mcp_realmak.config import EMPRESAS, load_settings
from mcp_realmak.licitacao import arquivos
from mcp_realmak.oauth import OAuthServer
from mcp_realmak.server import build_app

from .helpers import call_tool, parse_body, rpc

URL = "https://galeed.test/v1"
EMAIL = "analista@example.test"
KEYS = {e: f"gld_live_test_{e}" for e in EMPRESAS}
BOT = "gld_live_bot_aforca"


def acesso(empresa, nivel="total", registros=True):
    return {"brain": "Realmak" if empresa == "realmak" else empresa, "nivel": nivel,
            "areas": ["rh", "obras"] if nivel == "parcial" else ["*"], "registros": registros}


def pessoa():
    return AccessToken(token="rmk_person", client_id="person", scopes=[], claims={"email": EMAIL})


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", URL)
    monkeypatch.setenv("GALEED_SERVICE_KEYS", ",".join(f"{e}={k}" for e, k in KEYS.items()))
    return load_settings()


def test_config_multichave_e_sem_segredos(monkeypatch, caplog):
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_old_secret")
    assert load_settings().service_keys == {"realmak": "gld_live_old_secret"}
    monkeypatch.setenv("GALEED_SERVICE_KEYS", " realmak=gld_live_new_secret, aforca=, desconhecida=gld_live_bad_secret,, una=gld_live_una_secret")
    settings = load_settings()
    assert settings.galeed_service_keys == {"realmak": "gld_live_new_secret", "una": "gld_live_una_secret"}
    assert "aforca" in caplog.text
    assert "gld_live_" not in caplog.text + repr(settings)
    assert "desconhecida" not in caplog.text


def test_oauth_so_com_multichave(monkeypatch, settings):
    monkeypatch.setenv("MCP_REALMAK_PUBLIC_URL", "https://mcp.test")
    monkeypatch.setenv("MCP_REALMAK_OAUTH_SECRET", "s" * 40)
    monkeypatch.setenv("GALEED_LOGIN_URL", "https://login.test")
    assert load_settings().oauth_configured


async def test_descoberta_paralelo_cache_so_definitivos(settings):
    calls = Counter()

    def handler(req):
        empresa = next(e for e, key in KEYS.items() if req.headers["authorization"] == f"Bearer {key}")
        assert req.headers["x-galeed-act-as"] == EMAIL
        calls[empresa] += 1
        if empresa == "sublime":
            return httpx.Response(500)
        if empresa == "nortfort":
            return httpx.Response(403)
        return httpx.Response(200, json=acesso(empresa, "parcial" if empresa == "una" else "total"))

    directory = Empresas(settings, httpx.MockTransport(handler))
    first = (await directory.descobrir(pessoa())).publico()
    assert [e["empresa"] for e in first["empresas"]] == ["realmak", "aforca", "una"]
    assert first["indisponiveis"] == ["sublime"] and first["padrao"] is None
    assert first["empresas"][-1]["areas"] == ["rh", "obras"]
    assert "areas" not in first["empresas"][0]
    assert (await directory.descobrir(pessoa())).publico() == first
    assert calls == Counter(realmak=1, aforca=1, nortfort=1, una=1, sublime=2)
    assert list(directory._cache) == [token_hash(EMAIL)]
    assert all(key not in repr(directory._cache) for key in KEYS.values())


async def test_cache_nao_renova_ttl_e_revogacao_falha_fechada(settings, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(empresas_mod.time, "monotonic", lambda: now[0])
    calls = []

    def handler(req):
        calls.append(req)
        empresa = next(e for e, key in KEYS.items() if req.headers["authorization"] == f"Bearer {key}")
        return httpx.Response(200, json=acesso(empresa)) if now[0] < 1300 else httpx.Response(403)

    directory = Empresas(settings, httpx.MockTransport(handler))
    assert len((await directory.descobrir(pessoa())).empresas) == 5
    now[0] = 1299
    assert len((await directory.descobrir(pessoa())).empresas) == 5
    assert len(calls) == 5
    now[0] = 1301
    assert not (await directory.descobrir(pessoa())).empresas
    assert len(calls) == 10


@pytest.mark.parametrize(
    ("allowed", "padrao"),
    [(["realmak", "aforca"], None), (["realmak"], "realmak"), (["una", "aforca"], None), (["una"], "una"), ([], None)],
)
async def test_padrao_so_quando_ha_uma_unica_empresa(settings, allowed, padrao):
    def handler(req):
        e = next(e for e, key in KEYS.items() if req.headers["authorization"] == f"Bearer {key}")
        return httpx.Response(200, json=acesso(e)) if e in allowed else httpx.Response(403)
    result = await Empresas(settings, httpx.MockTransport(handler)).descobrir(pessoa())
    assert result.publico()["padrao"] == padrao


async def test_brain_servico_cache_permanente_e_chave_bot_isolada(settings):
    calls = Counter()
    def handler(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        calls[key] += 1
        assert "x-galeed-act-as" not in req.headers
        e = "aforca" if key == BOT else next(e for e, k in KEYS.items() if k == key)
        return httpx.Response(200, json=acesso(e))
    directory = Empresas(settings, httpx.MockTransport(handler))
    bot = AccessToken(token=BOT, client_id="bot", scopes=[])
    assert [e.empresa for e in (await directory.descobrir(bot)).empresas] == ["aforca"]
    await directory.descobrir(bot)
    assert calls[BOT] == 1
    await directory.brain_da_empresa("aforca")
    assert calls[KEYS["aforca"]] == 1
    assert list(directory._cache) == [token_hash(BOT)]


@pytest.mark.parametrize("data", [{}, {"brain": "una", "nivel": "total", "areas": ["*"], "registros": True}, {"brain": "Realmak", "nivel": "total", "areas": "*", "registros": True}])
async def test_resposta_invalida_ou_brain_trocado_falha_fechada(settings, data):
    directory = Empresas(settings, httpx.MockTransport(lambda r: httpx.Response(200, json=data)))
    result = await directory.descobrir(pessoa())
    assert not any(e.empresa == "realmak" for e in result.empresas)
    assert "realmak" in result.indisponiveis
    assert "realmak" not in directory._cache.get(token_hash(EMAIL), {})


async def test_auth_pessoa_aceita_uma_e_falha_fechada(settings):
    status = [200]
    def handler(req):
        e = next(e for e, k in KEYS.items() if req.headers["authorization"] == f"Bearer {k}")
        return httpx.Response(status[0] if e == "una" else 403, json=acesso(e))
    verifier = GaleedTokenVerifier(URL, service_keys=KEYS, transport=httpx.MockTransport(handler))
    assert await verifier.check_cerebro_person(EMAIL)
    empresas_mod._instances.clear()
    status[0] = 500
    with pytest.raises(GaleedUnavailableError):
        await verifier.check_cerebro_person(EMAIL)
    empresas_mod._instances.clear()
    status[0] = 401
    with pytest.raises(GaleedUnavailableError, match="chave de serviço recusada"):
        await verifier.check_cerebro_person(EMAIL)


@contextlib.asynccontextmanager
async def servidor(monkeypatch, allowed=None, partial=(), registros=(), failed=()):
    monkeypatch.setenv("GALEED_API_URL", URL)
    monkeypatch.setenv("GALEED_SERVICE_KEYS", ",".join(f"{e}={k}" for e, k in KEYS.items()))
    monkeypatch.setenv("MCP_REALMAK_PUBLIC_URL", "https://mcp.test")
    monkeypatch.setenv("MCP_REALMAK_OAUTH_SECRET", "s" * 40)
    monkeypatch.setenv("GALEED_LOGIN_URL", "https://login.test")
    allowed = set(EMPRESAS if allowed is None else allowed)
    state = {"allowed": allowed, "partial": set(partial), "registros": set(registros), "failed": set(failed)}
    app = build_app()
    oauth = OAuthServer("https://mcp.test", "s" * 40, verify_person=lambda e: True)
    token = oauth.issue_tokens(EMAIL, "rc_test")["access_token"]
    def handler(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        e = "aforca" if key == BOT else next(e for e, k in KEYS.items() if k == key)
        if req.headers.get("x-galeed-act-as"):
            if e in state["failed"]:
                return httpx.Response(500)
            if e not in state["allowed"]:
                return httpx.Response(403)
        return httpx.Response(200, json=acesso(e, "parcial" if e in state["partial"] else "total", e in state["registros"]))
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{URL}/facts").mock(return_value=httpx.Response(200, json={"facts": []}))
        mock.get(f"{URL}/acesso").mock(side_effect=handler)
        mock.post(f"{URL}/retrieve").mock(return_value=httpx.Response(200, json={"hits": []}))
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="https://mcp.test") as client:
                yield client, mock, token, state


def result_data(result):
    assert not result.get("isError"), result
    return json.loads(result["content"][0]["text"])


async def test_mcp_empresas_e_roteamento_parcial(monkeypatch):
    async with servidor(monkeypatch, partial=["nortfort"], registros=["realmak"]) as (c, mock, token, state):
        data = result_data(await call_tool(c, "cerebro_empresas", {}, token))
        assert len(data["empresas"]) == 5 and data["padrao"] is None
        data = result_data(await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "nortfort"}, token))
        assert data["empresa"] == "nortfort" and data["acesso"] == {"nivel": "parcial", "areas": ["rh", "obras"]}
        req = mock.calls.last.request
        assert req.url.path == "/v1/retrieve"
        assert req.headers["authorization"] == f"Bearer {KEYS['nortfort']}"
        assert req.headers["x-galeed-act-as"] == EMAIL
        sem_empresa = await call_tool(c, "cerebro_buscar", {"query": "obra"}, token)
        assert sem_empresa["isError"]


@pytest.mark.parametrize("partial", [[], ["una"]])
async def test_resultado_cortado_preserva_empresa_e_escopo(monkeypatch, partial):
    async with servidor(monkeypatch, partial=partial) as (c, mock, token, state):
        mock.post(f"{URL}/retrieve").mock(return_value=httpx.Response(200, json={
            "hits": [{"trecho": "x" * 200_000}],
            "empresa": "aforca", "acesso": {"nivel": "total"},
        }))
        result = await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "una"}, token)
        text = result["content"][0]["text"]
        assert not result.get("isError") and "Resultado cortado" in text
        assert text.startswith('{\n  "empresa": "una"')
        if partial:
            assert '"nivel": "parcial"' in text[:200]
            assert '"rh"' in text[:200] and '"obras"' in text[:200]
        else:
            assert '"acesso"' not in text


async def test_mcp_bot_nao_consulta_empresa_alheia(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token, state):
        data = result_data(await call_tool(c, "cerebro_empresas", {}, BOT))
        assert [e["empresa"] for e in data["empresas"]] == ["aforca"]
        result = await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "una"}, BOT)
        assert result["isError"] and "só lê a empresa AForça" in result["content"][0]["text"]
        assert not any(req.request.url.path == "/v1/retrieve" for req in mock.calls)
        data = result_data(await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "aforca"}, BOT))
        assert data["empresa"] == "aforca"
        assert mock.calls.last.request.headers["authorization"] == f"Bearer {BOT}"


async def test_mcp_sem_acesso_lista_empresas_e_configuracao(monkeypatch):
    async with servidor(monkeypatch, allowed=["realmak", "aforca"]) as (c, mock, token, state):
        result = await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "una"}, token)
        assert result["isError"]
        assert "Empresas liberadas: Realmak, AForça" in result["content"][0]["text"]
        monkeypatch.setenv("GALEED_SERVICE_KEYS", f"realmak={KEYS['realmak']}")
        result = await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "una"}, token)
        assert "não está configurada" in result["content"][0]["text"]


@pytest.mark.parametrize(("records", "visible"), [([], False), (["una"], True)])
async def test_mcp_visibilidade_por_empresa(monkeypatch, records, visible):
    async with servidor(monkeypatch, allowed=["una"], registros=records) as (c, mock, token, state):
        resp = await rpc(c, "tools/list", token=token)
        names = {t["name"] for t in parse_body(resp)["result"]["tools"]}
        assert "cerebro_empresas" in names
        assert ("cerebro_consulta" in names) == visible
        schema = next(t for t in parse_body(resp)["result"]["tools"] if t["name"] == "cerebro_buscar")["inputSchema"]
        assert "default" not in schema["properties"]["empresa"]
        assert "empresa" in schema["required"]
        assert schema["properties"]["empresa"]["enum"] == list(EMPRESAS)
        assert not any(req.request.url.path == "/v1/consulta/esquema" for req in mock.calls)


@pytest.mark.parametrize(
    "tool,args",
    [("cerebro_buscar", {"query": "obra", "empresa": "realmak"}), ("cerebro_consulta", {"sql": "select 1", "empresa": "realmak"})],
)
async def test_revogacao_403_invalida_cache_e_lista_empresas(monkeypatch, tool, args):
    async with servidor(monkeypatch, registros=["realmak"]) as (c, mock, token, state):
        await call_tool(c, "cerebro_empresas", {}, token)
        state["allowed"].remove("realmak")
        path = "retrieve" if tool == "cerebro_buscar" else "consulta"
        mock.post(f"{URL}/{path}").mock(return_value=httpx.Response(403))
        result = await call_tool(c, tool, args, token)
        text = result["content"][0]["text"]
        assert result["isError"] and "Você não tem acesso à empresa Realmak" in text
        assert "Empresas liberadas: AForça, Nortfort, UNA, Sublime" in text
        after = result_data(await call_tool(c, "cerebro_empresas", {}, token))
        assert "realmak" not in [e["empresa"] for e in after["empresas"]]


async def test_chaves_nao_vazam_em_erro_ou_retorno(monkeypatch, caplog):
    async with servidor(monkeypatch) as (c, mock, token, state):
        mock.post(f"{URL}/retrieve").mock(return_value=httpx.Response(500, json={"error": f"recusou {KEYS['realmak']}"}))
        result = await call_tool(c, "cerebro_buscar", {"query": "obra", "empresa": "realmak"}, token)
        assert result["isError"]
        for key in KEYS.values():
            assert key not in json.dumps(result) + caplog.text


@pytest.mark.parametrize("response", [httpx.Response(200, text="não é JSON"), httpx.Response(302, json=acesso("realmak")), httpx.Response(204)])
async def test_acesso_aceita_so_200_json_valido_sem_cache(settings, response):
    calls = []
    def handler(req):
        calls.append(req)
        return response
    directory = Empresas(settings, httpx.MockTransport(handler))
    for _ in range(2):
        result = await directory.descobrir(pessoa())
        assert result.empresas == [] and result.indisponiveis == list(EMPRESAS)
        assert not directory._cache
    assert len(calls) == 10


@pytest.mark.parametrize(("name", "args", "method", "path"), [
    ("cerebro_fatos", {}, "GET", "facts"),
    ("cerebro_esquema", {}, "GET", "consulta/esquema"),
    ("cerebro_consulta", {"sql": "select 1"}, "POST", "consulta"),
    ("cerebro_provas", {"ids": ["id_de_outro_brain"]}, "POST", "consulta/provas"),
])
async def test_todas_ferramentas_rotulam_e_usam_so_brain_escolhido(monkeypatch, name, args, method, path):
    async with servidor(monkeypatch, partial=["una"]) as (c, mock, token, state):
        route = mock.request(method, f"{URL}/{path}").mock(return_value=httpx.Response(200, json={"items": []}))
        result = result_data(await call_tool(c, name, {**args, "empresa": "una"}, token))
        assert result["empresa"] == "una" and result["acesso"]["areas"] == ["rh", "obras"]
        assert route.calls.last.request.headers["authorization"] == f"Bearer {KEYS['una']}"
        assert route.calls.last.request.headers["x-galeed-act-as"] == EMAIL


async def test_erro_dataset_nomeia_empresa_sem_confundir_revogacao(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token, state):
        mock.post(f"{URL}/consulta").mock(return_value=httpx.Response(403))
        result = await call_tool(c, "cerebro_consulta", {"sql": "select 1", "empresa": "una"}, token)
        assert result["isError"]
        assert "não lê o dataset de registros da empresa UNA" in result["content"][0]["text"]


async def test_brain_realmak_minusculo_e_outro_brain_falha_fechada(settings):
    directory = Empresas(settings, httpx.MockTransport(lambda req: httpx.Response(200, json={**acesso("realmak"), "brain": "realmak"})))
    result = await directory.descobrir(pessoa())
    assert not result.empresas and result.indisponiveis == list(EMPRESAS)
    with pytest.raises(GaleedApiError, match="Resposta de acesso inválida"):
        await directory.brain_da_empresa("realmak")


async def test_bot_sem_empresa_configurada_nao_ve_ferramentas_cerebro(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token, state):
        monkeypatch.setenv("GALEED_SERVICE_KEYS", f"realmak={KEYS['realmak']}")
        resp = await rpc(c, "tools/list", token=BOT)
        assert resp.status_code == 200
        names = {t["name"] for t in parse_body(resp)["result"]["tools"]}
        assert not any(name.startswith("cerebro_") for name in names)


def test_config_nova_invalida_nao_retorna_chave_legada(monkeypatch):
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_old")
    monkeypatch.setenv("GALEED_SERVICE_KEYS", "una=,desconhecida=gld_live_other")
    assert load_settings().service_keys == {}


async def test_original_ganha_links_assinados_para_pessoa_e_mantem_painel_para_bot(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token, state):
        painel = {"brain_link": "https://exemplo/brain/abrir/aforca/" + "a" * 64,
                  "brain_download_link": "https://exemplo/brain/baixar/aforca/" + "a" * 64}
        original = {"file_path": "E:\\acervo-2.0\\x.pdf", "os_open_link": "file://servidor/E/acervo-2.0/x.pdf", **painel,
                    "copies": [{"file_path": "E:\\c.pdf", "os_open_link": "file://servidor/E/c.pdf"}]}
        hits = {"hits": [{"slug": "atestado-x", "original": original}, {"original": dict(painel)}]}
        mock.post(f"{URL}/retrieve").mock(return_value=httpx.Response(200, json=hits))

        data = result_data(await call_tool(c, "cerebro_buscar", {"query": "x", "empresa": "aforca"}, token))
        com_slug, sem_slug = (h["original"] for h in data["hits"])
        assert set(com_slug) == {"file_path", "copies", "link", "expira_em"}
        assert com_slug["copies"] == [{"file_path": "E:\\c.pdf"}]
        assert com_slug["link"].startswith("https://mcp.test/a/")
        codigo = com_slug["link"].rsplit("/", 1)[-1]
        assert 8 <= len(codigo) <= 10 and codigo.isalnum()
        assert EMAIL not in com_slug["link"]
        assert sem_slug == painel  # sem slug, não há como pedir o original

        bot = result_data(await call_tool(c, "cerebro_buscar", {"query": "x", "empresa": "aforca"}, BOT))
        assert bot["hits"][0]["original"] == {"file_path": "E:\\acervo-2.0\\x.pdf", **painel,
                                              "copies": [{"file_path": "E:\\c.pdf"}]}


async def test_link_do_cerebro_repassa_o_original_e_o_erro_do_gateway(monkeypatch):
    async with servidor(monkeypatch, allowed=["una"], registros=["una"]) as (c, mock, token, state):
        registro = "at_3403d5caa961"
        provas = {"provas": [{
            "registro_id": registro, "slug": "atestado-x",
            "original": {"file_path": "E:\\x.doc", "brain_download_link": "https://painel.test/arquivo"},
        }]}
        consulta = mock.post(f"{URL}/consulta/provas").mock(return_value=httpx.Response(200, json=provas))
        original = mock.get(f"{URL}/original").mock(side_effect=[
            httpx.Response(200, content=b"\xd0\xcf\x11\xe0 doc", headers={
                "Content-Type": "application/msword", "Content-Disposition":
                "attachment; filename=\"Atestado obra.doc\"; filename*=UTF-8''Atestado%20obra%20%C3%A7.doc"}),
            httpx.Response(200, content=b"\xd0\xcf\x11\xe0 doc", headers={"Content-Type": "application/msword"}),
            httpx.Response(403, json={"error": "fora do escopo da pessoa"}),
            httpx.Response(404, json={"error": "página sem original"}),
        ])
        negado = await call_tool(c, "cerebro_provas", {"ids": [registro], "empresa": "nortfort"}, token)
        assert negado["isError"] and not consulta.called

        data = result_data(await call_tool(c, "cerebro_provas", {"ids": [registro], "empresa": "una"}, token))
        links = data["provas"][0]["original"]
        assert "brain_download_link" not in links
        caminho_curto = urlsplit(links["link"]).path

        r = await c.get(f"{caminho_curto}?b=1")
        assert r.status_code == 200 and r.content == b"\xd0\xcf\x11\xe0 doc"
        assert r.headers["content-disposition"] == (
            "attachment; filename=\"Atestado obra c.doc\"; filename*=UTF-8''Atestado%20obra%20%C3%A7.doc")
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
        pedido = original.calls.last.request
        assert pedido.url.params["slug"] == "atestado-x" and pedido.headers["x-galeed-act-as"] == EMAIL
        assert pedido.headers["authorization"] == f"Bearer {KEYS['una']}"
        r = await c.get(caminho_curto)
        assert r.status_code == 200 and r.headers["content-disposition"] == "inline"
        r = await c.get(caminho_curto)
        assert r.status_code == 403 and "fora do escopo" in r.json()["erro"]
        r = await c.get(f"{caminho_curto}?b=1")
        assert r.status_code == 404 and "sem original" in r.json()["erro"]
        assert (await c.get(caminho_curto[:-3] + "xyz")).status_code == 404 and original.call_count == 4
        vencido = arquivos.assinar(load_settings(), {
            "t": "cerebro", "e": EMAIL, "m": "una", "s": "atestado-x", "modo": "b",
            "x": int(time.time()) - 1,
        })
        assert (await c.get(f"/mcp/arquivos/cerebro/{vencido}")).status_code == 404
        assert original.call_count == 4
        assert KEYS["una"] not in r.text


async def test_bot_acervo_v2_descobre_todas_empresas_com_cache_e_falha_fechado_em_parcial_ou_v1(monkeypatch):
    bot_acervo = AccessToken(token="gld_live_bot_acervo", client_id="bot", scopes=[])
    monkeypatch.setenv("GALEED_API_URL", URL)
    monkeypatch.setenv("GALEED_SERVICE_KEYS", ",".join(f"{e}={k}" for e, k in KEYS.items()))

    # Em modo v2 com acesso total no brain acervo: libera todas as 5 empresas e preserva todas no cache.
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v2")
    calls = 0

    def handler_total(req):
        nonlocal calls
        calls += 1
        assert req.headers["authorization"] == "Bearer gld_live_bot_acervo"
        assert "x-galeed-act-as" not in req.headers
        return httpx.Response(200, json={"brain": "acervo", "nivel": "total", "areas": ["*"], "registros": False})

    directory = Empresas(load_settings(), httpx.MockTransport(handler_total))
    first = (await directory.descobrir(bot_acervo)).publico()
    second = (await directory.descobrir(bot_acervo)).publico()
    assert [e["empresa"] for e in first["empresas"]] == list(EMPRESAS)
    assert first["indisponiveis"] == [] and first["padrao"] is None
    assert second == first
    assert calls == 1

    # Acesso parcial no brain acervo: falha fechado (não adivinha empresas de galeed_v2_acessos).
    def handler_parcial(req):
        return httpx.Response(200, json={"brain": "acervo", "nivel": "parcial", "areas": ["operacional"], "registros": False})

    parcial = await Empresas(load_settings(), httpx.MockTransport(handler_parcial)).descobrir(bot_acervo)
    assert parcial.empresas == [] and parcial.indisponiveis == list(EMPRESAS)

    # Em modo v1: chave do brain acervo não corresponde a nenhum brain de empresa (falha fechado).
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v1")

    def handler_v1(req):
        key = req.headers["authorization"].removeprefix("Bearer ")
        if key == "gld_live_bot_acervo":
            return httpx.Response(200, json={"brain": "acervo", "nivel": "total", "areas": ["*"], "registros": False})
        empresa = next(e for e, k in KEYS.items() if k == key)
        return httpx.Response(200, json=acesso(empresa))

    v1_res = await Empresas(load_settings(), httpx.MockTransport(handler_v1)).descobrir(bot_acervo)
    assert v1_res.empresas == [] and v1_res.indisponiveis == list(EMPRESAS)


async def test_mcp_v2_bot_acervo_lista_e_chama_cerebro_empresas_e_v2_sem_quebrar_oauth(monkeypatch):
    bot_acervo = "gld_live_bot_acervo_e2e"
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v2")
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2_srv")
    async with servidor(monkeypatch) as (c, mock, token, state):
        def acesso_handler(req):
            key = req.headers["authorization"].removeprefix("Bearer ")
            if key == bot_acervo:
                return httpx.Response(200, json={"brain": "acervo", "nivel": "total", "areas": ["*"], "registros": False})
            e = next(e for e, k in KEYS.items() if k == key)
            return httpx.Response(200, json=acesso(e))

        mock.get(f"{URL}/acesso").mock(side_effect=acesso_handler)
        v2_busca = mock.post("https://galeed.test/v2/cerebro/texto/buscar").mock(
            return_value=httpx.Response(200, json={"contrato_versao": "1.8", "empresa": "REALMAK", "total": 1, "resultados": []})
        )

        # Bot do brain acervo vê cerebro_empresas e ferramentas v2 no tools/list, sem licitacao_*.
        lista_bot = parse_body(await rpc(c, "tools/list", token=bot_acervo))["result"]["tools"]
        nomes_bot = {t["name"] for t in lista_bot}
        assert "cerebro_empresas" in nomes_bot
        assert "cerebro_buscar_texto" in nomes_bot
        assert "cerebro_buscar_fichas" in nomes_bot
        assert not any(n.startswith("licitacao_") for n in nomes_bot)

        # Bot chama cerebro_empresas e cerebro_buscar_texto (enviando a própria chave sem act-as).
        emp_bot = result_data(await call_tool(c, "cerebro_empresas", {}, bot_acervo))
        assert [e["empresa"] for e in emp_bot["empresas"]] == list(EMPRESAS)
        assert emp_bot["padrao"] is None and emp_bot["indisponiveis"] == []

        busca_bot = result_data(await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "chiller"}, bot_acervo))
        assert busca_bot["empresa"] == "REALMAK" and busca_bot["total"] == 1
        req_bot = v2_busca.calls[-1].request
        assert req_bot.headers["authorization"] == f"Bearer {bot_acervo}"
        assert "x-galeed-act-as" not in req_bot.headers

        # Pessoa (OAuth) continua usando chave de serviço do v2 + X-Galeed-Act-As.
        busca_pessoa = result_data(await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "chiller"}, token))
        assert busca_pessoa["empresa"] == "REALMAK"
        req_pessoa = v2_busca.calls[-1].request
        assert req_pessoa.headers["authorization"] == "Bearer gld_live_v2_srv"
        assert req_pessoa.headers["x-galeed-act-as"] == EMAIL
