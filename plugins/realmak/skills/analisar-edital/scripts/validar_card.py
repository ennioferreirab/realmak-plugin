#!/usr/bin/env python3
"""Confere os campos do card (seções v2) em edital.json, habilitacao.json, tecnica.json, precificacao.json e indice-envio.json.

Uso: python3 validar_card.py <pasta analise/ ou arquivo.json> [...]
     python3 validar_card.py --pendencias <pasta analise/ ou habilitacao.json> [...]
       (pendências a fazer por nível e linhas do card com o agrupamento; sem `nivel`, estima pela régua do contrato)
  Pasta: confere edital.json, habilitacao.json, tecnica.json, precificacao.json e, se existir, ../../montagem-proposta/indice-envio.json.
  Sai com 1 e lista o que corrigir; 0 quando tudo confere. Campos v2 de edital/habilitacao são opcionais.

Regras (CONTRATO.md):
- edital.json: `convocacao` {modo: separada|conjunta, fonte}; `atencao[]` com `situacao` aberto|resolvido,
  `resolucao` (obrigatória quando resolvido) e `destino` {tipo, ref}; sem micro-prazo em `prazos[]`;
  `registro_precos` (quando presente) com `e_registro_precos` booleano, `fonte` com página, `adesao`
  sim|nao|edital_nao_diz (null quando não é registro de preços) e `resumo` curto, por extenso, sem a sigla.
  Com `registro_precos`, o relatório da técnica traz a resposta (manutenção: item "Registro de preços" em
  `leitura_rapida` de `dados-analise.json`; fornecimento: `ident.registro_precos` de `dados-fornecimento.json`).
- edital.json: `cabecalho.portal_sessao.cadastro_previo` {exige, regra, data_limite AAAA-MM-DD ou "", fonte, url_cadastro}
  sempre presente na análise nova com portal identificado; com `exige: true`, também a linha em `prazos[]` (mesma data)
  e o ponto em `atencao[]`. Análise antiga sem o campo segue válida.
- habilitacao.json (empresas[].exigencias[]) e indice-envio.json (itens[]): `depende_lance` booleano; item da
  etapa proposta que carrega preço (proposta ajustada, planilha, anexo com preço) precisa de `depende_lance: true`.
- habilitacao.json, níveis das pendências (empresa que já usa `nivel`): toda pendência a fazer tem `nivel`
  inabilita|atencao|rotina; `rotina` exige `grupo_aviso` certidoes_rotina|declaracoes e nunca cabe a atestado, CAT,
  registro no conselho, ato societário, balanço, capital, credenciamento ou documento de terceiro; `id` não se repete
  na empresa e tem o mesmo `rotulo` em todas as empresas; `pendencias[]` em `{ref}` (ou `{ref: null, texto, nivel}`)
  e `ultima_conferencia.ainda_pendentes_ref` com ids existentes.
- tecnica.json: `tipo` em manutencao|fornecimento; `empresa_avaliada` obrigatória em realmak|aforca|nortfort|una|sublime;
  `arquivos[]` obrigatório listando os HTMLs fixos da skill
  (manutenção: `analise/analise-manutencao.html` e `analise/analise-manutencao-relatorio.html`; fornecimento:
  `analise/analise-fornecimento.html`), com caminho relativo seguro e arquivo existente não vazio no disco;
  `conclusao.ressalvas[]` (strings curtas <= 200; a que vem de uma exigência vai como `{texto, ref}`, uma por
  pendência) e `conclusao.atencao[]` opcional
  com objetos `{titulo (<= 120), o_que_fazer (opcional <= 200), fonte (opcional), ref (opcional, id hab-NNN)}`; `entrega.vigencia`
  (opcional <= 120) e `entrega.vigencia_fonte` (opcional).
  Em `itens[]` (`atende`) e `sla[]` (`viavel`), resposta "nao" ou "verificar" exige `motivo` (<= 160) e
  `o_que_fazer` (<= 200): o card mostra os dois no balão da situação.
- precificacao.json: `empresa_precificada` obrigatória em realmak|aforca|nortfort|una|sublime;
  `arquivos[]` (quando presente) com caminhos relativos seguros e arquivos existentes não vazios no disco;
  `componentes[].resumo` (opcional) até 140 caracteres; `cidades_atendidas` (opcional) com duas ou mais cidades;
  `vigencia_precificacao.linhas` com Vigência e Reajuste (card antigo traz também "Efeito na margem");
  `testes_risco` só em card antigo.
- edital.json: `atencao[].gravidade` em muito_alta|alta|media|baixa; serviço fora do DF é "media" e limite de preço
  inexequível é "baixa"; `cabecalho.uf_execucao` obrigatório; precificacao.json: fora do DF, `equipe_base` "local" (avisos_grupo.py).
"""

from __future__ import annotations

import json
import re
import runpy
import sys
import unicodedata
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from statistics import median

MODOS_CONVOCACAO = ("separada", "conjunta")
SITUACOES_ATENCAO = ("aberto", "resolvido")
GRAVIDADES_ATENCAO = ("muito_alta", "alta", "media", "baixa")
PREFIXO_PROPOSTA_LANCE = "proposta e lance:"
ATENCAO_TITULO_MAX = 80
TIPOS_DESTINO = ("exigencia", "precificacao", "tecnica", "edital", "etapa")
ETAPAS_DESTINO = ("sessao", "proposta", "habilitacao", "contrato")
MARCADOR_HTML_RE = re.compile(r"\{([a-zA-ZÀ-ÿ_][a-zA-ZÀ-ÿ0-9_.-]{0,40})\}")
DADOS_SCRIPT_RE = re.compile(r"\bconst\s+DADOS\s*=\s*")
# Micro-prazo (horas/minutos) não é prazo de etapa: só a data da sessão; o resto é momento.
MICRO_PRAZO_RE = re.compile(
    r"\b\d+\s*(?:h|hs|hr|hrs|horas?|min|minutos?)\b|\b(?:uma|duas|tr[eê]s|quatro|meia)\s+horas?\b",
    re.IGNORECASE,
)
# Documento da etapa proposta que leva o preço final (proposta ajustada, planilha, anexo com preço).
DEPENDE_LANCE_RE = re.compile(
    r"\blance\b|planilha|composi[cç][aã]o de (?:pre[cç]|custo)|proposta de pre[cç]os"
    r"|pre[cç]os? (?:unit|global|final|de refer)|anexos? (?:de|com) pre[cç]o",
    re.IGNORECASE,
)
# Credenciamento / carta de solidariedade / autorização de terceiro não depende do lance mesmo quando cita itens da planilha.
DOCUMENTO_TERCEIRO_RE = re.compile(
    r"credenciamento|carta de solidariedade|autoriza[cç][aã]o (?:do|de) fabricante",
    re.IGNORECASE,
)
# Anti-padrão: mandar descobrir/confirmar a marca com o órgão ou em anexo sem constatar "marca não informada no edital".
MARCA_NAO_PROCURADA_RE = re.compile(
    r"(?:descobrir|identificar)\s+(?:a\s+|o\s+)?(?:marca(?:/modelo)?|fabricante)"
    r"|confirmar\s+(?:a\s+)?marca(?:\s+\w+){0,3}\s+(?:com\s+o\s+[oó]rg[aã]o|junto\s+ao\s+[oó]rg[aã]o)",
    re.IGNORECASE,
)
MARCA_NAO_INFORMADA_RE = re.compile(r"marca\s+n[aã]o\s+informada\s+no\s+edital", re.IGNORECASE)
# Nível das pendências da habilitação (CONTRATO.md): o que tira a empresa, o que pede decisão e a rotina agrupada.
NIVEIS_PENDENCIA = ("inabilita", "atencao", "rotina")
GRUPOS_AVISO = ("certidoes_rotina", "declaracoes")
DECLARACAO_RE = re.compile(r"\bdeclara[cç](?:[aã]o|[oõ]es)\b", re.IGNORECASE)
# O que o edital pede é só uma declaração que a própria empresa assina ("Declaração de que possui ou instalará escritório..."):
# é "só emitir" mesmo que a prova venha depois do contrato. Declaração de fabricante, cliente ou terceiro não entra.
SO_DECLARACAO_RE = re.compile(r"^\s*(?:uma\s+|a\s+)?declara[cç](?:[aã]o|[oõ]es)\b", re.IGNORECASE)
DECLARACAO_DE_TERCEIRO_RE = re.compile(r"fabricante|emitid[ao]|expedid[ao]|fornecid[ao]|cliente|terceiro|seguradora|cart[oó]rio", re.IGNORECASE)


def so_declaracao(edital_pede: object) -> bool:
    texto = str(edital_pede or "")
    return bool(SO_DECLARACAO_RE.search(texto)) and not DECLARACAO_DE_TERCEIRO_RE.search(texto)


# Garantia do contrato (caução, seguro-garantia, fiança) pedida só na assinatura não é habilitação: é "só emitir" (o custo já está no preço).
GARANTIA_CONTRATUAL_RE = re.compile(r"seguro[- ]garantia|garantia\s+(?:de\s+execu[cç][aã]o|contratual|de\s+\d+\s*%)|cau[cç][aã]o|fian[cç]a", re.IGNORECASE)


def so_garantia_na_assinatura(item: dict) -> bool:
    just = item.get("justificativa") if isinstance(item.get("justificativa"), dict) else {}
    texto = " ".join(str(v or "") for v in (item.get("rotulo"), just.get("edital_pede")))
    na_assinatura = item.get("momento") == "contrato" or bool(re.search(r"assinatura", str(item.get("entrega") or ""), re.IGNORECASE))
    return bool(GARANTIA_CONTRATUAL_RE.search(texto)) and na_assinatura


# Nunca é rotina (salvo declaração da própria empresa): o que decide a habilitação ou depende de terceiro.
NUNCA_ROTINA_RE = re.compile(
    r"atestado|\bCATs?\b|\bCAOs?\b|acervo|credenciament|solidariedade|fabricante|autoriza[cç][aã]o"
    r"|\bCREA\b|\bCAU\b|\bCFT\b|\bCRQ\b|\bCRA\b|conselho|ato constitutivo|contrato social|estatuto|ato societ"
    r"|balan[cç]o|\bDRE\b|[ií]ndices? cont|capital|patrim[oô]nio l[ií]quido|licen[cç]a|alvar[aá]|garantia"
    r"|bombeiro|CBM[A-Z]{2}\b|registro profissional|respons[aá]vel t[eé]cnico",
    re.IGNORECASE,
)
SICAF_RE = re.compile(r"\bSICAF\b", re.IGNORECASE)
REF_PENDENCIA_RE = re.compile(r"hab-\d{3}(?:-\d{2})?\Z")
INABILITA_RE = re.compile(r"\binabilit", re.IGNORECASE)
SIGLA_RE = re.compile(r"\b[A-Z][A-Z0-9]{2,}\b")
SIGLAS_COMUNS = {"LTDA", "EPP", "CNPJ", "PNCP", "SICAF", "ATA", "ARP", "DOU", "TR", "ETP", "NBR", "ABNT", "MEI"}
CODIGO_PENDENCIA_RE = re.compile(r"\bhab-\d+(?:-\d+)?\b|\b[HP]-\d+\b", re.IGNORECASE)


def depende_do_lance(item: dict) -> bool:
    """Pela regra: `depende_lance` explícito vale; sem ele, item da etapa proposta com preço no rótulo."""
    if isinstance(item.get("depende_lance"), bool):
        return item["depende_lance"]
    if item.get("etapa_envio") != "proposta":
        return False
    rotulo = str(item.get("rotulo") or item.get("nome") or "")
    if rotulo and DOCUMENTO_TERCEIRO_RE.search(rotulo) and not DEPENDE_LANCE_RE.search(rotulo):
        return False
    texto = " ".join(str(item.get(c) or "") for c in ("rotulo", "exigencia", "nome"))
    return bool(DEPENDE_LANCE_RE.search(texto))


def _checar_marca_nao_procurada(texto_acao: object, contexto: str, origem: str) -> list[str]:
    if not _texto(texto_acao):
        return []
    if MARCA_NAO_PROCURADA_RE.search(str(texto_acao)) and not MARCA_NAO_INFORMADA_RE.search(contexto):
        return [
            f"{origem} manda descobrir/confirmar a marca sem procurar no edital, TR e anexos; "
            "procure no inventário/anexos ou escreva explicitamente 'marca não informada no edital'"
        ]
    return []


def _texto(valor: object) -> bool:
    return isinstance(valor, str) and bool(valor.strip())


ADESAO_VALORES = ("sim", "nao", "edital_nao_diz")
REGISTRO_RESUMO_MAX = 160
PAGINA_RE = re.compile(r"\b(?:p|pp|p[aá]g|p[aá]gina|fl|fls)\.?\s*\d", re.IGNORECASE)
SIGLA_REGISTRO_RE = re.compile(r"\bSRP\b")


def validar_registro_precos(reg: object) -> list[str]:
    """`edital.json.registro_precos`: é registro de preços, adesão à ata e a fonte com página (CONTRATO.md)."""
    if reg is None:
        return []
    if not isinstance(reg, dict):
        return ["registro_precos deve ser um objeto"]
    erros: list[str] = []
    e_registro = reg.get("e_registro_precos")
    if not isinstance(e_registro, bool):
        erros.append("registro_precos.e_registro_precos deve ser true ou false")
    if not _texto(reg.get("fonte")) or not PAGINA_RE.search(reg["fonte"]):
        erros.append("registro_precos.fonte obrigatória com documento, item e página (ex.: 'Edital 1.1 (p. 1)')")
    adesao = reg.get("adesao")
    if e_registro is True:
        if adesao not in ADESAO_VALORES:
            erros.append("registro_precos.adesao deve ser 'sim', 'nao' ou 'edital_nao_diz' em registro de preços")
        elif adesao in ("sim", "nao") and not (_texto(reg.get("adesao_fonte")) and PAGINA_RE.search(reg["adesao_fonte"])):
            erros.append("registro_precos.adesao_fonte obrigatória com item e página quando a adesão é sim ou não")
    elif e_registro is False and adesao is not None:
        erros.append("registro_precos.adesao deve ser null quando não é registro de preços")
    for campo in ("limite_adesao", "vigencia_ata"):
        if _texto(reg.get(campo)) and not _texto(reg.get(f"{campo}_fonte")):
            erros.append(f"registro_precos.{campo}_fonte obrigatória quando {campo} vem preenchido")
    resumo = reg.get("resumo")
    if not _texto(resumo):
        erros.append("registro_precos.resumo obrigatório (uma frase curta para o leitor)")
    else:
        if len(resumo) > REGISTRO_RESUMO_MAX:
            erros.append(f"registro_precos.resumo com mais de {REGISTRO_RESUMO_MAX} caracteres")
        if "registro de preço" not in resumo.lower():
            erros.append("registro_precos.resumo deve dizer 'registro de preços' por extenso")
        if PAGINA_RE.search(resumo) or CLAUSULA_LEITURA_RE.search(resumo):
            erros.append("registro_precos.resumo: sem cláusula nem página no texto; a fonte fica nos campos *_fonte")
    for campo, valor in reg.items():
        if isinstance(valor, str) and SIGLA_REGISTRO_RE.search(valor):
            erros.append(f"registro_precos.{campo}: escreva 'registro de preços' por extenso, sem a sigla")
    return erros


def validar_registro_no_relatorio(edital: object, pasta: Path) -> list[str]:
    """Com `registro_precos` no edital, o relatório publicado da técnica traz a resposta."""
    reg = edital.get("registro_precos") if isinstance(edital, dict) else None
    if not isinstance(reg, dict) or not _texto(reg.get("resumo")):
        return []
    erros: list[str] = []
    manut = pasta / "dados-analise.json"
    if manut.exists():
        try:
            dados = json.loads(manut.read_text(encoding="utf-8"))
        except ValueError:
            dados = {}
        linhas = dados.get("leitura_rapida") if isinstance(dados, dict) else None
        if not any(
            isinstance(linha, list) and linha and "registro de preço" in str(linha[0]).lower()
            for linha in linhas or []
        ):
            erros.append(
                "dados-analise.json: inclua em leitura_rapida o item [\"Registro de preços\", <registro_precos.resumo "
                "do edital>] e gere de novo os HTMLs"
            )
    forn = pasta / "dados-fornecimento.json"
    if forn.exists():
        try:
            dados = json.loads(forn.read_text(encoding="utf-8"))
        except ValueError:
            dados = {}
        ident = dados.get("ident") if isinstance(dados, dict) else None
        if not (isinstance(ident, dict) and _texto(ident.get("registro_precos"))):
            erros.append(
                "dados-fornecimento.json: preencha ident.registro_precos com registro_precos.resumo do edital "
                "e gere de novo o HTML"
            )
    return erros


# --- Visão estratégica e texto objetivo (CONTRATO.md, especificação v1 de 10/12/2026) ---

CLAUSULA_LEITURA_RE = re.compile(
    r"\b(?:ite(?:m|ns)|subite(?:m|ns)|cl[aá]usulas?|se[cç][aã]o|anexos?|edital|TR|ETP|NT)\s+(?:[IVXL]+\b|\d+(?:\.\d+)*)"
    r"|(?<![\d.,])\d{1,2}\.\d{1,2}(?:\.\d{1,2})*(?![\d.,])",
    re.IGNORECASE,
)
SIGLA_LEITURA_RE = re.compile(r"\b(?:CCT|UPS|CBMDF|SRP|BDI|PMOC|ETP)\b|\bbus-?way\b|\b(?:o|do|no|pelo|ao)\s+TR\b")
NOME_COMUM = (
    "convenção coletiva (não CCT), nobreak (não UPS), barramento blindado (não bus-way), Corpo de Bombeiros do DF "
    "(não CBMDF), registro de preços (não SRP), termo de referência (não TR)"
)
NOMES_COMUNS = {
    "CCT": "convenção coletiva", "UPS": "nobreak", "BUSWAY": "barramento blindado",
    "CBMDF": "Corpo de Bombeiros do DF", "SRP": "registro de preços", "TR": "termo de referência",
    "ETP": "estudo técnico preliminar", "BDI": "sem BDI: diga o valor", "PMOC": "plano de manutenção do ar-condicionado",
}
TAREFA_RE = re.compile(
    r"\b(?:pedir|solicitar|confirmar|conferir|verificar|consultar|esclarecer|esclarecimento|levantar|providenciar"
    r"|cotar|negociar|recomenda-se|deve-se)\b",
    re.IGNORECASE,
)
DATA_TEXTO_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
CNPJ_RE = re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b|\bCNPJ\b")
INDICE_EXTENSO_RE = re.compile(r"\b(?:LG|LC|SG|ILG|ILC|ISG)\s*[:=]?\s*\d", re.IGNORECASE)
NUMERO_DOCUMENTO_RE = re.compile(r"\bn[º°o]\.?\s*\d|\b\w+\.(?:pdf|xlsx?|docx?|html)\b", re.IGNORECASE)
REDACAO_REPROVADA = (
    # Frases que Ennio reprovou no card (especificação v1, 10/12/2026): diga a consequência em palavras comuns.
    (re.compile(r"fabricante ou (?:de |pela |por )?(?:empresa )?credenciad", re.IGNORECASE),
     "escreva a consequência em palavras comuns: 'O edital exige autorização da fabricante (<marca>) para dar manutenção.'"),
    (re.compile(r"\bCAT de terceiros?\b", re.IGNORECASE), "escreva 'atestado em nome de terceiro'"),
    (re.compile(r"\bno Cérebro\b", re.IGNORECASE), "escreva 'no acervo da empresa'"),
)
ROTULO_REFERENCIA = "Referência desejada: R$"
REFERENCIA_SEM_ROTULO_RE = re.compile(r"(?<!termo de )\brefer[êe]ncia\b(?!\s+desejada)", re.IGNORECASE)
VEZES_RE = re.compile(r"\bvezes\b|\b\d+(?:,\d+)?\s*x\b", re.IGNORECASE)

