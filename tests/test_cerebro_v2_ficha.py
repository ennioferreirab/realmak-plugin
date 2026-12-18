"""Ferramentas cerebro_ficha e cerebro_ficha_gravar (rotas /v2/cerebro/ficha e /v2/cerebro/ficha/dado do Brain)."""

from __future__ import annotations

import json

import httpx

from .helpers import call_tool
from .test_cerebro_empresas import V2, result_data, servidor

DOC_ID = "doc-0123456789abcdef01234567"


async def test_cerebro_ficha_repassa_so_o_que_foi_pedido(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        rota = mock.get(f"{V2}/cerebro/ficha").mock(
            return_value=httpx.Response(200, json={"empresa": "REALMAK", "atestados": {"total": 1, "itens": []}, "lacunas": []})
        )
        dados = result_data(await call_tool(c, "cerebro_ficha", {"empresa": "realmak", "data": "2026-12-22", "secao": "atestados", "limite": 5}, token))
        assert dados["atestados"]["total"] == 1
        consulta = dict(rota.calls[0].request.url.params)
        assert consulta == {"empresa": "realmak", "data": "2026-12-22", "secao": "atestados", "limite": "5"}


async def test_cerebro_ficha_exige_empresa_e_recusa_secao_invalida(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        assert (await call_tool(c, "cerebro_ficha", {}, token))["isError"]
        assert (await call_tool(c, "cerebro_ficha", {"empresa": "realmak", "secao": "outra"}, token))["isError"]
        assert not mock.calls or all("/ficha" not in str(call.request.url) for call in mock.calls)


async def test_cerebro_ficha_gravar_manda_o_trecho_e_traduz_erro_do_servidor(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        rota = mock.post(f"{V2}/cerebro/ficha/dado").mock(
            side_effect=[
                httpx.Response(201, json={"documento": DOC_ID, "item": 2, "gravado": [{"campo": "servico_quantidade", "grupo_idx": 2, "id": "hum-9"}]}),
                httpx.Response(422, json={"error": "trecho_nao_encontrado", "codigo": "trecho_nao_encontrado", "message": "trecho fora da página"}),
            ]
        )
        pedido = {"empresa": "nortfort", "documento": DOC_ID, "item": 2, "quantidade": 13, "unidade": "un", "pagina": 3, "trecho": "13 self contained"}
        ok = result_data(await call_tool(c, "cerebro_ficha_gravar", pedido, token))
        assert ok["gravado"][0]["campo"] == "servico_quantidade"
        assert json.loads(rota.calls[0].request.content) == pedido
        ruim = await call_tool(c, "cerebro_ficha_gravar", {**pedido, "trecho": "outro texto"}, token)
        assert ruim["isError"]
