"""Ferramentas do cérebro v2 (contrato do Brain: 1.9).

A empresa é sempre um argumento obrigatório, sem valor padrão. Quem decide o que a chave enxerga (áreas,
sensibilidade, empresa, documento útil e permissão de escrita) é o Brain; o MCP só repassa a chave de quem
chamou (ou `GALEED_V2_SERVICE_KEY` + `X-Galeed-Act-As`) e nunca escolhe outra empresa.
"""

from __future__ import annotations

import base64
import binascii
import json
import shlex
from collections.abc import Awaitable
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from ..capping import dumps
from ..config import load_settings
from ..licitacao import arquivos
from .client import CONTEXTO_ENVIO_MAX_BYTES, GaleedApiError, GaleedClient
from .habilitacao import formatar_habilitacao
from .tools import explicar_erro, request_access

AcaoEnvio = Literal["enviar", "substituir"]
LIMITE_DIRETO = 1024 * 1024  # 1 MB direto; acima disso, link assinado de upload
LIMITE_ARQUIVOS_PASTA = 100

COMO_PROVAR = "Para provar um documento e abrir o original: cerebro_provar(empresa, documento, consulta)."

EMPRESA_V2_DESC = (
    "Obrigatória, sem empresa padrão: nome, slug ou CNPJ de uma das empresas do Acervo "
    "(REALMAK, AFORCA, NORTFORT, SUBLIME, UNA, ALFA). Só traz documentos dessa empresa."
)
EMPRESA_ENTIDADES_V2_DESC = (
    "Obrigatória, sem empresa padrão: nome, slug ou CNPJ de uma das empresas do Acervo "
    "(REALMAK, AFORCA, NORTFORT, SUBLIME, UNA, ALFA), ou 'todas' para consultar todas as empresas "
    "às quais quem chamou tem acesso (só esta ferramenta aceita 'todas')."
)
CEREBRO_V2_DESC = (
    "Opcional: só 'acervo' (padrão). O cérebro Restrito não existe mais; "
    "documentos restritos ficam na área financeiro do Acervo."
)
ENTIDADE_V2_DESC = (
    "Obrigatório: id da entidade ('ent-…') ou chave oficial "
    "('cnpj:00.000.000/0001-00', 'uasg:160054', 'registro_conselho:CREA-DF 12345/D', "
    "'rnp:1234567890', 'art:0720230012345', 'cat:CREA-DF 4321/2022', "
    "'contrato:<CNPJ>|<número>', 'cpf:<11 dígitos>')."
)


def client_v2(*, timeout: float | None = None) -> GaleedClient:
    """Cliente do /v2 com a chave de quem chamou (bot) ou a chave de serviço do v2 agindo em nome da pessoa (login)."""
    settings = load_settings()
    if not settings.galeed_configured:
        raise ToolError("Cérebro: o servidor não tem GALEED_API_URL configurado.")
    access = request_access()
    email = (access.claims or {}).get("email") or ""
    prazo = settings.galeed_timeout_s if timeout is None else timeout
    if email:
        if not settings.galeed_v2_service_key:
            raise ToolError("Cérebro v2: o servidor não tem chave de serviço do v2 para agir em nome de pessoas. Use uma chave do cérebro.")
        return GaleedClient(settings.galeed_v2_url, settings.galeed_v2_service_key, prazo, None, email)
    return GaleedClient(settings.galeed_v2_url, access.token, prazo)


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
                return (
                    f"Cérebro v2: falta um parâmetro obrigatório ({corpo}). "
                    "Confira os argumentos exigidos pela ferramenta (como data, documento, entidade, sha256 ou consulta)."
                )
            case "filtro_invalido" | "data_invalida" | "parametro_invalido" | "cerebro_invalido" | "corpo_invalido" | "parametro_repetido":
                return f"Cérebro v2: pedido inválido ({exc.codigo}): {corpo}. Ajuste os argumentos e tente de novo."
            case "nome_invalido":
                return f"Cérebro v2: nome de arquivo inválido (nome_invalido): {corpo}. Use um nome válido sem começar com '_'."
            case "contexto_invalido":
                return f"Cérebro v2: contexto de envio inválido (contexto_invalido): {corpo}."
            case "arquivo_vazio":
                return "Cérebro v2: arquivo vazio (arquivo_vazio). Envie um arquivo com conteúdo."
            case "envio_interrompido":
                return "Cérebro v2: o envio foi interrompido antes de concluir (envio_interrompido). Tente enviar novamente."
            case "arquivo_grande":
                return f"Cérebro v2: arquivo acima do limite permitido de 100 MB (arquivo_grande): {corpo}."
            case "tipo_proibido":
                return f"Cérebro v2: tipo de arquivo não permitido no acervo (tipo_proibido): {corpo}."
            case "envio_indisponivel":
                return f"Cérebro v2: serviço de envio temporariamente indisponível (envio_indisponivel): {corpo}. Tente de novo em instantes."
            case "envio_nao_encontrado":
                return f"Cérebro v2: envio não encontrado nesta empresa (envio_nao_encontrado): {corpo}."
            case "cerebro_restrito_extinto":
                return (
                    "Cérebro v2: o cérebro Restrito não existe mais. "
                    "Use o Acervo (os documentos restritos ficam na área financeiro, conforme o acesso da pessoa)."
                )
            case "restrito_sem_acesso":
                return "Cérebro v2: você não tem acesso ao cérebro Restrito. Não há como saber se existem documentos lá."
            case "empresa_sem_acesso":
                return "Cérebro v2: você não tem acesso a esta empresa. Diga isso à pessoa; não consulte outra empresa no lugar."
            case "acervo_sem_acesso":
                return "Cérebro v2: você não tem acesso ao cérebro Acervo."
            case "escrita_sem_acesso":
                return "Cérebro v2: você não tem permissão de escrita no Acervo (escrita_sem_acesso). Peça permissão a quem administra o cérebro."
            case "entidade_nao_encontrada":
                return f"Cérebro v2: entidade não encontrada para esta empresa ({corpo}). Confira o id ou a chave oficial e a empresa informada."
            case "documento_nao_encontrado":
                return f"Cérebro v2: documento não encontrado nesta empresa ({corpo}). Confira o identificador do documento e a empresa."
            case "documento_ambiguo":
                return (
                    f"Cérebro v2: este SHA-256 pertence a um arquivo dividido em partes (documento_ambiguo): {corpo}. "
                    "Informe o identificador específico `documento` (doc-…)."
                )
            case "campo_nao_encontrado":
                return (
                    f"Cérebro v2: campo não encontrado na extração deste documento ({corpo}). "
                    "Chame cerebro_provar sem `campo` para ver os campos disponíveis."
                )
    return explicar_erro(exc)


