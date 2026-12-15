"""Licitações do Odoo (`licitacao_*`) com o servidor completo em memória.

O Odoo e o Galeed são simulados. bia@realmak.com.br tem as licitações liberadas no Odoo e não tem o cérebro;
ana@realmak.com.br tem o cérebro e não tem as licitações.
"""

from __future__ import annotations

import contextlib
import json
import time
from urllib.parse import urlsplit

import httpx
import pytest
import respx

from mcp_realmak.config import load_settings
from mcp_realmak.licitacao import arquivos
from mcp_realmak.oauth import OAuthServer
from mcp_realmak.server import build_app

from .helpers import parse_body, rpc

GALEED = "https://galeed.test/v1"
GALEED_V2 = "https://galeed.test/v2"
ODOO = "http://odoo.test:8069"
API = f"{ODOO}/realmak_mcp/v1"
PUBLIC = "https://mcp.realmak.test"
SEGREDO_OAUTH = "s" * 40
SEGREDO_ODOO = "o" * 48
SERVICO = "gld_live_servico"
ANA = "ana@realmak.com.br"
BIA = "bia@realmak.com.br"


def _galeed_v2(req: httpx.Request) -> httpx.Response:
    auth, act_as = req.headers.get("authorization", ""), req.headers.get("x-galeed-act-as", "")
    corpo = {"contrato_versao": "1.8", "filtro": {"empresa": "todas", "empresas": ["REALMAK"]}, "total": 0, "resultados": []}
    if auth in ("Bearer gld_live_boa", f"Bearer {SERVICO}") and not act_as:
        return httpx.Response(200, json=corpo)
    if auth == f"Bearer {SERVICO}" and act_as:
        return httpx.Response(200 if act_as == ANA else 403, json=corpo)
    return httpx.Response(401, json={"error": "token inválido"})


def _odoo_acesso(req: httpx.Request) -> httpx.Response:
    if req.headers.get("authorization") != f"Bearer {SEGREDO_ODOO}":
        return httpx.Response(401, json={"erro": "Segredo inválido."})
    if req.headers.get("x-realmak-act-as") != BIA:
        return httpx.Response(403, json={"erro": "Pessoa sem as licitações liberadas no Odoo."})
    return httpx.Response(200, json={"resultado": {"usuario": "Bia"}})


@pytest.fixture
def ambiente(monkeypatch, tmp_path):
    segredo = tmp_path / "secret"
    segredo.write_text(SEGREDO_ODOO + "\n", encoding="ascii")
    for k, v in {
        "GALEED_API_URL": GALEED,
        "MCP_REALMAK_PUBLIC_URL": PUBLIC,
        "MCP_REALMAK_OAUTH_SECRET": SEGREDO_OAUTH,
        "GALEED_SERVICE_KEY": SERVICO,
        "GALEED_V2_SERVICE_KEY": SERVICO,
        "GALEED_LOGIN_URL": "https://painel.galeed.test",
        "ODOO_MCP_URL": ODOO,
        "ODOO_MCP_SECRET_FILE": str(segredo),
    }.items():
        monkeypatch.setenv(k, v)


def token_de(email: str) -> str:
    oauth = OAuthServer(PUBLIC, SEGREDO_OAUTH, verify_person=lambda e: True)
    return oauth.issue_tokens(email, "rc_teste")["access_token"]


@contextlib.asynccontextmanager
async def servidor():
    app = build_app()
    with respx.mock(assert_all_called=False) as mock:
        mock.get(f"{GALEED_V2}/cerebro/entidades/buscar").mock(side_effect=_galeed_v2)
        mock.post(f"{API}/acesso").mock(side_effect=_odoo_acesso)
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=PUBLIC) as c:
                c.mock = mock  # type: ignore[attr-defined]
                yield c


async def nomes(c, token: str) -> set[str]:
    r = await rpc(c, "tools/list", token=token)
    assert r.status_code == 200, r.text
    return {t["name"] for t in parse_body(r)["result"]["tools"]}


