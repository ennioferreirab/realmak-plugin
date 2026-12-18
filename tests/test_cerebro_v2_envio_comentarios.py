"""Ferramentas v2 de envio, acompanhamento e comentários (contrato 1.9, seção 6)."""

from __future__ import annotations

import base64
import json
from urllib.parse import unquote, urlsplit

import httpx
import pytest

from .helpers import call_tool, parse_body, rpc
from .test_cerebro_empresas import BOT, EMAIL, V2, V2_KEY, result_data, servidor

DOC_ID = "doc-0123456789abcdef01234567"
SHA = "a" * 64
ENVIO_ID = "11111111-2222-3333-4444-555555555555"


async def test_cerebro_enviar_direto_texto_base64_substituir_e_respostas_v2(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        rota = mock.post(f"{V2}/cerebro/envios").mock(
            side_effect=[
                httpx.Response(
                    201,
                    json={
                        "contrato_versao": "1.9",
                        "fonte": "cerebro",
                        "cerebro": "acervo",
                        "empresa": "AFORCA",
                        "envio": {"id": ENVIO_ID, "empresa": "AFORCA", "nome": "teste.txt", "sha256": SHA, "estado": "recebido"},
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "contrato_versao": "1.9",
                        "fonte": "cerebro",
                        "cerebro": "acervo",
                        "empresa": "AFORCA",
                        "repetido": True,
                        "envio": {"id": ENVIO_ID, "estado": "recebido"},
                    },
                ),
                httpx.Response(
                    200,
                    json={
                        "contrato_versao": "1.9",
                        "fonte": "cerebro",
                        "cerebro": "acervo",
                        "empresa": "AFORCA",
                        "ja_no_acervo": True,
                        "documento": DOC_ID,
                        "envio": {"id": ENVIO_ID, "estado": "organizado", "documento": DOC_ID},
                    },
                ),
            ]
        )

        # 1. Envio direto texto UTF-8 (OAuth)
        d1 = result_data(
            await call_tool(
                c,
                "cerebro_enviar",
                {"empresa": "aforca", "nome": "pasta/teste.txt", "conteudo_texto": "conteúdo fictício", "comentario": "novo doc"},
                token,
            )
        )
        assert d1["http_status"] == 201 and d1["repetido"] is False
        assert d1["envio"]["id"] == ENVIO_ID
        req1 = rota.calls[0].request
        assert dict(req1.url.params) == {"empresa": "aforca"}
        assert req1.headers["authorization"] == f"Bearer {V2_KEY}"
        assert req1.headers["x-galeed-act-as"] == EMAIL
        assert unquote(req1.headers["x-galeed-nome"]) == "teste.txt"
        ctx1 = json.loads(unquote(req1.headers["x-galeed-contexto"]))
        assert ctx1 == {"origem": "mcp", "empresa": "aforca", "acao": "enviar", "comentario": "novo doc", "quem": EMAIL}
        assert req1.content == "conteúdo fictício".encode()

        # 2. Envio binário base64 com acao='substituir' (bot)
        raw = b"%PDF-1.4 ficticio"
        d2 = result_data(
            await call_tool(
                c,
                "cerebro_enviar",
                {
                    "empresa": "AFORCA",
                    "nome": "certidao.pdf",
                    "conteudo_base64": base64.b64encode(raw).decode(),
                    "acao": "substituir",
                    "substitui_sha256": SHA,
                },
                BOT,
            )
        )
        assert d2["http_status"] == 200 and d2["repetido"] is True
        req2 = rota.calls[1].request
        assert req2.headers["authorization"] == f"Bearer {BOT}"
        assert "x-galeed-act-as" not in req2.headers
        assert req2.content == raw
        ctx2 = json.loads(unquote(req2.headers["x-galeed-contexto"]))
        assert ctx2["acao"] == "substituir" and ctx2["substitui"] == {"sha256": SHA}

        # 3. Conteúdo já no acervo (200 ja_no_acervo: true)
        d3 = result_data(
            await call_tool(c, "cerebro_enviar", {"empresa": "aforca", "nome": "dup.txt", "conteudo_texto": "x"}, token)
        )
        assert d3["http_status"] == 200 and d3["ja_no_acervo"] is True and d3["documento"] == DOC_ID
        assert not any(call.request.url.path.startswith("/v1/") for call in mock.calls)


async def test_cerebro_enviar_link_grande_e_lote_sobre_v2(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        rota = mock.post(f"{V2}/cerebro/envios").mock(
            return_value=httpx.Response(
                201,
                json={"contrato_versao": "1.9", "empresa": "REALMAK", "envio": {"id": ENVIO_ID, "estado": "recebido"}},
            )
        )

        # Sem conteúdo -> gera link assinado /mcp/arquivos/cerebro-envio/
        info = result_data(
            await call_tool(
                c,
                "cerebro_enviar",
                {"empresa": "realmak", "nome": "/tmp/arquivo grande.pdf", "comentario": "upload grande"},
                token,
            )
        )
        assert "/mcp/arquivos/cerebro-envio/" in info["url"]
        assert "curl -fsS --upload-file" in info["comando"]
        assert info["limite_mb"] == 100

        caminho = urlsplit(info["url"]).path
        # Corpo vazio -> 400
        assert (await c.put(caminho, content=b"")).status_code == 400
        # Upload real -> repassa para POST /v2/cerebro/envios com GALEED_V2_SERVICE_KEY + act-as
        up = await c.put(caminho, content=b"%PDF-1.7 corpo", headers={"Content-Type": "application/pdf"})
        assert up.status_code == 201
        assert up.json()["envio"]["id"] == ENVIO_ID
        req = rota.calls[-1].request
        assert req.url.path == "/v2/cerebro/envios"
        assert dict(req.url.params) == {"empresa": "realmak"}
        assert req.headers["authorization"] == f"Bearer {V2_KEY}"
        assert req.headers["x-galeed-act-as"] == EMAIL
        assert unquote(req.headers["x-galeed-nome"]) == "arquivo grande.pdf"
        # Reuso do mesmo link -> 409
        assert (await c.put(caminho, content=b"%PDF-1.7 outro")).status_code == 409

        # Pasta (lote com nomes)
        lote = result_data(
            await call_tool(
                c,
                "cerebro_enviar",
                {"empresa": "realmak", "nomes": ["/tmp/a.pdf", "/tmp/b.pdf"], "comentario": "lote"},
                token,
            )
        )
        assert lote["total"] == 2 and len(lote["envios"]) == 2
        assert " && " in lote["comando"]
        assert not any(call.request.url.path.startswith("/v1/") for call in mock.calls)


async def test_cerebro_enviar_validacoes_locais(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        for args in (
            {"empresa": "aforca"},
            {"empresa": "aforca", "nome": "a.txt", "nomes": ["a.txt"]},
            {"empresa": "aforca", "nome": "a.txt", "conteudo_texto": "a", "conteudo_base64": "YQ=="},
            {"empresa": "aforca", "nomes": ["a.txt"], "conteudo_texto": "a"},
            {"empresa": "aforca", "nome": "a.txt", "conteudo_texto": ""},
            {"empresa": "aforca", "nome": "a.txt", "conteudo_base64": "!!!invalido!!!"},
            {"empresa": "aforca", "nome": "a.txt", "conteudo_texto": "x", "acao": "substituir"},
        ):
            res = await call_tool(c, "cerebro_enviar", args, token)
            assert res["isError"], args


async def test_cerebro_envios_lista_e_filtra_por_id_e_sha(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        rota = mock.get(f"{V2}/cerebro/envios").mock(
            return_value=httpx.Response(
                200,
                json={
                    "contrato_versao": "1.9",
                    "fonte": "cerebro",
                    "cerebro": "acervo",
                    "empresa": "AFORCA",
                    "envios": [{"id": ENVIO_ID, "estado": "organizado", "documento": DOC_ID}],
                },
            )
        )
        res = result_data(
            await call_tool(
                c,
                "cerebro_envios",
                {"empresa": "aforca", "envio_id": ENVIO_ID, "sha256": SHA, "limite": 10},
                token,
            )
        )
        assert res["envios"][0]["estado"] == "organizado"
        req = rota.calls[0].request
        assert dict(req.url.params) == {"empresa": "aforca", "id": ENVIO_ID, "sha256": SHA, "limite": "10"}
        assert req.headers["authorization"] == f"Bearer {V2_KEY}"
        assert req.headers["x-galeed-act-as"] == EMAIL
        assert not any(call.request.url.path.startswith("/v1/") for call in mock.calls)


async def test_cerebro_comentar_e_comentarios_sobre_v2(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        post_rota = mock.post(f"{V2}/cerebro/documentos/comentarios").mock(
            return_value=httpx.Response(
                201,
                json={
                    "contrato_versao": "1.9",
                    "fonte": "cerebro",
                    "cerebro": "acervo",
                    "empresa": "AFORCA",
                    "comentario": {
                        "id": "hum-1",
                        "documento": DOC_ID,
                        "texto": "Conferido no pregão",
                        "autor": EMAIL,
                        "origem": "pessoa",
                        "criado_em": "2026-12-05T19:00:00Z",
                    },
                    "sha256": SHA,
                },
            )
        )
        get_rota = mock.get(f"{V2}/cerebro/documentos/comentarios").mock(
            return_value=httpx.Response(
                200,
                json={
                    "contrato_versao": "1.9",
                    "fonte": "cerebro",
                    "cerebro": "acervo",
                    "empresa": "AFORCA",
                    "documentos": [{"documento": DOC_ID, "sha256": SHA, "tipo": "certidao"}],
                    "total": 2,
                    "comentarios": [
                        {"id": "hum-0", "documento": DOC_ID, "texto": "Antigo", "autor": "a", "origem": "cerebro antigo"},
                        {"id": "hum-1", "documento": DOC_ID, "texto": "Conferido no pregão", "autor": EMAIL, "origem": "pessoa"},
                    ],
                },
            )
        )

        criado = result_data(
            await call_tool(
                c,
                "cerebro_comentar",
                {"empresa": "aforca", "documento": DOC_ID, "texto": " Conferido no pregão "},
                token,
            )
        )
        assert criado["comentario"]["id"] == "hum-1"
        assert json.loads(post_rota.calls[0].request.content) == {
            "empresa": "aforca",
            "documento": DOC_ID,
            "texto": "Conferido no pregão",
        }

        lista = result_data(
            await call_tool(c, "cerebro_comentarios", {"empresa": "aforca", "sha256": SHA}, token)
        )
        assert lista["total"] == 2
        assert dict(get_rota.calls[0].request.url.params) == {"empresa": "aforca", "sha256": SHA}

        # Validações locais: nem documento nem sha256, ou os dois juntos, ou campo caminho desconhecido
        for bad in (
            {"empresa": "aforca", "texto": "ok"},
            {"empresa": "aforca", "documento": DOC_ID, "sha256": SHA, "texto": "ok"},
            {"empresa": "aforca", "documento": DOC_ID, "texto": "   "},
        ):
            assert (await call_tool(c, "cerebro_comentar", bad, token))["isError"]
        for bad in (
            {"empresa": "aforca"},
            {"empresa": "aforca", "documento": DOC_ID, "sha256": SHA},
        ):
            assert (await call_tool(c, "cerebro_comentarios", bad, token))["isError"]
        # Schema não aceita mais `caminho`
        defs = {t["name"]: t for t in parse_body(await rpc(c, "tools/list", token=token))["result"]["tools"]}
        assert "caminho" not in defs["cerebro_comentar"]["inputSchema"]["properties"]
        assert "caminho" not in defs["cerebro_comentarios"]["inputSchema"]["properties"]
        assert not any(call.request.url.path.startswith("/v1/") for call in mock.calls)


@pytest.mark.parametrize(
    ("ferramenta", "metodo", "caminho", "args", "status", "codigo", "trecho"),
    [
        ("cerebro_enviar", "POST", "/cerebro/envios", {"empresa": "aforca", "nome": "_oculto.pdf", "conteudo_texto": "x"}, 400, "nome_invalido", "nome_invalido"),
        ("cerebro_enviar", "POST", "/cerebro/envios", {"empresa": "aforca", "nome": "a.pdf", "conteudo_texto": "x"}, 403, "escrita_sem_acesso", "escrita_sem_acesso"),
        ("cerebro_enviar", "POST", "/cerebro/envios", {"empresa": "aforca", "nome": "a.exe", "conteudo_texto": "x"}, 415, "tipo_proibido", "tipo_proibido"),
        ("cerebro_enviar", "POST", "/cerebro/envios", {"empresa": "aforca", "nome": "a.pdf", "conteudo_texto": "x"}, 413, "arquivo_grande", "arquivo_grande"),
        ("cerebro_enviar", "POST", "/cerebro/envios", {"empresa": "aforca", "nome": "a.pdf", "conteudo_texto": "x"}, 503, "envio_indisponivel", "envio_indisponivel"),
        ("cerebro_envios", "GET", "/cerebro/envios", {"empresa": "aforca", "envio_id": ENVIO_ID}, 404, "envio_nao_encontrado", "envio_nao_encontrado"),
        ("cerebro_comentar", "POST", "/cerebro/documentos/comentarios", {"empresa": "aforca", "sha256": SHA, "texto": "oi"}, 409, "documento_ambiguo", "documento_ambiguo"),
        ("cerebro_comentar", "POST", "/cerebro/documentos/comentarios", {"empresa": "aforca", "documento": DOC_ID, "texto": "oi"}, 403, "escrita_sem_acesso", "escrita_sem_acesso"),
        ("cerebro_comentarios", "GET", "/cerebro/documentos/comentarios", {"empresa": "aforca", "documento": DOC_ID}, 404, "documento_nao_encontrado", "documento não encontrado"),
    ],
)
async def test_erros_contrato_1_9_envio_e_comentarios(
    monkeypatch, ferramenta, metodo, caminho, args, status, codigo, trecho
):
    async with servidor(monkeypatch) as (c, mock, token):
        mock.request(metodo, f"{V2}{caminho}").mock(
            return_value=httpx.Response(status, json={"error": "detalhe", "codigo": codigo})
        )
        res = await call_tool(c, ferramenta, args, token)
    assert res["isError"]
    assert trecho in res["content"][0]["text"]


async def test_cerebro_ficha_e_gravar_ficha_sobre_v2(monkeypatch):
    async with servidor(monkeypatch) as (c, mock, token):
        ficha = mock.get(f"{V2}/cerebro/ficha").mock(
            return_value=httpx.Response(200, json={"contrato_versao": "1.11", "fonte": "cerebro", "empresa": "AFORCA", "atestados": {"total": 1, "itens": []}, "lacunas": []})
        )
        grava = mock.post(f"{V2}/cerebro/ficha/dado").mock(
            return_value=httpx.Response(201, json={"contrato_versao": "1.11", "fonte": "cerebro", "documento": DOC_ID, "item": 2, "gravado": [{"campo": "servico_quantidade", "grupo_idx": 2, "id": 7}]})
        )
        lida = result_data(await call_tool(c, "cerebro_ficha", {"empresa": "aforca", "data": "2026-12-18", "secao": "atestados", "servico": "btu", "detalhe": True}, token))
        assert lida["atestados"]["total"] == 1
        q = ficha.calls[0].request.url.params
        assert dict(q) == {"empresa": "aforca", "data": "2026-12-18", "secao": "atestados", "servico": "btu", "detalhe": "1"}
        gravada = result_data(
            await call_tool(c, "cerebro_gravar_ficha", {"empresa": "aforca", "documento": DOC_ID, "item": 2, "quantidade": 3, "unidade": "un", "pagina": 1, "trecho": " Balcão - 03 unidades "}, token)
        )
        assert gravada["gravado"][0]["campo"] == "servico_quantidade"
        assert json.loads(grava.calls[0].request.content) == {"empresa": "aforca", "documento": DOC_ID, "pagina": 1, "trecho": "Balcão - 03 unidades", "item": 2, "quantidade": 3, "unidade": "un"}