def _montar_parametros(obrigatorios: dict[str, Any], opcionais: tuple[tuple[str, Any], ...]) -> dict[str, Any]:
    dados = dict(obrigatorios)
    for chave, valor in opcionais:
        if valor is not None and valor != "":
            dados[chave] = valor
    return dados


async def _chamar_v2(chamada: Awaitable[Any]) -> Any:
    try:
        return await chamada
    except GaleedApiError as exc:
        raise ToolError(explicar_erro_v2(exc)) from None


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


def _nome_base(caminho: str) -> str:
    limpo = caminho.replace("\\", "/").rsplit("/", 1)[-1].strip()
    if not limpo or limpo in (".", ".."):
        raise ToolError(f"Cérebro v2: nome de arquivo inválido: {caminho!r}.")
    return limpo


def _montar_contexto_envio(
    empresa: str,
    acao: AcaoEnvio,
    comentario: str | None,
    email: str,
    substitui_sha256: str | None,
) -> dict[str, Any]:
    sha = (substitui_sha256 or "").strip()
    if acao == "substituir" and not sha:
        raise ToolError(
            "Cérebro v2: para acao='substituir', informe substitui_sha256 "
            "(obtenha o sha256 do documento antigo com cerebro_provar ou cerebro_buscar_fichas)."
        )
    if sha:
        acao = "substituir"
    contexto: dict[str, Any] = {"origem": "mcp", "empresa": empresa, "acao": acao}
    if comentario and comentario.strip():
        contexto["comentario"] = comentario.strip()
    if email:
        contexto["quem"] = email
    if sha:
        contexto["substitui"] = {"sha256": sha}
    codificado = quote(json.dumps(contexto, ensure_ascii=False, separators=(",", ":")), safe="")
    if len(codificado.encode("ascii")) > CONTEXTO_ENVIO_MAX_BYTES:
        raise ToolError("Cérebro v2: contexto do envio excede o limite de 8 KB. Encurte o comentario.")
    return contexto


async def cerebro_habilitacao(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    data: Annotated[str, Field(min_length=1, description="Data de referência no formato AAAA-MM-DD.")],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
) -> str:
    """Monta a ficha de habilitação de uma empresa do grupo na data de referência (`AAAA-MM-DD`), separada pelos grupos do Acervo (JURIDICO, FISCAL, ECONOMICO, TECNICO, CONTRATOS, ATAS) e listando lacunas explícitas. `empresa` é obrigatória e não há empresa padrão. Campos com status `não verificado` nunca viram `não consta`."""
    params = _montar_parametros(
        {"empresa": empresa.strip(), "data": data.strip()},
        (("cerebro", cerebro),),
    )
    resposta = await _chamar_v2(client_v2().habilitacao(params))
    return formatar_habilitacao(resposta, load_settings().max_result_chars)


async def cerebro_buscar_fichas(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    tipo: Annotated[str | None, Field(description="Tipo do documento (atestado, certidao, contrato, cat, art, aditivo, empenho...).")] = None,
    servico: Annotated[str | None, Field(description="Serviço ou especialidade do documento (ex.: chiller, split).")] = None,
    capacidade_tr_min: Annotated[float | None, Field(ge=0, description="Capacidade mínima em TR para filtrar fichas técnicas/atestados.")] = None,
    consulta: Annotated[str | None, Field(max_length=500, description="Texto livre (palavra, CNPJ, número; até 500 caracteres). Busca só entre as fichas que já passaram nos filtros; casamento exato vem primeiro.")] = None,
    situacao: Annotated[str | None, Field(description="Estado de hoje: `valor` (qualquer eixo) ou `eixo:valor` (eixos versao, validade, ciclo).")] = None,
    validade_em: Annotated[str | None, Field(description="AAAA-MM-DD: só documentos válidos nessa data (emitidos até ela e não vencidos, ou que não vencem).")] = None,
    limite: Annotated[int | None, Field(ge=1, le=200, description="Máximo de fichas devolvidas, inteiro de 1 a 200 (padrão 50); `total` é a contagem antes do limite.")] = None,
) -> str:
    """Busca estruturada nas fichas dos documentos do Acervo de uma empresa do grupo, com filtros por tipo, serviço, capacidade mínima em TR, texto livre nas fichas filtradas, situação e validade em uma data. `empresa` é obrigatória e não há empresa padrão: documentos de outras empresas nunca aparecem."""
    capacidade: int | float | None = (
        int(capacidade_tr_min)
        if capacidade_tr_min is not None and capacidade_tr_min.is_integer()
        else capacidade_tr_min
    )
    corpo = _montar_parametros(
        {"empresa": empresa.strip()},
        (
            ("cerebro", cerebro),
            ("tipo", tipo),
            ("servico", servico),
            ("capacidade_tr_min", capacidade),
            ("consulta", consulta),
            ("situacao", situacao),
            ("validade_em", validade_em),
            ("limite", limite),
        ),
    )
    return dumps(await _chamar_v2(client_v2().buscar_fichas(corpo)))


