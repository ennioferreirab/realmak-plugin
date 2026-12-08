from __future__ import annotations

import json

from fastmcp import FastMCP

from mcp_realmak.capping import ResultCapMiddleware, cap_text, dumps
from mcp_realmak.sanitize import mask_sensitive


def test_texto_curto_passa_inteiro():
    assert cap_text("abc", 10) == "abc"


def test_texto_longo_e_cortado_com_aviso_em_portugues():
    r = cap_text("x" * 500, 100)
    assert r.startswith("x" * 100) and "cortado em 100" in r and "paginação" in r
    assert len(r) < 300


def test_dumps_mantem_acentos():
    assert "licitação" in dumps({"a": "licitação"})


async def test_middleware_preserva_structured_content_em_ferramenta_str():
    mcp = FastMCP("teste-cap")

    @mcp.tool()
    async def grande_cru() -> str:
        return "a" * 500

    @mcp.tool()
    async def grande_dumps() -> str:
        return dumps({"texto": "b" * 500}, limit=100)

    @mcp.tool()
    async def json_perto_do_limite() -> str:
        # Com aspas escapadas, json.dumps({"result": texto}) passa de 100, mas len(texto) <= 100.
        return json.dumps({f"k{i}": "v" for i in range(10)}, separators=(",", ":"))

    mcp.add_middleware(ResultCapMiddleware(100))

    res_cru = await mcp.call_tool("grande_cru", {})
    assert res_cru.structured_content is not None
    assert res_cru.structured_content == {"result": res_cru.content[0].text}
    assert "tinha 500" in res_cru.content[0].text

    res_dumps = await mcp.call_tool("grande_dumps", {})
    assert res_dumps.structured_content is not None
    assert res_dumps.structured_content == {"result": res_dumps.content[0].text}
    # Não deve cortar duas vezes nem substituir o total original pelo tamanho pós-aviso.
    assert res_dumps.content[0].text.count("[Resultado cortado em ") == 1
    total_esperado = len(json.dumps({"texto": "b" * 500}, ensure_ascii=False, indent=2))
    assert f"tinha {total_esperado}" in res_dumps.content[0].text

    res_perto = await mcp.call_tool("json_perto_do_limite", {})
    assert len(res_perto.content[0].text) <= 100
    assert res_perto.structured_content == {"result": res_perto.content[0].text}
    assert "[Resultado cortado em " not in res_perto.content[0].text


def test_mask_sensitive():
    texto = (
        "x-auth-token: 'abc123def' Authorization: Bearer gld_live_zzfake99 "
        "https://h.test/download?auth=eyJabcdefghijklmnop&x=1 _boletim_web_session=zzz"
    )
    r = mask_sensitive(texto)
    for segredo in ("abc123def", "zzfake99", "eyJabcdefghijklmnop", "zzz", "x=1"):
        assert segredo not in r