async def chamar(c, nome: str, args: dict, token: str) -> dict:
    r = await rpc(c, "tools/call", {"name": nome, "arguments": args}, token)
    assert r.status_code == 200, r.text
    return parse_body(r)["result"]


def corpo(resultado: dict) -> dict:
    return json.loads(resultado["content"][0]["text"])


async def test_cada_grupo_so_aparece_para_quem_tem_o_acesso(ambiente):
    async with servidor() as c:
        bia = await nomes(c, token_de(BIA))
        assert {"licitacao_pasta", "licitacao_status", "licitacao_enviar_arquivo"} <= bia
        assert not any(n.startswith("cerebro_") for n in bia)
        ana = await nomes(c, token_de(ANA))
        assert "cerebro_buscar_texto" in ana and "cerebro_empresas" in ana and not any(n.startswith("licitacao_") for n in ana)
        bot = await nomes(c, "gld_live_boa")
        assert "cerebro_buscar_texto" in bot and "cerebro_empresas" in bot and not any(n.startswith("licitacao_") for n in bot)
        recusado = await chamar(c, "licitacao_pasta", {"licitacao_id": 7}, "gld_live_boa")
        assert recusado["isError"] and "login de pessoa" in recusado["content"][0]["text"]
        # Sem cérebro nem licitações, a pessoa não entra.
        assert (await rpc(c, "tools/list", token=token_de("ze@realmak.com.br"))).status_code == 401


async def test_agente_le_a_pasta_registra_e_deixa_status_como_a_pessoa(ambiente):
    async with servidor() as c:
        pasta = c.mock.post(f"{API}/pasta").mock(return_value=httpx.Response(200, json={"resultado": {
            "versao": 1, "licitacao": {"id": 7}, "documentos": [{"id": 31, "le_como_texto": True}]}}))
        status = c.mock.post(f"{API}/status").mock(return_value=httpx.Response(200, json={"resultado": {"ok": True}}))
        proibido = c.mock.post(f"{API}/registrar").mock(
            return_value=httpx.Response(403, json={"erro": "Você não vê esta licitação."}))
        token = token_de(BIA)

        aberta = await chamar(c, "licitacao_pasta", {"licitacao_id": 7}, token)
        assert corpo(aberta)["documentos"][0]["id"] == 31
        await chamar(c, "licitacao_status", {"licitacao_id": 7, "estado": "trabalhando", "texto": "Lendo o edital"}, token)
        negado = await chamar(c, "licitacao_registrar", {"licitacao_id": 8, "tipo": "pendencia", "texto": "x"}, token)

        for rota in (pasta, status):
            pedido = rota.calls.last.request
            assert pedido.headers["authorization"] == f"Bearer {SEGREDO_ODOO}"
            assert pedido.headers["x-realmak-act-as"] == BIA
        assert json.loads(status.calls.last.request.content) == {
            "licitacao_id": 7, "estado": "trabalhando", "texto": "Lendo o edital"}
        assert proibido.called and negado["isError"]
        texto = negado["content"][0]["text"]
        assert "sem permissão (403)" in texto and SEGREDO_ODOO not in texto


