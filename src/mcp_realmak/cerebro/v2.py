"""Ferramentas do cérebro v2 (MCP_CEREBRO_MODO=v2). Contrato do Brain: POST /v2/cerebro/texto/buscar (1.2).

A empresa é sempre um argumento obrigatório, sem valor padrão. Quem decide o que a chave enxerga (cérebro,
empresa, documento útil) é o Brain; o MCP só repassa a chave de quem chamou e nunca escolhe outra empresa.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from ..capping import dumps
from ..config import load_settings
from .client import GaleedApiError, GaleedClient
from .tools import explicar_erro, request_access

COMO_PROVAR = "Para provar um documento e abrir o original: cerebro_provar(documento, consulta)."


def client_v2() -> GaleedClient:
    """Cliente do /v2 com a chave de quem chamou (bot) ou a chave de serviço do v2 agindo em nome da pessoa (login)."""
    settings = load_settings()
    if not settings.galeed_configured:
        raise ToolError("Cérebro: o servidor não tem GALEED_API_URL configurado.")
    access = request_access()
    email = (access.claims or {}).get("email") or ""
    if email:
        if not settings.galeed_v2_service_key:
            raise ToolError("Cérebro v2: o servidor não tem chave de serviço do v2 para agir em nome de pessoas. Use uma chave do cérebro.")
        return GaleedClient(settings.galeed_v2_url, settings.galeed_v2_service_key, settings.galeed_timeout_s, None, email)
    return GaleedClient(settings.galeed_v2_url, access.token, settings.galeed_timeout_s)


def explicar_erro_v2(exc: Exception) -> str:
    """Erros do contrato v2 (campo `codigo`); o que não for dele cai na explicação comum."""
    if isinstance(exc, GaleedApiError) and exc.codigo:
        corpo = exc.body or str(exc)
        match exc.codigo:
            case "empresa_obrigatoria":
                return "Cérebro v2: informe a empresa. Não existe empresa padrão: pergunte à pessoa se não souber."
            case "empresa_invalida":
                return f"Cérebro v2: empresa desconhecida ({corpo}). Use o nome, o slug ou o CNPJ de uma empresa do Acervo."
            case "parametro_obrigatorio":
                return f"Cérebro v2: falta um parâmetro obrigatório ({corpo}). A busca por texto exige `consulta`."
            case "filtro_invalido" | "data_invalida" | "parametro_invalido" | "cerebro_invalido" | "corpo_invalido" | "parametro_repetido":
                return f"Cérebro v2: pedido inválido ({exc.codigo}): {corpo}. Ajuste os argumentos e tente de novo."
            case "restrito_sem_acesso":
                return "Cérebro v2: você não tem acesso ao cérebro Restrito. Não há como saber se existem documentos lá."
            case "empresa_sem_acesso":
                return "Cérebro v2: você não tem acesso a esta empresa. Diga isso à pessoa; não consulte outra empresa no lugar."
            case "acervo_sem_acesso":
                return "Cérebro v2: você não tem acesso ao cérebro Acervo."
    return explicar_erro(exc)


def avisos_da_busca(resposta: dict[str, Any]) -> list[str]:
    avisos: list[str] = []
    interp = resposta.get("interpretacao") if isinstance(resposta.get("interpretacao"), dict) else {}
    total = resposta.get("total")
    if interp.get("limitada"):
        avisos.append(
            "Consulta limitada: havia páginas demais para pontuar todas; só as de melhor relevância foram vistas e "
            "pode haver mais. Refine com mais termos, uma \"frase exata\" ou os filtros tipo, situacao e validade_em."
        )
    if interp.get("modo") == "qualquer":
        avisos.append(
            "Nenhuma página tem todas as palavras: os resultados trazem ao menos uma delas. "
            "Confirme no trecho se atende ao que a pessoa quer."
        )
    if total == 0:
        avisos.append(
            "Nada encontrado. O erro de digitação não é corrigido: confira a grafia, tente só parte da palavra "
            "ou o número sem pontuação. Documentos descartados ou sem análise vigente não entram na busca."
        )
    elif isinstance(total, int):
        mostrados = int(resposta.get("deslocamento") or 0) + len(resposta.get("resultados") or [])
        if total > mostrados:
            avisos.append(f"Há {total} documentos; mostrando até o {mostrados}º. Use `deslocamento` para ver os seguintes.")
    return avisos


def resumir_resposta(resposta: Any) -> dict[str, Any]:
    """Avisos primeiro (sobrevivem ao corte de respostas grandes); tira só os deslocamentos de realce, que são da tela."""
    if not isinstance(resposta, dict):
        return {"resultado": resposta, "como_provar": COMO_PROVAR}
    resultados = resposta.get("resultados")
    if isinstance(resultados, list):
        resposta = {
            **resposta,
            "resultados": [
                {
                    **r,
                    "paginas": [{k: v for k, v in p.items() if k != "realces"} if isinstance(p, dict) else p
                                for p in r.get("paginas") or []],
                }
                if isinstance(r, dict)
                else r
                for r in resultados
            ],
        }
    return {"avisos": avisos_da_busca(resposta), "como_provar": COMO_PROVAR, **resposta}


async def cerebro_buscar_texto(
    empresa: Annotated[str, Field(min_length=1, description="Obrigatória, sem empresa padrão: nome, slug ou CNPJ da empresa do Acervo (REALMAK, AFORCA, NORTFORT, SUBLIME, UNA, ALFA). Só traz documentos dessa empresa.")],
    consulta: Annotated[str, Field(min_length=1, max_length=500, description="Obrigatória, até 500 caracteres. Palavras (todas na mesma página; sem diferenciar maiúscula, acento nem flexão), \"frase exata entre aspas\", parte de palavra (climatiz, coil) ou número/identificador com ou sem pontuação (22333444000181, 22.333.444/0001-81, CAT 1234/2025).")],
    cerebro: Annotated[Literal["acervo", "restrito"] | None, Field(description="acervo (padrão) ou restrito (só quem tem acesso a ele).")] = None,
    tipo: Annotated[str | None, Field(description="Filtra o tipo do documento (atestado, certidao, contrato...), como em cerebro_buscar_fichas. Aplicado antes do texto.")] = None,
    situacao: Annotated[str | None, Field(description="Estado de hoje: `valor` (qualquer eixo) ou `eixo:valor` (versao, validade, ciclo).")] = None,
    validade_em: Annotated[str | None, Field(description="AAAA-MM-DD: só documentos válidos nessa data.")] = None,
    limite: Annotated[int | None, Field(ge=1, le=100, description="Documentos por resposta, 1 a 100 (padrão 20).")] = None,
    deslocamento: Annotated[int | None, Field(ge=0, description="Documentos a pular, para paginar (de 0 em diante).")] = None,
    paginas_por_documento: Annotated[int | None, Field(ge=1, le=10, description="Páginas devolvidas por documento, 1 a 10 (padrão 3).")] = None,
) -> str:
    """Busca qualquer palavra, frase, parte de palavra ou número no TEXTO de todos os documentos úteis do cérebro v2 de uma empresa, em ordem de relevância e agrupada por documento. Acha a palavra com flexão e sem diferenciar maiúscula nem acento ("climatizadas" acha "climatização"), "frase exata entre aspas", parte de palavra (climatiz, coil), número e identificador com ou sem pontuação (CNPJ, CAT, nº de contrato; fan-coil e fancoil se acham). Com várias palavras, todas têm de estar na MESMA página; se nenhuma página tiver todas, devolve as que têm alguma e avisa (interpretacao.modo = qualquer). `empresa` é obrigatória e não há empresa padrão: outra empresa nunca aparece. ERRO DE DIGITAÇÃO NÃO É CORRIGIDO: se não achar, tente parte da palavra ou outra grafia. Documentos descartados, rascunhos, cópias e sem análise vigente não entram. Cada resultado traz a ficha do documento (tipo, serviço, período, estado), a página e o trecho_realcado em markdown (**termo**). Mostre à pessoa a ficha, a página e o trecho; o trecho é só indício: para provar e abrir o original, chame cerebro_provar(documento, consulta). Quando a resposta trouxer `avisos` (consulta limitada, modo qualquer, mais documentos), repasse o que importa. Pagine com limite e deslocamento. Não gasta LLM."""
    corpo: dict[str, Any] = {"empresa": empresa.strip(), "consulta": consulta}
    for chave, valor in (("cerebro", cerebro), ("tipo", tipo), ("situacao", situacao), ("validade_em", validade_em),
                         ("limite", limite), ("deslocamento", deslocamento),
                         ("paginas_por_documento", paginas_por_documento)):
        if valor is not None and valor != "":
            corpo[chave] = valor
    try:
        resposta = await client_v2().buscar_texto(corpo)
    except GaleedApiError as exc:
        raise ToolError(explicar_erro_v2(exc)) from None
    return dumps(resumir_resposta(resposta))


V2_INSTRUCOES = """Cérebro v2 (MCP_CEREBRO_MODO=v2):
- cerebro_buscar_texto(empresa, consulta, ...): busca por palavra, frase, parte de palavra ou número no texto de todos os documentos úteis de UMA empresa. A empresa é obrigatória e não tem valor padrão: pergunte se não souber. Erro de digitação não é corrigido. Mostre ficha, página e trecho; para provar, cerebro_provar(documento, consulta). Repasse os `avisos` (consulta limitada, modo qualquer)."""


def registrar(mcp: FastMCP) -> None:
    # Tag própria: a visibilidade do v1 (empresas liberadas no gateway /v1) não vale para o v2, cujo acesso o Brain decide na chamada.
    mcp.tool(cerebro_buscar_texto, tags={"cerebro_v2"}, annotations={"readOnlyHint": True, "openWorldHint": False})