PERGUNTAS_VISAO = {
    "registro_precos": "É registro de preços?",
    "local_execucao": "Onde o serviço é executado?",
    "especialidades": "Quais profissionais o edital exige?",
    "preventiva_pecas": "A preventiva inclui peças?",
    "pecas_caras": "Quem paga as peças de alto custo?",
    "preco_": "Quanto o edital paga p",
    "garantia_seguro": "A garantia exige seguro?",
    "combustivel_gerador": "Quem paga o combustível do gerador?",
    "chiller": "Tem chiller no contrato?",
    "equipamento_sigiloso": "Tem equipamento sigiloso?",
    "instalacao_desinstalacao": "Tem instalação ou desinstalação?",
}
VISAO_SEMPRE = ("registro_precos", "local_execucao")
SITUACOES_VISAO = ("sem_alerta", "atencao", "nao_verificado", "nao_se_aplica")
VISAO_DESTAQUE_MAX = 40
VISAO_RESPOSTA_MAX = 90
VISAO_RESPOSTA_PALAVRAS = 14
OBJETO_BLOCO_MAX = 90
OBJETO_BLOCOS_MAX = 4
LINHAS_TECNICA = {
    "manutencao": ("Equipe", "Fora da equipe fixa", "Depende de terceiros"),
    "fornecimento": ("Produto", "Entrega", "Depende de terceiros"),
}
LINHA_TECNICA_MAX = 140
RESUMO_TECNICA_MAX = 600
LINHAS_VIGENCIA = ("Vigência", "Reajuste")
LINHAS_VIGENCIA_ANTIGAS = (*LINHAS_VIGENCIA, "Efeito na margem")
RESUMO_COMPONENTE_MAX = 140
LINHA_VIGENCIA_MAX = 160
LINHA_DESTAQUE_MAX = 50
RESUMO_PRECIFICACAO_MAX = 400
PARECER_ROTULOS = ("Fecha", "Atenção", "Decidem")
PARECER_MAX = 160
PARECER_BARRA_MAX = 120
PROVA_CURTA_MAX = 110
ENTREGA_MAX = 60
TAREFA_MAX = 120


TEXTO_OBJETIVO_DESDE = "2026-12-10"


# Prova em tópicos (14/12/2026). O corte tem hora porque o validador confere a pasta inteira: uma rodada que só refaz o
# preço não pode mandar reescrever a habilitação que já estava publicada.
PROVA_TOPICOS_DESDE = "2026-12-14T19:00"
PROVA_PARAGRAFO_MAX = 260
PROVA_ITENS_MIN, PROVA_ITENS_MAX = 2, 4
PROVA_ROTULO_MAX = 40
COPIAS_RE = re.compile(r"\s*C[oó]pias?:[\s\S]*$", re.IGNORECASE)  # o mesmo corte que o card faz antes de exibir
EXIGIDO_RE = re.compile(r"^\W*Exigido\s*:", re.IGNORECASE)

# Prova sem bastidor (14/12/2026): leitura/OCR, nome de arquivo com hash e link não são texto para quem lê o card.
# Nome de arquivo e link ficam na última linha "Cópias: ...", que o card tira do texto e usa para listar os PDFs.
PROVA_SEM_BASTIDOR_DESDE = "2026-12-14T19:30"
LINHA_COPIAS_RE = re.compile(r"(?:^|\n)[ \t]*C[oó]pias?:[^\n]*\s*\Z", re.IGNORECASE)
BASTIDOR_PROVA_RE = re.compile(
    r"\bOCR\b|imagem da p[áa]gina|conferid[oa]s? (?:na|com a|contra a) imagem|leitura visual|no texto (?:lido|indexado)"
    r"|[-_ ][0-9a-f]{8}\.(?:pdf|docx?|xlsx?|png|jpe?g)\b|/brain/\S*",
    re.IGNORECASE,
)


ESSENCIAL = runpy.run_path(str(Path(__file__).with_name("dado_essencial.py")))
AVISOS = runpy.run_path(str(Path(__file__).with_name("avisos_grupo.py")))


def analise_nova(dados: object) -> bool:
    """Análise gerada a partir da especificação v1 (10/12/2026): presença e texto de leitura são exigidos.

    Análise antiga (sem `gerado_em` ou anterior) continua válida; os campos novos, quando vêm, são conferidos sempre.
    """
    gerado = dados.get("gerado_em") if isinstance(dados, dict) else None
    return isinstance(gerado, str) and gerado[:10] >= TEXTO_OBJETIVO_DESDE


def texto_leitura(texto: object, nome: str, limite: int | None = None, tarefa: bool = False) -> list[str]:
    """Campo de leitura rápida: tamanho, sem cláusula no texto, sem sigla com nome comum e, se pedido, sem tarefa."""
    if not isinstance(texto, str) or not texto.strip():
        return []
    erros: list[str] = []
    if limite and len(texto.strip()) > limite:
        erros.append(f"{nome} com {len(texto.strip())} caracteres (máximo {limite}); o detalhe fica no campo de detalhe")
    if CLAUSULA_LEITURA_RE.search(texto):
        erros.append(f"{nome}: tire o número de cláusula, item ou anexo do texto ({CLAUSULA_LEITURA_RE.search(texto).group(0).strip()!r}); ele vai só em fonte")
    sigla = SIGLA_LEITURA_RE.search(texto)
    if sigla:
        achado = sigla.group(0).strip()
        chave = achado.split()[-1].upper().replace("-", "")
        comum = NOMES_COMUNS.get(chave, NOME_COMUM)
        erros.append(f"{nome}: troque {achado!r} pelo nome comum ({comum})")
    for padrao, troca in REDACAO_REPROVADA:
        achado = padrao.search(texto)
        if achado:
            erros.append(f"{nome}: {achado.group(0)!r} é redação reprovada; {troca}")
    if tarefa and TAREFA_RE.search(texto):
        erros.append(f"{nome}: escreva o fato, sem tarefa ({TAREFA_RE.search(texto).group(0)!r}); a tarefa fica no Plano")
    return erros


def _estilo_visao(destaque: object, resposta: object, nome: str) -> list[str]:
    """Destaque é a resposta completa, que se lê sozinha; a resposta é um complemento de uma linha.

    A tela mostra os dois na mesma linha: destaque em negrito, depois a resposta (Ennio reprovou a frase partida).
    """
    erros: list[str] = []
    if _texto(destaque) and not destaque.strip().endswith("."):
        erros.append(
            f"{nome}.destaque {destaque.strip()!r}: é a resposta completa e curta, terminada em ponto "
            "(ex.: 'Brasília/DF.'), nunca um começo de frase que a resposta continua"
        )
    if not _texto(resposta):
        return erros
    texto = resposta.strip()
    if texto[0].islower():
        erros.append(f"{nome}.resposta começa em minúscula: é uma frase própria, não a continuação do destaque")
    if ";" in texto:
        erros.append(f"{nome}.resposta sem ponto e vírgula: deixe só o dado que muda a decisão")
    palavras = len([p for p in texto.split() if p != "R$"])
    if palavras > VISAO_RESPOSTA_PALAVRAS:
        erros.append(
            f"{nome}.resposta com {palavras} palavras (mire em 12, máximo {VISAO_RESPOSTA_PALAVRAS}): "
            "uma linha, só o dado que muda a decisão"
        )
    return erros


def _id_visao(ident: object) -> str | None:
    if not isinstance(ident, str):
        return None
    if ident.startswith("preco_") and len(ident) > len("preco_"):
        return "preco_"
    return ident if ident in PERGUNTAS_VISAO and ident != "preco_" else None


def _validar_comparacao(item: dict, nome: str) -> list[str]:
    erros: list[str] = []
    comp = item.get("comparacao")
    if not isinstance(comp, dict):
        return [f"{nome}.comparacao obrigatória: valor do edital e valor de referência, cada um com a unidade"]
    for lado in ("edital", "referencia"):
        bloco = comp.get(lado)
        valor = bloco.get("valor") if isinstance(bloco, dict) else None
        if not isinstance(valor, (int, float)) or isinstance(valor, bool) or valor <= 0:
            erros.append(f"{nome}.comparacao.{lado}.valor obrigatório (reais, número)")
        if not (isinstance(bloco, dict) and _texto(bloco.get("unidade"))):
            erros.append(f"{nome}.comparacao.{lado}.unidade obrigatória (ex.: 'por mês, 2 geradores', 'por gerador por mês')")
    mesma = comp.get("mesma_base")
    if not isinstance(mesma, bool):
        erros.append(f"{nome}.comparacao.mesma_base deve ser true ou false (mesmo serviço e mesma unidade?)")
    texto = f"{item.get('destaque') or ''} {item.get('resposta') or ''}"
    if mesma is not True:
        if comp.get("vezes") is not None:
            erros.append(f"{nome}.comparacao.vezes só com mesma_base true: pacote maior que a referência não leva multiplicador")
        if VEZES_RE.search(texto):
            erros.append(f"{nome}: sem 'vezes' quando o edital paga um pacote diferente da referência; diga o valor, o que inclui e a referência")
    if texto.count("R$") < 2:
        erros.append(f"{nome}: o texto traz os dois valores com a unidade (o do edital e o de referência)")
    if ROTULO_REFERENCIA not in str(item.get("resposta") or ""):
        erros.append(
            f"{nome}.resposta: o valor de referência vem sempre como '{ROTULO_REFERENCIA} …' "
            "(ex.: 'Referência desejada: R$ 900/gerador (só a preventiva).'), para não parecer que é o edital que paga"
        )
    return erros


def validar_visao_estrategica(lista: object, obrigatoria: bool) -> list[str]:
    """`edital.json.visao_estrategica` (e as complementações da técnica e da precificação)."""
    if lista is None:
        if obrigatoria:
            return [
                "visao_estrategica obrigatória: responda as perguntas fixas da Visão estratégica "
                "(sempre 'É registro de preços?' e 'Onde o serviço é executado?')"
            ]
        return []
    if not isinstance(lista, list):
        return ["visao_estrategica deve ser uma lista"]
    erros: list[str] = []
    ordem = list(PERGUNTAS_VISAO)
    vistos: list[str] = []
    posicoes: list[int] = []
    for i, item in enumerate(lista):
        nome = f"visao_estrategica[{i}]"
        if not isinstance(item, dict):
            erros.append(f"{nome} deve ser um objeto")
            continue
        chave = _id_visao(item.get("id"))
        if chave is None:
            erros.append(f"{nome}.id {item.get('id')!r} desconhecido; use um de {', '.join(k for k in ordem if k != 'preco_')} ou preco_<servico>")
            continue
        if item["id"] in vistos:
            erros.append(f"{nome}.id {item['id']!r} repetido")
        vistos.append(item["id"])
        posicoes.append(ordem.index(chave))
        pergunta = item.get("pergunta")
        if chave == "preco_":
            if not (isinstance(pergunta, str) and pergunta.startswith(PERGUNTAS_VISAO["preco_"]) and pergunta.endswith("?")):
                erros.append(f"{nome}.pergunta: 'Quanto o edital paga por <serviço>?' com o nome do serviço")
        elif pergunta != PERGUNTAS_VISAO[chave]:
            erros.append(f"{nome}.pergunta deve ser o texto fixo {PERGUNTAS_VISAO[chave]!r}, sem abreviar")
        situacao = item.get("situacao")
        if situacao not in SITUACOES_VISAO:
            erros.append(f"{nome}.situacao deve ser um de {', '.join(SITUACOES_VISAO)}")
            continue
        exibir = item.get("exibir")
        if not isinstance(exibir, bool):
            erros.append(f"{nome}.exibir deve ser true ou false")
        if situacao == "nao_se_aplica":
            if chave in VISAO_SEMPRE:
                erros.append(f"{nome}: '{PERGUNTAS_VISAO[chave]}' vale para toda licitação; responda")
            if exibir is True:
                erros.append(f"{nome}.exibir deve ser false em nao_se_aplica")
            continue
        if exibir is False and chave != "garantia_seguro":
            erros.append(f"{nome}.exibir só fica false em nao_se_aplica ou na garantia sem seguro obrigatório")
        for campo in ("destaque", "resposta", "fonte"):
            if not _texto(item.get(campo)):
                erros.append(f"{nome}.{campo} obrigatório em pergunta aplicável")
        erros += texto_leitura(item.get("destaque"), f"{nome}.destaque", VISAO_DESTAQUE_MAX, tarefa=True)
        erros += texto_leitura(item.get("resposta"), f"{nome}.resposta", VISAO_RESPOSTA_MAX, tarefa=True)
        erros += _estilo_visao(item.get("destaque"), item.get("resposta"), nome)
        if chave == "preventiva_pecas" and _texto(item.get("destaque")) and item["destaque"].strip().lower().startswith("indefinido"):
            erros.append(
                f"{nome}.destaque: a preventiva responde pela cláusula geral do preço (inclui, não inclui ou o edital "
                "não diz); a divergência com o pagamento à parte vai só em 'Quem paga as peças de alto custo?'"
            )
        if chave == "especialidades":
            erros += validar_profissionais(item.get("profissionais"), nome)
        if chave == "preco_" and REFERENCIA_SEM_ROTULO_RE.search(f"{item.get('destaque')} {item.get('resposta')}"):
            erros.append(f"{nome}: escreva 'Referência desejada', nunca só 'referência'")
        if chave == "preco_" and situacao != "nao_verificado":
            erros += _validar_comparacao(item, nome)
    erros += _pecas_coerentes(lista)
    if posicoes != sorted(posicoes):
        erros.append("visao_estrategica fora da ordem fixa das perguntas (CONTRATO.md)")
    if obrigatoria:
        for chave in VISAO_SEMPRE:
            if chave not in vistos:
                erros.append(f"visao_estrategica sem '{PERGUNTAS_VISAO[chave]}' (id {chave}), que vale para toda licitação")
    return erros


PAGO_A_PARTE = ("à parte", "a parte", "verba", "ressarc", "reembols", "demanda", "orçamento")
NO_PRECO = ("preço", "valor", "inclu", "embut", "mensal", "contratada")


def _pecas_coerentes(lista: list) -> list[str]:
    """Exceção à cláusula geral é resposta ('O órgão.'); 'Indefinido.' só quando os dois trechos disputam a mesma peça."""
    por_id = {i.get("id"): i for i in lista if isinstance(i, dict)}
    prev, caras = por_id.get("preventiva_pecas"), por_id.get("pecas_caras")
    if not (prev and caras):
        return []
    d_prev = str(prev.get("destaque") or "").strip().lower()
    d_caras = str(caras.get("destaque") or "").strip().lower()
    resposta = str(caras.get("resposta") or "").lower()
    a_parte = any(p in f"{d_caras} {resposta}" for p in PAGO_A_PARTE)
    if d_prev.startswith(("sim", "inclui")) and d_caras.startswith(("o órgão", "a administração", "a contratante")) and not a_parte:
        return ["pecas_caras: a preventiva inclui peças; diga como o órgão paga as de alto custo à parte"]
    if d_caras.startswith("indefinido") and not (a_parte and any(p in resposta for p in NO_PRECO)):
        return [
            "pecas_caras: 'Indefinido.' diz os dois trechos: o que põe no preço e o que paga à parte. Se o documento tira "
            "as peças de alto custo do preço, não há dúvida: responda 'O órgão.' (CONTRATO.md, regra de decisão das peças)"
        ]
    return []


EDITAL_BASE = ("versao", "gerado_em", "cabecalho", "atencao", "prazos", "habilitacao")


def validar_edital_completo(edital: object) -> list[str]:
    """O arquivo publicado substitui o anterior inteiro: sem os campos de base, o card perde riscos, prazos e vigência."""
    if not isinstance(edital, dict):
        return ["edital.json deve ser um objeto"]
    faltam = [k for k in EDITAL_BASE if k not in edital]
    if not faltam:
        return []
    return [
        f"edital.json sem {', '.join(faltam)}: o arquivo é a análise inteira e substitui a anterior no card. "
        "Grave todas as seções (cabecalho, atencao, prazos, vigencia, habilitacao e as demais), nunca só uma parte"
    ]


def validar_objeto_blocos(blocos: object) -> list[str]:
    if blocos is None:
        return []
    if not isinstance(blocos, list):
        return ["objeto_blocos deve ser uma lista"]
    erros: list[str] = []
    if len(blocos) > OBJETO_BLOCOS_MAX:
        erros.append(f"objeto_blocos com {len(blocos)} blocos (máximo {OBJETO_BLOCOS_MAX}); a lista item a item fica na técnica")
    for i, bloco in enumerate(blocos):
        nome = f"objeto_blocos[{i}]"
        if not isinstance(bloco, dict) or not _texto(bloco.get("texto")):
            erros.append(f"{nome}.texto obrigatório (o que é o bloco)")
            continue
        erros += texto_leitura(bloco["texto"], f"{nome}.texto", OBJETO_BLOCO_MAX)
        if "bdi" in bloco["texto"].lower():
            erros.append(f"{nome}.texto: sem 'sem BDI'")
        valor = bloco.get("valor_anual")
        if not isinstance(valor, (int, float)) or isinstance(valor, bool) or valor < 0:
            erros.append(f"{nome}.valor_anual obrigatório (reais por ano, número)")
        if bloco.get("ate") is not None and not isinstance(bloco.get("ate"), bool):
            erros.append(f"{nome}.ate deve ser booleano")
    return erros


def validar_linhas_tecnica(tec: dict) -> list[str]:
    conclusao = tec.get("conclusao")
    if not isinstance(conclusao, dict):
        return []
    erros: list[str] = []
    rotulos = LINHAS_TECNICA.get(tec.get("tipo"), LINHAS_TECNICA["manutencao"])
    novo = analise_nova(tec)
    linhas = conclusao.get("linhas")
    if novo:
        resumo = conclusao.get("resumo")
        if isinstance(resumo, str) and len(resumo) > RESUMO_TECNICA_MAX:
            erros.append(f"conclusao.resumo com mais de {RESUMO_TECNICA_MAX} caracteres")
        for i, ponto in enumerate(conclusao.get("atencao") or []):
            if isinstance(ponto, dict):
                erros += texto_leitura(ponto.get("titulo"), f"conclusao.atencao[{i}].titulo")
    if linhas is None:
        if novo:
            erros.append(f"conclusao.linhas obrigatória: até 3 linhas com os rótulos {', '.join(rotulos)}")
        return erros
    if not isinstance(linhas, list) or not linhas or len(linhas) > 3:
        return erros + [f"conclusao.linhas deve ter de 1 a 3 linhas com os rótulos {', '.join(rotulos)}"]
    vistos = []
    for i, linha in enumerate(linhas):
        nome = f"conclusao.linhas[{i}]"
        rotulo = linha.get("rotulo") if isinstance(linha, dict) else None
        if rotulo not in rotulos:
            erros.append(f"{nome}.rotulo deve ser um de {', '.join(rotulos)}")
        elif rotulo in vistos:
            erros.append(f"{nome}.rotulo {rotulo!r} repetido")
        vistos.append(rotulo)
        if not (isinstance(linha, dict) and _texto(linha.get("texto"))):
            erros.append(f"{nome}.texto obrigatório (uma frase)")
            continue
        erros += texto_leitura(linha["texto"], f"{nome}.texto", LINHA_TECNICA_MAX)
    return erros


def validar_texto_precificacao(prec: dict) -> list[str]:
    erros: list[str] = []
    novo = analise_nova(prec)
    if novo:
        erros += texto_leitura(prec.get("resumo"), "resumo", RESUMO_PRECIFICACAO_MAX)
    vig = prec.get("vigencia_precificacao")
    if isinstance(vig, dict) and (novo or vig.get("linhas") is not None):
        linhas = vig.get("linhas")
        rotulos = tuple(
            linha.get("rotulo") if isinstance(linha, dict) else None for linha in linhas
        ) if isinstance(linhas, list) else None
        if rotulos not in (LINHAS_VIGENCIA, LINHAS_VIGENCIA_ANTIGAS):
            erros.append(
                "vigencia_precificacao.linhas obrigatória: 2 linhas, nesta ordem, com os rótulos "
                + ", ".join(LINHAS_VIGENCIA)
            )
        for i, linha in enumerate(linhas if isinstance(linhas, list) else []):
            if not isinstance(linha, dict):
                continue
            nome = f"vigencia_precificacao.linhas[{i}]"
            if not _texto(linha.get("texto")) and not _texto(linha.get("destaque")):
                erros.append(f"{nome}.texto obrigatório")
            erros += texto_leitura(linha.get("texto"), f"{nome}.texto", LINHA_VIGENCIA_MAX)
            erros += texto_leitura(linha.get("destaque"), f"{nome}.destaque", LINHA_DESTAQUE_MAX)
    cenarios = [c for c in prec.get("cenarios") or [] if isinstance(c, dict)]
    if cenarios and (novo or any("destaque" in c for c in cenarios)):
        destacados = sum(1 for c in cenarios if c.get("destaque") is True)
        if destacados != min(3, len(cenarios)):
            erros.append(
                f"cenarios: marque destaque true em exatamente {min(3, len(cenarios))} (teto, preço-alvo e crítico); "
                f"hoje {destacados}"
            )
        for i, cen in enumerate(cenarios if novo else []):
            erros += texto_leitura(cen.get("nome"), f"cenarios[{i}].nome")
    return erros