async def test_links_baixam_e_enviam_arquivo_sem_passar_pela_conversa(ambiente):
    async with servidor() as c:
        token = token_de(BIA)
        download = c.mock.get(f"{API}/arquivo/7/6560").mock(side_effect=[
            httpx.Response(200, content=b"%PDF-1.7 TR", headers={
                "Content-Type": "application/pdf", "Content-Disposition": 'attachment; filename="tr.pdf"',
            }) for _ in range(3)
        ] + [httpx.Response(403, json={"erro": "Você não vê este documento."})])
        upload = c.mock.post(f"{API}/arquivo/7").mock(return_value=httpx.Response(
            200, json={"resultado": {"documento_id": 90, "pasta": "Saída IA / Agentes MCP"}}))

        args = {"licitacao_id": 7, "documento_id": 6560}
        negado = await chamar(c, "licitacao_link_arquivo", args, token_de(ANA))
        assert negado["isError"] and not download.called
        link = corpo(await chamar(c, "licitacao_link_arquivo", args, token))
        assert link["comando"] == f"curl -fsSL -OJ '{link['link']}?b=1'"
        caminho_curto = urlsplit(link["link"]).path
        assert caminho_curto.startswith("/a/")
        for caminho, disposicao in ((caminho_curto, "inline"), (f"{caminho_curto}?b=1", "attachment"),
                                    (f"{caminho_curto}?b=1", "attachment")):
            r = await c.get(caminho)  # sem login; o link vale mais de uma vez
            assert r.status_code == 200 and r.content == b"%PDF-1.7 TR"
            assert r.headers["content-disposition"] == f'{disposicao}; filename="tr.pdf"'
            assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
        assert download.call_count == 3 and download.calls.last.request.headers["x-realmak-act-as"] == BIA
        assert (await c.get(f"{caminho_curto}?b=1")).status_code == 403
        assert (await c.get(caminho_curto[:-3] + "xyz")).status_code == 404  # código inexistente
        vencido = arquivos.assinar(load_settings(), {"t": "baixar", "e": BIA, "l": 7, "d": 6560, "modo": "b",
                                                     "x": int(time.time()) - 1})
        assert (await c.get(f"/mcp/arquivos/{vencido}")).status_code == 404
        assert download.call_count == 4

        envio = corpo(await chamar(c, "licitacao_enviar_arquivo",
                                   {"licitacao_id": 7, "nome": "planilha.xlsx", "descricao": "Preços"}, token))
        caminho = urlsplit(envio["url"]).path
        assert envio["limite_mb"] == 50
        r = await c.put(caminho, content=b"PK\x03\x04 planilha")
        assert r.status_code == 200 and r.json()["resultado"]["documento_id"] == 90
        pedido = upload.calls.last.request
        assert pedido.content == b"PK\x03\x04 planilha" and pedido.headers["x-realmak-act-as"] == BIA
        assert pedido.url.params["nome"] == "planilha.xlsx" and pedido.url.params["descricao"] == "Preços"
        assert (await c.put(caminho, content=b"de novo")).status_code == 409  # o link vale uma vez

        direto = await chamar(c, "licitacao_enviar_arquivo",
                              {"licitacao_id": 7, "nome": "notas.md", "conteudo_texto": "# Achados"}, token)
        assert not direto.get("isError") and upload.calls.last.request.content == b"# Achados"
        assert "destino" not in upload.calls.last.request.url.params

        # Envio de documento oficial do portal (destino=documento), direto e por link assinado.
        doc_direto = await chamar(
            c, "licitacao_enviar_arquivo",
            {"licitacao_id": 7, "nome": "edital.pdf", "conteudo_base64": "JVBERi0xLjQ=", "destino": "documento"},
            token,
        )
        assert not doc_direto.get("isError")
        assert upload.calls.last.request.url.params["destino"] == "documento"

        envio_doc = corpo(await chamar(
            c, "licitacao_enviar_arquivo",
            {"licitacao_id": 7, "nome": "tr.pdf", "descricao": "TR oficial", "destino": "documento"},
            token,
        ))
        r_doc = await c.put(urlsplit(envio_doc["url"]).path, content=b"%PDF-1.4 TR")
        assert r_doc.status_code == 200
        assert upload.calls.last.request.url.params["destino"] == "documento"
        assert upload.calls.last.request.url.params["nome"] == "tr.pdf"


async def test_regras_grupo_repassa_o_json_do_painel_como_a_pessoa(ambiente):
    async with servidor() as c:
        token = token_de(BIA)
        regras = {"versao": 2, "triagem": [], "analise": [], "precificacao": [],
                  "empresas_disputam": ["realmak", "aforca", "nortfort", "una"], "parametros": {"margem_minima_pct": 5}}
        rota = c.mock.post(f"{API}/regras_grupo").mock(return_value=httpx.Response(200, json={"resultado": regras}))
        assert "regras_grupo" in await nomes(c, token)
        assert "regras_grupo" not in await nomes(c, "gld_live_boa")
        assert corpo(await chamar(c, "regras_grupo", {}, token)) == regras
        assert json.loads(rota.calls.last.request.content) == {}
        assert rota.calls.last.request.headers["x-realmak-act-as"] == BIA


