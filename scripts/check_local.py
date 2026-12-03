"""Verificação local ponta a ponta, sem rede externa.

Sobe um Galeed falso e o mcp-realmak em 127.0.0.1 (portas livres), e confere:
  1. /healthz responde ok sem chave;
  2. POST /mcp sem Authorization devolve 401;
  3. chave que o Galeed falso recusa devolve 401;
  4. tools/list com chave válida, pelo cliente MCP (Streamable HTTP), traz as ferramentas;
  5. uma chamada de cerebro_buscar chega ao Galeed falso com a chave do próprio usuário.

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


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


async def _resposta(request: Request) -> JSONResponse:
    chave = request.headers.get("authorization", "").removeprefix("Bearer ")
    recebidas.append((request.url.path, chave))
    if chave != CHAVE_VALIDA:
        return JSONResponse({"error": "chave inválida"}, status_code=401)
    if request.url.path.endswith("/acesso"):
        return JSONResponse({"brain": "Realmak", "nivel": "total", "areas": ["*"], "registros": True})
    if request.url.path.endswith("/consulta/esquema"):
        return JSONResponse({"tabelas": []})
    if request.url.path.endswith("/retrieve"):
        return JSONResponse({"hits": [{"trecho": "exemplo"}]})
    if request.url.path.endswith("/cerebro/fichas/buscar"):
        return JSONResponse({"empresa": "aforca", "total": 1, "resultados": [{"documento": "AF_DOC_1"}]})
    if request.url.path.endswith("/cerebro/entidades/buscar"):
        return JSONResponse({"contrato_versao": "1.8", "empresa": "AFORCA", "total": 1, "resultados": [{"entidade": "ent-1", "nome": "Pessoa Exemplo"}]})
    return JSONResponse({"facts": []})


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

    porta_galeed, porta_mcp, porta_mcp_v2 = porta_livre(), porta_livre(), porta_livre()
    galeed = Starlette(
        routes=[
            Route("/v1/{rest:path}", _resposta, methods=["GET", "POST"]),
            Route("/v2/{rest:path}", _resposta, methods=["GET", "POST"]),
        ]
    )
    servir(galeed, porta_galeed)
    os.environ["GALEED_API_URL"] = f"http://127.0.0.1:{porta_galeed}/v1"

    os.environ["GALEED_SERVICE_KEYS"] = f"realmak={CHAVE_VALIDA},aforca={CHAVE_VALIDA}"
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
        conferir(not (nomes_v2 & set(nomes)), "modo padrão (sem MCP_CEREBRO_MODO) mantém v2 oculto")
        for exemplo in exemplos:
            nome, argumentos = exemplo["tool"], exemplo["arguments"]
            if nome in nomes_v2:
                continue
            conferir(nome in esquemas, f"skill (v1): {nome} existe no tools/list real")
            esquema = esquemas[nome]
            extras = argumentos.keys() - esquema.get("properties", {}).keys()
            erros = list(Draft202012Validator(esquema).iter_errors(argumentos))
            conferir(not extras and not erros, f"skill (v1): parâmetros de {nome} conferem com o schema MCP")
        grupos: dict[str, int] = {}
        for n in nomes:
            grupos[n.split("_")[0]] = grupos.get(n.split("_")[0], 0) + 1
        print(f"tools/list (padrão v1): {len(nomes)} ferramentas, por grupo: {grupos}")
        conferir(len(nomes) >= 40, "tools/list com chave válida trouxe as ferramentas")
        conferir("cerebro_consulta" in nomes, "ferramentas de registros listadas (acesso confirmou registros)")
        resultado = await cliente.call_tool("cerebro_buscar", {"query": "teste", "empresa": "realmak", "os": "windows"})
        conferir("exemplo" in str(resultado.content), "cerebro_buscar devolveu o trecho do Galeed falso")

    os.environ["MCP_CEREBRO_MODO"] = "v2"
    servir(build_app(), porta_mcp_v2)
    transporte_v2 = StreamableHttpTransport(
        f"http://127.0.0.1:{porta_mcp_v2}/mcp", headers={"Authorization": f"Bearer {CHAVE_VALIDA}"}
    )
    async with Client(transporte_v2) as cliente_v2:
        ferramentas_v2 = await cliente_v2.list_tools()
        esquemas_v2 = {t.name: t.input_schema for t in ferramentas_v2}
        leitura_v1 = {"cerebro_buscar", "cerebro_fatos", "cerebro_esquema", "cerebro_consulta", "cerebro_provas"}
        escrita_v1 = {"cerebro_empresas", "cerebro_enviar", "cerebro_envios", "cerebro_comentar", "cerebro_comentarios"}
        conferir(not (leitura_v1 & set(esquemas_v2)), "MCP_CEREBRO_MODO=v2 não expõe ferramentas de leitura v1")
        conferir(escrita_v1 <= set(esquemas_v2), "MCP_CEREBRO_MODO=v2 mantém ferramentas de escrita/admin v1")
        conferir(nomes_v2 <= set(esquemas_v2), f"MCP_CEREBRO_MODO=v2 lista todas as {len(nomes_v2)} ferramentas v2")
        exemplos_v2 = [e for e in exemplos if e["tool"] in nomes_v2]
        conferir(bool(exemplos_v2), "a skill cerebro contém exemplos de argumentos v2")
        for exemplo in exemplos:
            nome, argumentos = exemplo["tool"], exemplo["arguments"]
            conferir(nome in esquemas_v2, f"skill (v2): {nome} existe no tools/list real")
            esquema = esquemas_v2[nome]
            extras = argumentos.keys() - esquema.get("properties", {}).keys()
            erros = list(Draft202012Validator(esquema).iter_errors(argumentos))
            conferir(not extras and not erros, f"skill (v2): parâmetros de {nome} conferem com o schema MCP")
        res_v2 = await cliente_v2.call_tool("cerebro_buscar_fichas", {"empresa": "aforca", "tipo": "atestado"})
        conferir("AF_DOC_1" in str(res_v2.content), "cerebro_buscar_fichas (v2) devolveu o documento do Galeed falso")
        res_ent = await cliente_v2.call_tool("cerebro_buscar_entidades", {"empresa": "aforca", "tipo": "pessoa", "papel": "funcionario", "limite": 5})
        conferir("ent-1" in str(res_ent.content), "cerebro_buscar_entidades (v2) devolveu a entidade do Galeed falso")

    chaves_v1 = {c for p, c in recebidas if p.endswith("/retrieve")}
    conferir(chaves_v1 == {CHAVE_VALIDA}, "o Galeed v1 recebeu a chave do próprio usuário na chamada")
    chaves_v2 = {c for p, c in recebidas if p.endswith("/cerebro/fichas/buscar")}
    conferir(chaves_v2 == {CHAVE_VALIDA}, "o Galeed v2 recebeu a chave do próprio usuário na chamada")
    print("Verificação local concluída sem falhas.")


if __name__ == "__main__":
    asyncio.run(principal())