def validar_texto_habilitacao(hab: dict) -> list[str]:
    erros: list[str] = []
    novo = analise_nova(hab)
    for e, empresa in enumerate(hab.get("empresas") or []):
        if not isinstance(empresa, dict):
            continue
        parecer = empresa.get("parecer")
        nome_emp = f"empresas[{e}]"
        exigencias = [x for x in empresa.get("exigencias") or [] if isinstance(x, dict)]
        if parecer is None:
            if novo:
                erros.append(
                    f"{nome_emp}.parecer obrigatório: até 3 linhas Fecha, Atenção, Decidem "
                    "(empresa não aprofundada: uma linha Barra com o que a barra)"
                )
        elif not isinstance(parecer, list) or not parecer:
            erros.append(f"{nome_emp}.parecer deve ser uma lista de linhas {{rotulo, texto}}")
        else:
            rotulos = [p.get("rotulo") if isinstance(p, dict) else None for p in parecer]
            if "Barra" in rotulos:
                if rotulos != ["Barra"]:
                    erros.append(f"{nome_emp}.parecer: empresa não aprofundada leva só a linha Barra")
            elif len(rotulos) > 3 or any(r not in PARECER_ROTULOS for r in rotulos) or len(set(rotulos)) != len(rotulos):
                erros.append(f"{nome_emp}.parecer: até 3 linhas, rótulos {', '.join(PARECER_ROTULOS)}, sem repetir")
            for i, linha in enumerate(parecer):
                if not isinstance(linha, dict) or not _texto(linha.get("texto")):
                    erros.append(f"{nome_emp}.parecer[{i}].texto obrigatório")
                    continue
                nome = f"{nome_emp}.parecer[{i}].texto"
                limite = PARECER_BARRA_MAX if linha.get("rotulo") == "Barra" else PARECER_MAX
                erros += texto_leitura(linha["texto"], nome, limite)
                if CNPJ_RE.search(linha["texto"]):
                    erros.append(f"{nome}: sem CNPJ no parecer")
                if INDICE_EXTENSO_RE.search(linha["texto"]):
                    erros.append(f"{nome}: sem índice contábil por extenso (diga 'índices contábeis acima do mínimo')")
                if NUMERO_DOCUMENTO_RE.search(linha["texto"]):
                    erros.append(f"{nome}: sem número de atestado, certidão ou nome de arquivo")
        for i, item in enumerate(exigencias):
            nome = f"{nome_emp}.exigencias[{i}]"
            if novo:
                erros += texto_leitura(item.get("rotulo"), f"{nome}.rotulo")
            if novo and _texto(item.get("prova")) and not _texto(item.get("prova_curta")):
                erros.append(f"{nome}.prova_curta obrigatória com prova: documento, data e validade (até {PROVA_CURTA_MAX})")
            curta = item.get("prova_curta")
            erros += texto_leitura(curta, f"{nome}.prova_curta", PROVA_CURTA_MAX)
            if isinstance(curta, str) and NUMERO_DOCUMENTO_RE.search(curta):
                erros.append(f"{nome}.prova_curta: sem número do documento nem nome de arquivo (a citação fica em prova)")
            if novo and a_fazer(item) and not _texto(item.get("entrega")):
                erros.append(f"{nome}.entrega obrigatória no item a fazer (quando entregar, sem cláusula)")
            erros += texto_leitura(item.get("entrega"), f"{nome}.entrega", ENTREGA_MAX)
            acao = item.get("acao")
            o_que = acao.get("o_que") if isinstance(acao, dict) else None
            if not novo:
                continue
            erros += texto_leitura(o_que, f"{nome}.acao.o_que", TAREFA_MAX)
            if isinstance(o_que, str) and DATA_TEXTO_RE.search(o_que):
                erros.append(f"{nome}.acao.o_que: sem data na tarefa (prazo de esclarecimento fica só em Prazos; data em acao.ate)")
    return erros


# Data do certame não é risco (Ennio, 15/12/2026): prazo de impugnação ou esclarecimento e sessão próxima ou passada ficam
# só em prazos[]. Divergência de datas entre documentos continua risco.
PRAZO_CERTAME_RE = re.compile(
    r"(?:impugna|esclarec).*(?:prazo|venc|encerr|termin|passou|passaram|at[ée]\b|hoje|[úu]ltimo dia|limite)"
    r"|(?:prazo|venc|encerr|termin|[úu]ltimo dia|limite).*(?:impugna|esclarec)"
    r"|^sess[ãa]o\b(?!.*(?:cadastr|suspens|retific)).*(?:passou|ocorreu|encerr|venc|\bhoje\b|amanh[ãa])",
    re.IGNORECASE,
)
EXCECAO_PRAZO_RE = re.compile(r"diverg|contradi|n[ãa]o fixa prazo|^sem\b|impugna\w+ aceita", re.IGNORECASE)


def prazo_do_certame(titulo: object) -> bool:
    """O título do risco é só prazo de impugnação/esclarecimento ou data da sessão."""
    return isinstance(titulo, str) and bool(PRAZO_CERTAME_RE.search(titulo)) and not EXCECAO_PRAZO_RE.search(titulo)


CADASTRO_PREVIO_DESDE = "2026-12-17T23:00"  # `cadastro_previo` obrigatório na análise gerada a partir daqui
DATA_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CADASTRO_RE = re.compile(r"cadastr|credenciament|registro cadastral|habilita[çc][ãa]o pr[ée]via", re.IGNORECASE)


def _data_iso(valor: object) -> bool:
    if not isinstance(valor, str) or not DATA_ISO_RE.match(valor):
        return False
    try:
        date.fromisoformat(valor)
    except ValueError:
        return False
    return True


def validar_cadastro_previo(edital: dict) -> list[str]:
    """`cabecalho.portal_sessao.cadastro_previo`: exigência de cadastro no portal antes da sessão (CONTRATO.md).

    Obrigatório na análise nova com portal identificado; análise antiga sem o campo segue válida (a tela usa `prazos[]`).
    Com `exige: true`, a linha em `prazos[]` e o ponto em `atencao[]` continuam sendo gravados.
    """
    cab = edital.get("cabecalho") if isinstance(edital.get("cabecalho"), dict) else {}
    portal = cab.get("portal_sessao")
    if not isinstance(portal, dict):
        return []  # sem portal identificado não há onde gravar; o aviso em `avisos` já cobre
    gerado = edital.get("gerado_em")
    nova = isinstance(gerado, str) and gerado >= CADASTRO_PREVIO_DESDE
    cad = portal.get("cadastro_previo")
    if cad is None:
        return ["cabecalho.portal_sessao.cadastro_previo obrigatório: {exige, regra, data_limite, fonte, url_cadastro}; "
                "procure no edital o prazo de cadastro no portal antes da sessão (exige false quando o edital não fixa prazo)"] if nova else []
    if not isinstance(cad, dict):
        return ["cabecalho.portal_sessao.cadastro_previo deve ser um objeto"]
    nome = "cabecalho.portal_sessao.cadastro_previo"
    erros: list[str] = []
    exige = cad.get("exige")
    if exige not in (True, False):
        erros.append(f"{nome}.exige deve ser true ou false")
    for campo in ("regra", "data_limite", "fonte", "url_cadastro"):
        if not isinstance(cad.get(campo), str):
            erros.append(f"{nome}.{campo} deve ser texto (\"\" quando não houver)")
    data_limite = cad.get("data_limite")
    if isinstance(data_limite, str) and data_limite != "" and not _data_iso(data_limite):
        erros.append(f"{nome}.data_limite deve ser AAAA-MM-DD válida, ou \"\" quando o edital não permite calcular (e a regra explica)")
    url = cad.get("url_cadastro")
    if isinstance(url, str) and url != "" and not url.startswith(("http://", "https://")):
        erros.append(f"{nome}.url_cadastro deve começar com http:// ou https://, ou ser \"\"")
    if exige is True:
        if not _texto(cad.get("regra")):
            erros.append(f"{nome}.regra obrigatória com exige true (a regra do edital em uma frase; sem data calculada, diga por quê)")
        if not _texto(cad.get("fonte")):
            erros.append(f"{nome}.fonte obrigatória com exige true (item do edital, ex.: 'Edital 2.1.1')")
        textos_prazos = [p for p in edital.get("prazos") or [] if isinstance(p, dict) and CADASTRO_RE.search(
            " ".join(str(p.get(c) or "") for c in ("prazo", "observacao")))]
        if not textos_prazos:
            erros.append("prazos[]: com cadastro_previo.exige true, grave também a linha do prazo de cadastro no portal")
        elif _data_iso(data_limite) and not any(str(p.get("data") or "").startswith(data_limite) for p in textos_prazos):
            erros.append(f"prazos[]: a linha do cadastro deve ter a mesma data do cadastro_previo.data_limite ({data_limite})")
        if not any(isinstance(a, dict) and CADASTRO_RE.search(f"{a.get('titulo') or ''} {a.get('ponto') or ''}")
                   for a in edital.get("atencao") or []):
            erros.append("atencao[]: com cadastro_previo.exige true, grave também o ponto de atenção do cadastro no portal")
    elif exige is False and data_limite not in ("", None):
        erros.append(f"{nome}.data_limite deve ser \"\" quando exige é false")
    return erros


def validar_edital(edital: dict) -> list[str]:
    erros: list[str] = []
    erros += validar_cadastro_previo(edital)
    erros += ESSENCIAL["validar"](edital, str(edital.get("gerado_em") or "") >= ESSENCIAL["DESDE"])
    erros += AVISOS["validar_edital"](edital)
    conv = edital.get("convocacao")
    if conv is not None:
        if not isinstance(conv, dict) or conv.get("modo") not in MODOS_CONVOCACAO:
            erros.append("convocacao.modo deve ser 'separada' ou 'conjunta'")
        elif not _texto(conv.get("fonte")):
            erros.append("convocacao.fonte obrigatória (item do edital)")
    ids_hab = {h.get("id") for h in edital.get("habilitacao") or [] if isinstance(h, dict) and h.get("id")}
    for i, ponto in enumerate(edital.get("atencao") or []):
        nome = f"atencao[{i}]"
        titulo = ponto.get("titulo")
        if isinstance(titulo, str) and titulo.strip().lower().startswith(PREFIXO_PROPOSTA_LANCE):
            if len(titulo.strip()) > ATENCAO_TITULO_MAX:
                erros.append(f"{nome}.titulo com mais de {ATENCAO_TITULO_MAX} caracteres")
            if not _texto(ponto.get("fonte")):
                erros.append(f"{nome}.fonte obrigatória em alerta de proposta e lance (cite a cláusula)")
            if not _texto(ponto.get("o_que_fazer")):
                erros.append(f"{nome}.o_que_fazer obrigatório em alerta de proposta e lance (o que conferir ao preencher)")
            if ponto.get("gravidade") not in GRAVIDADES_ATENCAO:
                erros.append(f"{nome}.gravidade deve ser um de {', '.join(GRAVIDADES_ATENCAO)}")
        if prazo_do_certame(titulo):
            erros.append(f"{nome}: prazo de impugnação/esclarecimento e data da sessão não são risco; deixe só em prazos[] "
                         "(se o ponto traz cadastro obrigatório para participar, escreva só ele)")
        if analise_nova(edital):
            if (isinstance(titulo, str) and not titulo.strip().lower().startswith(PREFIXO_PROPOSTA_LANCE)
                    and len(titulo.strip()) > ATENCAO_TITULO_MAX):
                erros.append(f"{nome}.titulo com mais de {ATENCAO_TITULO_MAX} caracteres")
            erros += texto_leitura(titulo, f"{nome}.titulo")
        contexto_at = " ".join(str(ponto.get(c) or "") for c in ("titulo", "ponto", "o_que_fazer"))
        erros += _checar_marca_nao_procurada(ponto.get("o_que_fazer"), contexto_at, f"{nome}.o_que_fazer")
        situacao = ponto.get("situacao")
        if situacao is not None and situacao not in SITUACOES_ATENCAO:
            erros.append(f"{nome}.situacao deve ser 'aberto' ou 'resolvido'")
        if situacao == "resolvido" and not _texto(ponto.get("resolucao")):
            erros.append(f"{nome}.resolucao obrigatória quando resolvido (frase curta)")
        if ponto.get("resolucao") is not None and len(str(ponto["resolucao"])) > 160:
            erros.append(f"{nome}.resolucao com mais de 160 caracteres")
        destino = ponto.get("destino")
        if situacao == "resolvido" and not isinstance(destino, dict):
            erros.append(f"{nome}.destino obrigatório quando resolvido")
        if destino is None:
            continue
        if not isinstance(destino, dict) or destino.get("tipo") not in TIPOS_DESTINO:
            erros.append(f"{nome}.destino.tipo deve ser um de {', '.join(TIPOS_DESTINO)}")
            continue
        tipo, ref = destino["tipo"], destino.get("ref")
        if tipo in ("exigencia", "etapa") and not _texto(ref):
            erros.append(f"{nome}.destino.ref obrigatório para tipo '{tipo}'")
        elif tipo == "etapa" and ref not in ETAPAS_DESTINO:
            erros.append(f"{nome}.destino.ref de etapa deve ser um de {', '.join(ETAPAS_DESTINO)}")
        elif tipo == "exigencia" and ids_hab and ref not in ids_hab:
            erros.append(f"{nome}.destino.ref '{ref}' não existe em habilitacao[].id do edital")
        if tipo == "exigencia" and isinstance(titulo, str) and INABILITA_RE.search(titulo):
            erros.append(
                f"{nome}.titulo: tire \"inabilita\" do título do risco ligado a uma exigência; o card mostra o nível "
                "dela (Inabilita, Atenção ou Rotina) ao lado"
            )
    for i, perg in enumerate(edital.get("perguntas_tecnico") or []):
        if isinstance(perg, dict):
            texto_p = str(perg.get("pergunta") or "")
            erros += _checar_marca_nao_procurada(texto_p, texto_p, f"perguntas_tecnico[{i}].pergunta")
    for i, prazo in enumerate(edital.get("prazos") or []):
        for campo in ("prazo", "data", "momento"):
            if MICRO_PRAZO_RE.search(str(prazo.get(campo) or "")):
                erros.append(
                    f"prazos[{i}].{campo} traz micro-prazo (horas/minutos); "
                    "use só a data da sessão ou o momento ('quando o pregoeiro pedir')"
                )
    erros += validar_registro_precos(edital.get("registro_precos"))
    erros += validar_visao_estrategica(edital.get("visao_estrategica"), obrigatoria=analise_nova(edital))
    erros += validar_objeto_blocos(edital.get("objeto_blocos"))
    erros += validar_edital_v3(edital)
    if analise_nova(edital):
        for i, req in enumerate(edital.get("habilitacao") or []):
            if isinstance(req, dict):
                erros += texto_leitura(req.get("rotulo"), f"habilitacao[{i}].rotulo")
    return erros


V3_DESDE = "2026-12-17T20:00"  # análise de edital v3: campos novos obrigatórios a partir daqui
FASES_EXIGENCIA = ("participacao", "habilitacao", "proposta", "assinatura", "implantacao", "execucao", "medicao", "encerramento")
CRITERIOS_JULGAMENTO = ("menor_preco", "maior_desconto", "melhor_tecnica", "tecnica_e_preco", "maior_lance", "outro")
UNIDADES_LANCE = ("mensal", "unitario", "global", "lote", "item", "desconto", "outro")
TEMAS_TERMO_CONTRATO = (
    "frequencia_preventiva", "prazo_atendimento", "plantao_horario", "dano_bem_orgao", "pecas", "garantia_servico",
    "recebimento", "medicao", "descontos_desempenho", "reajuste", "repactuacao", "multas", "saida_contrato",
    "transicao_preposto",
)
SITUACOES_TEMA = ("igual", "diverge", "so_um_fala", "nenhum_fala", "nao_se_aplica")
NIVEIS_FALTA = ("emitir", "terceiro", "sem_saida")
NIVEL_LEGADO = {"emitir": "rotina", "terceiro": "atencao", "sem_saida": "inabilita"}
FUNCOES_PROFISSIONAL = ("engenheiro", "tecnico")
ESPECIALIDADES = ("mecanica", "eletrica", "industrial", "outra")
QUANDO_COBRA = ("habilitacao", "proposta", "assinatura", "execucao")
ARQUIVO_RE = re.compile(r"\b[\w./-]+\.(?:json|html|xlsx|md|pdf|docx?)\b", re.IGNORECASE)


def analise_v3(dados: object) -> bool:
    gerado = dados.get("gerado_em") if isinstance(dados, dict) else None
    return isinstance(gerado, str) and gerado >= V3_DESDE


def _nivel_falta(item: dict) -> str | None:
    just = item.get("justificativa")
    nivel = just.get("nivel_falta") if isinstance(just, dict) else None
    return nivel if nivel in NIVEIS_FALTA else None


def _texto_simples(valor: object, nome: str, limite: int | None = None) -> list[str]:
    """Texto de leitura da v3: sem código interno, sem nome de arquivo."""
    if not _texto(valor):
        return [f"{nome}: texto obrigatório"]
    erros = []
    if CODIGO_PENDENCIA_RE.search(valor):
        erros.append(f"{nome}: código interno no texto (hab-NNN); cite a exigência pelo nome")
    if ARQUIVO_RE.search(valor):
        erros.append(f"{nome}: nome de arquivo no texto")
    if limite and len(valor) > limite:
        erros.append(f"{nome}: {len(valor)} caracteres (máximo {limite})")
    return erros