async def cerebro_provar(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    documento: Annotated[str, Field(min_length=1, description="Identificador do documento (o campo `documento` das fichas ou buscas).")],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    campo: Annotated[str | None, Field(description="Nome de um campo extraído específico para provar; sem ele, devolve todos os campos do documento.")] = None,
    consulta: Annotated[str | None, Field(description="Texto a procurar nas páginas deste documento: devolve `paginas_encontradas` (frase literal primeiro, depois por palavra).")] = None,
) -> str:
    """Prova os campos extraídos de um documento específico do Acervo de uma empresa do grupo, retornando página, trecho literal, status de conferência, campos não verificados, referência do original e, quando informada `consulta`, as páginas encontradas no documento. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros(
        {"empresa": empresa.strip(), "documento": documento.strip()},
        (("cerebro", cerebro), ("campo", campo), ("consulta", consulta)),
    )
    return dumps(await _chamar_v2(client_v2().provar(params)))


async def cerebro_mapa(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
) -> str:
    """Mostra o mapa de pastas/grupos (JURIDICO, FISCAL, ECONOMICO, TECNICO, CONTRATOS, ATAS) e a quantidade de documentos disponíveis no Acervo para uma empresa do grupo. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros({"empresa": empresa.strip()}, (("cerebro", cerebro),))
    return dumps(await _chamar_v2(client_v2().mapa(params)))


async def cerebro_buscar_texto(
    empresa: Annotated[str, Field(min_length=1, description="Obrigatória, sem empresa padrão: nome, slug ou CNPJ da empresa do Acervo (REALMAK, AFORCA, NORTFORT, SUBLIME, UNA, ALFA). Só traz documentos dessa empresa.")],
    consulta: Annotated[str, Field(min_length=1, max_length=500, description="Obrigatória, até 500 caracteres. Palavras (todas na mesma página; sem diferenciar maiúscula, acento nem flexão), \"frase exata entre aspas\", parte de palavra (climatiz, coil) ou número/identificador com ou sem pontuação (22333444000181, 22.333.444/0001-81, CAT 1234/2025).")],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    tipo: Annotated[str | None, Field(description="Filtra o tipo do documento (atestado, certidao, contrato...), como em cerebro_buscar_fichas. Aplicado antes do texto.")] = None,
    situacao: Annotated[str | None, Field(description="Estado de hoje: `valor` (qualquer eixo) ou `eixo:valor` (versao, validade, ciclo).")] = None,
    validade_em: Annotated[str | None, Field(description="AAAA-MM-DD: só documentos válidos nessa data.")] = None,
    limite: Annotated[int | None, Field(ge=1, le=100, description="Documentos por resposta, 1 a 100 (padrão 20).")] = None,
    deslocamento: Annotated[int | None, Field(ge=0, description="Documentos a pular, para paginar (de 0 em diante).")] = None,
    paginas_por_documento: Annotated[int | None, Field(ge=1, le=10, description="Páginas devolvidas por documento, 1 a 10 (padrão 3).")] = None,
) -> str:
    """Busca qualquer palavra, frase, parte de palavra ou número no TEXTO de todos os documentos úteis do cérebro v2 de uma empresa, em ordem de relevância e agrupada por documento. Acha a palavra com flexão e sem diferenciar maiúscula nem acento ("climatizadas" acha "climatização"), "frase exata entre aspas", parte de palavra (climatiz, coil), número e identificador com ou sem pontuação (CNPJ, CAT, nº de contrato; fan-coil e fancoil se acham). Com várias palavras, todas têm de estar na MESMA página; se nenhuma página tiver todas, devolve as que têm alguma e avisa (interpretacao.modo = qualquer). `empresa` é obrigatória e não há empresa padrão: outra empresa nunca aparece. ERRO DE DIGITAÇÃO NÃO É CORRIGIDO: se não achar, tente parte da palavra ou outra grafia. Documentos descartados, rascunhos, cópias e sem análise vigente não entram. Cada resultado traz a ficha do documento (tipo, serviço, período, estado), a página e o trecho_realcado em markdown (**termo**). Mostre à pessoa a ficha, a página e o trecho; o trecho é só indício: para provar e abrir o original, chame cerebro_provar(documento, consulta). Quando a resposta trouxer `avisos` (consulta limitada, modo qualquer, mais documentos), repasse o que importa. Pagine com limite e deslocamento. Não gasta LLM."""
    corpo = _montar_parametros(
        {"empresa": empresa.strip(), "consulta": consulta},
        (
            ("cerebro", cerebro),
            ("tipo", tipo),
            ("situacao", situacao),
            ("validade_em", validade_em),
            ("limite", limite),
            ("deslocamento", deslocamento),
            ("paginas_por_documento", paginas_por_documento),
        ),
    )
    resposta = await _chamar_v2(client_v2().buscar_texto(corpo))
    return dumps(resumir_resposta(resposta))