async def test_base_de_custos_vem_da_plataforma_e_sobe_por_link_como_a_pessoa(ambiente):
    async with servidor() as c:
        token = token_de(BIA)
        base = {"competencia": "2026-01", "empresas": {"aforca": {}}, "cargos_por_empresa": []}
        leitura = c.mock.post(f"{API}/base_custos").mock(side_effect=[
            httpx.Response(200, json={"resultado": {"competencia": "2026-02", "competencias": ["2026-02", "2026-01"],
                                                    "base": base}}),
            httpx.Response(403, json={"erro": "Esta pessoa não tem a base de custos da precificação liberada no Odoo."}),
        ])
        upload = c.mock.post(f"{API}/base_custos/enviar").mock(return_value=httpx.Response(
            200, json={"resultado": {"competencia": "2026-01", "nova": False, "alteracoes": 3, "ignoradas": []}}))

        assert "precificacao_base_custos" in await nomes(c, token)
        lida = corpo(await chamar(c, "precificacao_base_custos", {}, token))
        assert lida["base"] == base and lida["competencias"] == ["2026-02", "2026-01"]
        assert json.loads(leitura.calls.last.request.content) == {}
        negada = await chamar(c, "precificacao_base_custos", {"competencia": "2026-01"}, token)
        assert json.loads(leitura.calls.last.request.content) == {"competencia": "2026-01"}
        assert negada["isError"] and "sem permissão (403)" in negada["content"][0]["text"]
        invalida = await chamar(c, "precificacao_base_custos", {"competencia": "jan/2026"}, token)
        assert invalida["isError"] and leitura.call_count == 2

        envio = corpo(await chamar(c, "precificacao_enviar_base_custos", {}, token))
        assert "-F base=@base-custos.json" in envio["comando_json"] and "-F planilha=@" in envio["comando_planilha"]
        caminho = urlsplit(envio["url"]).path
        arquivos = {"base": ("base-custos.json", json.dumps(base).encode(), "application/json"),
                    "planilha": ("base-custos.xlsx", b"PK\x03\x04 planilha", "application/octet-stream")}
        assert (await c.post(caminho, content=b"{}")).status_code == 400  # sem formulário
        r = await c.post(caminho, files=arquivos)
        assert r.status_code == 200 and r.json()["resultado"]["competencia"] == "2026-01"
        pedido = upload.calls.last.request
        assert pedido.headers["x-realmak-act-as"] == BIA and pedido.headers["content-type"].startswith("multipart/form-data")
        assert b'name="planilha"' in pedido.content and b"PK\x03\x04 planilha" in pedido.content
        assert (await c.post(caminho, files=arquivos)).status_code == 409  # o link vale uma vez
        # O link de um documento da licitação não serve para enviar a base.
        link_doc = corpo(await chamar(c, "licitacao_link_arquivo", {"licitacao_id": 7, "documento_id": 31}, token))
        from mcp_realmak.licitacao import arquivos as arquivos_mod
        legado_doc = arquivos_mod.links_download(load_settings(), "", {"t": "baixar", "e": BIA, "l": 7, "d": 31})
        token_doc = urlsplit(legado_doc["link_baixar"]).path.rsplit("/", 1)[-1]
        assert link_doc["link"].startswith(f"{PUBLIC}/a/")
        assert (await c.post(f"/mcp/arquivos/base-custos/{token_doc}", files=arquivos)).status_code == 404


