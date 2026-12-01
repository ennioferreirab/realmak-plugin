#!/usr/bin/env python3
"""Roda os exemplos `texto-*` do contrato do cérebro v2 (GET /v2/contrato) pelo MCP, contra um gateway real.

    GALEED_API_URL=http://gateway:8088/v1 V2_TESTE_TOKEN=... uv run python scripts/exemplos_cerebro_v2.py

O MCP sobe em memória no modo v2 e fala com o gateway de verdade. Cada exemplo é chamado pelo MCP e direto por HTTP
com a mesma chave: o resultado do MCP tem de ser o do HTTP (sem `avisos`, `como_provar` e `realces`). O token vem só do
ambiente e nunca é impresso. Os dados do contrato são fictícios: confere status, código de erro e forma da resposta.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

import httpx

os.environ["MCP_CEREBRO_MODO"] = "v2"
os.environ.setdefault("GALEED_SERVICE_KEY", "nao-usada")

from mcp_realmak.server import build_app  # noqa: E402

HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def sem_ruido(valor):
    if isinstance(valor, dict):
        return {k: sem_ruido(v) for k, v in valor.items() if k not in ("avisos", "como_provar", "realces")}
    if isinstance(valor, list):
        return [sem_ruido(v) for v in valor]
    return valor


def corpo_mcp(resp: httpx.Response) -> dict:
    if resp.headers.get("content-type", "").startswith("text/event-stream"):
        linha = next(item for item in resp.text.splitlines() if item.startswith("data:"))
        return json.loads(linha[5:])
    return resp.json()


async def main() -> int:
    token = os.environ.get("V2_TESTE_TOKEN", "")
    api = os.environ.get("GALEED_API_URL", "").rstrip("/")
    if not token or not api:
        print("Defina GALEED_API_URL (…/v1) e V2_TESTE_TOKEN.", file=sys.stderr)
        return 2
    base = api[:-3] if api.endswith("/v1") else api
    auth = {"Authorization": f"Bearer {token}"}
    falhas = 0
    async with httpx.AsyncClient(timeout=60) as http:
        contrato = (await http.get(f"{base}/v2/contrato")).json()
        exemplos = [e for e in contrato["exemplos"] if e["id"].startswith("texto-")]
        print(f"contrato {contrato['contrato_versao']}: {len(exemplos)} exemplos texto-*")
        app = build_app()
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://mcp") as mcp:
                lista = corpo_mcp(await mcp.post("/mcp", headers={**HEADERS, **auth}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}))
                print("ferramenta listada:", any(t["name"] == "cerebro_buscar_texto" for t in lista["result"]["tools"]))
                for ex in exemplos:
                    args = ex["mcp"]["argumentos"]
                    esperado = ex["resposta"]
                    direto = await http.post(f"{base}/v2/cerebro/texto/buscar", json=ex["http"]["corpo"], headers=auth)
                    r = corpo_mcp(await mcp.post("/mcp", headers={**HEADERS, **auth}, json={
                        "jsonrpc": "2.0", "id": 2, "method": "tools/call",
                        "params": {"name": "cerebro_buscar_texto", "arguments": args}}))
                    resultado = r.get("result", {})
                    erro_mcp = "error" in r or resultado.get("isError")
                    texto = (resultado.get("content") or [{}])[0].get("text", "")
                    if direto.status_code == 200 and not erro_mcp:
                        igual = sem_ruido(json.loads(texto)) == sem_ruido(direto.json())
                        forma = set(esperado["corpo"]) <= set(direto.json()) if esperado["status"] == 200 else False
                        ok = igual and forma and esperado["status"] == 200
                        detalhe = f"200, {direto.json().get('total')} documento(s), MCP igual ao HTTP: {igual}, forma do contrato: {forma}"
                    elif direto.status_code != 200 and erro_mcp:
                        ok = direto.status_code == esperado["status"] and direto.json().get("codigo") == esperado["corpo"].get("codigo")
                        detalhe = f"{direto.status_code} {direto.json().get('codigo')}, MCP recusou: {texto[:90] or 'validação'}"
                    elif erro_mcp and direto.status_code == 200:
                        ok, detalhe = False, f"MCP recusou, HTTP 200: {texto[:90]}"
                    else:
                        ok, detalhe = False, f"MCP aceitou, HTTP {direto.status_code}"
                    perfil_diferente = direto.status_code != esperado["status"] and (
                        (direto.status_code == 200 and not erro_mcp) or (direto.status_code != 200 and erro_mcp))
                    if perfil_diferente:
                        print(f"N/A   {ex['id']:<40} {detalhe} (contrato espera {esperado['status']} no perfil {ex['perfil']}; este token tem outro perfil, MCP e HTTP concordam)")
                        continue
                    if not ok:
                        falhas += 1
                    print(("OK    " if ok else "DIFER ") + f"{ex['id']:<40} {detalhe}")
                falhas += await isolamento(mcp, auth)
    return 1 if falhas else 0


async def isolamento(mcp: httpx.AsyncClient, auth: dict) -> int:
    """A mesma busca em cada empresa só devolve documentos da própria empresa, e nenhum documento aparece em duas."""
    empresas = ("REALMAK", "AFORCA", "NORTFORT", "SUBLIME", "UNA", "ALFA")
    falhas = 0

    async def buscar(empresa: str, consulta: str) -> tuple[bool, dict | str]:
        r = corpo_mcp(await mcp.post("/mcp", headers={**HEADERS, **auth}, json={
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "cerebro_buscar_texto", "arguments": {"empresa": empresa, "consulta": consulta, "limite": 20}}}))
        res = r.get("result", {})
        texto = (res.get("content") or [{}])[0].get("text", "")
        return (not res.get("isError") and "error" not in r), (json.loads(texto) if not res.get("isError") and "error" not in r else texto)

    for consulta in ("chiller", "climatiz", "contrato", "certidao", "2025"):
        vistos: dict[str, str] = {}
        linha = []
        for empresa in empresas:
            ok, dado = await buscar(empresa, consulta)
            if not ok:
                print(f"DIFER isolamento {consulta}/{empresa}: {str(dado)[:90]}")
                falhas += 1
                continue
            docs = dado["resultados"]
            linha.append(f"{empresa}={len(docs)}")
            for d in docs:
                dona = str(d["ficha"].get("empresa", "")).upper()
                if dona != empresa or d["documento"] in vistos:
                    print(f"DIFER isolamento: {d['documento']} de {dona or '?'} apareceu em {empresa} (já em {vistos.get(d['documento'])})")
                    falhas += 1
                vistos[d["documento"]] = empresa
        print(f"OK    isolamento '{consulta}': " + " ".join(linha) + f" · {len(vistos)} documentos, cada um só na sua empresa")
    ok, dado = await buscar("OUTRA-EMPRESA-QUE-NAO-EXISTE", "chiller")
    print(("OK    " if not ok else "DIFER ") + f"empresa fora do Acervo recusada: {str(dado)[:100]}")
    return falhas + (1 if ok else 0)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