async def cerebro_relacoes(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    entidade: Annotated[str, Field(min_length=1, description=ENTIDADE_V2_DESC)],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    data: Annotated[str | None, Field(description="AAAA-MM-DD: considera só documentos em vigor nessa data; sem data, todos os documentos.")] = None,
    papel: Annotated[str | None, Field(description="Só as entidades que aparecem com este papel nos documentos (responsavel_tecnico, contratada, contratante, emissor, orgao, contrato, aditivo, art, cat, proprio, socio, administrador, titular...).")] = None,
) -> str:
    """Lista as entidades relacionadas a uma entidade consultada (organização, pessoa, órgão, contrato, ART, CAT...) nos documentos do Acervo de uma empresa do grupo, com papel, data e trecho de menção. Opcionalmente filtra por data de vigência e papel. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros(
        {"empresa": empresa.strip(), "entidade": entidade.strip()},
        (("cerebro", cerebro), ("data", data), ("papel", papel)),
    )
    return dumps(await _chamar_v2(client_v2().relacoes(params)))


async def cerebro_rt_comprovado(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    entidade: Annotated[str, Field(min_length=1, description=ENTIDADE_V2_DESC)],
    data: Annotated[str, Field(min_length=1, description="Data de referência no formato AAAA-MM-DD para verificar a comprovação do responsável técnico.")],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
) -> str:
    """Verifica o responsável técnico (RT) comprovado de uma entidade na data de referência (`AAAA-MM-DD`) exclusivamente por certidão do conselho que cubra a data (citar não é provar), separando comprovados, certidões analisadas, citados sem comprovação e lacunas. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros(
        {"empresa": empresa.strip(), "entidade": entidade.strip(), "data": data.strip()},
        (("cerebro", cerebro),),
    )
    return dumps(await _chamar_v2(client_v2().rt_comprovado(params)))


async def cerebro_documentos_da_entidade(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    entidade: Annotated[str, Field(min_length=1, description=ENTIDADE_V2_DESC)],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    papel: Annotated[str | None, Field(description="Papel da entidade no documento (os do mapa, mais `titular`).")] = None,
    tipo: Annotated[str | None, Field(description="Tipo do documento (atestado, cat, cao, art, contrato, aditivo...).")] = None,
) -> str:
    """Lista todos os documentos do Acervo de uma empresa do grupo em que uma entidade aparece, com o papel exercido, página e trecho da menção, filtrável por papel e tipo de documento. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros(
        {"empresa": empresa.strip(), "entidade": entidade.strip()},
        (("cerebro", cerebro), ("papel", papel), ("tipo", tipo)),
    )
    return dumps(await _chamar_v2(client_v2().documentos_da_entidade(params)))


async def cerebro_documentos_ligados(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    documento: Annotated[str, Field(min_length=1, description="Identificador do documento (o campo `documento` das fichas).")],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    tipo: Annotated[str | None, Field(description="Tipo dos documentos ligados a retornar (ex.: atestado, para achar os atestados ligados a uma CAT).")] = None,
) -> str:
    """Encontra os documentos do Acervo de uma empresa do grupo ligados a um documento pelas mesmas chaves compartilhadas (ART, CAT, contrato ou ata), opcionalmente filtrados por tipo. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros(
        {"empresa": empresa.strip(), "documento": documento.strip()},
        (("cerebro", cerebro), ("tipo", tipo)),
    )
    return dumps(await _chamar_v2(client_v2().documentos_ligados(params)))


async def cerebro_buscar_entidades(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_ENTIDADES_V2_DESC)],
    cerebro: Annotated[Literal["acervo"] | None, Field(description=CEREBRO_V2_DESC)] = None,
    tipo: Annotated[str | None, Field(description="Tipo da entidade: pessoa, organizacao, contrato, ata ou registro_tecnico (empresa e orgao valem como organizacao; sem tipo, traz todos).")] = None,
    papel: Annotated[str | None, Field(description="Papel do modelo (titular, responsavel_tecnico, socio, administrador, contratante, contratada, emissor, orgao, contrato, aditivo, citado, art, art_principal, cat, ata, proprio, anterior, mencao) ou papel de busca: funcionario/vinculo (pessoa com titular, responsavel_tecnico, socio ou administrador), rt (responsavel_tecnico), representante (socio ou administrador). 'preposto' não é um papel válido (retorna 400).")] = None,
    consulta: Annotated[str | None, Field(max_length=500, description="Texto livre até 500 caracteres: id ent-…, chave com prefixo (cnpj:, cpf:, registro_conselho:, rnp:), CPF/CNPJ só com números, registro CREA/CAU/RNP (em qualquer grafia ou só o número com 4+ dígitos) ou nome (todas as palavras, sem acento nem caixa).")] = None,
    limite: Annotated[int | None, Field(ge=1, le=100, description="Máximo de entidades devolvidas, inteiro de 1 a 100 (padrão 20); `total` é a contagem antes do limite.")] = None,
    deslocamento: Annotated[int | None, Field(ge=0, description="Entidades a pular para paginar (de 0 em diante; padrão 0).")] = None,
) -> str:
    """Lista ou busca pessoas (funcionários, RTs, sócios, administradores), organizações (órgãos e empresas), contratos, atas e registros técnicos no Acervo do Cérebro v2, ordenados por `n_documentos` decrescente. `empresa` é obrigatória e não há empresa padrão; aceita `'todas'` para consultar todas as empresas liberadas a quem chamou. Devolve id canônico (`entidade`), `tipo`, `slug`, `nome`, `papeis`, `registros_profissionais`, `chaves` (nunca CPF), `n_documentos` e `empresas`. Use o id `entidade` obtido em `cerebro_relacoes`, `cerebro_documentos_da_entidade` e `cerebro_rt_comprovado`."""
    params = _montar_parametros(
        {"empresa": empresa.strip()},
        (
            ("cerebro", cerebro),
            ("tipo", tipo.strip() if tipo is not None else None),
            ("papel", papel.strip() if papel is not None else None),
            ("consulta", consulta.strip() if consulta is not None else None),
            ("limite", limite),
            ("deslocamento", deslocamento),
        ),
    )
    return dumps(await _chamar_v2(client_v2().buscar_entidades(params)))