def _validar_justificativas(empresa: dict, e: int, obrigatoria: bool) -> list[str]:
    """`exigencias[].justificativa`: o edital pede, nível mínimo, temos, falta, como resolver e efeito na nota."""
    erros: list[str] = []
    for i, item in enumerate(empresa.get("exigencias") or []):
        if not isinstance(item, dict):
            continue
        nome = f"empresas[{e}].exigencias[{i}].justificativa"
        just = item.get("justificativa")
        if just is None:
            if obrigatoria and a_fazer(item) and item.get("nivel") is not None:
                erros.append(
                    f"empresas[{e}].exigencias[{i}] ({item.get('rotulo')}): exigência a fazer sem justificativa em campos "
                    "(nivel_falta, edital_pede, nivel_minimo, temos, falta, como_resolver, efeito_pontos, efeito_nota)"
                )
            continue
        if not isinstance(just, dict):
            erros.append(f"{nome} deve ser um objeto")
            continue
        nivel = just.get("nivel_falta")
        if nivel not in NIVEIS_FALTA:
            erros.append(f"{nome}.nivel_falta deve ser um de {', '.join(NIVEIS_FALTA)}")
            continue
        if item.get("nivel") is not None and item["nivel"] != NIVEL_LEGADO[nivel]:
            erros.append(
                f"empresas[{e}].exigencias[{i}].nivel '{item['nivel']}' não combina com nivel_falta '{nivel}' "
                f"(use '{NIVEL_LEGADO[nivel]}')"
            )
        for campo in ("edital_pede", "nivel_minimo", "temos"):
            erros += _texto_simples(just.get(campo), f"{nome}.{campo}")
        if nivel != "emitir" or _texto(just.get("falta")):
            erros += _texto_simples(just.get("falta"), f"{nome}.falta", 200)
        passos = just.get("como_resolver")
        if not isinstance(passos, list) or not passos or not all(_texto(p) for p in passos):
            erros.append(f"{nome}.como_resolver deve ser uma lista de passos curtos")
        else:
            for k, passo in enumerate(passos):
                erros += _texto_simples(passo, f"{nome}.como_resolver[{k}]", 240)
        erros += _texto_simples(just.get("efeito_nota"), f"{nome}.efeito_nota", 240)
        if nivel == "terceiro" and so_declaracao(just.get("edital_pede")):
            erros.append(
                f"{nome}: o edital pede só uma declaração que a própria empresa assina; é nivel_falta 'emitir' (0 pontos), "
                "mesmo que a prova (escritório, equipe, local) venha depois do contrato. O custo da estrutura vai no preço, não na nota"
            )
        if nivel == "terceiro" and so_garantia_na_assinatura(item):
            erros.append(
                f"{nome}: garantia do contrato pedida só na assinatura não é habilitação; é nivel_falta 'emitir' (0 pontos). "
                "O custo da apólice ou da fiança vai no preço, não na nota"
            )
        efeito = just.get("efeito_pontos")
        if not isinstance(efeito, int) or isinstance(efeito, bool) or efeito > 0:
            erros.append(f"{nome}.efeito_pontos deve ser inteiro, 0 ou negativo")
        elif nivel == "emitir" and efeito != 0:
            erros.append(f"{nome}: falta que é só emitir ou juntar não tira ponto (efeito_pontos 0)")
        elif nivel == "terceiro" and efeito == 0 and item.get("justificativa", {}).get("efeito_nota", "").strip() == "":
            erros.append(f"{nome}: falta que depende de terceiro tira pontos de 'Podemos participar?'")
        if re.search(r"\bnota\s+[1-5]\s+de\s+5\b", str(just.get("efeito_nota") or ""), re.IGNORECASE):
            erros.append(f"{nome}.efeito_nota: a nota de 1 a 5 não existe mais")
    return erros


def validar_profissionais(lista: object, nome: str) -> list[str]:
    if not isinstance(lista, list):
        return [f"{nome}.profissionais deve ser uma lista (vazia quando o edital não exige profissional)"]
    erros: list[str] = []
    for i, p in enumerate(lista):
        n = f"{nome}.profissionais[{i}]"
        if not isinstance(p, dict):
            erros.append(f"{n} deve ser um objeto")
            continue
        if p.get("funcao") not in FUNCOES_PROFISSIONAL:
            erros.append(f"{n}.funcao deve ser engenheiro ou tecnico")
        if p.get("especialidade") not in ESPECIALIDADES:
            erros.append(f"{n}.especialidade deve ser um de {', '.join(ESPECIALIDADES)}")
        if p.get("quando_cobra") not in QUANDO_COBRA:
            erros.append(f"{n}.quando_cobra deve ser um de {', '.join(QUANDO_COBRA)}")
        if p.get("participa_do_servico") not in (True, False, None):
            erros.append(f"{n}.participa_do_servico deve ser true, false ou null")
        for campo in ("conselho", "temos", "falta", "fonte"):
            erros += _texto_simples(p.get(campo), f"{n}.{campo}")
    return erros


def _clausula_ok(bloco: object, nome: str) -> list[str]:
    if not isinstance(bloco, dict):
        return [f"{nome} deve ser um objeto com texto e fonte"]
    return [] if _texto(bloco.get("texto")) and _texto(bloco.get("fonte")) else [f"{nome}: texto e fonte obrigatórios"]


def validar_cruzamento(edital: dict) -> list[str]:
    lista = edital.get("cruzamento_termo_contrato")
    if lista is None:
        return [] if _texto(edital.get("cruzamento_motivo")) else [
            "cruzamento_termo_contrato ausente: cruze os 14 temas, ou grave null com cruzamento_motivo (qual documento falta)"
        ]
    if not isinstance(lista, list):
        return ["cruzamento_termo_contrato deve ser uma lista"]
    erros: list[str] = []
    ids = [x.get("id") if isinstance(x, dict) else None for x in lista]
    if ids != list(TEMAS_TERMO_CONTRATO):
        erros.append("cruzamento_termo_contrato deve trazer os 14 temas fixos, na ordem: " + ", ".join(TEMAS_TERMO_CONTRATO))
    for i, x in enumerate(lista):
        if not isinstance(x, dict):
            continue
        n = f"cruzamento_termo_contrato[{i}]"
        if x.get("situacao") not in SITUACOES_TEMA:
            erros.append(f"{n}.situacao deve ser um de {', '.join(SITUACOES_TEMA)}")
            continue
        if x["situacao"] == "nao_se_aplica":
            continue
        erros += _texto_simples(x.get("tema"), f"{n}.tema")
        erros += _texto_simples(x.get("efeito"), f"{n}.efeito", 240)
        erros += _texto_simples(x.get("leitura_usada"), f"{n}.leitura_usada", 240)
        for lado in ("termo", "contrato"):
            bloco = x.get(lado)
            if x["situacao"] in ("so_um_fala", "nenhum_fala") and isinstance(bloco, dict) and not _texto(bloco.get("texto")):
                continue  # quem não fala: texto vazio ou "não fala"
            erros += _clausula_ok(bloco, f"{n}.{lado}") if _texto((bloco or {}).get("texto") if isinstance(bloco, dict) else None) else []
        if x["situacao"] == "diverge":
            for campo in ("custo_mes_termo", "custo_mes_contrato"):
                if campo not in x:
                    erros.append(f"{n}.{campo}: divergência mostra o custo de cada leitura (número em reais por mês, ou null)")
    return erros


def validar_divergencias(lista: object) -> list[str]:
    if lista is None:
        return []
    if not isinstance(lista, list):
        return ["divergencias deve ser uma lista"]
    erros: list[str] = []
    for i, d in enumerate(lista):
        n = f"divergencias[{i}]"
        if not isinstance(d, dict):
            erros.append(f"{n} deve ser um objeto")
            continue
        erros += _texto_simples(d.get("titulo"), f"{n}.titulo", 120)
        for lado in ("leitura_a", "leitura_b"):
            erros += _clausula_ok(d.get(lado), f"{n}.{lado}")
            if isinstance(d.get(lado), dict) and "custo_mes" not in d[lado]:
                erros.append(f"{n}.{lado}.custo_mes: mostre o custo de cada leitura (reais por mês, ou null se não muda custo)")
        if d.get("usada") not in ("a", "b"):
            erros.append(f"{n}.usada deve ser 'a' ou 'b'")
        erros += _texto_simples(d.get("motivo_da_escolha"), f"{n}.motivo_da_escolha", 240)
        erros += _texto_simples(d.get("explicacao_alternativa"), f"{n}.explicacao_alternativa", 240)
        pergunta = d.get("pergunta_orgao")
        if pergunta is not None:
            if not isinstance(pergunta, dict) or not _texto(pergunta.get("texto")):
                erros.append(f"{n}.pergunta_orgao: texto obrigatório (ou null)")
            elif pergunta.get("prazo_aberto") is not True:
                erros.append(f"{n}.pergunta_orgao: só com o prazo de esclarecimento aberto; com o prazo encerrado grave null")
    return erros


def _numero_edital(valor: object) -> float | None:
    return float(valor) if isinstance(valor, (int, float)) and not isinstance(valor, bool) else None


def validar_ordem_de_grandeza(edital: dict) -> list[str]:
    """Valor estimado contra a soma dos blocos do objeto: fator 10, 100 ou 1.000 é vírgula ou ponto trocado."""
    cab = edital.get("cabecalho") if isinstance(edital.get("cabecalho"), dict) else {}
    estimado = _numero_edital(cab.get("valor_estimado"))
    blocos = [b for b in edital.get("objeto_blocos") or [] if isinstance(b, dict) and _numero_edital(b.get("valor_anual"))]
    if not estimado or not blocos:
        return []
    soma = sum(_numero_edital(b["valor_anual"]) for b in blocos)
    razao = soma / estimado
    for fator in (10, 100, 1000):
        if abs(razao / fator - 1) < 0.02 or abs(razao * fator - 1) < 0.02:
            return [
                f"valor_estimado (R$ {estimado:,.2f}) e a soma dos blocos do objeto (R$ {soma:,.2f}) diferem por um fator "
                f"{fator}: confira o separador decimal (1.234,56 contra 1,234.56) no edital antes de seguir"
            ]
    return []


def validar_edital_v3(edital: dict) -> list[str]:
    """Campos da leitura da v3 (CONTRATO.md, seção 5). Presença exigida só em análise de 17/12/2026 em diante."""
    nova = analise_v3(edital)
    erros: list[str] = []
    cab = edital.get("cabecalho") if isinstance(edital.get("cabecalho"), dict) else {}

    def campo(nome: str, valor: object, obrigatorio: bool = True) -> object:
        if valor is None and nova and obrigatorio:
            erros.append(f"{nome} obrigatório (grave o que o edital diz, ou o objeto com o texto 'o edital não diz')")
        return valor

    crit = campo("cabecalho.criterio_julgamento", cab.get("criterio_julgamento"))
    if isinstance(crit, dict) and crit.get("tipo") not in CRITERIOS_JULGAMENTO:
        erros.append(f"cabecalho.criterio_julgamento.tipo deve ser um de {', '.join(CRITERIOS_JULGAMENTO)}")
    ve = campo("cabecalho.valor_e_teto", cab.get("valor_e_teto"))
    if isinstance(ve, dict):
        if ve.get("e_limite") not in (True, False, None):
            erros.append("cabecalho.valor_e_teto.e_limite deve ser true, false ou null")
        if ve.get("e_limite") is not None and not _texto(ve.get("fonte")):
            erros.append("cabecalho.valor_e_teto.fonte obrigatória quando o edital diz")
    ul = campo("cabecalho.unidade_lance", cab.get("unidade_lance"))
    if isinstance(ul, dict) and ul.get("unidade") not in UNIDADES_LANCE:
        erros.append(f"cabecalho.unidade_lance.unidade deve ser um de {', '.join(UNIDADES_LANCE)}")
    if isinstance(ul, dict) and ul.get("inclui_pecas") not in (True, False, None):
        erros.append("cabecalho.unidade_lance.inclui_pecas deve ser true (o edital manda somar a verba de peças no lance), false ou null")
    ac = cab.get("aceitabilidade")
    if ac is not None and (not isinstance(ac, dict) or not _texto(ac.get("fonte"))):
        erros.append("cabecalho.aceitabilidade: objeto com preco_maximo, inexequivel, desclassifica e fonte (ou ausente)")
    dl = cab.get("diferenca_entre_lances")
    if dl is not None and (not isinstance(dl, dict) or _numero_edital(dl.get("valor")) is None):
        erros.append("cabecalho.diferenca_entre_lances: {valor (número), unidade, fonte} ou null")
    consorcio = campo("consorcio", edital.get("consorcio"))
    if isinstance(consorcio, dict) and consorcio.get("permitido") not in ("sim", "nao", "edital_nao_diz"):
        erros.append("consorcio.permitido deve ser sim, nao ou edital_nao_diz")
    sub = campo("subcontratacao", edital.get("subcontratacao"))
    if isinstance(sub, dict) and sub.get("permitido") not in ("sim", "nao", "parcial", "edital_nao_diz"):
        erros.append("subcontratacao.permitido deve ser sim, nao, parcial ou edital_nao_diz")
    reg = edital.get("registro_precos")
    if isinstance(reg, dict) and reg.get("e_registro_precos") is True:
        garantia = campo("registro_precos.quantidade_garantida", reg.get("quantidade_garantida"))
        if isinstance(garantia, dict) and garantia.get("ha_garantia") not in (True, False, None):
            erros.append("registro_precos.quantidade_garantida.ha_garantia deve ser true, false ou null")
    for i, req in enumerate(edital.get("habilitacao") or []):
        if not isinstance(req, dict):
            continue
        fase = req.get("fase")
        if fase is None and nova:
            erros.append(f"habilitacao[{i}].fase obrigatória: {', '.join(FASES_EXIGENCIA)}")
        elif fase is not None and fase not in FASES_EXIGENCIA:
            erros.append(f"habilitacao[{i}].fase deve ser um de {', '.join(FASES_EXIGENCIA)}")
    if nova:
        for i, doc in enumerate(edital.get("documentos") or []):
            if isinstance(doc, dict) and doc.get("paginas_lidas") is None:
                erros.append(f"documentos[{i}].paginas_lidas obrigatório (ex.: \"1-56\"; \"todas\" quando leu tudo)")
        conf = campo("conferencias_leitura", edital.get("conferencias_leitura"))
        if isinstance(conf, dict):
            if conf.get("modelo_local") not in ("ok", "divergente", "nao_conferido"):
                erros.append("conferencias_leitura.modelo_local deve ser ok, divergente ou nao_conferido")
            if conf.get("ordem_de_grandeza") not in ("ok", "suspeito", "nao_conferido"):
                erros.append("conferencias_leitura.ordem_de_grandeza deve ser ok, suspeito ou nao_conferido")
            if conf.get("formulas_planilha_orgao") not in ("lidas", "sem_formulas", "nao_aplica"):
                erros.append("conferencias_leitura.formulas_planilha_orgao deve ser lidas, sem_formulas ou nao_aplica")
            for k, obs in enumerate(conf.get("observacoes") or []):
                if not isinstance(obs, dict) or obs.get("resultado") not in ("ok", "problema"):
                    erros.append(f"conferencias_leitura.observacoes[{k}].resultado deve ser ok ou problema")
                elif obs["resultado"] == "problema":
                    erros += _texto_simples(obs.get("explicacao_simples"), f"conferencias_leitura.observacoes[{k}].explicacao_simples")
        erros += validar_cruzamento(edital)
        visao = edital.get("visao_estrategica")
        if isinstance(visao, list) and cab.get("tipo_objeto") in ("manutencao", "misto") and not any(
            isinstance(v, dict) and v.get("id") == "especialidades" for v in visao
        ):
            erros.append("visao_estrategica sem 'Quais profissionais o edital exige?' (id especialidades)")
    erros += validar_divergencias(edital.get("divergencias"))
    erros += validar_ordem_de_grandeza(edital)
    return erros


def validar_precificacao_v3(prec: dict) -> list[str]:
    erros: list[str] = []
    decisao = prec.get("decisao_preco")
    if decisao is not None:
        if not isinstance(decisao, dict) or decisao.get("codigo") not in ("disputar", "nao_disputar_neste_preco"):
            erros.append("decisao_preco.codigo deve ser disputar ou nao_disputar_neste_preco")
        elif decisao["codigo"] == "nao_disputar_neste_preco" and decisao.get("lance_recomendado") is not None:
            erros.append("decisao_preco: com prejuízo no teto nenhum lance é recomendado (lance_recomendado null)")
    custo, preco = prec.get("custo_mensal"), prec.get("preco_mensal")
    trib, margem = prec.get("tributos_pct"), prec.get("margem_pct")
    if all(_numero_edital(v) is not None for v in (custo, preco, trib, margem)) and custo > 0 and preco > 0:
        # custo_mensal é sem tributos: a margem gravada tem de bater com (preço × (1 − tributos) − custo) ÷ preço
        esperada = (preco * (1 - trib / 100) - custo) / preco * 100
        if abs(esperada - margem) > 0.5:
            erros.append(
                f"custo_mensal deve ser o custo sem tributos: com custo {custo:,.0f}, preço {preco:,.0f} e tributos {trib}% a margem seria "
                f"{esperada:.1f}%, mas margem_pct é {margem}. Tire os tributos (e a margem) do custo_mensal; eles entram uma vez, no preço"
            )
    erros += validar_lance_com_pecas(prec)
    if prec.get("premissa_decisiva") is True:
        pior, base = prec.get("margem_premissa_pct"), prec.get("margem_pct")
        if _numero_edital(pior) is None:
            erros.append("premissa_decisiva exige margem_premissa_pct: a margem (em pontos percentuais) do lance se o dado não confirmado "
                         "ficar no valor esperado; o score tira pontos quando ela cai abaixo da mínima do grupo")
        elif _numero_edital(base) is not None and pior > base + 0.01:
            erros.append(f"margem_premissa_pct ({pior}) deve ser menor ou igual à margem_pct ({base})")
        else:
            estresse = [t for t in prec.get("sensibilidade") or []
                        if isinstance(t, dict) and _numero_edital(t.get("margem_pct")) is not None and abs(t["margem_pct"] - pior) <= 0.015]
            if estresse:
                erros.append(
                    f"margem_premissa_pct ({pior}) é a de um teste de estresse da sensibilidade ('{estresse[0].get('rotulo')}'). "
                    "Premissa decisiva é o caso esperado sobre dado não confirmado, não um teste de estresse (±20%, todos os custos sobem, "
                    "uma pessoa a mais): estresse fica só em `sensibilidade` e tira parte dos pontos pelo score. Se o caso esperado já está "
                    "no preço (verba toda usada ao custo cotado), não é premissa: grave premissa_decisiva false"
                )
    for i, f in enumerate(prec.get("falta_confirmar") or []):
        n = f"falta_confirmar[{i}]"
        if not isinstance(f, dict):
            erros.append(f"{n} deve ser um objeto")
            continue
        erros += _texto_simples(f.get("pergunta"), f"{n}.pergunta", 120)
        erros += _texto_simples(f.get("detalhe"), f"{n}.detalhe", 240)
        if _numero_edital(f.get("custo_cai_mes")) is None or f["custo_cai_mes"] < 0:
            erros.append(f"{n}.custo_cai_mes deve ser um valor em reais por mês (positivo)")
        if _numero_edital(f.get("margem_de_pct")) is None:
            erros.append(f"{n}.margem_de_pct obrigatório (margem do teto antes, em pontos percentuais)")
    juntas = prec.get("falta_confirmar_juntas")
    if juntas is not None and (not isinstance(juntas, dict) or _numero_edital(juntas.get("custo_cai_mes")) is None):
        erros.append("falta_confirmar_juntas: {custo_cai_mes, margem_de_pct, margem_para_pct, texto}")
    return erros


FORA_DO_LANCE_RE = re.compile(r"fora d[oa] lance|n[ãa]o entra(?:m)? no lance|s[óo] os? servi[çc]os", re.IGNORECASE)


