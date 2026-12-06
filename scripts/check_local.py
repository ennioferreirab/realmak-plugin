"""Verificação local ponta a ponta, sem rede externa.

Sobe um Galeed falso e o mcp-realmak em 127.0.0.1 (portas livres), e confere:
  1. /healthz responde ok sem chave;
  2. POST /mcp sem Authorization devolve 401;
  3. chave que o Galeed falso recusa devolve 401;
  4. tools/list com chave válida, pelo cliente MCP (Streamable HTTP), traz cerebro_empresas e as 10 v2, sem ferramentas v1;
  5. todos os exemplos da skill cerebro conferem com os schemas MCP reais;
  6. chamadas v2 chegam ao Galeed falso em /v2 com a chave do próprio usuário e ZERO chamadas a /v1/*.

Uso: uv run python scripts/check_local.py
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import sys
import threading
import time
from pathlib import Path

import httpx
import uvicorn
from jsonschema import Draft202012Validator
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

CHAVE_VALIDA = "gld_live_chave_de_teste_valida"
CHAVE_INVALIDA = "gld_live_chave_de_teste_recusada"
recebidas: list[tuple[str, str]] = []  # (caminho, chave)

FERRAMENTAS_V1_REMOVIDAS = {
    "cerebro_buscar",
    "cerebro_fatos",
    "cerebro_esquema",
    "cerebro_consulta",
    "cerebro_provas",
}


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _resposta(request: Request) -> JSONResponse:
    chave = request.headers.get("authorization", "").removeprefix("Bearer ")
    recebidas.append((request.url.path, chave))
    if chave != CHAVE_VALIDA:
        return JSONResponse({"error": "chave inválida"}, status_code=401)
    if request.url.path.endswith("/cerebro/fichas/buscar"):
        return JSONResponse({"empresa": "aforca", "total": 1, "resultados": [{"documento": "AF_DOC_1"}]})
    if request.url.path.endswith("/cerebro/entidades/buscar"):
        return JSONResponse(
            {
                "contrato_versao": "1.8",
                "cerebro": "acervo",
                "empresa": request.query_params.get("empresa", "todas"),
                "filtro": {"empresa": "todas", "empresas": ["REALMAK", "AFORCA"]},
                "total": 1,
                "resultados": [{"entidade": "ent-1", "nome": "Pessoa Exemplo"}],
            }
        )
    if request.url.path.endswith("/cerebro/envios"):
        if request.method == "POST":
            return JSONResponse(
                {
                    "contrato_versao": "1.9",
                    "fonte": "cerebro",
                    "cerebro": "acervo",
                    "empresa": "AFORCA",
                    "envio": {"id": "00000000-0000-0000-0000-000000000001", "estado": "recebido"},
                },
                status_code=201,
            )
        return JSONResponse(
            {
                "contrato_versao": "1.9",
                "fonte": "cerebro",
                "cerebro": "acervo",
                "empresa": "AFORCA",
                "envios": [{"id": "00000000-0000-0000-0000-000000000001", "estado": "recebido"}],
            }
        )
    if request.url.path.endswith("/cerebro/documentos/comentarios"):
        if request.method == "POST":
            return JSONResponse(
                {
                    "contrato_versao": "1.9",
                    "fonte": "cerebro",
                    "cerebro": "acervo",
                    "empresa": "AFORCA",
                    "comentario": {"id": "com-1", "documento": "doc-000000000000000000000001", "texto": "ok"},
                },
                status_code=201,
            )
        return JSONResponse(
            {
                "contrato_versao": "1.9",
                "fonte": "cerebro",
                "cerebro": "acervo",
                "empresa": "AFORCA",
                "documentos": [],
                "total": 1,
                "comentarios": [{"id": "com-1", "documento": "doc-000000000000000000000001", "texto": "ok"}],
            }
        )
    if request.url.path.endswith("/cerebro/corpos"):
        corpo_req = await request.json()
        shas = corpo_req.get("shas") or []
        return JSONResponse(
            {
                "contrato_versao": "1.10",
                "fonte": "cerebro",
                "cerebro": "acervo",
                "empresa": corpo_req.get("empresa", "REALMAK"),
                "brain": "Realmak",
                "corpos": {s: {"corpo": "[PÁGINA 1]\nMétodo desta unidade: texto\nok", "body_sha": "b" * 64} for s in shas},
                "ausentes": [],
                "adiados": [],
            }
        )
    return JSONResponse({"ok": True})


def servir(app, porta: int) -> uvicorn.Server:
    servidor = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=porta, log_level="warning", lifespan="on")
    )
    threading.Thread(target=servidor.run, daemon=True).start()
    for _ in range(100):
        if servidor.started:
            return servidor
        time.sleep(0.1)
    raise RuntimeError("servidor não subiu")


def conferir(ok: bool, mensagem: str) -> None:
    print(("OK    " if ok else "FALHA ") + mensagem)
    if not ok:
        sys.exit(1)


async def principal() -> None:
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    porta_galeed, porta_mcp = porta_livre(), porta_livre()
    galeed = Starlette(
        routes=[
            Route("/v1/{rest:path}", _resposta, methods=["GET", "POST"]),
            Route("/v2/{rest:path}", _resposta, methods=["GET", "POST"]),
        ]
    )
    servir(galeed, porta_galeed)
    os.environ["GALEED_API_URL"] = f"http://127.0.0.1:{porta_galeed}/v1"
    os.environ["GALEED_V2_SERVICE_KEY"] = CHAVE_VALIDA
    os.environ.pop("MCP_CEREBRO_MODO", None)

    from mcp_realmak.cerebro.v2 import FERRAMENTAS_V2
    from mcp_realmak.server import build_app

    nomes_v2 = {f.__name__ for f in FERRAMENTAS_V2}

    servir(build_app(), porta_mcp)
    base = f"http://127.0.0.1:{porta_mcp}"

    async with httpx.AsyncClient() as http:
        r = await http.get(f"{base}/healthz")
        conferir(r.status_code == 200 and r.json() == {"status": "ok"}, "/healthz responde ok sem chave")

        corpo = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        cab = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}
        r = await http.post(f"{base}/mcp", json=corpo, headers=cab)
        conferir(r.status_code == 401, f"POST /mcp sem token devolve 401 (veio {r.status_code})")
        r = await http.post(
            f"{base}/mcp", json=corpo, headers={**cab, "Authorization": f"Bearer {CHAVE_INVALIDA}"}
        )
        conferir(r.status_code == 401, f"POST /mcp com chave recusada devolve 401 (veio {r.status_code})")

    skill = Path(__file__).resolve().parents[1] / "plugins/realmak/skills/cerebro/SKILL.md"
    exemplos = [json.loads(bloco) for bloco in re.findall(r"```json\s*\n(.*?)\n```", skill.read_text(), re.DOTALL)]
    conferir(bool(exemplos), "a skill cerebro contém exemplos de argumentos")

    transporte = StreamableHttpTransport(
        f"{base}/mcp", headers={"Authorization": f"Bearer {CHAVE_VALIDA}"}
    )
    async with Client(transporte) as cliente:
        ferramentas = await cliente.list_tools()
        nomes = sorted(t.name for t in ferramentas)
        esquemas = {t.name: t.input_schema for t in ferramentas}
        conferir(not (FERRAMENTAS_V1_REMOVIDAS & set(nomes)), "modo padrão (sem MCP_CEREBRO_MODO) não expõe ferramentas v1")
        conferir("cerebro_empresas" in esquemas, "modo padrão expõe cerebro_empresas")
        conferir(nomes_v2 <= set(esquemas), f"modo padrão lista todas as {len(nomes_v2)} ferramentas v2")
        for exemplo in exemplos:
            nome, argumentos = exemplo["tool"], exemplo["arguments"]
            conferir(nome in esquemas, f"skill: {nome} existe no tools/list real")
            esquema = esquemas[nome]
            extras = argumentos.keys() - esquema.get("properties", {}).keys()
            erros = list(Draft202012Validator(esquema).iter_errors(argumentos))
            conferir(not extras and not erros, f"skill: parâmetros de {nome} conferem com o schema MCP")
        grupos: dict[str, int] = {}
        for n in nomes:
            grupos[n.split("_")[0]] = grupos.get(n.split("_")[0], 0) + 1
        print(f"tools/list (padrão v2): {len(nomes)} ferramentas, por grupo: {grupos}")
        conferir(len(nomes) >= 40, "tools/list com chave válida trouxe as ferramentas")
        res_emp = await cliente.call_tool("cerebro_empresas", {})
        conferir("realmak" in str(res_emp.content) and "aforca" in str(res_emp.content), "cerebro_empresas devolveu empresas via v2")
        res_v2 = await cliente.call_tool("cerebro_buscar_fichas", {"empresa": "aforca", "tipo": "atestado"})
        conferir("AF_DOC_1" in str(res_v2.content), "cerebro_buscar_fichas (v2) devolveu o documento do Galeed falso")
        res_ent = await cliente.call_tool("cerebro_buscar_entidades", {"empresa": "aforca", "tipo": "pessoa", "papel": "funcionario", "limite": 5})
        conferir("ent-1" in str(res_ent.content), "cerebro_buscar_entidades (v2) devolveu a entidade do Galeed falso")
        res_env = await cliente.call_tool("cerebro_enviar", {"empresa": "aforca", "nome": "teste.txt", "conteudo_texto": "dados ficticios"})
        conferir("recebido" in str(res_env.content), "cerebro_enviar (v2) enviou para /v2/cerebro/envios")
        res_com = await cliente.call_tool("cerebro_comentar", {"empresa": "aforca", "documento": "doc-000000000000000000000001", "texto": "nota teste"})
        conferir("com-1" in str(res_com.content), "cerebro_comentar (v2) anotou via /v2/cerebro/documentos/comentarios")

    async with httpx.AsyncClient() as http:
        sha_teste = "a" * 64
        r_corpos = await http.post(
            f"{base}/mcp/corpos",
            json={"empresa": "realmak", "shas": [sha_teste]},
            headers={"Authorization": f"Bearer {CHAVE_VALIDA}"},
        )
        conferir(
            r_corpos.status_code == 200 and sha_teste in (r_corpos.json().get("corpos") or {}),
            "POST /mcp/corpos repassou para /v2/cerebro/corpos",
        )

    rotas_v1 = [p for p, _ in recebidas if p.startswith("/v1/")]
    conferir(not rotas_v1, f"nenhuma rota /v1/ foi chamada durante o fluxo (recebidas: {rotas_v1})")
    chaves_v2 = {c for p, c in recebidas if p.endswith("/cerebro/fichas/buscar")}
    conferir(chaves_v2 == {CHAVE_VALIDA}, "o Galeed v2 recebeu a chave do próprio usuário na chamada")
    print("Verificação local concluída sem falhas.")


if __name__ == "__main__":
    asyncio.run(principal())