async def cerebro_enviar(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    nome: Annotated[str | None, Field(description="Nome de um arquivo único com extensão (ex.: Empresa_CNPJ_2026-12-05.pdf). Não comece com '_'. Para enviar vários arquivos de uma pasta numa chamada, use 'nomes'.")] = None,
    nomes: Annotated[list[str] | None, Field(min_length=1, max_length=LIMITE_ARQUIVOS_PASTA, description="Lista de arquivos (ou caminhos locais de uma pasta) para enviar em lote numa chamada. Devolve um link assinado por arquivo e um comando único de envio.")] = None,
    conteudo_texto: Annotated[str | None, Field(description="Conteúdo de texto UTF-8 de um arquivo único, até 1 MB. Não use com 'nomes'.")] = None,
    conteudo_base64: Annotated[str | None, Field(description="Conteúdo binário em base64 de um arquivo único, até 1 MB. Para arquivo maior que 1 MB, omita o conteúdo para receber o link assinado de envio (curl --upload-file).")] = None,
    comentario: Annotated[str | None, Field(max_length=2000, description="O que a pessoa disse sobre o arquivo ou pasta (finalidade, data, o que atualiza).")] = None,
    acao: Annotated[AcaoEnvio, Field(description="'enviar' para documento novo ou 'substituir' para atualizar documento existente no acervo (informe substitui_sha256 do documento antigo).")] = "enviar",
    substitui_sha256: Annotated[str | None, Field(description="SHA-256 (64 hex) do documento antigo a substituir (obtido em cerebro_provar ou cerebro_buscar_fichas). Obrigatório quando acao='substituir'.")] = None,
) -> str:
    """Envia um arquivo ou uma pasta (vários arquivos) para `ENTRADA/<EMPRESA>/` no Acervo do Cérebro v2, onde a entrada automática classifica e move o documento (nunca apaga nem sobrescreve arquivos existentes). Até 1 MB de arquivo único vai direto em `conteudo_texto` ou `conteudo_base64`; arquivo maior (até 100 MB) ou pasta (`nomes`) devolve links assinados de uso único (15 minutos) e comando `curl --upload-file`. Exige permissão de escrita (`canIngest`) no Acervo. Depois, acompanhe o andamento (`recebido` → `organizado`/`revisao`/`recusado`) com `cerebro_envios`."""
    if bool(nome) == bool(nomes):
        raise ToolError("Cérebro v2: informe 'nome' (arquivo único) ou 'nomes' (lista de arquivos de uma pasta), não os dois.")
    if conteudo_texto is not None and conteudo_base64 is not None:
        raise ToolError("Cérebro v2: informe conteudo_texto ou conteudo_base64, não os dois.")
    if nomes and (conteudo_texto is not None or conteudo_base64 is not None):
        raise ToolError("Cérebro v2: para enviar vários arquivos ('nomes'), não envie conteúdo direto; use os links assinados devolvidos.")

    empresa_limpa = empresa.strip()
    access = request_access()
    email = str((access.claims or {}).get("email") or "")
    settings = load_settings()
    if not settings.galeed_configured:
        raise ToolError("Cérebro: o servidor não tem GALEED_API_URL configurado.")
    contexto = _montar_contexto_envio(empresa_limpa, acao, comentario, email, substitui_sha256)

    if nomes:
        if not email or not arquivos.links_disponiveis(settings) or not settings.galeed_v2_service_key:
            raise ToolError("Cérebro v2: envio por link exige login de pessoa (OAuth), chave de serviço do v2 e URL pública configurada neste servidor.")
        envios: list[dict[str, Any]] = []
        comandos: list[str] = []
        for caminho_local in nomes:
            nome_arquivo = _nome_base(caminho_local)
            dados = {"t": "cerebro_enviar", "e": email, "m": empresa_limpa, "n": nome_arquivo, "c": contexto}
            link_info = arquivos.link(settings, "cerebro-envio/", dados)
            cmd = f"curl -fsS --upload-file {shlex.quote(caminho_local)} {shlex.quote(link_info['url'])}"
            envios.append({"caminho": caminho_local, "nome": nome_arquivo, **link_info, "comando": cmd})
            comandos.append(cmd)
        return dumps(
            {
                "empresa": empresa_limpa,
                "total": len(envios),
                "envios": envios,
                "comando": " && ".join(comandos),
                "expira_em": envios[0]["expira_em"],
                "limite_mb": max(settings.arquivo_max_bytes, arquivos.CEREBRO_ENVIO_MAX_BYTES) // (1024 * 1024),
            }
        )

    assert nome is not None
    nome_arquivo = _nome_base(nome)
    if conteudo_texto is None and conteudo_base64 is None:
        if not email or not arquivos.links_disponiveis(settings) or not settings.galeed_v2_service_key:
            raise ToolError("Cérebro v2: envio por link exige login de pessoa (OAuth), chave de serviço do v2 e URL pública configurada neste servidor.")
        dados = {"t": "cerebro_enviar", "e": email, "m": empresa_limpa, "n": nome_arquivo, "c": contexto}
        link_info = arquivos.link(settings, "cerebro-envio/", dados)
        return dumps(
            {
                "empresa": empresa_limpa,
                "nome": nome_arquivo,
                **link_info,
                "comando": f"curl -fsS --upload-file {shlex.quote(nome)} {shlex.quote(link_info['url'])}",
                "limite_mb": max(settings.arquivo_max_bytes, arquivos.CEREBRO_ENVIO_MAX_BYTES) // (1024 * 1024),
            }
        )

    if conteudo_texto is not None:
        conteudo = conteudo_texto.encode("utf-8")
        content_type = "text/plain; charset=utf-8"
    else:
        try:
            conteudo = base64.b64decode(conteudo_base64 or "", validate=True)
        except (binascii.Error, ValueError):
            raise ToolError("Cérebro v2: conteudo_base64 inválido.") from None
        content_type = "application/octet-stream"
    if not conteudo:
        raise ToolError("Cérebro v2: arquivo vazio.")
    if len(conteudo) > LIMITE_DIRETO:
        raise ToolError("Cérebro v2: acima de 1 MB direto na chamada. Chame sem conteúdo para receber o link de envio.")

    client = client_v2(timeout=max(settings.galeed_timeout_s, 120.0))
    status, resp = await _chamar_v2(
        client.enviar_v2(empresa_limpa, nome_arquivo, conteudo, contexto=contexto, content_type=content_type)
    )
    if isinstance(resp, dict):
        corpo = {"http_status": status, **resp}
        if "repetido" not in corpo and not corpo.get("ja_no_acervo"):
            corpo["repetido"] = status == 200
    else:
        corpo = {"empresa": empresa_limpa, "http_status": status, "repetido": status == 200, "resultado": resp}
    return dumps(corpo)