def validar_lance_com_pecas(prec: dict) -> list[str]:
    """Edital que manda somar a verba de peças no lance (`lance_inclui_pecas: true`): preço, teto, faixas, custo e margem do
    arquivo são do lance TOTAL (serviços + verba de peças), e os serviços ficam como detalhe em `servicos`."""
    if prec.get("lance_inclui_pecas") is not True:
        return []
    erros: list[str] = []
    servicos, pecas = prec.get("servicos"), prec.get("pecas_no_lance")
    campos = ("preco_mensal", "preco_global", "custo_mensal", "tributos_pct")
    for nome, bloco in (("servicos", servicos), ("pecas_no_lance", pecas)):
        if not isinstance(bloco, dict) or any(_numero_edital(bloco.get(c)) is None for c in campos):
            erros.append(f"lance_inclui_pecas: {nome} deve trazer {', '.join(campos)} (números)")
    if erros:
        return erros
    if not _texto(pecas.get("fonte")):
        erros.append("pecas_no_lance.fonte obrigatória: a cláusula do edital que manda somar a verba de peças no lance")
    preco, glob, custo, trib = (prec.get(c) for c in ("preco_mensal", "preco_global", "custo_mensal", "tributos_pct"))
    soma = lambda c: servicos[c] + pecas[c]  # noqa: E731
    for c, valor in (("preco_mensal", preco), ("preco_global", glob), ("custo_mensal", custo)):
        if _numero_edital(valor) is None or abs(valor - soma(c)) > max(1.0, abs(valor) * 0.0005):
            erros.append(f"lance_inclui_pecas: {c} do arquivo ({valor}) deve ser serviços + peças ({soma(c):.2f}), o lance total do sistema do órgão")
    if _numero_edital(trib) is not None and preco and abs(trib - (servicos["tributos_pct"] * servicos["preco_mensal"] + pecas["tributos_pct"] * pecas["preco_mensal"]) / preco) > 0.1:
        erros.append("lance_inclui_pecas: tributos_pct do arquivo deve ser a alíquota média do lance total (tributos dos serviços e das peças ponderados pelo preço)")
    verba = pecas["preco_mensal"]
    for i, faixa in enumerate(prec.get("faixas_lance") or []):
        if isinstance(faixa, dict) and _numero_edital(faixa.get("preco_mensal")) is not None and faixa["preco_mensal"] <= verba:
            erros.append(f"faixas_lance[{i}]: preço de R$ {faixa['preco_mensal']:,.0f} não passa da verba de peças (R$ {verba:,.0f}): a faixa tem de ser do lance total")
        if isinstance(faixa, dict) and faixa.get("tipo") == "alvo" and _numero_edital(faixa.get("preco_mensal")) is not None and abs(faixa["preco_mensal"] - preco) > 1:
            erros.append("faixas_lance: o preço-alvo deve ser o preco_mensal do arquivo (lance total)")
    teto = prec.get("valor_estimado_disputado")
    for faixa in prec.get("faixas_lance") or []:
        if isinstance(faixa, dict) and faixa.get("tipo") == "teto" and _numero_edital(teto) and _numero_edital(faixa.get("preco_global")) is not None \
                and abs(faixa["preco_global"] - teto) > teto * 0.01:
            erros.append("faixas_lance: o teto deve ser o valor orçado do que se disputa (serviços + verba de peças), não só os serviços")
    for i, c in enumerate(prec.get("cenarios") or []):
        if isinstance(c, dict) and _numero_edital(c.get("preco_mensal")) is not None and c["preco_mensal"] <= verba:
            erros.append(f"cenarios[{i}]: preço de R$ {c['preco_mensal']:,.0f} não passa da verba de peças: o cenário tem de ser do lance total")
    decisao = prec.get("decisao_preco")
    if isinstance(decisao, dict) and decisao.get("codigo") == "disputar" and _numero_edital(decisao.get("lance_recomendado")) is not None \
            and abs(decisao["lance_recomendado"] - preco) > 1:
        erros.append("decisao_preco.lance_recomendado deve ser o preco_mensal do arquivo (lance total)")
    textos = [("resumo", prec.get("resumo")), ("recomendacao", prec.get("recomendacao"))] + [
        (f"condicoes[{i}].texto", c.get("texto")) for i, c in enumerate(prec.get("condicoes") or []) if isinstance(c, dict)] + [
        (f"componentes[{i}].{k}", c.get(k)) for i, c in enumerate(prec.get("componentes") or []) if isinstance(c, dict) for k in ("fonte", "resumo")] + [
        (f"faixas_lance[{i}].explicacao", c.get("explicacao")) for i, c in enumerate(prec.get("faixas_lance") or []) if isinstance(c, dict)]
    for nome, texto in textos:
        if isinstance(texto, str) and FORA_DO_LANCE_RE.search(texto):
            erros.append(f"{nome}: diz que a verba de peças fica fora do lance, mas lance_inclui_pecas é true (o lance do sistema soma serviços e peças)")
    return erros


def validar_lance_x_edital(edital: dict, prec: dict) -> list[str]:
    """O que o edital diz sobre peças no lance (`cabecalho.unidade_lance.inclui_pecas`) e o que a precificação grava têm de bater."""
    ul = ((edital or {}).get("cabecalho") or {}).get("unidade_lance")
    quer = ul.get("inclui_pecas") if isinstance(ul, dict) else None
    tem = prec.get("lance_inclui_pecas") is True
    if quer is True and not tem:
        return ["precificacao.json: o edital manda somar a verba de peças no lance (cabecalho.unidade_lance.inclui_pecas), "
                "então preço, teto, faixas e margem são do lance total: grave lance_inclui_pecas, servicos e pecas_no_lance"]
    if quer is False and tem:
        return ["precificacao.json: lance_inclui_pecas é true, mas o edital diz que o lance não soma peças (cabecalho.unidade_lance.inclui_pecas false)"]
    return []


def validar_carga(carga: dict) -> list[str]:
    """`analise/carga.json`: com preventiva no escopo, a carga sai mês a mês, e os campos que o painel lê não saem vazios."""
    if not isinstance(carga, dict):
        return ["carga.json deve ser um objeto"]
    exige = carga.get("exige_calendario")
    if exige is None:  # arquivo sem a marca: vale a regra quando há carga
        exige = bool(carga.get("necessario_h_mes"))
    erros: list[str] = []
    if exige:
        if len(carga.get("meses") or []) != 12:
            erros.append("carga.json: meses vazio ou incompleto; a carga sai mês a mês, do calendário de visitas (use `aparelhos` no gerar_analise.py)")
        if not carga.get("mes_pesado"):
            erros.append("carga.json: mes_pesado vazio")
        for campo in ("familias", "tipos_de_visita", "parametros", "versoes"):
            if not carga.get(campo):
                erros.append(f"carga.json: {campo} vazio")
    for f in carga.get("familias") or []:
        if isinstance(f, dict) and f.get("distribuicao") == "concentrada" and not _texto(f.get("concentrada_fonte")):
            erros.append(f"carga.json: {f.get('grupo')} tem as visitas concentradas no mesmo mês sem a cláusula do edital que manda "
                         "(concentrar_fonte); sem ela as visitas maiores se escalonam pelos meses")
    for f in carga.get("por_funcao") or []:
        if isinstance(f, dict) and f.get("demanda_h_mes") and not f.get("oferta_h_mes") and not f.get("motivo"):
            erros.append(f"carga.json: {f.get('funcao')} tem trabalho e 0 h de oferta, sem explicação (motivo)")
    return erros


def _validar_itens(itens: list, nome: str) -> list[str]:
    erros = []
    for i, item in enumerate(itens):
        if not isinstance(item, dict):
            continue
        flag = item.get("depende_lance")
        if flag is not None and not isinstance(flag, bool):
            erros.append(f"{nome}[{i}].depende_lance deve ser booleano")
        elif flag is not True and depende_do_lance(item):
            erros.append(f"{nome}[{i}] ({item.get('exigencia') or item.get('rotulo')}): marque depende_lance: true")
    return erros


def a_fazer(item: dict) -> bool:
    """Exigência que o card mostra como "a fazer": não atende ou tem providência em `acao`."""
    acao = item.get("acao")
    tem_acao = isinstance(acao, dict) and _texto(acao.get("o_que"))
    return item.get("situacao") != "atende" or tem_acao


def _texto_exigencia(item: dict) -> str:
    return " ".join(str(item.get(c) or "") for c in ("rotulo", "exigencia"))


def _validar_niveis(empresa: dict, e: int) -> list[str]:
    """Nível e agrupamento das pendências (CONTRATO.md, "Níveis e agrupamento das pendências").

    Só vale para a empresa que já usa `nivel` (análise nova); análise antiga sem o campo continua válida.
    """
    erros: list[str] = []
    exigencias = [x for x in empresa.get("exigencias") or [] if isinstance(x, dict)]
    usa_nivel = any("nivel" in x for x in exigencias)
    vistos: set[str] = set()
    for i, item in enumerate(empresa.get("exigencias") or []):
        if not isinstance(item, dict):
            continue
        nome = f"empresas[{e}].exigencias[{i}]"
        rotulo = item.get("rotulo") or item.get("exigencia") or item.get("id")
        ident = item.get("id")
        if usa_nivel and _texto(ident):
            if ident in vistos:
                erros.append(f"{nome}: id '{ident}' repetido na empresa; emita cada pendência uma vez")
            vistos.add(ident)
        nivel = item.get("nivel")
        grupo_aviso = item.get("grupo_aviso")
        if nivel is not None and nivel not in NIVEIS_PENDENCIA:
            erros.append(f"{nome}.nivel deve ser um de {', '.join(NIVEIS_PENDENCIA)}")
            continue
        if grupo_aviso is not None:
            if grupo_aviso not in GRUPOS_AVISO:
                erros.append(f"{nome}.grupo_aviso deve ser um de {', '.join(GRUPOS_AVISO)}")
            elif nivel != "rotina":
                erros.append(f"{nome}.grupo_aviso só vale com nivel 'rotina'")
        if usa_nivel and nivel is None and a_fazer(item):
            erros.append(f"{nome} ({rotulo}): pendência sem nivel (inabilita, atencao ou rotina)")
        if nivel in ("inabilita", "atencao") and a_fazer(item) and not _texto(item.get("motivo")):
            erros.append(
                f"{nome} ({rotulo}): nivel '{nivel}' exige motivo (a lacuna, a ressalva ou o caminho conhecido), "
                "inclusive com situacao 'atende'"
            )
        if (
            item.get("situacao") == "atende"
            and ACERVO_PROFISSIONAL_RE.search(_texto_exigencia(item))
            and PROFISSIONAL_FORA_QUADRO_RE.search(str(item.get("prova") or ""))
        ):
            erros.append(
                f"{nome} ({rotulo}): a prova diz que o profissional não é RT atual nem do quadro; use situacao "
                "'parcial' com nivel 'atencao' se o edital aceita membro da equipe (ação: compromisso de participar) "
                "ou 'inabilita' se exige vínculo na sessão, com o motivo"
            )
        if nivel == "rotina":
            if grupo_aviso is None:
                erros.append(f"{nome} ({rotulo}): nivel 'rotina' exige grupo_aviso (certidoes_rotina ou declaracoes)")
            rotulo_txt = str(item.get("rotulo") or item.get("exigencia") or "")
            declaracao = bool(DECLARACAO_RE.search(rotulo_txt))
            sicaf = bool(SICAF_RE.search(rotulo_txt))
            so_emitir = _nivel_falta(item) == "emitir"  # atestado já provado na pasta: só juntar (v3)
            if not declaracao and not sicaf and not so_emitir and NUNCA_ROTINA_RE.search(rotulo_txt):
                erros.append(
                    f"{nome} ({rotulo}): atestado, CAT, registro no conselho, ato societário, balanço, capital, "
                    "credenciamento ou documento de terceiro não é rotina; use 'inabilita' ou 'atencao'"
                )
            elif grupo_aviso == "declaracoes" and not DECLARACAO_RE.search(_texto_exigencia(item)):
                erros.append(f"{nome} ({rotulo}): grupo 'declaracoes' só para declaração redigida pela empresa")
    return erros


def _validar_rotulos_entre_empresas(hab: dict) -> list[str]:
    """O mesmo `id` tem o mesmo `rotulo` em todas as empresas: a chave do checklist do card vem do rótulo."""
    if not any(
        isinstance(x, dict) and "nivel" in x
        for emp in hab.get("empresas") or []
        for x in emp.get("exigencias") or []
    ):
        return []
    erros: list[str] = []
    rotulos: dict[str, str] = {}
    for emp in hab.get("empresas") or []:
        for item in emp.get("exigencias") or []:
            if not isinstance(item, dict) or not _texto(item.get("id")):
                continue
            rotulo = str(item.get("rotulo") or "")
            anterior = rotulos.setdefault(item["id"], rotulo)
            if anterior != rotulo:
                erros.append(
                    f"{item['id']}: rotulo diferente entre empresas ('{anterior}' x '{rotulo}'); use o rótulo do edital"
                )
    return erros


# Certidão ou consulta de rotina emitida na internet (estimativa para análises antigas sem `nivel`).
CERTIDAO_ROTINA_RE = re.compile(
    r"FGTS|\bCRF\b|fal[eê]ncia|recupera[cç][aã]o judicial|concordata|\bCNDT\b|trabalhist|RFB|PGFN|federal"
    r"|estadual|distrital|municipal|fazenda|tribut|\bCNPJ\b|SICAF|\bCEIS\b|\bCNEP\b|CADIN|san[cç][oõ]|inid[oô]ne"
    r"|improbidade|impedid|cadastro|inscri[cç][aã]o|certid[aã]o negativa|regularidade",
    re.IGNORECASE,
)
NAO_APROFUNDADA_RE = re.compile(r"n[ãa]o aprofundada|n[ãa]o avaliada em profundidade", re.IGNORECASE)


def estimar_nivel(item: dict) -> tuple[str, str | None]:
    """Nível e grupo de uma pendência sem `nivel` (análise antiga), pela mesma régua do contrato.

    Serve para contar avisos antes/depois; não substitui o `nivel` que a análise nova grava.
    """
    if item.get("nivel") in NIVEIS_PENDENCIA:
        return item["nivel"], item.get("grupo_aviso")
    rotulo = str(item.get("rotulo") or item.get("exigencia") or "")
    if DECLARACAO_RE.search(rotulo):
        return "rotina", "declaracoes"
    decisiva = NUNCA_ROTINA_RE.search(rotulo) and not SICAF_RE.search(rotulo)
    if decisiva:
        return ("atencao" if item.get("situacao") == "atende" else "inabilita"), None
    if CERTIDAO_ROTINA_RE.search(rotulo):
        if item.get("situacao") in ("nao_atende", "parcial"):
            return "atencao", None
        return "rotina", "certidoes_rotina"
    return ("inabilita" if item.get("risco_principal") else "atencao"), None


def resumo_pendencias(hab: dict) -> list[dict]:
    """Por empresa aprofundada: pendências a fazer por nível e quantas linhas o card mostra com o agrupamento."""
    saida = []
    for emp in hab.get("empresas") or []:
        if not isinstance(emp, dict):
            continue
        if NAO_APROFUNDADA_RE.search(f"{emp.get('resumo') or ''} {emp.get('resultado') or ''}"):
            continue
        itens = [x for x in emp.get("exigencias") or [] if isinstance(x, dict) and a_fazer(x)]
        contagem = {n: 0 for n in NIVEIS_PENDENCIA}
        grupos: dict[str, list[str]] = {g: [] for g in GRUPOS_AVISO}
        destacadas = []
        estimado = False
        for x in itens:
            estimado = estimado or x.get("nivel") not in NIVEIS_PENDENCIA
            nivel, grupo = estimar_nivel(x)
            contagem[nivel] += 1
            if nivel == "rotina" and grupo in grupos:
                grupos[grupo].append(str(x.get("rotulo") or x.get("id")))
            else:
                destacadas.append((NIVEIS_PENDENCIA.index(nivel), x.get("ordem_edital") or 999, nivel, x))
        destacadas.sort(key=lambda t: (t[0], t[1]))
        linhas = [f"[{n}] {x.get('id') or ''} {x.get('rotulo') or ''}".strip() for _, _, n, x in destacadas]
        if grupos["certidoes_rotina"]:
            linhas.append(f"Certidões de rotina: {len(grupos['certidoes_rotina'])} a emitir/renovar")
        if grupos["declaracoes"]:
            linhas.append(f"Declarações a gerar ({len(grupos['declaracoes'])})")
        saida.append({
            "empresa": emp.get("empresa"), "a_fazer": len(itens), "por_nivel": contagem,
            "linhas_card": len(linhas), "linhas": linhas, "grupos": grupos, "nivel_estimado": estimado,
            "inabilita": [x.get("id") for _, _, n, x in destacadas if n == "inabilita"],
        })
    return saida


def _validar_textos_sem_codigo(hab: dict) -> list[str]:
    """O `id` vai só em campo de referência; texto que o card mostra a pessoas não leva `hab-NNN` (análise nova)."""
    empresas = [e for e in hab.get("empresas") or [] if isinstance(e, dict)]
    if not any(isinstance(x, dict) and "nivel" in x for e in empresas for x in e.get("exigencias") or []):
        return []
    erros: list[str] = []
    textos = [("resultado", hab.get("resultado"))]
    for e, emp in enumerate(empresas):
        textos.append((f"empresas[{e}].resumo", emp.get("resumo")))
        textos += [(f"empresas[{e}].pendencias[{i}]", t.get("texto") if isinstance(t, dict) else t)
                   for i, t in enumerate(emp.get("pendencias") or [])]
        for i, x in enumerate(emp.get("exigencias") or []):
            if isinstance(x, dict):
                acao = x.get("acao") if isinstance(x.get("acao"), dict) else {}
                textos += [(f"empresas[{e}].exigencias[{i}].motivo", x.get("motivo")),
                           (f"empresas[{e}].exigencias[{i}].acao.o_que", acao.get("o_que"))]
                textos += [(f"empresas[{e}].exigencias[{i}].prova_itens[{j}].{c}", t.get(c))
                           for j, t in enumerate(x.get("prova_itens") if isinstance(x.get("prova_itens"), list) else [])
                           if isinstance(t, dict) for c in ("rotulo", "texto")]
    for nome, texto in textos:
        if isinstance(texto, str) and CODIGO_PENDENCIA_RE.search(texto):
            erros.append(f"{nome}: tire o código interno ({CODIGO_PENDENCIA_RE.search(texto).group(0)}) do texto; "
                         "cite a exigência pelo rótulo")
    return erros


def _validar_referencias(hab: dict) -> list[str]:
    """`pendencias[]` como `{ref}` ou `{ref: null, texto, nivel}` e `ultima_conferencia.ainda_pendentes_ref`."""
    erros: list[str] = []
    todos_ids: set[str] = set()
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict):
            continue
        exigencias = [x for x in emp.get("exigencias") or [] if isinstance(x, dict)]
        ids = {x.get("id") for x in exigencias if _texto(x.get("id"))}
        todos_ids |= ids
        usa_nivel = any("nivel" in x for x in exigencias)
        vistos: set[str] = set()
        for i, p in enumerate(emp.get("pendencias") or []):
            nome = f"empresas[{e}].pendencias[{i}]"
            if isinstance(p, str):
                if usa_nivel:
                    erros.append(f"{nome}: em análise nova use {{\"ref\": \"hab-NNN\"}} ou {{\"ref\": null, \"texto\", \"nivel\"}}")
                continue
            if not isinstance(p, dict):
                erros.append(f"{nome}: deve ser objeto {{ref}} ou texto (legado)")
                continue
            ref = p.get("ref")
            if ref is None:
                if not _texto(p.get("texto")):
                    erros.append(f"{nome}: pendência sem ref precisa de texto")
                if p.get("nivel") not in NIVEIS_PENDENCIA:
                    erros.append(f"{nome}: pendência sem ref precisa de nivel ({', '.join(NIVEIS_PENDENCIA)})")
            elif not isinstance(ref, str) or ref not in ids:
                erros.append(f"{nome}: ref {ref!r} não é id de exigência desta empresa")
            elif ref in vistos:
                erros.append(f"{nome}: ref '{ref}' repetida; cada pendência aparece uma vez")
            else:
                vistos.add(ref)
    conferencia = hab.get("ultima_conferencia")
    refs = conferencia.get("ainda_pendentes_ref") if isinstance(conferencia, dict) else None
    if refs is not None:
        if not isinstance(refs, list):
            erros.append("ultima_conferencia.ainda_pendentes_ref deve ser lista de ids")
        else:
            for ref in refs:
                if not isinstance(ref, str) or ref not in todos_ids:
                    erros.append(f"ultima_conferencia.ainda_pendentes_ref: {ref!r} não é id de exigência")
    return erros


BASTIDOR_BUSCA_RE = re.compile(
    r"\brodada\b|ferramenta|pagin[ae]|\bdevolveu\b|\bretornou\b|foram lidos|\bbusca por\b|\bd\d{2,}\b", re.IGNORECASE
)
CONTAGEM_PENDENCIAS_RE = re.compile(
    r"\b(?:\d+|dois|duas|tr[êe]s|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|qua?torze|quinze|dezesseis|dezessete|dezoito|dezenove|vinte)\s+(?:pend[êe]ncias?|exig[êe]ncias?\s+(?:a fazer|pendentes?|em aberto)|inabilit\w*|de aten[çc][ãa]o|de rotina|a fazer)\b",
    re.IGNORECASE,
)
ATO_SOCIETARIO_RE = re.compile(
    r"ato constitutivo|contrato social|estatuto|altera[çc][ãa]o contratual|consolida[çc][ãa]o contratual|ato societ", re.IGNORECASE
)
PROVA_INEXISTENCIA_RE = re.compile(
    r"n[ãa]o (?:existe|est[áa] registrad|foi registrad|consta (?:da|na) junta)|inexistente|sem registro", re.IGNORECASE
)
ACERVO_PROFISSIONAL_RE = re.compile(r"\bCATs?\b|acervo t[ée]cnico|atestado|t[ée]cnico[- ]profissional", re.IGNORECASE)
PROFISSIONAL_FORA_QUADRO_RE = re.compile(
    r"(?:n[ãa]o|nenhum\w*(?: dos \w+)?)\s+(?:consta\w*|[ée]|s[ãa]o|est[áa]\w*|aparece\w*|figura\w*)\s+"
    r"(?:mais\s+)?(?:como\s+|entre\s+(?:os\s+)?|no\s+)?(?:o\s+|um\s+)?"
    r"(?:RTs?\b|respons[áa]ve(?:l|is)\s+t[ée]cnic|quadro)",
    re.IGNORECASE,
)
CAMPOS_REFERENCIA = {"id", "ref", "ainda_pendentes_ref", "caminho", "arquivos", "tipo"}


