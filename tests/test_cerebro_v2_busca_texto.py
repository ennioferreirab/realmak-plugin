"""cerebro_buscar_texto (modo v2): só aparece em MCP_CEREBRO_MODO=v2, chama /v2 com a chave de quem pediu."""

from __future__ import annotations

import json

import httpx
import pytest
from fastmcp.server.auth import AccessToken

from mcp_realmak.cerebro import v2
from mcp_realmak.cerebro.client import GaleedApiError
from mcp_realmak.config import load_settings

from .helpers import call_tool, parse_body, rpc
from .test_server_http import GALEED, abrir_servidor

V2 = "https://galeed.test/v2"
ROTA = f"{V2}/cerebro/texto/buscar"

RESPOSTA = {
    "contrato_versao": "1.2",
    "cerebro": "acervo",
    "empresa": "REALMAK",
    "consulta": "climatiz",
    "interpretacao": {"termos": [{"texto": "climatiz", "tipo": "palavra"}], "modo": "todas", "motor": "bm25", "limitada": False},
    "total": 1,
    "limite": 20,
    "deslocamento": 0,
    "resultados": [
        {
            "documento": "RMK_ATESTADO_X",
            "relevancia": 100,
            "paginas_com_o_texto": 1,
            "ficha": {"empresa": "REALMAK", "tipo": "atestado"},
            "paginas": [{"pagina": 3, "trecho": "climatização", "trecho_realcado": "**climatiz**ação", "realces": [[0, 8]]}],
        }
    ],
}


@pytest.fixture
def modo_v2(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_servico")
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v2")


async def nomes(cliente) -> set[str]:
    return {t["name"] for t in parse_body(await rpc(cliente, "tools/list"))["result"]["tools"]}


async def definicoes(cliente) -> dict:
    return {t["name"]: t for t in parse_body(await rpc(cliente, "tools/list"))["result"]["tools"]}


async def test_v1_nao_tem_v2_e_v2_remove_leitura_v1_mantendo_escrita(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    monkeypatch.setenv("GALEED_SERVICE_KEY", "gld_live_servico")
    async with abrir_servidor() as c:
        v1 = await definicoes(c)
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v1")
    async with abrir_servidor() as c:
        assert await definicoes(c) == v1  # v1 explícito = padrão
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v2")
    async with abrir_servidor() as c:
        v2_defs = await definicoes(c)
    from mcp_realmak.cerebro.v2 import FERRAMENTAS_V2

    esperadas_v2 = {f.__name__ for f in FERRAMENTAS_V2}
    leitura_v1 = {"cerebro_buscar", "cerebro_fatos", "cerebro_esquema", "cerebro_consulta", "cerebro_provas"}
    escrita_admin_v1 = {"cerebro_empresas", "cerebro_enviar", "cerebro_envios", "cerebro_comentar", "cerebro_comentarios"}
    assert not (esperadas_v2 & set(v1))
    assert leitura_v1 <= set(v1)
    assert escrita_admin_v1 <= set(v1)
    assert not (leitura_v1 & set(v2_defs))
    assert escrita_admin_v1 <= set(v2_defs)
    assert esperadas_v2 <= set(v2_defs)
    assert set(v2_defs) == (set(v1) - leitura_v1) | esperadas_v2


async def test_valor_invalido_do_modo_fica_em_v1(monkeypatch):
    monkeypatch.setenv("MCP_CEREBRO_MODO", "v3")
    assert load_settings().cerebro_modo == "v1"
    monkeypatch.setenv("MCP_CEREBRO_MODO", " V2 ")
    assert load_settings().cerebro_modo == "v2"
    monkeypatch.delenv("MCP_CEREBRO_MODO")
    assert load_settings().cerebro_modo == "v1"


def test_url_v2_troca_o_sufixo(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", "http://gw:8088/v1/")
    assert load_settings().galeed_v2_url == "http://gw:8088/v2"
    monkeypatch.setenv("GALEED_API_URL", "http://gw:8088")
    assert load_settings().galeed_v2_url == "http://gw:8088/v2"


async def test_esquema_da_ferramenta(modo_v2):
    async with abrir_servidor() as c:
        t = (await definicoes(c))["cerebro_buscar_texto"]
    props = t["inputSchema"]["properties"]
    assert t["inputSchema"]["required"] == ["empresa", "consulta"]
    assert set(props) == {"empresa", "consulta", "cerebro", "tipo", "situacao", "validade_em", "limite", "deslocamento", "paginas_por_documento"}
    assert "incluir_descartados" not in props
    def faixa(nome):
        inteiro = next(o for o in props[nome]["anyOf"] if o.get("type") == "integer")
        return inteiro["minimum"], inteiro["maximum"]

    assert faixa("limite") == (1, 100) and faixa("paginas_por_documento") == (1, 10)
    assert "ERRO DE DIGITAÇÃO NÃO É CORRIGIDO" in t["description"] and "cerebro_provar" in t["description"]


async def test_chama_o_v2_com_a_chave_de_quem_pediu_e_so_os_campos_dados(modo_v2):
    async with abrir_servidor() as c:
        rota = c.galeed.post(ROTA).mock(return_value=httpx.Response(200, json=RESPOSTA))
        r = await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "climatiz", "limite": 5, "tipo": "atestado"}, "gld_live_outra")
    assert not r.get("isError")
    assert rota.calls[0].request.headers["authorization"] == "Bearer gld_live_outra"
    assert json.loads(rota.calls[0].request.content) == {"empresa": "REALMAK", "consulta": "climatiz", "limite": 5, "tipo": "atestado"}
    saida = json.loads(r["content"][0]["text"])
    assert saida["avisos"] == [] and "cerebro_provar" in saida["como_provar"]
    assert saida["resultados"][0]["paginas"][0] == {"pagina": 3, "trecho": "climatização", "trecho_realcado": "**climatiz**ação"}
    assert saida["resultados"][0]["ficha"] == {"empresa": "REALMAK", "tipo": "atestado"}


async def test_avisos_de_limitada_qualquer_vazio_e_mais_paginas(modo_v2):
    corpo = {**RESPOSTA, "total": 40, "interpretacao": {**RESPOSTA["interpretacao"], "modo": "qualquer", "limitada": True}}
    vazio = {**RESPOSTA, "total": 0, "resultados": []}
    async with abrir_servidor() as c:
        rota = c.galeed.post(ROTA)
        rota.mock(side_effect=[httpx.Response(200, json=corpo), httpx.Response(200, json=vazio)])
        a = json.loads((await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "x y"}))["content"][0]["text"])
        b = json.loads((await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "zzz"}))["content"][0]["text"])
    assert len(a["avisos"]) == 3
    assert "limitada" in a["avisos"][0] and "ao menos uma" in a["avisos"][1] and "deslocamento" in a["avisos"][2]
    assert len(b["avisos"]) == 1 and "digitação" in b["avisos"][0]