async def cerebro_envios(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    limite: Annotated[int | None, Field(ge=1, le=200, description="Máximo de envios recentes a retornar (1–200, padrão 50).")] = None,
    sha256: Annotated[str | None, Field(description="Filtra pelo SHA-256 (64 hex) do arquivo enviado.")] = None,
    envio_id: Annotated[str | None, Field(description="Filtra pelo UUID do envio devolvido por cerebro_enviar (`envio.id`).")] = None,
) -> str:
    """Consulta o andamento dos envios ao Acervo do Cérebro v2 para uma empresa (`recebido`, `organizado`, `revisao`, `recusado`, com destino, motivo e id `documento`). Use após `cerebro_enviar` para acompanhar o processamento na entrada automática. `empresa` é obrigatória e não há empresa padrão."""
    params = _montar_parametros(
        {"empresa": empresa.strip()},
        (
            ("id", envio_id.strip() if envio_id is not None else None),
            ("sha256", sha256.strip() if sha256 is not None else None),
            ("limite", limite),
        ),
    )
    return dumps(await _chamar_v2(client_v2().envios_v2(params)))


async def cerebro_comentar(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    texto: Annotated[str, Field(min_length=1, max_length=4000, description="Texto do comentário/anotação a registrar na camada humana do documento (1 a 4000 caracteres).")],
    documento: Annotated[str | None, Field(description="Identificador do documento (`doc-…`, preferível; evita erro 409 em arquivos divididos em partes).")] = None,
    sha256: Annotated[str | None, Field(description="SHA-256 (64 hex) do arquivo no Acervo, quando não tiver o `documento`. Em arquivo com partes, retorna 409 documento_ambiguo.")] = None,
) -> str:
    """Registra um comentário/anotação na camada humana do Cérebro v2 para um documento existente da empresa (só acréscimo; não edita nem apaga). Informe `documento` (preferível) ou `sha256` (não existe mais `caminho`). Exige permissão de escrita (`canIngest`) no Acervo. `empresa` é obrigatória e não há empresa padrão."""
    texto_limpo = texto.strip()
    doc = (documento or "").strip() or None
    sha = (sha256 or "").strip() or None
    if not texto_limpo:
        raise ToolError("Cérebro v2: informe o texto do comentário.")
    if bool(doc) == bool(sha):
        raise ToolError("Cérebro v2: informe 'documento' (doc-…) ou 'sha256' do documento a comentar, não os dois.")
    corpo = _montar_parametros(
        {"empresa": empresa.strip(), "texto": texto_limpo},
        (("documento", doc), ("sha256", sha)),
    )
    return dumps(await _chamar_v2(client_v2().comentar_v2(corpo)))


async def cerebro_comentarios(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    documento: Annotated[str | None, Field(description="Identificador do documento (`doc-…`).")] = None,
    sha256: Annotated[str | None, Field(description="SHA-256 (64 hex) do arquivo no Acervo (junta comentários de todas as partes do arquivo).")] = None,
) -> str:
    """Lista os comentários registrados na camada humana do Cérebro v2 para um documento da empresa (do mais antigo ao mais novo, incluindo os migrados do cérebro antigo). Informe `documento` ou `sha256`. Exige só leitura. `empresa` é obrigatória e não há empresa padrão."""
    doc = (documento or "").strip() or None
    sha = (sha256 or "").strip() or None
    if bool(doc) == bool(sha):
        raise ToolError("Cérebro v2: informe 'documento' (doc-…) ou 'sha256' do documento, não os dois.")
    params = _montar_parametros(
        {"empresa": empresa.strip()},
        (("documento", doc), ("sha256", sha)),
    )
    return dumps(await _chamar_v2(client_v2().comentarios_v2(params)))


