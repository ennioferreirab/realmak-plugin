"""Ferramentas do cérebro v2 (MCP_CEREBRO_MODO=v2). Contrato do Brain: 1.8.

A empresa é sempre um argumento obrigatório, sem valor padrão. Quem decide o que a chave enxerga (áreas,
sensibilidade, empresa, documento útil) é o Brain; o MCP só repassa a chave de quem chamou e nunca escolhe outra empresa.
"""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Annotated, Any, Literal

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field

from ..capping import dumps
from ..config import load_settings
from .client import GaleedApiError, GaleedClient
from .tools import explicar_erro, request_access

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
                return (
                    f"Cérebro v2: falta um parâmetro obrigatório ({corpo}). "
                    "Confira os argumentos exigidos pela ferramenta (como data, documento, entidade ou consulta)."
                )
            case "filtro_invalido" | "data_invalida" | "parametro_invalido" | "cerebro_invalido" | "corpo_invalido" | "parametro_repetido":
                return f"Cérebro v2: pedido inválido ({exc.codigo}): {corpo}. Ajuste os argumentos e tente de novo."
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
            case "entidade_nao_encontrada":
                return f"Cérebro v2: entidade não encontrada para esta empresa ({corpo}). Confira o id ou a chave oficial e a empresa informada."
            case "documento_nao_encontrado":
                return f"Cérebro v2: documento não encontrado nesta empresa ({corpo}). Confira o identificador do documento e a empresa."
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
    return dumps(await _chamar_v2(client_v2().habilitacao(params)))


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
    cerebro: Annotated[Literal["acervo", "restrito"] | None, Field(description="acervo (padrão) ou restrito (só quem tem acesso a ele).")] = None,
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
    """Verifica o responsável técnico (RT) comprovado de uma entidade na data de referência (`AAAA-MM-DD`) exclusivamente por certidão do conselho que cubra essa data (citar não é provar), separando comprovados, certidões analisadas, citados sem comprovação e lacunas. `empresa` é obrigatória e não há empresa padrão."""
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


V2_INSTRUCOES = """Cérebro v2 (MCP_CEREBRO_MODO=v2, contrato 1.8):
Toda leitura do cérebro usa exclusivamente estas 10 ferramentas v2 (sem fallback para v1). Todas exigem `empresa` (sem empresa padrão — pergunte à pessoa se não souber) e consultam o Acervo apenas nas empresas permitidas.
- cerebro_buscar_entidades(empresa, tipo?, papel?, consulta?, limite?, deslocamento?): lista ou busca pessoas (funcionários, RTs, sócios, representantes), órgãos, empresas, contratos, atas e registros técnicos. Aceita `empresa="todas"` para o grupo. Para listar funcionários/pessoas/RTs/sócios, comece sempre por aqui (`tipo="pessoa"`, `papel="funcionario"` | `"rt"` | `"representante"`) e depois aprofunde com `cerebro_relacoes` ou `cerebro_documentos_da_entidade` usando o id `entidade`.
- cerebro_mapa(empresa): mostra as pastas/grupos do Acervo (JURIDICO, FISCAL, ECONOMICO, TECNICO, CONTRATOS, ATAS) e a contagem de documentos da empresa.
- cerebro_habilitacao(empresa, data): monta a ficha de habilitação da empresa na data de referência (`AAAA-MM-DD`), por grupo e com lacunas explícitas.
- cerebro_buscar_fichas(empresa, ...): filtra fichas estruturadas por tipo, serviço, capacidade mínima em TR, consulta, situação, validade em data e limite.
- cerebro_buscar_texto(empresa, consulta, ...): busca por palavra, frase, parte de palavra ou número no texto de todos os documentos úteis da empresa. Erro de digitação não é corrigido; mostre ficha, página e trecho e repasse os `avisos`.
- cerebro_provar(empresa, documento, campo?, consulta?): prova campos extraídos de um documento específico com página, trecho literal, conferência, referência do original e busca nas páginas do documento.
- cerebro_relacoes(empresa, entidade, data?, papel?): lista entidades relacionadas a uma entidade (id ou chave oficial) nos documentos da empresa, opcionalmente na data ou por papel.
- cerebro_rt_comprovado(empresa, entidade, data): verifica o responsável técnico comprovado da empresa na data (`AAAA-MM-DD`) apenas por certidão do conselho que cubra a data (citar não é provar).
- cerebro_documentos_da_entidade(empresa, entidade, papel?, tipo?): lista os documentos da empresa em que uma entidade aparece, filtrando por papel ou tipo.
- cerebro_documentos_ligados(empresa, documento, tipo?): encontra documentos ligados a um documento pelas mesmas chaves (ART, CAT, contrato ou ata)."""

FERRAMENTAS_V2 = (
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
)


def registrar(mcp: FastMCP) -> None:
    # Tag própria: a visibilidade do v1 (empresas liberadas no gateway /v1) não vale para o v2, cujo acesso o Brain decide na chamada.
    ro = {"readOnlyHint": True, "openWorldHint": False}
    for ferramenta in FERRAMENTAS_V2:
        mcp.tool(ferramenta, tags={"cerebro_v2"}, annotations=ro)