def textos_com_codigo(dados, caminho: str = "") -> list[str]:
    """Textos (fora dos campos de referência) com `hab-NNN`, `H-18` ou `P-3`: o card não retira esses códigos."""
    erros = []
    if isinstance(dados, dict):
        for k, v in dados.items():
            if k not in CAMPOS_REFERENCIA:
                erros += textos_com_codigo(v, f"{caminho}.{k}" if caminho else k)
    elif isinstance(dados, list):
        for i, v in enumerate(dados):
            erros += textos_com_codigo(v, f"{caminho}[{i}]")
    elif isinstance(dados, str) and CODIGO_PENDENCIA_RE.search(dados):
        erros.append(
            f"{caminho}: tire o código interno ({CODIGO_PENDENCIA_RE.search(dados).group(0)}) do texto; "
            "cite a exigência pelo nome"
        )
    return erros


def _empresa_usa_nivel(emp: dict) -> bool:
    return any(isinstance(x, dict) and "nivel" in x for x in emp.get("exigencias") or [])


def contagem_na_prosa(textos) -> list[str]:
    """Prosa sem número de pendências: só a tela conta (checklist, depois do lance)."""
    erros = []
    for nome, texto in textos:
        achado = CONTAGEM_PENDENCIAS_RE.search(texto) if isinstance(texto, str) else None
        if achado:
            erros.append(
                f"{nome}: tire o número de pendências (\"{achado.group(0)}\"); a tela conta com a regra dela. "
                "Diga o que decide pelo rótulo curto"
            )
    return erros


def _textos_prosa_habilitacao(hab: dict) -> list:
    textos = [("resultado", hab.get("resultado"))]
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict) or not _empresa_usa_nivel(emp):
            continue
        textos += [(f"empresas[{e}].resumo", emp.get("resumo")), (f"empresas[{e}].resultado", emp.get("resultado"))]
        conf = emp.get("ultima_conferencia")
        if isinstance(conf, dict):
            textos.append((f"empresas[{e}].ultima_conferencia.resumo", conf.get("resumo")))
    if not any(_empresa_usa_nivel(e) for e in hab.get("empresas") or [] if isinstance(e, dict)):
        return []
    return textos


def _validar_ato_societario(hab: dict) -> list[str]:
    """Ato societário só é `inabilita` com prova, no motivo, de que o ato exigido não existe ou não está registrado."""
    erros = []
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict):
            continue
        for i, x in enumerate(emp.get("exigencias") or []):
            if not isinstance(x, dict) or x.get("nivel") != "inabilita" or not a_fazer(x):
                continue
            if ATO_SOCIETARIO_RE.search(str(x.get("rotulo") or "")) and not PROVA_INEXISTENCIA_RE.search(str(x.get("motivo") or "")):
                erros.append(
                    f"empresas[{e}].exigencias[{i}] ({x.get('rotulo')}): ato societário está em registro público; use "
                    "nivel \"atencao\" com a ação de pedir a certidão na Junta, ou prove no motivo que o ato não existe "
                    "ou não está registrado"
                )
    return erros


def _validar_pesquisa_incompleta(hab: dict) -> list[str]:
    """`pesquisa_incompleta[].motivo` diz o efeito para quem lê, sem código nem bastidor da busca."""
    erros = []
    for i, item in enumerate(hab.get("pesquisa_incompleta") or []):
        motivo = item.get("motivo") if isinstance(item, dict) else None
        if not isinstance(motivo, str):
            continue
        nome = f"pesquisa_incompleta[{i}].motivo"
        if CODIGO_PENDENCIA_RE.search(motivo):
            erros.append(f"{nome}: tire o código interno ({CODIGO_PENDENCIA_RE.search(motivo).group(0)}) do texto")
        achado = BASTIDOR_BUSCA_RE.search(motivo)
        if achado:
            erros.append(
                f"{nome}: tire o bastidor da busca (\"{achado.group(0)}\"); diga o que ficou sem conferir e o efeito, "
                "ex.: \"Atestados de disjuntor conferidos só em parte no Cérebro; pode haver prova não lida\""
            )
    return erros


def _validar_prova_topicos(hab: dict) -> list[str]:
    """`prova_itens` (opcional) e a prova de quem inabilita em linhas, nunca num parágrafo longo."""
    gerado = hab.get("gerado_em")
    nova = isinstance(gerado, str) and gerado >= PROVA_TOPICOS_DESDE
    erros: list[str] = []
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict):
            continue
        for i, x in enumerate(emp.get("exigencias") or []):
            if not isinstance(x, dict):
                continue
            nome = f"empresas[{e}].exigencias[{i}]"
            itens = x.get("prova_itens")
            if itens is not None and not (
                isinstance(itens, list)
                and PROVA_ITENS_MIN <= len(itens) <= PROVA_ITENS_MAX
                and all(isinstance(t, dict) and _texto(t.get("rotulo")) and _texto(t.get("texto")) for t in itens)
            ):
                erros.append(f"{nome}.prova_itens deve ter de {PROVA_ITENS_MIN} a {PROVA_ITENS_MAX} objetos {{rotulo, texto}}")
                continue
            for j, t in enumerate(itens or []):
                if len(t["rotulo"].strip()) > PROVA_ROTULO_MAX:
                    erros.append(f"{nome}.prova_itens[{j}].rotulo com mais de {PROVA_ROTULO_MAX} caracteres")
            if not nova:
                continue
            prova = x.get("prova") if isinstance(x.get("prova"), str) else ""
            textos = [prova] + [t[c] for t in itens or [] for c in ("rotulo", "texto")]
            if any(EXIGIDO_RE.search(t) for t in textos):
                erros.append(f"{nome}: não comece prova nem prova_itens com \"Exigido:\"; a tela já mostra \"O edital exige\"")
            corpo = COPIAS_RE.sub("", prova).strip()
            if x.get("nivel") == "inabilita" and not itens and len(corpo) > PROVA_PARAGRAFO_MAX and "\n" not in corpo:
                erros.append(
                    f"{nome} ({x.get('rotulo')}): prova num parágrafo de {len(corpo)} caracteres; grave prova_itens "
                    "(2 a 4 tópicos) e a prova em linhas \"- Rótulo: texto\", com \"Cópias: ...\" na última linha"
                )
    return erros


def _validar_prova_sem_bastidor(hab: dict) -> list[str]:
    """`prova`, `prova_itens`, `prova_curta` e `motivo` dizem o que o documento comprova, não como ele foi lido."""
    gerado = hab.get("gerado_em")
    if not (isinstance(gerado, str) and gerado >= PROVA_SEM_BASTIDOR_DESDE):
        return []
    erros: list[str] = []
    for e, emp in enumerate(hab.get("empresas") or []):
        if not isinstance(emp, dict):
            continue
        for i, x in enumerate(emp.get("exigencias") or []):
            if not isinstance(x, dict):
                continue
            prova = x.get("prova")
            textos = [("prova", LINHA_COPIAS_RE.sub("", prova) if isinstance(prova, str) else None),
                      ("prova_curta", x.get("prova_curta")), ("motivo", x.get("motivo"))]
            itens = x.get("prova_itens")
            textos += [(f"prova_itens[{j}].{c}", t.get(c))
                       for j, t in enumerate(itens if isinstance(itens, list) else [])
                       if isinstance(t, dict) for c in ("rotulo", "texto")]
            for campo, texto in textos:
                achado = BASTIDOR_PROVA_RE.search(texto) if isinstance(texto, str) else None
                if achado:
                    erros.append(
                        f"empresas[{e}].exigencias[{i}].{campo} ({x.get('rotulo')}): tire \"{achado.group(0).strip()}\"; "
                        "cite o documento em linguagem natural, sem falar da leitura, e deixe nome de arquivo e link "
                        "só na última linha \"Cópias: ...\""
                    )
    return erros


def validar_habilitacao(hab: dict) -> list[str]:
    erros: list[str] = (
        _validar_rotulos_entre_empresas(hab) + _validar_textos_sem_codigo(hab) + _validar_referencias(hab)
        + _validar_pesquisa_incompleta(hab) + _validar_ato_societario(hab)
        + contagem_na_prosa(_textos_prosa_habilitacao(hab))
        + validar_texto_habilitacao(hab)
        + _validar_prova_topicos(hab)
        + _validar_prova_sem_bastidor(hab)
    )
    for e, empresa in enumerate(hab.get("empresas") or []):
        exigencias = empresa.get("exigencias") or []
        erros += _validar_itens(exigencias, f"empresas[{e}].exigencias")
        erros += _validar_niveis(empresa, e)
        erros += _validar_justificativas(empresa, e, analise_v3(hab))
        for i, item in enumerate(exigencias):
            if not isinstance(item, dict):
                continue
            acao = item.get("acao")
            if isinstance(acao, dict):
                contexto = " ".join(
                    str(v or "")
                    for v in (item.get("rotulo"), item.get("exigencia"), item.get("motivo"), acao.get("o_que"))
                )
                erros += _checar_marca_nao_procurada(
                    acao.get("o_que"), contexto, f"empresas[{e}].exigencias[{i}].acao.o_que"
                )
    return erros


def validar_indice(indice: dict) -> list[str]:
    erros = _validar_itens(indice.get("itens") or [], "itens")
    for i, item in enumerate(indice.get("itens") or []):
        if item.get("depende_lance") is True and item.get("situacao") == "OK" and item.get("lance_informado") is not True:
            erros.append(f"itens[{i}] ({item.get('exigencia')}): depende do lance e não pode estar OK sem lance_informado: true")
    return erros


EMPRESAS_ACEITAS = ("realmak", "aforca", "nortfort", "una", "sublime")
TIPOS_TECNICA = ("manutencao", "fornecimento")
HTMLS_OBRIGATORIOS_TECNICA = {
    "manutencao": ("analise/analise-manutencao.html", "analise/analise-manutencao-relatorio.html"),
    "fornecimento": ("analise/analise-fornecimento.html",),
}
RESSALVA_TEXTO_MAX = 200
ATENCAO_TEC_TITULO_MAX = 120
ATENCAO_TEC_ACAO_MAX = 200
ENTREGA_VIGENCIA_MAX = 120
PERIODO_VIGENCIA_RE = re.compile(r"\b(\d+)\s*(meses|mês|mes|anos?)\b", re.IGNORECASE)
TERMO_VIGENCIA_RE = re.compile(r"\b(?:prorrog[aá]vel|vig[eê]ncia)\b", re.IGNORECASE)


def _caminho_relativo_seguro(caminho: object) -> bool:
    if not isinstance(caminho, str):
        return False
    limpo = caminho.strip()
    if not limpo or limpo.startswith("/") or "\\" in limpo:
        return False
    partes = limpo.split("/")
    return not any(p in ("", ".", "..") for p in partes)


def _chave_titulo(texto) -> str:
    return " ".join(str(texto or "").lower().split()).rstrip(".")


def _validar_conclusao_tecnica(tec: dict) -> list[str]:
    erros: list[str] = []
    conclusao = tec.get("conclusao")
    if conclusao is None:
        return erros
    if not isinstance(conclusao, dict):
        return ["conclusao deve ser objeto JSON"]
    refs_ressalvas: set = set()
    refs_por_titulo = {
        _chave_titulo(a.get("titulo")): a.get("ref")
        for a in conclusao.get("atencao") or []
        if isinstance(a, dict) and isinstance(a.get("titulo"), str) and isinstance(a.get("ref"), str)
    }
    ressalvas = conclusao.get("ressalvas")
    if ressalvas is not None:
        if not isinstance(ressalvas, list):
            erros.append("conclusao.ressalvas deve ser lista")
        else:
            for i, item in enumerate(ressalvas):
                nome = f"conclusao.ressalvas[{i}]"
                if isinstance(item, dict):
                    texto, ref = item.get("texto"), item.get("ref")
                    if not (isinstance(ref, str) and REF_PENDENCIA_RE.match(ref)):
                        erros.append(f"{nome}.ref deve ser o id da pendência na habilitação (ex.: hab-019)")
                    elif ref in refs_ressalvas:
                        erros.append(f"{nome}.ref '{ref}' repetida; uma ressalva por pendência")
                    refs_ressalvas.add(ref)
                    sobra = set(item) - {"texto", "ref"}
                    if sobra:
                        erros.append(
                            f"{nome}: objeto só com texto e ref (sobrou {', '.join(sorted(sobra))}); "
                            "o_que_fazer e fonte vão em conclusao.atencao[]"
                        )
                elif isinstance(item, str):
                    texto = item
                    ref_atencao = refs_por_titulo.get(_chave_titulo(item))
                    if ref_atencao:
                        erros.append(
                            f"{nome} é a pendência {ref_atencao} de conclusao.atencao[]; grave {{\"texto\", \"ref\": \"{ref_atencao}\"}}"
                        )
                else:
                    erros.append(f"{nome} deve ser texto ou {{texto, ref}} quando vier de uma exigência")
                    continue
                if not isinstance(texto, str) or not texto.strip():
                    erros.append(f"{nome} vazio")
                elif len(texto) > RESSALVA_TEXTO_MAX:
                    erros.append(f"{nome} com mais de {RESSALVA_TEXTO_MAX} caracteres")
            if ressalvas:
                for i, a in enumerate(conclusao.get("atencao") or []):
                    ref = a.get("ref") if isinstance(a, dict) else None
                    if isinstance(ref, str) and REF_PENDENCIA_RE.match(ref) and ref not in refs_ressalvas:
                        erros.append(
                            f"conclusao.atencao[{i}] aponta {ref}, mas nenhuma ressalva traz essa ref: grave a ressalva "
                            f"dessa pendência como {{\"texto\", \"ref\": \"{ref}\"}} (troque a string que fala dela)"
                        )
    atencao = conclusao.get("atencao")
    if atencao is not None:
        if not isinstance(atencao, list):
            erros.append("conclusao.atencao deve ser lista")
        else:
            for i, item in enumerate(atencao):
                nome = f"conclusao.atencao[{i}]"
                if not isinstance(item, dict):
                    erros.append(f"{nome} deve ser objeto {{titulo, o_que_fazer, fonte}}")
                    continue
                titulo = item.get("titulo")
                if not _texto(titulo):
                    erros.append(f"{nome}.titulo obrigatório")
                elif len(str(titulo)) > ATENCAO_TEC_TITULO_MAX:
                    erros.append(f"{nome}.titulo com mais de {ATENCAO_TEC_TITULO_MAX} caracteres")
                acao = item.get("o_que_fazer")
                if acao is not None and not isinstance(acao, str):
                    erros.append(f"{nome}.o_que_fazer deve ser texto")
                elif isinstance(acao, str) and len(acao) > ATENCAO_TEC_ACAO_MAX:
                    erros.append(f"{nome}.o_que_fazer com mais de {ATENCAO_TEC_ACAO_MAX} caracteres")
                fonte = item.get("fonte")
                if fonte is not None and not isinstance(fonte, str):
                    erros.append(f"{nome}.fonte deve ser texto")
                ref = item.get("ref")
                if ref is not None and not (isinstance(ref, str) and REF_PENDENCIA_RE.match(ref)):
                    erros.append(f"{nome}.ref deve ser o id da pendência na habilitação (ex.: hab-019)")
    return erros


def _validar_entrega_tecnica(tec: dict) -> list[str]:
    erros: list[str] = []
    entrega = tec.get("entrega")
    if entrega is None:
        return erros
    if not isinstance(entrega, dict):
        return ["entrega deve ser objeto JSON"]
    prazo = entrega.get("prazo")
    vigencia = entrega.get("vigencia")
    vigencia_fonte = entrega.get("vigencia_fonte")
    if vigencia is not None:
        if not isinstance(vigencia, str):
            erros.append("entrega.vigencia deve ser texto")
        elif len(vigencia) > ENTREGA_VIGENCIA_MAX:
            erros.append(f"entrega.vigencia com mais de {ENTREGA_VIGENCIA_MAX} caracteres")
    if vigencia_fonte is not None and not isinstance(vigencia_fonte, str):
        erros.append("entrega.vigencia_fonte deve ser texto")
    if _texto(prazo) and _texto(vigencia):
        prazo_str = str(prazo)
        vig_periodos = {(m.group(1), m.group(2).lower().rstrip("s")) for m in PERIODO_VIGENCIA_RE.finditer(str(vigencia))}
        prazo_periodos = {(m.group(1), m.group(2).lower().rstrip("s")) for m in PERIODO_VIGENCIA_RE.finditer(prazo_str)}
        if TERMO_VIGENCIA_RE.search(prazo_str) or (vig_periodos and vig_periodos & prazo_periodos):
            erros.append(
                "entrega.prazo deve trazer apenas o início do serviço/entrega inicial, sem repetir a vigência "
                "(que fica em entrega.vigencia)"
            )
    return erros


class _TextoVisivelHtml(HTMLParser):
    """Coleta texto fora de <style> e <script> e o conteúdo bruto de <script> para checar const DADOS."""

    def __init__(self) -> None:
        super().__init__()
        self._ignorar: list[str] = []
        self.partes: list[str] = []
        self.scripts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in ("style", "script"):
            self._ignorar.append(t)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if self._ignorar and self._ignorar[-1] == t:
            self._ignorar.pop()

    def handle_data(self, data: str) -> None:
        if not self._ignorar:
            self.partes.append(data)
        elif self._ignorar[-1] == "script":
            self.scripts.append(data)


def _encontrar_marcadores_html(conteudo: str) -> list[str]:
    achados: set[str] = set()
    parser = _TextoVisivelHtml()
    parser.feed(conteudo)
    parser.close()
    achados.update(m.group(0) for m in MARCADOR_HTML_RE.finditer("".join(parser.partes)))
    decoder = json.JSONDecoder()
    script_texto = "\n".join(parser.scripts)
    for m in DADOS_SCRIPT_RE.finditer(script_texto):
        try:
            dados, _ = decoder.raw_decode(script_texto, m.end())
        except json.JSONDecodeError:
            continue

        def _percorrer(valor: object) -> None:
            if isinstance(valor, dict):
                for v in valor.values():
                    _percorrer(v)
            elif isinstance(valor, list):
                for v in valor:
                    _percorrer(v)
            elif isinstance(valor, str):
                achados.update(hit.group(0) for hit in MARCADOR_HTML_RE.finditer(valor))

        _percorrer(dados)
    return sorted(achados)


def _validar_porques(tec: dict) -> list[str]:
    erros: list[str] = []
    for lista, campo in (("itens", "atende"), ("sla", "viavel")):
        for i, linha in enumerate(tec.get(lista) or []):
            if not isinstance(linha, dict) or linha.get(campo) not in ("nao", "verificar"):
                continue
            for chave, limite in (("motivo", 160), ("o_que_fazer", 200)):
                texto = linha.get(chave)
                if not _texto(texto):
                    erros.append(f"{lista}[{i}].{chave} obrigatório quando {campo} é '{linha[campo]}'")
                elif len(str(texto)) > limite:
                    erros.append(f"{lista}[{i}].{chave} com mais de {limite} caracteres")
    return erros