async def cerebro_ficha(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    data: Annotated[str | None, Field(description="Data de referência AAAA-MM-DD (padrão hoje): a validade das certidões e dos registros é calculada nela.")] = None,
    secao: Annotated[Literal["atestados", "tecnico", "financeiro", "certidoes", "juridico"] | None, Field(description="Só uma seção da ficha (padrão: todas).")] = None,
    servico: Annotated[str | None, Field(description="Atestados cujo objeto ou itens contêm o texto (ex.: 'btu', 'câmara frigorífica') ou o tipo (ex.: 'ar_condicionado', 'chiller', 'gerador').")] = None,
    documento: Annotated[str | None, Field(description="`doc-…` de um atestado: devolve todos os itens dele (quantidade, unidade, capacidade, página).")] = None,
    limite: Annotated[int | None, Field(ge=1, le=100, description="Atestados e acervo por página (1 a 100, padrão 20).")] = None,
    deslocamento: Annotated[int | None, Field(ge=0, description="Paginação dos atestados e do acervo.")] = None,
    detalhe: Annotated[bool | None, Field(description="Traz todos os itens de cada atestado da página (use com `servico`): entrada da conta de quantidade e percentual por tipo.")] = None,
) -> str:
    """Ficha de habilitação da empresa no Cérebro: o que ela TEM, já medido, com documento e página de cada dado. Atestados com QUANTIDADE por tipo e capacidade (`quantidades`, `maior_quantidade_por_tipo`, `quantidade_status` e o motivo quando não há quantidade impressa), responsáveis técnicos e registro no conselho, balanço por exercício com LC/SG/LG, certidões com validade na data, contrato social e sócios. Documento novo entra sozinho; certidão vencida muda de situação pela `data`. Dado `não verificado` nunca vira número nem 'não consta'."""
    params = _montar_parametros(
        {"empresa": empresa.strip()},
        (
            ("data", data.strip() if data else None),
            ("secao", secao),
            ("servico", servico.strip() if servico else None),
            ("documento", documento.strip() if documento else None),
            ("limite", limite),
            ("deslocamento", deslocamento),
            ("detalhe", 1 if detalhe else None),
        ),
    )
    return dumps(await _chamar_v2(client_v2().ficha(params)))


async def cerebro_gravar_ficha(
    empresa: Annotated[str, Field(min_length=1, description=EMPRESA_V2_DESC)],
    documento: Annotated[str, Field(min_length=1, description="`doc-…` do documento onde o dado foi lido.")],
    pagina: Annotated[int | None, Field(ge=1, description="Página do documento onde o dado está (obrigatória, menos com `sem_quantidade_motivo`).")] = None,
    trecho: Annotated[str | None, Field(max_length=1500, description="Cópia LITERAL de 3 a 1500 caracteres da página, com o número gravado como impresso. O servidor recusa trecho que não esteja na página ou que não traga o número.")] = None,
    item: Annotated[int | None, Field(ge=0, description="Item de atestado que já existe (número `item` da ficha): preenche a quantidade dele.")] = None,
    descricao: Annotated[str | None, Field(max_length=300, description="Item NOVO do atestado (sem `item`): descrição como impressa.")] = None,
    quantidade: Annotated[float | None, Field(ge=0, description="Quantidade impressa daquele item (03 vira 3).")] = None,
    unidade: Annotated[str | None, Field(max_length=20, description="un (padrão), serv, m², m³, m, h, mês, posto, pontos…")] = None,
    capacidade: Annotated[float | None, Field(ge=0, description="Capacidade unitária impressa no item (ex.: 12000).")] = None,
    capacidade_unidade: Annotated[str | None, Field(max_length=20, description="BTU/h, TR, kVA, kW…")] = None,
    campo: Annotated[str | None, Field(max_length=60, description="Dado avulso permitido: realizavel_longo_prazo, indice_lg, indice_sg, indice_lc (balanço) e capital_social (contrato social).")] = None,
    valor_num: Annotated[float | None, Field(description="Valor numérico do `campo` avulso.")] = None,
    sem_quantidade_motivo: Annotated[str | None, Field(min_length=5, max_length=500, description="O atestado não imprime quantidade: o motivo (substitui o motivo calculado). Não exige página nem trecho.")] = None,
) -> str:
    """Grava na ficha da empresa um dado que a análise leu no original e a ficha não tinha (ex.: a quantidade de um item de atestado), para a próxima licitação já achar pronto. O servidor confere que o `trecho` está literalmente na `pagina` e traz o número; entra como correção da camada humana (origem 'extraído pela IA', autor 'análise'), só acrescenta e vale na hora em `cerebro_ficha`, `cerebro_provar` e na busca. Use `item` (item existente) ou `descricao` (item novo); `campo`+`valor_num` para os dados avulsos; `sem_quantidade_motivo` para registrar por que o atestado não tem quantidade."""
    corpo = _montar_parametros(
        {"empresa": empresa.strip(), "documento": documento.strip()},
        (
            ("pagina", pagina),
            ("trecho", trecho.strip() if trecho else None),
            ("item", item),
            ("descricao", descricao.strip() if descricao else None),
            ("quantidade", quantidade),
            ("unidade", unidade.strip() if unidade else None),
            ("capacidade", capacidade),
            ("capacidade_unidade", capacidade_unidade.strip() if capacidade_unidade else None),
            ("campo", campo.strip() if campo else None),
            ("valor_num", valor_num),
            ("sem_quantidade_motivo", sem_quantidade_motivo.strip() if sem_quantidade_motivo else None),
        ),
    )
    return dumps(await _chamar_v2(client_v2().gravar_ficha(corpo)))