@pytest.mark.parametrize("peca", ["TR", "Planilha"])
async def test_buscar_fontes_preserva_ocorrencias_e_identidade(ambiente, peca):
    async with servidor() as c:
        achados = {"resultados": [{"pagina": pag, "texto": "Texto literal", "item": "8.1",
                                   "url": f"https://crm.test/fonte/{pag}"} for pag in (14, 29)],
                   "proximo_offset": 2}
        rota = c.mock.post(f"{API}/buscar_fontes").mock(side_effect=[
            httpx.Response(200, json={"resultado": achados}),
            httpx.Response(403, json={"erro": "Sem acesso ao documento."}),
        ])
        filtros = dict(lead_id=6563, documento="Anexo.pdf", peca=peca, item="8.1",
                       texto="Texto", pagina=0, offset=0, limite=2)
        r = await chamar(c, "licitacao_buscar_fontes", filtros, token_de(BIA))
        assert corpo(r) == achados
        assert json.loads(rota.calls.last.request.content) == filtros
        assert rota.calls.last.request.headers["x-realmak-act-as"] == BIA
        negado = await chamar(c, "licitacao_buscar_fontes", {"lead_id":9}, token_de(BIA))
        assert negado["isError"] and "403" in negado["content"][0]["text"]


async def test_fontes_longas_retornam_cursor_e_json_integro(ambiente):
    async with servidor() as c:
        linhas = [{"pagina": n, "texto": "x" * 40000} for n in range(3)]
        c.mock.post(f"{API}/buscar_fontes").mock(return_value=httpx.Response(
            200, json={"resultado": {"resultados": linhas, "proximo_offset": None}}))
        r = corpo(await chamar(c, "licitacao_buscar_fontes", {"lead_id": 2, "offset": 4}, token_de(BIA)))
        assert r == {"resultados": linhas[:2], "proximo_offset": 6}


async def test_visao_geral_pendencias_e_licitacao_respeitam_acesso_e_contrato(ambiente):
    async with servidor() as c:
        pendencias = c.mock.post(f"{API}/visao_geral_pendencias").mock(side_effect=[
            httpx.Response(200, json={"resultado": {
                "versao": 1, "referencia_hoje": "2026-11-25",
                "resumo": {"total": 2}, "licitacoes": [{"id": 6563, "etapa": "disputa"}],
            }}),
            httpx.Response(403, json={"erro": "Pessoa sem as licitações liberadas no Odoo."}),
        ])
        detalhe = c.mock.post(f"{API}/visao_geral_licitacao").mock(side_effect=[
            httpx.Response(200, json={"resultado": {
                "versao": 1, "referencia_hoje": "2026-11-25",
                "licitacao": {"id": 6563, "etapa": "disputa", "alertas": []},
            }}),
            httpx.Response(403, json={"erro": "Você não vê esta licitação."}),
        ])

        bia = await nomes(c, token_de(BIA))
        assert {"visao_geral_pendencias", "visao_geral_licitacao"} <= bia
        assert not ({"visao_geral_pendencias", "visao_geral_licitacao"} & await nomes(c, token_de(ANA)))
        assert not ({"visao_geral_pendencias", "visao_geral_licitacao"} & await nomes(c, "gld_live_boa"))

        res_pend = corpo(await chamar(
            c, "visao_geral_pendencias",
            {"escopo": "meus", "empresa": "realmak", "etapa": "disputa", "incluir_em_dia": False},
            token_de(BIA),
        ))
        assert res_pend["versao"] == 1 and res_pend["licitacoes"][0]["id"] == 6563
        req_pend = pendencias.calls.last.request
        assert req_pend.headers["authorization"] == f"Bearer {SEGREDO_ODOO}"
        assert req_pend.headers["x-realmak-act-as"] == BIA
        assert json.loads(req_pend.content) == {
            "escopo": "meus", "empresa": "realmak", "etapa": "disputa", "incluir_em_dia": False,
        }

        res_det = corpo(await chamar(c, "visao_geral_licitacao", {"licitacao_id": 6563}, token_de(BIA)))
        assert res_det["licitacao"]["id"] == 6563
        req_det = detalhe.calls.last.request
        assert req_det.headers["authorization"] == f"Bearer {SEGREDO_ODOO}"
        assert req_det.headers["x-realmak-act-as"] == BIA
        assert json.loads(req_det.content) == {"licitacao_id": 6563}

        # Bot não acessa; pessoa sem acesso recebe 403 do Odoo sem vazar segredo.
        bot_negado = await chamar(c, "visao_geral_pendencias", {}, "gld_live_boa")
        assert bot_negado["isError"] and "login de pessoa" in bot_negado["content"][0]["text"]
        ana_negada = await chamar(c, "visao_geral_pendencias", {}, token_de(ANA))
        assert ana_negada["isError"] and "sem permissão (403)" in ana_negada["content"][0]["text"]
        assert SEGREDO_ODOO not in ana_negada["content"][0]["text"]
        det_negado = await chamar(c, "visao_geral_licitacao", {"licitacao_id": 6563}, token_de(BIA))
        assert det_negado["isError"] and "sem permissão (403)" in det_negado["content"][0]["text"]


