"""Cliente do gateway (v2): rotas, corpo, erros e segurança da chave."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from mcp_realmak.cerebro.client import GaleedApiError, GaleedClient
from mcp_realmak.cerebro.tools import explicar_erro

URL_V2 = "https://galeed.test/v2"


@respx.mock
async def test_rotas_e_corpos_v2():
    txt = respx.post(f"{URL_V2}/cerebro/texto/buscar").mock(return_value=httpx.Response(200, json={"resultados": []}))
    hab = respx.get(f"{URL_V2}/cerebro/habilitacao").mock(return_value=httpx.Response(200, json={"grupos": []}))
    fic = respx.post(f"{URL_V2}/cerebro/fichas/buscar").mock(return_value=httpx.Response(200, json={"candidatos": []}))
    prv = respx.get(f"{URL_V2}/cerebro/provar").mock(return_value=httpx.Response(200, json={"provas": []}))
    ent = respx.get(f"{URL_V2}/cerebro/entidades/buscar").mock(return_value=httpx.Response(200, json={"resultados": []}))
    crp = respx.post(f"{URL_V2}/cerebro/corpos").mock(
        return_value=httpx.Response(200, json={"brain": "Realmak", "corpos": {}, "ausentes": [], "adiados": []})
    )
    c = GaleedClient(URL_V2 + "/", "gld_live_k")

    await c.buscar_texto({"empresa": "REALMAK", "consulta": "chiller"})
    assert json.loads(txt.calls[0].request.content) == {"empresa": "REALMAK", "consulta": "chiller"}
    await c.habilitacao({"empresa": "AFORCA", "data": "2026-12-05"})
    assert dict(hab.calls[0].request.url.params) == {"empresa": "AFORCA", "data": "2026-12-05"}
    await c.buscar_fichas({"empresa": "UNA", "tipo": "atestado"})
    assert json.loads(fic.calls[0].request.content) == {"empresa": "UNA", "tipo": "atestado"}
    await c.provar({"empresa": "UNA", "documento": "DOC_1"})
    assert dict(prv.calls[0].request.url.params) == {"empresa": "UNA", "documento": "DOC_1"}
    await c.buscar_entidades({"empresa": "todas", "tipo": "ata", "limite": 1})
    assert dict(ent.calls[0].request.url.params) == {"empresa": "todas", "tipo": "ata", "limite": "1"}
    sha = "a" * 64
    await c.corpos("REALMAK", [sha])
    assert json.loads(crp.calls[0].request.content) == {"empresa": "REALMAK", "shas": [sha]}
    for rota in (txt, hab, fic, prv, ent, crp):
        assert rota.calls[0].request.headers["authorization"] == "Bearer gld_live_k"


@respx.mock
async def test_erro_do_gateway_nao_vaza_a_chave():
    respx.get(f"{URL_V2}/cerebro/mapa").mock(
        return_value=httpx.Response(400, json={"error": "chave gld_live_k é ruim"})
    )
    with pytest.raises(GaleedApiError) as exc:
        await GaleedClient(URL_V2, "gld_live_k").mapa({"empresa": "REALMAK"})
    assert "gld_live_k" not in str(exc.value) and "gld_live_k" not in exc.value.body


@respx.mock
async def test_falha_de_rede_vira_status_zero():
    respx.get(f"{URL_V2}/cerebro/mapa").mock(side_effect=httpx.ConnectError("x"))
    with pytest.raises(GaleedApiError) as exc:
        await GaleedClient(URL_V2, "k").mapa({"empresa": "REALMAK"})
    assert exc.value.status == 0
    assert "falha de conexão" in explicar_erro(exc.value)


@pytest.mark.parametrize(
    ("status", "trecho"),
    [(401, "chave inválida"), (402, "limite diário"), (429, "Aguarde"), (403, "permissão")],
)
def test_mensagens_acionaveis(status, trecho):
    assert trecho in explicar_erro(GaleedApiError(status, "m", "corpo"))