V2_INSTRUCOES = """Cérebro v2 (contrato 1.9):
Toda interação com o cérebro usa exclusivamente `cerebro_empresas` e estas 16 ferramentas v2. Todas exigem `empresa` (sem empresa padrão — pergunte à pessoa se não souber) e consultam/escrevem no Acervo apenas nas empresas permitidas.
- cerebro_buscar_entidades(empresa, tipo?, papel?, consulta?, limite?, deslocamento?): lista ou busca pessoas (funcionários, RTs, sócios, representantes), órgãos, empresas, contratos, atas e registros técnicos. Aceita `empresa="todas"` para o grupo. Para listar funcionários/pessoas/RTs/sócios, comece sempre por aqui (`tipo="pessoa"`, `papel="funcionario"` | `"rt"` | `"representante"`) e depois aprofunde com `cerebro_relacoes` ou `cerebro_documentos_da_entidade` usando o id `entidade`.
- cerebro_mapa(empresa): mostra as pastas/grupos do Acervo (JURIDICO, FISCAL, ECONOMICO, TECNICO, CONTRATOS, ATAS) e a contagem de documentos da empresa.
- cerebro_habilitacao(empresa, data): monta a ficha de habilitação da empresa na data de referência (`AAAA-MM-DD`), por grupo e com lacunas explícitas.
- cerebro_buscar_fichas(empresa, ...): filtra fichas estruturadas por tipo, serviço, capacidade mínima em TR, consulta, situação, validade em data e limite.
- cerebro_buscar_texto(empresa, consulta, ...): busca por palavra, frase, parte de palavra ou número no texto de todos os documentos úteis da empresa. Erro de digitação não é corrigido; mostre ficha, página e trecho e repasse os `avisos`.
- cerebro_provar(empresa, documento, campo?, consulta?): prova campos extraídos de um documento específico com página, trecho literal, conferência, referência do original e busca nas páginas do documento.
- cerebro_relacoes(empresa, entidade, data?, papel?): lista entidades relacionadas a uma entidade (id ou chave oficial) nos documentos da empresa, opcionalmente na data ou por papel.
- cerebro_rt_comprovado(empresa, entidade, data): verifica o responsável técnico comprovado da empresa na data (`AAAA-MM-DD`) apenas por certidão do conselho que cubra a data (citar não é provar).
- cerebro_documentos_da_entidade(empresa, entidade, papel?, tipo?): lista os documentos da empresa em que uma entidade aparece, filtrando por papel ou tipo.
- cerebro_documentos_ligados(empresa, documento, tipo?): encontra documentos ligados a um documento pelas mesmas chaves (ART, CAT, contrato ou ata).
- cerebro_enviar(empresa, nome|nomes, conteudo_texto|conteudo_base64?, comentario?, acao?, substitui_sha256?): envia arquivo ou pasta para `ENTRADA/<EMPRESA>/` no Acervo v2 (nunca apaga nem sobrescreve).
- cerebro_envios(empresa, limite?, sha256?, envio_id?): acompanha o andamento dos envios (`recebido`, `organizado`, `revisao`, `recusado`).
- cerebro_comentar(empresa, texto, documento|sha256): registra comentário na camada humana do documento no Acervo v2 (prefira `documento` `doc-…` para evitar 409 em arquivos divididos em partes).
- cerebro_comentarios(empresa, documento|sha256): lista todos os comentários registrados para o documento no Acervo v2.
- cerebro_ficha(empresa, data?, secao?, servico?, documento?, limite?, deslocamento?, detalhe?): ficha de habilitação da empresa (atestados com quantidade por tipo, técnico, financeiro com índices, certidões com validade, jurídico), com documento e página de cada dado.
- cerebro_gravar_ficha(empresa, documento, pagina, trecho, item|descricao, quantidade, ...): grava na ficha um dado lido no original (trecho literal e número conferidos pelo servidor)."""

FERRAMENTAS_V2_LEITURA = (
    cerebro_habilitacao,
    cerebro_buscar_fichas,
    cerebro_provar,
    cerebro_mapa,
    cerebro_buscar_texto,
    cerebro_relacoes,
    cerebro_rt_comprovado,
    cerebro_documentos_da_entidade,
    cerebro_documentos_ligados,
    cerebro_buscar_entidades,
    cerebro_envios,
    cerebro_comentarios,
    cerebro_ficha,
)

FERRAMENTAS_V2_ESCRITA = (
    cerebro_enviar,
    cerebro_comentar,
    cerebro_gravar_ficha,
)

FERRAMENTAS_V2 = (*FERRAMENTAS_V2_LEITURA, *FERRAMENTAS_V2_ESCRITA)


def registrar(mcp: FastMCP) -> None:
    ro: dict[str, Any] = {"readOnlyHint": True, "openWorldHint": False}
    escrita: dict[str, Any] = {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }
    for ferramenta in FERRAMENTAS_V2_LEITURA:
        mcp.tool(ferramenta, tags={"cerebro", "cerebro_v2"}, annotations=ro)
    for ferramenta in FERRAMENTAS_V2_ESCRITA:
        mcp.tool(ferramenta, tags={"cerebro", "cerebro_v2"}, annotations=escrita)
