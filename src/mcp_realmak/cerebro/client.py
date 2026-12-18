"""Cliente HTTP fino do gateway do Galeed (cérebro v2, contrato 1.10).

Rotas v2 (a base do cliente termina em /v2):
    GET  /cerebro/habilitacao
    POST /cerebro/fichas/buscar
    POST /cerebro/texto/buscar
    GET  /cerebro/provar
    GET  /cerebro/mapa
    GET  /cerebro/entidades/relacoes
    GET  /cerebro/entidades/rt
    GET  /cerebro/entidades/documentos
    GET  /cerebro/documentos/ligados
    GET  /cerebro/entidades/buscar
    POST /cerebro/corpos                  {empresa, shas}  textos em lote (repasse de POST /mcp/corpos)
    POST /cerebro/envios?empresa=         corpo = arquivo cru, x-galeed-nome, x-galeed-contexto (201 novo / 200 repetido ou ja_no_acervo)
    GET  /cerebro/envios?empresa=         ?id&sha256&limite   andamento dos envios
    POST /cerebro/documentos/comentarios  {empresa, documento|sha256, texto}  anota documento (201)
    GET  /cerebro/documentos/comentarios  ?empresa&documento|sha256           lista comentários

Rotas auxiliares mantidas temporariamente até o corte dos links legados:
    GET  /original   (base /v1, links legados /mcp/arquivos/cerebro/)

Regra de segurança: a chave nunca aparece em mensagem de erro, log ou exceção.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import quote

import httpx

CONTEXTO_ENVIO_MAX_BYTES = 8 * 1024


class GaleedApiError(Exception):
    """Erro do gateway com o status HTTP preservado (0 = falha de rede ou tempo)."""

    def __init__(self, status: int, message: str, body: str = "", codigo: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.body = body
        self.codigo = codigo


class GaleedClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
        act_as: str = "",
    ) -> None:
        self._base = base_url.rstrip("/")
        self._token = token
        self._act_as = act_as
        self._timeout = timeout
        self._transport = transport

    async def corpos(self, empresa: str, shas: list[str]) -> Any:
        """Cérebro v2 (1.10): textos de documentos em lote (`galeed_v2_paginas`)."""
        return await self._request("POST", "/cerebro/corpos", json_body={"empresa": empresa, "shas": shas})

    def original(self, slug: str) -> tuple[httpx.AsyncClient, httpx.Request]:
        """Cliente e pedido do original em fluxo; quem chama abre `send(stream=True)` e fecha os dois."""
        cliente = httpx.AsyncClient(timeout=self._timeout, transport=self._transport, follow_redirects=False)
        return cliente, cliente.build_request(
            "GET",
            f"{self._base}/original",
            params={"slug": slug},
            headers=self._headers(),
        )

    async def buscar_texto(self, corpo: dict[str, Any]) -> Any:
        """Cérebro v2 (a base do cliente termina em /v2): busca por texto em todos os documentos úteis."""
        return await self._request("POST", "/cerebro/texto/buscar", json_body=corpo)

    async def habilitacao(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: ficha de habilitação da empresa na data de referência."""
        return await self._request("GET", "/cerebro/habilitacao", params=params)

    async def buscar_fichas(self, corpo: dict[str, Any]) -> Any:
        """Cérebro v2: busca estruturada nas fichas dos documentos da empresa."""
        return await self._request("POST", "/cerebro/fichas/buscar", json_body=corpo)

    async def provar(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: prova campos extraídos e busca páginas de um documento."""
        return await self._request("GET", "/cerebro/provar", params=params)

    async def mapa(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: mapa de pastas/grupos e contagem de documentos da empresa."""
        return await self._request("GET", "/cerebro/mapa", params=params)

    async def relacoes(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: relações de uma entidade nos documentos da empresa."""
        return await self._request("GET", "/cerebro/entidades/relacoes", params=params)

    async def rt_comprovado(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: responsável técnico comprovado da empresa na data de referência."""
        return await self._request("GET", "/cerebro/entidades/rt", params=params)

    async def documentos_da_entidade(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: documentos da empresa em que uma entidade aparece."""
        return await self._request("GET", "/cerebro/entidades/documentos", params=params)

    async def documentos_ligados(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: documentos ligados a um documento pelas mesmas chaves (ART, CAT, contrato, ata)."""
        return await self._request("GET", "/cerebro/documentos/ligados", params=params)

    async def buscar_entidades(self, params: dict[str, Any]) -> Any:
        """Cérebro v2: lista ou busca pessoas, organizações, contratos, atas e registros técnicos."""
        return await self._request("GET", "/cerebro/entidades/buscar", params=params)

    async def enviar_v2(
        self,
        empresa: str,
        nome: str,
        conteudo: bytes,
        *,
        contexto: dict[str, Any] | None = None,
        content_type: str = "application/octet-stream",
    ) -> tuple[int, Any]:
        """Cérebro v2 (1.9): envia bytes crus de um arquivo para ENTRADA/<EMPRESA>/."""
        headers = {
            **self._headers(),
            "Content-Type": content_type or "application/octet-stream",
            "x-galeed-nome": quote(nome, safe=""),
        }
        if contexto:
            codificado = quote(json.dumps(contexto, ensure_ascii=False, separators=(",", ":")), safe="")
            if len(codificado.encode("ascii")) > CONTEXTO_ENVIO_MAX_BYTES:
                raise GaleedApiError(
                    400,
                    "x-galeed-contexto excede o limite de 8 KB",
                    "contexto acima de 8 KB",
                    "contexto_invalido",
                )
            headers["x-galeed-contexto"] = codificado
        url = f"{self._base}/cerebro/envios"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport, follow_redirects=False
            ) as client:
                resp = await client.post(url, params={"empresa": empresa}, content=conteudo, headers=headers)
        except httpx.TimeoutException:
            raise GaleedApiError(
                0, f"tempo esgotado após {int(self._timeout * 1000)}ms ao chamar POST /cerebro/envios"
            ) from None
        except httpx.HTTPError as exc:
            raise GaleedApiError(
                0, f"falha de rede ao chamar POST /cerebro/envios: {type(exc).__name__}"
            ) from None
        return resp.status_code, self._parse_response("POST", "/cerebro/envios", resp)

    async def envios_v2(self, params: dict[str, Any]) -> Any:
        """Cérebro v2 (1.9): lista ou consulta andamento de envios da empresa."""
        return await self._request("GET", "/cerebro/envios", params=params)

    async def comentar_v2(self, corpo: dict[str, Any]) -> Any:
        """Cérebro v2 (1.9): registra comentário na camada humana do documento."""
        return await self._request("POST", "/cerebro/documentos/comentarios", json_body=corpo)

    async def comentarios_v2(self, params: dict[str, Any]) -> Any:
        """Cérebro v2 (1.9): lista comentários registrados na camada humana do documento."""
        return await self._request("GET", "/cerebro/documentos/comentarios", params=params)

    async def ficha_v2(self, params: dict[str, Any]) -> Any:
        """Cérebro v2 (1.11): ficha de habilitação da empresa (atestados com quantidades por tipo, técnico, financeiro, certidões, jurídico)."""
        return await self._request("GET", "/cerebro/ficha", params=params)

    async def ficha_gravar_v2(self, corpo: dict[str, Any]) -> Any:
        """Cérebro v2 (1.11): grava na ficha um dado lido de um original (camada humana, com página e trecho conferidos)."""
        return await self._request("POST", "/cerebro/ficha/dado", json_body=corpo)

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._token}", **({"X-Galeed-Act-As": self._act_as} if self._act_as else {})}

    def _parse_response(
        self, method: str, path: str, resp: httpx.Response, expected_status: int | None = None
    ) -> Any:
        text = resp.text
        if resp.status_code >= 300 or (expected_status is not None and resp.status_code != expected_status):
            server_msg = text
            codigo = ""
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict) and isinstance(parsed.get("error"), str):
                    server_msg = parsed["error"]
                if isinstance(parsed, dict) and isinstance(parsed.get("codigo"), str):
                    codigo = parsed["codigo"][:60]
            except ValueError:
                pass
            server_msg = server_msg.replace(self._token, "***")[:500]
            raise GaleedApiError(
                resp.status_code if resp.status_code >= 300 else 502,
                f"{method} {path} -> HTTP {resp.status_code}: {server_msg}",
                server_msg,
                codigo,
            )
        if not text:
            return None
        try:
            return resp.json()
        except ValueError:
            raise GaleedApiError(502, f"{method} {path} -> resposta não é JSON válido") from None

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: Any | None = None,
        params: dict[str, Any] | None = None,
        expected_status: int | None = None,
    ) -> Any:
        url = f"{self._base}{path}"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport, follow_redirects=False
            ) as client:
                resp = await client.request(
                    method,
                    url,
                    json=json_body,
                    params=params,
                    headers=self._headers(),
                )
        except httpx.TimeoutException:
            raise GaleedApiError(
                0, f"tempo esgotado após {int(self._timeout * 1000)}ms ao chamar {method} {path}"
            ) from None
        except httpx.HTTPError as exc:
            raise GaleedApiError(
                0, f"falha de rede ao chamar {method} {path}: {type(exc).__name__}"
            ) from None
        return self._parse_response(method, path, resp, expected_status)