async def test_sem_empresa_ou_consulta_ou_limite_fora_da_faixa_nem_chama_o_brain(modo_v2):
    async with abrir_servidor() as c:
        rota = c.galeed.post(ROTA).mock(return_value=httpx.Response(200, json=RESPOSTA))
        for args in ({"consulta": "x"}, {"empresa": "REALMAK"}, {"empresa": "REALMAK", "consulta": "x", "limite": 101},
                     {"empresa": "REALMAK", "consulta": "x", "paginas_por_documento": 11}, {"empresa": "REALMAK", "consulta": "x", "incluir_descartados": True}):
            resp = await rpc(c, "tools/call", {"name": "cerebro_buscar_texto", "arguments": args})
            corpo = parse_body(resp)
            assert "error" in corpo or corpo["result"].get("isError"), args
        assert not rota.called


@pytest.mark.parametrize(
    ("status", "codigo", "trecho"),
    [
        (403, "empresa_sem_acesso", "não consulte outra empresa"),
        (403, "restrito_sem_acesso", "Restrito"),
        (400, "filtro_invalido", "pedido inválido"),
        (400, "data_invalida", "AAAA"),
        (400, "empresa_obrigatoria", "Não existe empresa padrão"),
        (400, "parametro_obrigatorio", "consulta"),
    ],
)
async def test_erros_do_contrato_sao_claros(modo_v2, status, codigo, trecho):
    async with abrir_servidor() as c:
        c.galeed.post(ROTA).mock(return_value=httpx.Response(status, json={"error": "AAAA-MM-DD inválida", "codigo": codigo}))
        r = await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "x"})
    assert r["isError"] and trecho in r["content"][0]["text"]
    assert "gld_live_boa" not in r["content"][0]["text"]


async def test_chave_recusada_no_v2_usa_a_mensagem_comum(modo_v2):
    async with abrir_servidor() as c:
        c.galeed.post(ROTA).mock(return_value=httpx.Response(401, json={"error": "chave inválida"}))
        r = await call_tool(c, "cerebro_buscar_texto", {"empresa": "REALMAK", "consulta": "x"})
    assert r["isError"] and "chave inválida ou revogada" in r["content"][0]["text"]


def test_pessoa_usa_a_chave_de_servico_do_v2_com_act_as(monkeypatch):
    monkeypatch.setenv("GALEED_API_URL", GALEED)
    pessoa = AccessToken(token="rmk_x", client_id="pessoa", scopes=[], claims={"email": "a@b.c"})
    monkeypatch.setattr(v2, "request_access", lambda: pessoa)
    with pytest.raises(Exception, match="chave de serviço do v2"):
        v2.client_v2()
    monkeypatch.setenv("GALEED_V2_SERVICE_KEY", "gld_live_v2")
    cliente = v2.client_v2()
    assert cliente._base == V2 and cliente._token == "gld_live_v2" and cliente._act_as == "a@b.c"


def test_erro_traz_o_codigo_sem_mudar_a_mensagem():
    from mcp_realmak.cerebro.client import GaleedClient

    resp = httpx.Response(403, json={"error": "sem acesso", "codigo": "empresa_sem_acesso"})
    with pytest.raises(GaleedApiError) as exc:
        GaleedClient(V2, "k")._parse_response("POST", "/x", resp)
    assert exc.value.codigo == "empresa_sem_acesso" and str(exc.value) == "POST /x -> HTTP 403: sem acesso"


async def test_visivel_mesmo_quando_o_v1_nao_libera_empresa(modo_v2):
    async with abrir_servidor() as c:
        c.galeed.get(f"{GALEED}/acesso").mock(return_value=httpx.Response(403, json={"error": "sem acesso"}))
        lista = await nomes(c)
    assert "cerebro_buscar_texto" in lista and "cerebro_buscar" not in lista