def _validar_arquivos_lista(
    arquivos: object, pasta_agente: Path | None, *, checar_marcadores_html: bool = False
) -> tuple[list[str], list[str]]:
    erros: list[str] = []
    caminhos: list[str] = []
    if not isinstance(arquivos, list):
        return ["arquivos deve ser uma lista"], caminhos
    raiz_real = pasta_agente.resolve() if pasta_agente is not None else None
    for i, item in enumerate(arquivos):
        nome = f"arquivos[{i}]"
        if not isinstance(item, dict):
            erros.append(f"{nome} deve ser objeto com rotulo e caminho")
            continue
        if not _texto(item.get("rotulo")):
            erros.append(f"{nome}.rotulo obrigatório")
        caminho = item.get("caminho")
        if not _caminho_relativo_seguro(caminho):
            erros.append(f"{nome}.caminho inválido ({caminho!r}): use caminho relativo sem '..'")
            continue
        caminho_str = str(caminho).strip()
        caminhos.append(caminho_str)
        if raiz_real is not None:
            alvo = pasta_agente / caminho_str
            try:
                alvo_real = alvo.resolve(strict=True)
            except OSError:
                erros.append(f"{nome}.caminho '{caminho_str}' não existe no disco")
                continue
            if not alvo_real.is_relative_to(raiz_real):
                erros.append(f"{nome}.caminho '{caminho_str}' aponta para fora da pasta do agente")
            elif not alvo.is_file() or alvo.is_symlink():
                erros.append(f"{nome}.caminho '{caminho_str}' não é arquivo regular")
            elif alvo.stat().st_size <= 0:
                erros.append(f"{nome}.caminho '{caminho_str}' está vazio (0 bytes)")
            elif checar_marcadores_html and alvo.suffix.lower() in (".html", ".htm"):
                marcadores = _encontrar_marcadores_html(alvo.read_text(encoding="utf-8", errors="replace"))
                if marcadores:
                    erros.append(
                        f"{nome}.caminho '{caminho_str}' contém marcadores não preenchidos: {', '.join(marcadores)}"
                    )
    return erros, caminhos


def _validar_refs_tecnica(tec: dict, pasta_agente: Path | None) -> list[str]:
    """`ref` de `conclusao.atencao[]` e `conclusao.ressalvas[]` existe em `analise/habilitacao.json` (quando há)."""
    caminho = pasta_agente / "analise" / "habilitacao.json" if pasta_agente else None
    conclusao = tec.get("conclusao")
    if not caminho or not caminho.exists() or not isinstance(conclusao, dict):
        return []
    try:
        hab = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    ids = {
        x.get("id")
        for e in (hab.get("empresas") or [] if isinstance(hab, dict) else [])
        if isinstance(e, dict)
        for x in e.get("exigencias") or []
        if isinstance(x, dict) and x.get("id")
    }
    if not ids:
        return []
    erros = []
    for campo in ("atencao", "ressalvas"):
        for i, item in enumerate(conclusao.get(campo) or []):
            ref = item.get("ref") if isinstance(item, dict) else None
            if isinstance(ref, str) and REF_PENDENCIA_RE.match(ref) and ref not in ids:
                erros.append(f"conclusao.{campo}[{i}].ref '{ref}' não existe em habilitacao.json")
    return erros


def _ler_habilitacao(pasta_agente: Path | None) -> dict:
    caminho = pasta_agente / "analise" / "habilitacao.json" if pasta_agente else None
    if not caminho or not caminho.exists():
        return {}
    try:
        hab = json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return hab if isinstance(hab, dict) else {}


EMPRESAS_NOMES = {"AFORÇA", "AFORCA", "REALMAK", "NORTFORT", "UNA", "SUBLIME", "FORÇA"}


def termos_da_pendencia(rotulo: str) -> set[str]:
    """Siglas e nomes próprios do rótulo (CBMDF, CAT, Socomec), fora dos parênteses (nome só depois da 1ª palavra)."""
    texto = re.sub(r"\([^)]*\)", " ", str(rotulo or ""))
    palavras = re.findall(r"[A-Za-zÀ-ÿ0-9]+", texto)
    return {
        w for n, w in enumerate(palavras)
        if (SIGLA_RE.fullmatch(w) or (n and w[0].isupper() and len(w) >= 4))
        and w.upper() not in SIGLAS_COMUNS | EMPRESAS_NOMES
    }


def termos_das_pendencias(hab: dict, refs: set | None = None) -> dict[str, str]:
    """Termo -> rótulo das pendências `inabilita`/`atencao` a fazer (só as de `refs`, quando informado)."""
    saida: dict[str, str] = {}
    for emp in hab.get("empresas") or []:
        if not isinstance(emp, dict):
            continue
        for x in emp.get("exigencias") or []:
            if (isinstance(x, dict) and x.get("nivel") in ("inabilita", "atencao") and a_fazer(x)
                    and (refs is None or x.get("id") in refs)):
                for termo in termos_da_pendencia(x.get("rotulo")):
                    saida.setdefault(termo, str(x.get("rotulo")))
    return saida


def _checar_pendencia_repetida(textos, pasta_agente: Path | None, refs: set | None = None,
                               so_com_habilitacao: bool = False) -> list[str]:
    """Texto corrido de técnica e precificação não repete a pendência da habilitação: diz a contagem e aponta o Plano."""
    termos = termos_das_pendencias(_ler_habilitacao(pasta_agente), refs)
    if not termos:
        return []
    erros = []
    for nome, texto in textos:
        if not isinstance(texto, str):
            continue
        for frase in re.split(r"(?<=[.;!?])\s+", texto):
            if so_com_habilitacao and not re.search(r"habilita", frase, re.IGNORECASE):
                continue
            achados = [t for t in re.findall(r"[A-Za-zÀ-ÿ0-9]+", frase) if t in termos]
            if achados:
                erros.append(
                    f"{nome}: repete a pendência da habilitação ({termos[achados[0]]}) em \"{frase[:80]}\"; aponte o Plano "
                    "sem nomear a pendência e sem número (ex.: \"o preço só vale com as pendências que inabilitam "
                    "resolvidas; ver Plano\")"
                )
                break
    return erros


def validar_tecnica(tec: dict, pasta_agente: Path | None = None) -> list[str]:
    erros: list[str] = []
    if not isinstance(tec, dict):
        return ["tecnica.json deve ser um objeto JSON"]
    tipo = tec.get("tipo")
    if tipo not in TIPOS_TECNICA:
        erros.append(f"tipo deve ser um de {', '.join(TIPOS_TECNICA)} (recebeu {tipo!r})")
    empresa = tec.get("empresa_avaliada")
    if not isinstance(empresa, str) or empresa not in EMPRESAS_ACEITAS:
        erros.append(
            f"empresa_avaliada obrigatória em {', '.join(EMPRESAS_ACEITAS)} (recebeu {empresa!r})"
        )

    erros += _validar_conclusao_tecnica(tec)
    erros += _validar_refs_tecnica(tec, pasta_agente)
    conclusao_tec = tec.get("conclusao") if isinstance(tec.get("conclusao"), dict) else {}
    refs_tec = {
        item.get("ref")
        for campo in ("atencao", "ressalvas")
        for item in conclusao_tec.get(campo) or []
        if isinstance(item, dict) and item.get("ref")
    }
    if refs_tec:
        erros += _checar_pendencia_repetida([("conclusao.resumo", conclusao_tec.get("resumo"))], pasta_agente, refs_tec)
    erros += contagem_na_prosa([("conclusao.resumo", conclusao_tec.get("resumo"))])
    erros += _validar_entrega_tecnica(tec)
    erros += _validar_porques(tec)
    erros += validar_linhas_tecnica(tec)
    erros += validar_visao_estrategica(tec.get("visao_estrategica"), obrigatoria=False)

    arquivos = tec.get("arquivos")
    edital = ESSENCIAL["ler"](pasta_agente / "analise" / "edital.json") if pasta_agente else None
    erros += AVISOS["validar_tecnica"](tec, edital)
    erros += ESSENCIAL["validar"](tec, False)
    if str(tec.get("gerado_em") or "") >= ESSENCIAL["DESDE"]:
        erros += [f"equipe calculada por fração da demanda é suposição ('{t}'): use a quantidade estimada pelo órgão e as horas das composições"
                  for t in ESSENCIAL["demanda_suposta"](tec)]
    if ESSENCIAL["faltas"](edital, tec):
        # Sem dado essencial não há dimensionamento: hora ou equipe aqui seria suposição.
        for campo in ("equipe", "dimensionamento"):
            if tec.get(campo):
                erros.append(f"{campo}: deixe vazio, falta dado essencial (references/dado-essencial.md)")
        if (tec.get("conclusao") or {}).get("viavel"):
            erros.append("conclusao.viavel: deixe null, sem dado essencial não dá para concluir")
        return erros + (_validar_arquivos_lista(arquivos, pasta_agente, checar_marcadores_html=True)[0] if arquivos else [])
    if not isinstance(arquivos, list) or not arquivos:
        erros.append("arquivos obrigatório e não vazio (liste os relatórios HTML gerados pela skill)")
        return erros

    erros_arq, caminhos = _validar_arquivos_lista(arquivos, pasta_agente, checar_marcadores_html=True)
    erros += erros_arq

    if tipo in HTMLS_OBRIGATORIOS_TECNICA:
        obrigatorios = HTMLS_OBRIGATORIOS_TECNICA[tipo]
        for html_obrig in obrigatorios:
            if html_obrig not in caminhos:
                erros.append(
                    f"arquivos deve listar '{html_obrig}' para tipo '{tipo}' (gere o HTML pelo script da skill)"
                )
        if (
            tipo == "manutencao"
            and obrigatorios[0] in caminhos
            and obrigatorios[1] in caminhos
            and caminhos.index(obrigatorios[0]) > caminhos.index(obrigatorios[1])
        ):
            erros.append(
                f"em manutenção, '{obrigatorios[0]}' (painel) deve vir antes de '{obrigatorios[1]}' em arquivos[]"
            )
    return erros


# `piso_seguro` e "Piso seguro" saíram da precificação nova (18/12/2026), mas análise antiga que os grava continua válida.
TIPOS_FAIXA = ("teto", "alvo", "piso_seguro", "equilibrio")
TIPOS_TESTE = ("otimista", "conservador", "critico")
LANCES_BASE = ("Preço-alvo", "Piso seguro")
SITUACOES_TESTE = ("confortavel", "apertado", "prejuizo", "inviavel")


def validar_faixas_e_testes(prec: dict) -> list[str]:
    """`faixas_lance` e `testes_risco`, opcionais: ausentes, nada a conferir."""
    erros: list[str] = []

    def itens(campo: str, tipos: tuple, numeros: tuple, max_explicacao: int):
        lista = prec.get(campo)
        if lista is None:
            return
        if not isinstance(lista, list) or not all(isinstance(x, dict) for x in lista):
            erros.append(f"{campo} deve ser lista de objetos")
            return
        nomes = [x.get("tipo") for x in lista]
        if any(n not in tipos for n in nomes) or len(set(map(str, nomes))) != len(nomes):
            erros.append(f"{campo}: tipo deve ser um de {', '.join(tipos)}, sem repetir")
        for i, item in enumerate(lista):
            nome = f"{campo}[{i}]"
            rotulo = item.get("rotulo")
            if not _texto(rotulo) or len(rotulo) > 28:
                erros.append(f"{nome}.rotulo obrigatório, até 28 caracteres")
            explicacao = item.get("explicacao")
            if not _texto(explicacao) or len(explicacao) > max_explicacao:
                erros.append(f"{nome}.explicacao obrigatória, até {max_explicacao} caracteres")
            for chave in numeros:
                valor = item.get(chave)
                if isinstance(valor, bool) or not isinstance(valor, (int, float)):
                    erros.append(f"{nome}.{chave} deve ser número")

    itens("faixas_lance", TIPOS_FAIXA, ("preco_mensal", "preco_global", "lucro_mensal", "margem_pct"), 220)
    itens("testes_risco", TIPOS_TESTE, ("preco_mensal", "lucro_mensal", "margem_pct"), 240)

    for i, faixa in enumerate(prec.get("faixas_lance") or []):
        if not isinstance(faixa, dict):
            continue
        desconto = faixa.get("desconto_teto_pct")
        if desconto is not None and (not isinstance(desconto, (int, float)) or desconto < 0):
            erros.append(f"faixas_lance[{i}].desconto_teto_pct deve ser número de 0 para cima")
        nota = faixa.get("nota_curta")
        if nota and (not isinstance(nota, str) or len(nota.split()) > 3):
            erros.append(f"faixas_lance[{i}].nota_curta: até 3 palavras")

    testes = prec.get("testes_risco")
    if isinstance(testes, list) and len(testes) != 3:
        erros.append(f"testes_risco: exatamente 3 cenários ({', '.join(TIPOS_TESTE)})")
    for i, teste in enumerate(testes if isinstance(testes, list) else []):
        if not isinstance(teste, dict):
            continue
        nome = f"testes_risco[{i}]"
        if teste.get("lance_base") not in LANCES_BASE:
            erros.append(f"{nome}.lance_base deve ser um de {', '.join(LANCES_BASE)}")
        premissas = teste.get("premissas")
        if not isinstance(premissas, list) or not 2 <= len(premissas) <= 4 or not all(
            _texto(p) and len(p) <= 28 for p in premissas
        ):
            erros.append(f"{nome}.premissas: 2 a 4 etiquetas de até 28 caracteres")
        situacao, lucro = teste.get("situacao"), teste.get("lucro_mensal")
        if situacao not in SITUACOES_TESTE:
            erros.append(f"{nome}.situacao deve ser um de {', '.join(SITUACOES_TESTE)}")
        elif isinstance(lucro, (int, float)) and (lucro < 0) != (situacao in ("prejuizo", "inviavel")):
            erros.append(f"{nome}.situacao {situacao!r} não combina com lucro_mensal {lucro}")
    return erros


def _numero(valor: object) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def validar_composicao_e_cidades(prec: dict) -> list[str]:
    """`componentes[].resumo` e `cidades_atendidas`, opcionais: card antigo não os traz."""
    erros: list[str] = []
    componentes = prec.get("componentes")
    for i, item in enumerate(componentes if isinstance(componentes, list) else []):
        if not isinstance(item, dict) or item.get("resumo") is None:
            continue
        nome = f"componentes[{i}].resumo"
        if not isinstance(item["resumo"], str):
            erros.append(f"{nome} deve ser texto")
        else:
            erros += texto_leitura(item["resumo"], nome, RESUMO_COMPONENTE_MAX)

    cidades = prec.get("cidades_atendidas")
    if cidades is None:
        return erros
    if not isinstance(cidades, dict) or not _texto(cidades.get("origem")):
        return erros + ["cidades_atendidas deve ter origem (capital do estado) e itens"]
    itens = cidades.get("itens")
    if not isinstance(itens, list) or len(itens) < 2:
        return erros + ["cidades_atendidas.itens: só grave com duas ou mais cidades"]
    for i, item in enumerate(itens):
        nome = f"cidades_atendidas.itens[{i}]"
        if not isinstance(item, dict) or not _texto(item.get("cidade")) or not _texto(item.get("uf")):
            erros.append(f"{nome} precisa de cidade e uf")
        elif "km" not in item or not (item["km"] is None or (_numero(item["km"]) and item["km"] >= 0)):
            erros.append(f"{nome}.km deve ser a distância por estrada (número) ou null quando não há rota")
    if not _numero(cidades.get("km_ida_volta_total")):
        erros.append("cidades_atendidas.km_ida_volta_total deve ser número")
    combustivel = cidades.get("combustivel_estimado")
    if combustivel is not None and not _numero(combustivel):
        erros.append("cidades_atendidas.combustivel_estimado deve ser número ou null")
    return erros


ORIGENS_PECA = ("conferido", "anuncio", "percentual", "sem_preco")
LIMITE_CUSTO_PECA = 2.0  # custo acima de 2× o máximo do edital: pesquisar de novo e conferir produto e unidade
MAX_ANUNCIOS_PECA = 3  # a mediana é de até 3 anúncios do mesmo modelo e unidade (0.50.0)
FRETE_PERDAS_PCT = 5.0  # frete e perdas: peça com anúncio, peça sem anúncio e verba fora da lista; igual a cotacoes.py
TETO_FRETE_E_IMPOSTO = 1.25  # o custo parte da mediana, com no máximo 25% de frete, perdas e impostos


def validar_conferencia_do_custo(peca: dict, nome: str) -> list[str]:
    """Peça com custo acima de 2× o máximo do edital só entra no preço depois de pesquisada de novo, com produto e unidade conferidos."""
    maximo, custo = peca.get("maximo_edital"), peca.get("custo_unitario")
    if not (_numero(maximo) and _numero(custo) and maximo > 0) or custo <= LIMITE_CUSTO_PECA * maximo:
        return []
    razao = custo / maximo
    conf = peca.get("conferencia")
    if (isinstance(conf, dict) and conf.get("pesquisado_de_novo") is True and conf.get("mesmo_produto") is True
            and conf.get("mesma_unidade") is True and _texto(conf.get("base")) and len(conf["base"]) <= 200):
        return []
    return [f"{nome} ({peca.get('nome')}): custo R$ {custo:,.2f} é {razao:.1f}× o máximo do edital (R$ {maximo:,.2f}). Pesquise de novo e confira se é o mesmo "
            "produto e a mesma unidade (kit, pacote, metro, BTU) antes de usar; depois grave conferencia {pesquisado_de_novo: true, "
            "mesmo_produto: true, mesma_unidade: true, base: \"o que foi conferido\"}, ou troque pelo custo certo"]


def _conferencia_completa(conf: object) -> bool:
    return (isinstance(conf, dict) and conf.get("pesquisado_de_novo") is True and conf.get("mesmo_produto") is True
            and conf.get("mesma_unidade") is True and _texto(conf.get("base")) and len(conf["base"]) <= 200)


def validar_mediana_da_peca(peca: dict, nome: str) -> list[str]:
    """Custo da peça pela mediana dos anúncios (opcional e aditivo): com 2 ou mais anúncios, a mediana é obrigatória e o custo parte dela."""
    anuncios, mediana, regra = peca.get("anuncios"), peca.get("mediana"), peca.get("regra")
    custo, maximo = peca.get("custo_unitario"), peca.get("maximo_edital")
    erros: list[str] = []
    if regra is not None and regra not in ("mediana", "sem_anuncio"):
        erros.append(f"{nome}.regra deve ser mediana ou sem_anuncio")
    if regra == "sem_anuncio":
        if anuncios:
            erros.append(f"{nome}: peça sem anúncio não leva anuncios")
        if not (_numero(maximo) and maximo > 0):
            erros.append(f"{nome}: peça sem anúncio usa o máximo do edital mais {FRETE_PERDAS_PCT:g}% de frete e perdas, e o máximo do edital não veio")
        elif abs(custo - round(maximo * (1 + FRETE_PERDAS_PCT / 100), 2)) > 0.01:
            erros.append(f"{nome}: peça sem anúncio custa o máximo do edital (R$ {maximo:,.2f}) mais {FRETE_PERDAS_PCT:g}% de frete e perdas, "
                         f"R$ {maximo * (1 + FRETE_PERDAS_PCT / 100):,.2f}, e o custo_unitario é R$ {custo:,.2f}")
    if anuncios is None:
        if mediana is not None and not (_numero(mediana) and mediana > 0):
            erros.append(f"{nome}.mediana deve ser número maior que zero")
        return erros
    if not isinstance(anuncios, list) or not 1 <= len(anuncios) <= MAX_ANUNCIOS_PECA:
        return erros + [f"{nome}.anuncios deve ter de 1 a {MAX_ANUNCIOS_PECA} anúncios do mesmo modelo e da mesma unidade"]
    precos: list[float] = []
    for k, a in enumerate(anuncios):
        if not isinstance(a, dict) or not (_numero(a.get("preco")) and a["preco"] > 0) or not str(a.get("link") or "").startswith("https://"):
            erros.append(f"{nome}.anuncios[{k}] precisa de preco (número maior que zero) e link https da página do produto")
            continue
        precos.append(float(a["preco"]))
    if len(precos) != len(anuncios):
        return erros
    if len(precos) >= 2 and mediana is None:
        return erros + [f"{nome} ({peca.get('nome')}): {len(precos)} anúncios e nenhuma mediana registrada. Grave `mediana` (o preço do meio dos "
                        "anúncios, ou a média dos dois) e parta dela para o custo_unitario"]
    if mediana is None:
        return erros
    if not (_numero(mediana) and mediana > 0):
        return erros + [f"{nome}.mediana deve ser número maior que zero"]
    esperada = round(median(precos), 2)
    if abs(mediana - esperada) > 0.01:
        erros.append(f"{nome}.mediana é R$ {mediana:,.2f} e a dos anúncios é R$ {esperada:,.2f}")
    if _numero(custo) and not mediana - 0.01 <= custo <= mediana * TETO_FRETE_E_IMPOSTO:
        erros.append(f"{nome}: custo_unitario R$ {custo:,.2f} não parte da mediana R$ {mediana:,.2f} dos anúncios "
                     f"(só frete, perdas e impostos podem somar, até {round((TETO_FRETE_E_IMPOSTO - 1) * 100)}%)")
    if _numero(maximo) and maximo > 0 and any(x > LIMITE_CUSTO_PECA * maximo for x in precos) and not _conferencia_completa(peca.get("conferencia")):
        erros.append(f"{nome}: anúncio acima de 2× o máximo do edital (R$ {maximo:,.2f}) só entra na mediana depois de pesquisado de novo, com produto "
                     "e unidade conferidos (conferencia {pesquisado_de_novo, mesmo_produto, mesma_unidade, base}); senão, tire-o da mediana")
    return erros


