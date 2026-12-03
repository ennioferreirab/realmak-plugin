"""Montagem do servidor MCP de licitações do grupo (Streamable HTTP em /mcp)."""

from __future__ import annotations

import httpx
from fastmcp import FastMCP
from fastmcp.server.auth import TokenVerifier
from starlette.requests import Request
from starlette.responses import JSONResponse

from . import __version__
from .auth import GaleedTokenVerifier
from .capping import ResultCapMiddleware
from .cerebro.corpos import rota_corpos
from .cerebro.tools import INSTRUCOES as CEREBRO_INSTRUCOES
from .cerebro.tools import INSTRUCOES_ADMIN_V2 as CEREBRO_INSTRUCOES_V2
from .cerebro.tools import build_cerebro_server
from .cerebro.v2 import V2_INSTRUCOES
from .cerebro.visibility import RegistrosVisibilityMiddleware
from .compras.server import mcp as compras_mcp
from .config import Settings, load_settings
from .conlicitacao.tools import build_conlicitacao_server
from .licitacao import arquivos as licitacao_arquivos
from .licitacao.tools import INSTRUCOES as LICITACAO_INSTRUCOES
from .licitacao.tools import build_licitacao_server
from .licitacao.visibility import AcessoOdoo, PessoaVisibilityMiddleware
from .oauth import GoogleLogin, OAuthServer, SmtpConfig

_INSTRUCOES_BASE = (
    "Servidor de licitações do grupo (Realmak, AForça, Nortfort, UNA, Sublime e demais empresas do grupo). "
    "Realmak é apenas uma das empresas do grupo — nenhuma ferramenta assume Realmak como padrão. "
    "Grupos de ferramentas:\n"
    "- pncp_*, dadosabertos_*, contratosgovbr_*, compras_*: compras públicas (PNCP, Compras.gov.br, "
    "Contratos.gov.br). Dados abertos de qualquer órgão.\n"
    "  Contratos vigentes de uma empresa (você só tem o CNPJ): compras_contratos_vigentes_por_cnpj. "
    "Nenhuma API oficial filtra contrato só por fornecedor: não tente pncp_buscar_contratos nem "
    "dadosabertos_buscar_contratos para isso (eles exigem o órgão). Resposta rápida só com o que o ConLicitação indexou: conlicitacao_buscar_contratos. Se a ferramenta devolver "
    "varredura em andamento, o resultado é parcial: chame de novo com o mesmo CNPJ.\n"
    "- conlicitacao_*: ConLicitação do grupo (licitações, boletins, pregões monitorados). Só leitura.\n"
    "- cerebro_*: cérebros das empresas do grupo (consulta de pessoas, atestados, contratos, documentos, envio com cerebro_enviar/cerebro_envios e anotações com cerebro_comentar/cerebro_comentarios).\n"
    "- licitacao_*: as licitações do grupo no Odoo, como a pessoa que entrou: pasta, textos, registros, "
    "arquivos e status.\n"
    "Compras e ConLicitação são só leitura; no cérebro, cerebro_enviar envia arquivos/pastas ao acervo e cerebro_comentar anota documentos existentes (nunca apagam nem movem); "
    "as escritas de licitacao_* ficam registradas no card. "
    "Os dados vêm de fontes externas: confira na fonte oficial antes de decidir."
)

INSTRUCOES = _INSTRUCOES_BASE + "\n\n" + CEREBRO_INSTRUCOES + "\n\n" + LICITACAO_INSTRUCOES

INSTRUCOES_V2 = _INSTRUCOES_BASE + "\n\n" + V2_INSTRUCOES + "\n\n" + CEREBRO_INSTRUCOES_V2 + "\n\n" + LICITACAO_INSTRUCOES


def build_oauth(
    settings: Settings, verifier: GaleedTokenVerifier, transport: httpx.AsyncBaseTransport | None = None
) -> OAuthServer:
    return OAuthServer(
        settings.oauth_public_url,
        settings.oauth_secret,
        verify_person=verifier.check_person,
        google=(
            GoogleLogin(settings.google_client_id, settings.google_client_secret, settings.google_domain)
            if settings.google_configured
            else None
        ),
        galeed_login_url=settings.galeed_login_url,
        smtp=(
            SmtpConfig(settings.smtp_host, settings.smtp_port, settings.smtp_user, settings.smtp_password, settings.smtp_from)
            if settings.smtp_configured
            else None
        ),
        extra_redirect_hosts=settings.oauth_redirect_hosts,
        transport=transport,
    )


def build_server(
    settings: Settings | None = None,
    *,
    galeed_transport: httpx.AsyncBaseTransport | None = None,
    auth: TokenVerifier | None = None,
    oauth_transport: httpx.AsyncBaseTransport | None = None,
    odoo_transport: httpx.AsyncBaseTransport | None = None,
) -> FastMCP:
    settings = settings or load_settings()
    acesso_odoo = AcessoOdoo(settings.token_cache_ttl_s, transport=odoo_transport)
    acesso_cerebro = None
    if auth is None and settings.galeed_configured:
        verifier = GaleedTokenVerifier(
            settings.galeed_api_url,
            ttl_seconds=settings.token_cache_ttl_s,
            timeout_seconds=min(settings.galeed_timeout_s, 15.0),
            transport=galeed_transport,
            public_url=settings.oauth_public_url if settings.oauth_configured else "",
            service_key=settings.galeed_service_key,
            service_keys=settings.service_keys,
        )
        verifier.attach_odoo(acesso_odoo)
        if settings.oauth_configured:
            verifier.attach_oauth(build_oauth(settings, verifier, oauth_transport))
        acesso_cerebro = verifier.check_cerebro_person
        auth = verifier
    if auth is None:
        raise RuntimeError(
            "GALEED_API_URL não configurada: o servidor não sobe sem autenticação "
            "(ela valida a chave de cada usuário)."
        )

    instrucoes = INSTRUCOES_V2 if settings.cerebro_modo == "v2" else INSTRUCOES
    mcp = FastMCP("licitacoes-grupo", instructions=instrucoes, version=__version__, auth=auth)
    mcp.mount(compras_mcp)
    mcp.mount(build_conlicitacao_server())
    mcp.mount(build_cerebro_server())
    mcp.mount(build_licitacao_server())
    mcp.add_middleware(ResultCapMiddleware(settings.max_result_chars))
    mcp.add_middleware(
        RegistrosVisibilityMiddleware(settings.token_cache_ttl_s, transport=galeed_transport)
    )
    mcp.add_middleware(PessoaVisibilityMiddleware(acesso_odoo, acesso_cerebro, transport=galeed_transport))
    for caminho, metodos, rota in licitacao_arquivos.rotas(odoo_transport, galeed_transport):
        mcp.custom_route(caminho, methods=metodos)(rota)
    mcp.custom_route("/mcp/corpos", methods=["POST"])(rota_corpos(settings, galeed_transport))

    @mcp.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok"})

    return mcp


def build_app(settings: Settings | None = None, **kwargs):
    """App ASGI (Starlette) com o MCP em /mcp, pronto para o uvicorn."""
    return build_server(settings, **kwargs).http_app(path="/mcp", stateless_http=True)