FILTRO_PRE = {
    "habilitado": True, "combinacao": "todas", "indeterminado": "admitir",
    "alternativa": {"combinacao": "todas", "condicoes": [{"campo": "orgao.uf", "operador": "in", "valor": ["DF"]}]},
    "alternativa_go": {"combinacao": "todas", "condicoes": [{"campo": "orgao.uf", "operador": "in", "valor": ["GO"]}]},
    "condicoes": [
        {"campo": "valor_estimado", "operador": "gte", "valor": "250000"},
        {"campo": "objeto", "operador": "contains_any", "valor": ["manutenção predial", "ar condicionado"]},
        {"campo": "orgao.uf", "operador": "present", "valor": None},
    ],
}


async def test_filtros_le_simula_e_altera_como_a_pessoa(ambiente):
    async with servidor() as c:
        token = token_de(BIA)
        leitura = c.mock.post(f"{API}/filtros").mock(return_value=httpx.Response(200, json={"resultado": {
            "revisao": {"id": 123, "numero": 18}, "rascunho_pendente": True, "fases": {}}}))
        simular = c.mock.post(f"{API}/filtros_simular").mock(return_value=httpx.Response(200, json={"resultado": {
            "fase": "entrada_analise_ia", "passam_a_entrar": {"total": 3, "exemplos": []}}}))
        alterar = c.mock.post(f"{API}/filtros_alterar").mock(return_value=httpx.Response(200, json={"resultado": {
            "aplicado": True, "revisao": {"id": 124, "numero": 19}}}))

        assert {"licitacao_filtros", "licitacao_filtros_simular", "licitacao_filtros_alterar"} <= await nomes(c, token)
        assert not any(n.startswith("licitacao_filtros") for n in await nomes(c, token_de(ANA)))

        assert corpo(await chamar(c, "licitacao_filtros", {}, token))["revisao"]["id"] == 123
        assert json.loads(leitura.calls.last.request.content) == {}
        await chamar(c, "licitacao_filtros", {"empresa_id": 2}, token)
        assert json.loads(leitura.calls.last.request.content) == {"empresa_id": 2}

        sim = await chamar(c, "licitacao_filtros_simular",
                           {"fase": "entrada_analise_ia", "filtro": FILTRO_PRE, "exemplos": 5}, token)
        assert corpo(sim)["passam_a_entrar"]["total"] == 3
        assert json.loads(simular.calls.last.request.content) == {
            "fase": "entrada_analise_ia", "filtro": FILTRO_PRE, "exemplos": 5}

        args = {"fase": "entrada_analise_ia", "filtro": FILTRO_PRE, "revisao_id": 123, "motivo": "Ligar a pré-análise"}
        assert corpo(await chamar(c, "licitacao_filtros_alterar", args, token))["revisao"]["numero"] == 19
        await chamar(c, "licitacao_filtros_alterar", args, token)
        pedidos = [json.loads(chamada.request.content) for chamada in alterar.calls]
        for pedido in pedidos:
            request_id = pedido.pop("request_id")
            assert len(request_id) == 36 and request_id.count("-") == 4
            assert pedido == {"fase": "entrada_analise_ia", "filtro": FILTRO_PRE, "revisao_id": 123,
                              "motivo": "Ligar a pré-análise"}
        assert len({json.loads(chamada.request.content)["request_id"] for chamada in alterar.calls}) == 2
        for rota in (leitura, simular, alterar):
            assert rota.calls.last.request.headers["x-realmak-act-as"] == BIA
            assert rota.calls.last.request.headers["authorization"] == f"Bearer {SEGREDO_ODOO}"