def validar_verba_fora_da_lista(prec: dict) -> list[str]:
    """Grupo de peças marcado `regra: fora_da_lista` custa a verba do edital mais o percentual fixo de frete e perdas, sem custo de administração."""
    erros: list[str] = []
    for i, g in enumerate(prec.get("pecas_grupos") or []):
        if not isinstance(g, dict) or g.get("regra") != "fora_da_lista":
            continue
        verba, valor = g.get("maximo_anual"), g.get("valor_anual")
        esperado = round(verba * (1 + FRETE_PERDAS_PCT / 100), 2) if _numero(verba) else None
        if esperado is None or not _numero(valor) or abs(valor - esperado) > 1:
            erros.append(f"pecas_grupos[{i}] (fora da lista): o custo é a verba do edital (maximo_anual) mais {FRETE_PERDAS_PCT:g}% de frete e "
                         f"perdas, sem custo de administração{f', R$ {esperado:,.2f}' if esperado is not None else ''}; o valor_anual é {valor!r}")
    return erros


def validar_pecas_itens(prec: dict) -> list[str]:
    """Tabela de peças do card: números válidos, origem conhecida e soma de cada grupo igual ao `valor_anual` dele."""
    itens = prec.get("pecas_itens")
    if itens is None:
        return []
    if not isinstance(itens, list):
        return ["pecas_itens deve ser uma lista"]
    def positivo(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0
    grupos = {g.get("rotulo"): g.get("valor_anual") for g in prec.get("pecas_grupos") or [] if isinstance(g, dict)}
    erros: list[str] = []
    somas: dict[str, float] = {}
    for i, p in enumerate(itens):
        nome = f"pecas_itens[{i}]"
        if not isinstance(p, dict) or not _texto(p.get("nome")):
            erros.append(f"{nome}.nome obrigatório")
            continue
        if p.get("grupo") not in grupos:
            erros.append(f"{nome}.grupo deve ser um rotulo de pecas_grupos")
        if p.get("origem") not in ORIGENS_PECA:
            erros.append(f"{nome}.origem deve ser um de {', '.join(ORIGENS_PECA)}")
        if not positivo(p.get("quantidade_anual")) or not positivo(p.get("custo_unitario")):
            erros.append(f"{nome}: quantidade_anual e custo_unitario devem ser números")
            continue
        if p.get("maximo_edital") is not None and not positivo(p["maximo_edital"]):
            erros.append(f"{nome}.maximo_edital deve ser número ou null")
        erros += validar_conferencia_do_custo(p, nome)
        erros += validar_mediana_da_peca(p, nome)
        somas[p.get("grupo")] = somas.get(p.get("grupo"), 0) + p["quantidade_anual"] * p["custo_unitario"]
    for grupo, soma in somas.items():
        total = grupos.get(grupo)
        if positivo(total) and abs(soma - total) > max(1, total * 0.005):
            erros.append(f"pecas_itens: o grupo {grupo!r} soma R$ {soma:.2f} e pecas_grupos traz R$ {total:.2f}")
    return erros


def validar_precificacao(prec: dict, pasta_agente: Path | None = None) -> list[str]:
    erros: list[str] = []
    if not isinstance(prec, dict):
        return ["precificacao.json deve ser um objeto JSON"]
    empresa = prec.get("empresa_precificada")
    if not isinstance(empresa, str) or empresa not in EMPRESAS_ACEITAS:
        erros.append(
            f"empresa_precificada obrigatória em {', '.join(EMPRESAS_ACEITAS)} (recebeu {empresa!r})"
        )
    arquivos = prec.get("arquivos")
    if arquivos is not None:
        erros_arq, _ = _validar_arquivos_lista(arquivos, pasta_agente)
        erros += erros_arq
    textos = [("resumo", prec.get("resumo"))] + [
        (f"condicoes[{i}].texto", c.get("texto")) for i, c in enumerate(prec.get("condicoes") or []) if isinstance(c, dict)
    ] + [
        (f"{campo}[{i}].explicacao", x.get("explicacao"))
        for campo in ("faixas_lance", "testes_risco") if isinstance(prec.get(campo), list)
        for i, x in enumerate(prec[campo]) if isinstance(x, dict)
    ]
    edital = ESSENCIAL["ler"](pasta_agente / "analise" / "edital.json") if pasta_agente else None
    if not prec.get("sem_preco") and ESSENCIAL["faltas"](edital, ESSENCIAL["ler"](pasta_agente / "analise" / "tecnica.json") if pasta_agente else None):
        erros.append("falta dado essencial: não grave preço; rode dado_essencial.py <pasta analise> --sem-preco <empresa>")
    if str(prec.get("gerado_em") or "") >= ESSENCIAL["DESDE"]:
        erros += [f"custo como porcentagem do valor orçado é suposição ('{t}'): use cotação, base de custos ou tabela oficial"
                  for t in ESSENCIAL["custo_por_porcentagem"](prec)]
    erros += validar_faixas_e_testes(prec)
    erros += validar_pecas_itens(prec)
    erros += validar_verba_fora_da_lista(prec)
    erros += validar_composicao_e_cidades(prec)
    erros += textos_com_codigo(prec)
    erros += contagem_na_prosa(textos)
    erros += _checar_pendencia_repetida(textos, pasta_agente, so_com_habilitacao=True)
    erros += validar_texto_precificacao(prec)
    erros += validar_visao_estrategica(prec.get("visao_estrategica"), obrigatoria=False)
    erros += validar_precificacao_v3(prec)
    erros += AVISOS["validar_precificacao"](prec, edital)
    return erros


UNIDADE_PLANILHA_RE = re.compile(r"^\s*(?:m[eê]s|unid\.?|un\.?|und\.?|serviço|sv)\s*$", re.IGNORECASE)
VALOR_PLANILHA_RE = re.compile(r"R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})")
PAGINA_TEXTO_RE = re.compile(r"^--- Página (\d+) ---")


def linhas_de_preco(extraidos: Path, termo: re.Pattern) -> list[str]:
    """Linhas de planilha (descrição com o termo, unidade e valor em reais) no texto extraído dos documentos."""
    achados: list[str] = []
    for arquivo in sorted(extraidos.rglob("*.txt")):
        linhas = arquivo.read_text(encoding="utf-8", errors="ignore").splitlines()
        pagina = None
        for i, linha in enumerate(linhas):
            marca = PAGINA_TEXTO_RE.match(linha)
            if marca:
                pagina = marca.group(1)
            if not termo.search(linha):
                continue
            unidade = next((j for j in range(i + 1, min(i + 4, len(linhas))) if UNIDADE_PLANILHA_RE.match(linhas[j])), None)
            if unidade is None:
                continue
            valor = VALOR_PLANILHA_RE.search(" ".join(linhas[unidade + 1 : unidade + 5]))
            if not valor:
                continue
            descricao = " ".join(x.strip() for x in linhas[max(i - 1, 0) : unidade] if not x.strip().isdigit())
            if not re.search(r"manuten|servi[cç]o|preventiva", descricao, re.IGNORECASE):
                continue  # linha de compra de peça ou equipamento, não o preço do serviço
            onde = f"{arquivo.name}, p. {pagina}" if pagina else arquivo.name
            achados.append(f"{descricao} ({linhas[unidade].strip()}): R$ {valor.group(1)} [{onde}]")
    return achados


def validar_preco_na_planilha(edital: object, extraidos: Path) -> list[str]:
    """`preco_<servico>` sem valor enquanto a planilha do edital tem a linha do serviço: a leitura não procurou."""
    if not isinstance(edital, dict) or not extraidos.is_dir():
        return []
    erros = []
    for item in edital.get("visao_estrategica") or []:
        if not isinstance(item, dict) or _id_visao(item.get("id")) != "preco_" or item.get("situacao") != "nao_verificado":
            continue
        if _texto(item.get("preco_descartado")):
            continue
        servico = item["id"].removeprefix("preco_")
        achados = linhas_de_preco(extraidos, re.compile(r"\b" + ".".join(map(re.escape, servico.split("_"))), re.IGNORECASE))
        if achados:
            erros.append(
                f"{item['id']}: a planilha do edital tem linha de preço para o serviço: {'; '.join(achados[:3])}. "
                "Responda com o valor, a unidade e a comparacao; se nenhuma dessas linhas é do serviço, diga o motivo "
                "em preco_descartado"
            )
    return erros


EXIGE_QUANTITATIVO_RE = re.compile(
    r"SER[ÁA]\s+exigida\s+a\s+comprova[çc][ãa]o\s+de\s+quantitativos?\s+m[ií]nimos?\s+nos\s+atestados", re.IGNORECASE)
QUANTITATIVO_NA_LEITURA_RE = re.compile(r"\d+\s*%[^.]{0,120}quantitativ|quantitativ[^.]{0,120}\d+\s*%|quantitativos? m[ií]nimos? (?:de|em) \d", re.IGNORECASE)


def validar_quantitativo_nos_documentos(edital: object, extraidos: Path) -> list[str]:
    """O Termo de Justificativas (ou qualquer anexo) diz que SERÁ exigido quantitativo mínimo nos atestados, e a leitura não o traz.

    Foi a regressão do 6817: o anexo exigia 50% dos quantitativos (Anexo XIII, item 14) e a análise escreveu "sem quantitativo mínimo"."""
    if not isinstance(edital, dict) or not extraidos.is_dir():
        return []
    lido = json.dumps([edital.get("habilitacao"), edital.get("divergencias"), edital.get("atencao")], ensure_ascii=False)
    if QUANTITATIVO_NA_LEITURA_RE.search(lido):
        return []
    achados: list[str] = []
    for arquivo in sorted(extraidos.rglob("*.txt")):
        if "agents" in arquivo.relative_to(extraidos).parts:
            continue  # arquivo enviado pela equipe, não é do órgão
        pagina, texto = 1, []
        marcas: list[tuple[int, int]] = []
        for linha in arquivo.read_text(encoding="utf-8", errors="ignore").splitlines():
            marca = PAGINA_TEXTO_RE.match(linha)
            if marca:
                pagina = int(marca.group(1))
                continue
            marcas.append((sum(len(t) + 1 for t in texto), pagina))
            texto.append(linha.strip())
        corrido = " ".join(texto)
        for m in EXIGE_QUANTITATIVO_RE.finditer(corrido):
            if re.search(r"(?:N[ÃA]O|\(\s*\))\s*$", corrido[max(0, m.start() - 12) : m.start()], re.IGNORECASE):
                continue  # alternativa do modelo que não foi marcada
            pag = next((pg for ini, pg in reversed(marcas) if ini <= m.start()), 1)
            achados.append(f"{arquivo.name}, p. {pag}")
    if not achados:
        return []
    return [
        f"habilitacao: {'; '.join(achados[:3])} diz que será exigida a comprovação de quantitativos mínimos nos atestados, e a leitura do edital "
        "não traz esse quantitativo (nem o percentual ou a quantidade, nem a divergência com o termo de referência). Leia o item de qualificação "
        "técnica de todos os anexos, grave o mínimo em habilitacao[] e, se um documento diz 'sem quantitativo', registre a contradição em divergencias[]"
    ]


def validar_pasta(pasta: Path) -> dict[str, list[str]]:
    pasta_agente = pasta.parent
    alvos = {
        "edital.json": (pasta / "edital.json", lambda dados: validar_edital_completo(dados) + validar_edital(dados)),
        "habilitacao.json": (pasta / "habilitacao.json", validar_habilitacao),
        "tecnica.json": (pasta / "tecnica.json", lambda dados: validar_tecnica(dados, pasta_agente=pasta_agente)),
        "precificacao.json": (
            pasta / "precificacao.json",
            lambda dados: validar_precificacao(dados, pasta_agente=pasta_agente),
        ),
        "indice-envio.json": (pasta.parent / "montagem-proposta" / "indice-envio.json", validar_indice),
    }
    saida: dict[str, list[str]] = {}
    for nome, (caminho, funcao) in alvos.items():
        if caminho.exists():
            saida[nome] = funcao(json.loads(caminho.read_text(encoding="utf-8")))
    topo = pasta.parent / "relatorio" / "topo.json"
    if topo.exists():
        dados_topo = json.loads(topo.read_text(encoding="utf-8"))
        saida["relatorio/topo.json"] = textos_com_codigo(dados_topo) + contagem_na_prosa(
            [("sintese", dados_topo.get("sintese"))]
            + [(f"motivos_nota[{i}].texto", m.get("texto")) for i, m in enumerate(dados_topo.get("motivos_nota") or [])
               if isinstance(m, dict)]
            + [("limitou", dados_topo.get("limitou"))]
            + [(f"contas[{c}].justificativas[{j}].{campo}", item.get(campo))
               for c, conta in enumerate(dados_topo.get("contas") or []) if isinstance(conta, dict)
               for j, item in enumerate(conta.get("justificativas") or []) if isinstance(item, dict)
               for campo in ("titulo", "causa")]
        )
    if "edital.json" in saida:
        saida["edital.json"] += validar_preco_na_planilha(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")), pasta.resolve().parents[2] / "extraidos"
        )
    if "edital.json" in saida:
        saida["edital.json"] += validar_quantitativo_nos_documentos(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")), pasta.resolve().parents[2] / "extraidos"
        )
    if "edital.json" in saida:
        saida["edital.json"] += validar_falta_x_pasta(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")), pasta.resolve().parents[2],
            pasta.parent / "fontes" / "mapa_leitura.json",
        )
    if "tecnica.json" in saida and "edital.json" in saida:
        saida["tecnica.json"] += validar_registro_no_relatorio(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")), pasta
        )
    if "precificacao.json" in saida and "edital.json" in saida:
        saida["precificacao.json"] += validar_lance_x_edital(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")),
            json.loads((pasta / "precificacao.json").read_text(encoding="utf-8")),
        )
    if (pasta / "carga.json").exists():
        saida["carga.json"] = validar_carga(json.loads((pasta / "carga.json").read_text(encoding="utf-8")))
    if "habilitacao.json" in saida and "edital.json" in saida:
        saida["habilitacao.json"] += validar_risco_x_nivel(
            json.loads((pasta / "edital.json").read_text(encoding="utf-8")),
            json.loads((pasta / "habilitacao.json").read_text(encoding="utf-8")),
        )
    return saida


# Documento que traz quantidade, pelo nome. O card guarda o arquivo com a pontuação trocada por "_".
_QUANTIDADE_NA_PASTA = {
    "orçamento com quantidades": r"curvas?\W*abc|orc\w*\W+(?:analit|sintet)|planilha\w*\W+orcament|quantitativ",
    "termo de referência": r"termo\W+de\W+referencia|projeto\W+basico",
    "relação de equipamentos": r"(?:relacao|lista)\W+de\W+equip|inventario",
}


def validar_falta_x_pasta(edital: dict, raiz: Path, mapa: Path) -> list[str]:
    """Dizer que falta documento que está numa pasta pública citada no edital (`mapa_leitura.json.pastas_nuvem`) é erro."""
    campo = edital.get("dados_essenciais") if isinstance(edital, dict) else None
    if not isinstance(campo, dict) or campo.get("completo") is not False or not mapa.is_file():
        return []

    def limpo(nome: str) -> str:
        return unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower().replace("_", " ")

    na_pasta = [a["nome"] for p in json.loads(mapa.read_text(encoding="utf-8")).get("pastas_nuvem") or [] for a in p["arquivos"]]
    no_card = [limpo(p.name) for p in (raiz / "extraidos").rglob("*.txt")]
    erros = []
    for tipo, termos in _QUANTIDADE_NA_PASTA.items():
        achados = [nome for nome in na_pasta if re.search(termos, limpo(nome))]
        if achados and not any(re.search(termos, nome) for nome in no_card):
            erros.append(
                f"dados_essenciais: não falta. A pasta citada no edital tem {len(achados)} arquivo(s) de {tipo} que não estão no card "
                f"(ex.: {achados[0]}). Baixe pelos links de fontes/mapa_leitura.json (pastas_nuvem) com baixar_documento, leia e responda de novo"
            )
    return erros


def validar_risco_x_nivel(edital: dict, hab: dict) -> list[str]:
    """Exigência com risco no edital (`atencao[].destino.ref`) não é rotina: o edital viu algo além de juntar."""
    if not isinstance(edital, dict) or not isinstance(hab, dict):
        return []
    refs = {
        (a.get("destino") or {}).get("ref")
        for a in edital.get("atencao") or []
        if isinstance(a, dict) and isinstance(a.get("destino"), dict) and a["destino"].get("tipo") == "exigencia"
    }
    erros = []
    for emp in hab.get("empresas") or []:
        if not isinstance(emp, dict):
            continue
        for x in emp.get("exigencias") or []:
            if isinstance(x, dict) and x.get("id") in refs and x.get("nivel") == "rotina" and a_fazer(x):
                erros.append(
                    f"{emp.get('empresa')} {x.get('id')} ({x.get('rotulo')}): o edital aponta risco nesta exigência, "
                    "então ela não é rotina; use nivel \"atencao\" (ou \"inabilita\") e diga no motivo o que vai além "
                    "de juntar o documento"
                )
    return erros


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    if argv[0] == "--pendencias":
        for arg in argv[1:]:
            caminho = Path(arg)
            caminho = caminho / "habilitacao.json" if caminho.is_dir() else caminho
            resumo = resumo_pendencias(json.loads(caminho.read_text(encoding="utf-8")))
            print(json.dumps({"arquivo": str(caminho), "empresas": resumo}, ensure_ascii=False, indent=1))
        return 0
    total = 0
    for arg in argv:
        caminho = Path(arg)
        if caminho.is_dir():
            resultado = validar_pasta(caminho)
        else:
            dados = json.loads(caminho.read_text(encoding="utf-8"))
            stem = caminho.stem.split("-")[0]
            pasta_agente = caminho.parent.parent if caminho.parent.name == "analise" else None
            if stem == "tecnica":
                resultado = {caminho.name: validar_tecnica(dados, pasta_agente=pasta_agente)}
            elif stem == "precificacao":
                resultado = {caminho.name: validar_precificacao(dados, pasta_agente=pasta_agente)}
            else:
                funcao = {"edital": lambda d: validar_edital_completo(d) + validar_edital(d), "habilitacao": validar_habilitacao}.get(
                    stem, validar_indice if caminho.stem.startswith("indice") else validar_edital
                )
                resultado = {caminho.name: funcao(dados)}
                if stem == "edital" and pasta_agente and len(pasta_agente.resolve().parents) > 1:
                    resultado[caminho.name] += validar_falta_x_pasta(
                        dados, pasta_agente.resolve().parents[1], pasta_agente / "fontes" / "mapa_leitura.json")
        for nome, erros in resultado.items():
            total += len(erros)
            print(f"{nome}: {'OK' if not erros else str(len(erros)) + ' problema(s)'}")
            for erro in erros:
                print(f"  - {erro}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
