"""Ferramentas do cérebro (Galeed v2): descoberta de empresas e consulta ao Acervo.

A chave usada em cada chamada é a do próprio usuário (chave de bot do Acervo), ou
`GALEED_V2_SERVICE_KEY` agindo em nome da pessoa (OAuth) com o cabeçalho `X-Galeed-Act-As`.
As ferramentas antigas do cérebro v1 foram removidas.
"""

from __future__ import annotations

from typing import Any

import httpx
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken
from fastmcp.server.dependencies import get_access_token

from ..capping import dumps
from ..config import Settings
from .client import GaleedApiError, GaleedClient
from .empresas import Empresa, get_empresas


def client_for_access(
    access: AccessToken,
    settings: Settings,
    *,
    empresa: Empresa,
    transport: httpx.AsyncBaseTransport | None = None,
) -> GaleedClient:
    """Cliente da rota legada POST /mcp/corpos (usada pelo CRM até o corte na Parte D)."""
    email = (access.claims or {}).get("email")
    return GaleedClient(
        settings.galeed_api_url,
        settings.service_keys.get(empresa, "") if email else access.token,
        timeout=settings.galeed_timeout_s,
        transport=transport,
        act_as=email or "",
    )


def request_access() -> AccessToken:
    access = get_access_token()
    if access is None or not access.token:
        raise ToolError("Cérebro: requisição sem chave. Envie o cabeçalho Authorization: Bearer <chave>.")
    return access


async def cerebro_empresas() -> str:
    """Lista as empresas liberadas no Cérebro v2 (Acervo). Chame uma vez por conversa."""
    return dumps((await get_empresas().descobrir(request_access())).publico())


def explicar_erro(exc: Exception) -> str:
    """Traduz o erro do gateway numa mensagem que diz o que fazer."""
    if isinstance(exc, GaleedApiError):
        corpo = exc.body or str(exc)
        match exc.status:
            case 401:
                return "Cérebro: chave inválida ou revogada (401). Peça uma chave nova a quem administra o cérebro."
            case 402:
                return (
                    "Cérebro: o limite diário de custo deste cérebro foi atingido (402). "
                    "Tente amanhã ou avise quem administra o cérebro."
                )
            case 403:
                return f"Cérebro: esta chave não tem permissão para isso (403): {corpo}"
            case 429:
                return "Cérebro: limite de requisições atingido (429). Aguarde alguns segundos e tente de novo."
            case 400:
                return f"Cérebro: requisição inválida (400): {corpo}. Ajuste os argumentos e tente de novo."
            case 404:
                return f"Cérebro: não encontrado (404): {corpo}."
            case 409:
                return f"Cérebro: conflito ou documento ambíguo (409): {corpo}."
            case 413:
                return f"Cérebro: arquivo acima do limite permitido (413): {corpo}."
            case 415:
                return f"Cérebro: tipo de arquivo não suportado (415): {corpo}."
            case 0:
                return f"Cérebro: falha de conexão com o gateway: {exc}. Tente de novo em instantes."
            case _:
                return f"Cérebro: erro do gateway (HTTP {exc.status}): {corpo}."
    return f"Cérebro: erro inesperado: {type(exc).__name__}."


INSTRUCOES_V2 = """Cérebros das empresas do grupo (Realmak, AForça, Nortfort, UNA, Sublime, Alfa — Cérebro v2):
- Toda interação com o cérebro usa exclusivamente `cerebro_empresas` e as 14 ferramentas v2 (leitura, envio e comentários).
- Comece com `cerebro_empresas` sem argumentos (`{}`) uma vez por conversa para ver as empresas liberadas no Acervo.
- Nas demais ferramentas `cerebro_*`, `empresa` é obrigatória e não existe empresa padrão (nunca assuma `realmak` por padrão).
  Use o alias minúsculo da empresa do grupo: realmak, aforca, nortfort, una, sublime ou alfa (ou `todas` em `cerebro_buscar_entidades`; nunca `brain`).
  Se a pessoa tiver apenas 1 empresa liberada em `cerebro_empresas`, pode usá-la. Se houver mais de uma e a
  pergunta ou o card não especificar qual empresa consultar ou atualizar, pergunte antes de consultar ou enviar
  (ou consulte todas as empresas liberadas quando a pergunta for sobre o grupo).
- Pergunta sobre "o grupo" ou "todas as empresas": consulte cada empresa liberada (ou use `empresa="todas"` onde permitido) e separe a resposta por empresa.
- Diga sempre de que empresa veio cada resultado.
- Sem acesso a uma empresa: diga isso. Não use outra empresa no lugar.
- Apelidos de documentos que não aparecem no texto oficial: ao buscar pelo apelido, busque também pelo título oficial:
  - cartão CNPJ -> "comprovante de inscrição e de situação cadastral"
  - CND federal / conjunta -> "certidão negativa de débitos relativos aos tributos federais"
  - CRF / FGTS -> "certificado de regularidade do fgts"
  - CNDT / trabalhista -> "certidão negativa de débitos trabalhistas"
- Para enviar documento ou pasta ao acervo do Cérebro v2, use sempre `cerebro_enviar` — nunca copie arquivos à mão para pastas ou compartilhamentos, e nunca apague nem mova documentos existentes.
  - Coloque em `comentario` o que a pessoa disse sobre o arquivo ou pasta.
  - Até 1 MB de arquivo único: envie direto (`conteudo_base64` ou `conteudo_texto`). Maior que 1 MB: chame sem conteúdo e execute o `comando` (`curl --upload-file`). Pasta / vários arquivos: passe a lista em `nomes` numa única chamada e rode o `comando` único devolvido.
  - Para atualizar documento existente (ex.: cartão CNPJ novo, certidão renovada): localize o antigo pelas ferramentas v2, pegue `substitui_sha256` e envie com `acao="substituir"`.
  - Informe à pessoa o estado devolvido e acompanhe o processamento (`recebido` -> `organizado`/`revisao`/`recusado`) com `cerebro_envios`.
- Comentários e anotações em documentos existentes (camada humana do v2):
  - Use `cerebro_comentarios(empresa, documento ou sha256)` para conferir todas as anotações registradas (inclusive migradas do cérebro antigo).
  - Para anotar um documento, use `cerebro_comentar(empresa, texto, documento ou sha256)` — prefira `documento` (`doc-…`) para evitar `409 documento_ambiguo` em arquivos divididos em partes. Não existe mais `caminho`.
- Em HTTP 5xx ou timeout do cérebro, aguarde e tente de novo. Se persistir, tente outra ferramenta v2 complementar e registre a limitação.
- Em HTTP 400, ajuste os argumentos conforme a mensagem antes de reenviar.
- Nº de CAT, atestado ou contrato encontrado como pista: faça busca dirigida pelo identificador e confira o original com `cerebro_provar`.
"""


def build_cerebro_server() -> FastMCP:
    mcp = FastMCP("cerebro")
    ro: dict[str, Any] = {"readOnlyHint": True, "openWorldHint": False}
    mcp.tool(cerebro_empresas, tags={"cerebro", "cerebro_v2"}, annotations=ro)
    from .v2 import registrar

    registrar(mcp)
    return mcp