@pytest.mark.parametrize(("status", "erro", "esperado"), [
    (400, "Campo/operador não permitido no catálogo.",
     "pedido recusado (400): Campo/operador não permitido no catálogo. Ajuste os argumentos"),
    (400, "A revisão publicada mudou. Leia de novo.",
     "pedido recusado (400): A revisão publicada mudou. Leia de novo. Ajuste os argumentos"),
    (403, "Pessoa sem as licitações liberadas no Odoo.",
     "sem permissão (403): Pessoa sem as licitações liberadas no Odoo."),
    (404, "Ferramenta desconhecida.", "não encontrado (404): Ferramenta desconhecida."),
])
async def test_filtros_repassam_o_erro_do_odoo(ambiente, status, erro, esperado):
    async with servidor() as c:
        for rota in ("filtros", "filtros_simular", "filtros_alterar"):
            c.mock.post(f"{API}/{rota}").mock(return_value=httpx.Response(status, json={"erro": erro}))
        token = token_de(BIA)
        for nome, args in (
            ("licitacao_filtros", {}),
            ("licitacao_filtros_simular", {"fase": "entrada_acervo", "filtro": FILTRO_PRE}),
            ("licitacao_filtros_alterar", {"fase": "entrada_acervo", "filtro": FILTRO_PRE, "revisao_id": 123}),
        ):
            r = await chamar(c, nome, args, token)
            assert r["isError"] and esperado in r["content"][0]["text"], r
            assert ".." not in r["content"][0]["text"]
            assert SEGREDO_ODOO not in r["content"][0]["text"]


@pytest.mark.parametrize(("ajuste", "trecho"), [
    ({"fase": "acervo"}, "fase"),
    ({"filtro": {**FILTRO_PRE, "combinacao": "ou"}}, "combinacao"),
    ({"filtro": {**FILTRO_PRE, "indeterminado": "barrar"}}, "indeterminado"),
    ({"filtro": {k: v for k, v in FILTRO_PRE.items() if k != "indeterminado"}}, "indeterminado"),
    ({"filtro": {k: v for k, v in FILTRO_PRE.items() if k != "alternativa"}}, "alternativa"),
    ({"filtro": {k: v for k, v in FILTRO_PRE.items() if k != "alternativa_go"}}, "alternativa_go"),
    ({"filtro": {**FILTRO_PRE, "extra": 1}}, "extra"),
    ({"filtro": {**FILTRO_PRE, "condicoes": [{"campo": "orgao.uf", "operador": "igual", "valor": "DF"}]}}, "operador"),
    ({"filtro": {**FILTRO_PRE, "condicoes": [{"campo": "orgao.uf", "operador": "present", "valor": "DF"}]}}, "valor null"),
    ({"filtro": {**FILTRO_PRE, "condicoes": [{"campo": "orgao.uf", "operador": "in", "valor": []}]}}, "lista de textos"),
    ({"filtro": {**FILTRO_PRE, "condicoes": [{"campo": "orgao.uf", "operador": "eq", "valor": None}]}}, "único valor"),
    ({"filtro": {**FILTRO_PRE, "condicoes": [{"campo": "orgao.uf", "operador": "eq"}]}}, "valor"),
    ({"revisao_id": 0}, "revisao_id"),
])
async def test_filtros_validam_os_tipos_antes_de_chamar_o_odoo(ambiente, ajuste, trecho):
    async with servidor() as c:
        rota = c.mock.post(f"{API}/filtros_alterar").mock(return_value=httpx.Response(200, json={"resultado": {}}))
        args = {"fase": "entrada_acervo", "filtro": FILTRO_PRE, "revisao_id": 123, **ajuste}
        r = await rpc(c, "tools/call", {"name": "licitacao_filtros_alterar", "arguments": args}, token_de(BIA))
        texto = r.text
        assert r.status_code == 200 and trecho in texto, texto
        assert '"isError":true' in texto
        assert not rota.called
