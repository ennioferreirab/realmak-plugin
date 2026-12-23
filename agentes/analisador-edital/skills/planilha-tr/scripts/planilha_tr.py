"""Conferidor e gerador da planilha Excel do Termo de Referência (TR).

Uso:
  python3 planilha_tr.py <licitacao_id> --dados <pasta_agente>
  python3 planilha_tr.py --dados <pasta_agente>
  python3 planilha_tr.py --entrada analise/tr.json --saida analise/termo-de-referencia.xlsx
  python3 planilha_tr.py --conferir --entrada analise/tr.json
  python3 planilha_tr.py --conferir --dados <pasta_agente>

Modos:
  --conferir  Valida analise/tr.json (numeração sem buraco, qtd × unitário = total,
              soma contra total_tr e TR sem preço quando uma planilha do órgão no
              card traz os itens). Arredondamento não conta. Sai com 0
              quando tudo fecha e 1 quando há divergência para a skill reler e corrigir.
  (padrão)    Gera analise/termo-de-referencia.xlsx a partir de analise/tr.json.
              Divergências que persistirem aparecem como aviso no topo da planilha.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import runpy
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

PASTA_LICITACOES = Path(os.environ.get("PASTA_LICITACOES", "/data/conlicitacao/licitacoes"))
NOME_AGENTE = os.environ.get("NOME_AGENTE", "analisador-edital")
CHAVE_SEGURA = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
CONTROLE_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

FONTE = "Arial"
CORPO = 10
COR_BORDA = "BFBFBF"
COR_CABECALHO = "1F3864"
COR_AVISO_FUNDO = "FFF2B3"
COR_AVISO_ROTULO = "FFD84D"
FORMATO_MOEDA = "[$R$-416] #,##0.00"
# Largura das letras da Arial em milésimos do corpo (acentuada vale a letra sem acento; fora da lista, 556). Diz quanto a
# coluna precisa e onde o texto quebra: a altura da linha sai certa no Excel, no Google e no LibreOffice.
LETRAS = {
    letra: largura
    for largura, letras in (
        (191, "'"), (222, "ijl"), (278, " !,./:;I[\\]ft|"), (333, "()-`r{}"), (389, '*"'), (500, "Jcksvxyz"), (584, "+<=>~"),
        (611, "FTZ"), (667, "&ABEKPSVXY"), (722, "CDHNRUw"), (778, "GOQ"), (833, "Mm"), (889, "%"), (944, "W"), (1015, "@"),
    )
    for letra in letras
}
LARGURA_DESCRICAO = (36, 80)
LARGURA_DESCRICAO_LONGA = 120  # só quando, com 80, uma linha passaria da altura máxima
ALTURA_LINHA = 12.75
ALTURA_MAXIMA = 409  # limite do Excel
# O que fica acima do cabeçalho congela com ele: aviso que passa disto vai para a aba Avisos.
ALTURA_AVISOS_NO_TOPO = 66
# Diferença que é só arredondamento do órgão: não vira aviso nem faz a skill reler o termo.
FOLGA_LINHA = 0.005
FOLGA_TOTAL = 0.001


def folga_total(total: float) -> float:
    return max(1.0, abs(total) * FOLGA_TOTAL)


def chave_segura(valor: object) -> bool:
    s = str(valor or "")
    return bool(CHAVE_SEGURA.fullmatch(s)) and ".." not in s


def numero(valor: object) -> float | None:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None
    if not math.isfinite(valor):
        return None
    return float(valor)


def moeda_br(valor: float) -> str:
    sinal = "-" if valor < 0 else ""
    inteiro, dec = f"{abs(valor):.2f}".split(".")
    grupos = []
    while len(inteiro) > 3:
        grupos.append(inteiro[-3:])
        inteiro = inteiro[:-3]
    grupos.append(inteiro)
    return f"{sinal}R$ {'.'.join(reversed(grupos))},{dec}"


def texto_excel(valor: object) -> str | None:
    """Limpa caracteres de controle XML mantendo o texto literal do edital."""
    if valor is None:
        return None
    return CONTROLE_XML.sub("", str(valor))


def _escrever_texto(ws: Any, linha: int, coluna: int, valor: object) -> Any:
    """Grava texto forçando tipo string (data_type='s') para nunca virar fórmula."""
    cel = ws.cell(linha, coluna)
    txt = texto_excel(valor)
    if txt is not None:
        cel.value = txt
        cel.data_type = "s"
    return cel


def normalizar_lote(valor: object) -> str | None:
    if valor is None:
        return None
    return str(valor).strip() or None


def lotes_distintos(itens: list[dict[str, Any]]) -> list[str]:
    vistos: list[str] = []
    for it in itens:
        lote = normalizar_lote(it.get("lote"))
        if lote is not None and lote not in vistos:
            vistos.append(lote)
    return vistos


def _parse_item_int(valor: object) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if valor > 0 else None
    if isinstance(valor, str):
        s = valor.strip()
        if s.isdigit():
            n = int(s)
            return n if n > 0 else None
    return None


def _parse_subitem(valor: object) -> tuple[str, int] | None:
    if not isinstance(valor, str):
        return None
    m = re.fullmatch(r"([A-Za-z0-9]+(?:\.[A-Za-z0-9]+)*)\.(\d+)", valor.strip())
    if not m:
        return None
    n = int(m.group(2))
    return (m.group(1), n) if n > 0 else None


def _checar_sequencia(numeros: list[int]) -> tuple[list[int], list[int]]:
    if not numeros:
        return [], []
    contagem = Counter(numeros)
    duplicados = sorted(n for n, q in contagem.items() if q > 1)
    presentes = set(numeros)
    faltando = [n for n in range(1, max(presentes) + 1) if n not in presentes]
    return faltando, duplicados


def _formatar_lista_itens(itens: list[Any], limite: int = 20) -> str:
    textos = [str(x) for x in itens]
    if len(textos) <= limite:
        return ", ".join(textos)
    return ", ".join(textos[:limite]) + f" (e mais {len(textos) - limite})"


def planilhas_do_orgao(entrada: Path) -> list[dict[str, Any]]:
    """Planilhas do card com itens e preço, pelo mapa de leitura ao lado de `analise/`; vazio quando não há mapa."""
    mapa = entrada.resolve().parent.parent / "fontes" / "mapa_leitura.json"
    try:
        dados = json.loads(mapa.read_text(encoding="utf-8"))
        return runpy.run_path(str(Path(__file__).with_name("ler_planilha_anexa.py")))["listar"](dados)
    except (OSError, ValueError, ImportError):
        return []


def conferir_tr(dados: Any, planilhas: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Confere estrutura, numeração, linhas e soma total de tr.json. `planilhas`: as do órgão com itens e preço, para não
    aprovar um termo sem preço quando a lista está num anexo do card."""
    if not isinstance(dados, dict):
        return {
            "ok": False,
            "itens": 0,
            "lotes": 0,
            "sigiloso": False,
            "sem_tabela": False,
            "soma_calculada": None,
            "soma_linhas": None,
            "total_tr": None,
            "diferenca_total": None,
            "numeracao_faltando": [],
            "numeracao_duplicada": [],
            "linhas_divergentes": [],
            "itens_sem_preco": [],
            "erros_estrutura": ["tr.json deve ser um objeto JSON"],
            "avisos": ["tr.json inválido: raiz deve ser um objeto JSON."],
        }

    itens_raw = dados.get("itens")
    sigiloso = bool(dados.get("sigiloso"))
    sem_tabela = bool(dados.get("sem_tabela"))
    total_tr = numero(dados.get("total_tr"))
    erros_estrutura: list[str] = []

    if not isinstance(itens_raw, list):
        erros_estrutura.append("campo 'itens' deve ser uma lista")
        itens: list[dict[str, Any]] = []
    else:
        itens = [it for it in itens_raw if isinstance(it, dict)]
        if len(itens) != len(itens_raw):
            erros_estrutura.append("todos os elementos de 'itens' devem ser objetos")

    if not itens and not sem_tabela:
        erros_estrutura.append(
            "lista de itens vazia sem sem_tabela=true (se o TR não traz tabela, marque sem_tabela: true)"
        )

    lotes = lotes_distintos(itens)
    multi_lote = len(lotes) > 1

    # 1. Numeração (faltando e duplicada)
    numeracao_faltando: list[dict[str, Any]] = []
    numeracao_duplicada: list[dict[str, Any]] = []

    if multi_lote:
        por_lote_ints: dict[str | None, list[int]] = defaultdict(list)
        por_lote_subs: dict[tuple[str | None, str], list[int]] = defaultdict(list)
        for it in itens:
            lote = normalizar_lote(it.get("lote"))
            ni = _parse_item_int(it.get("item"))
            if ni is not None:
                por_lote_ints[lote].append(ni)
            else:
                sub = _parse_subitem(it.get("item"))
                if sub is not None:
                    por_lote_subs[(lote, sub[0])].append(sub[1])

        listas_lotes = [nums for nums in por_lote_ints.values() if nums]
        todos_ints = [n for nums in listas_lotes for n in nums]
        # Reinicia por lote quando algum número de item se repete entre lotes diferentes.
        tem_sobreposicao = len(set(todos_ints)) < sum(len(set(nums)) for nums in listas_lotes)
        if tem_sobreposicao:
            for lote, nums in por_lote_ints.items():
                falt, dup = _checar_sequencia(nums)
                if falt:
                    numeracao_faltando.append({"lote": lote, "itens": falt})
                if dup:
                    numeracao_duplicada.append({"lote": lote, "itens": dup})
        else:
            falt, dup = _checar_sequencia(todos_ints)
            if falt:
                numeracao_faltando.append({"lote": None, "itens": falt})
            if dup:
                numeracao_duplicada.append({"lote": None, "itens": dup})

        for (lote, pref), nums in por_lote_subs.items():
            falt, dup = _checar_sequencia(nums)
            if falt:
                numeracao_faltando.append({"lote": lote, "itens": [f"{pref}.{n}" for n in falt]})
            if dup:
                numeracao_duplicada.append({"lote": lote, "itens": [f"{pref}.{n}" for n in dup]})
    else:
        ints: list[int] = []
        subs: dict[str, list[int]] = defaultdict(list)
        for it in itens:
            ni = _parse_item_int(it.get("item"))
            if ni is not None:
                ints.append(ni)
            else:
                sub = _parse_subitem(it.get("item"))
                if sub is not None:
                    subs[sub[0]].append(sub[1])
        falt, dup = _checar_sequencia(ints)
        if falt:
            numeracao_faltando.append({"lote": None, "itens": falt})
        if dup:
            numeracao_duplicada.append({"lote": None, "itens": dup})
        for pref, nums in subs.items():
            falt_s, dup_s = _checar_sequencia(nums)
            if falt_s:
                numeracao_faltando.append({"lote": None, "itens": [f"{pref}.{n}" for n in falt_s]})
            if dup_s:
                numeracao_duplicada.append({"lote": None, "itens": [f"{pref}.{n}" for n in dup_s]})

    # 2. Conferência linha a linha e somas
    linhas_divergentes: list[dict[str, Any]] = []
    itens_sem_preco: list[dict[str, Any]] = []
    soma_calc_acum = 0.0
    soma_linhas_acum = 0.0
    qtd_com_calculo = 0
    qtd_com_total = 0

    for idx, it in enumerate(itens, 1):
        desc = it.get("descricao")
        if not isinstance(desc, str) or not desc.strip():
            erros_estrutura.append(f"item na posição {idx} sem descrição")
        item_id = it.get("item")
        lote = normalizar_lote(it.get("lote"))
        pagina = it.get("pagina")
        qtd = numero(it.get("quantidade"))
        unit = numero(it.get("preco_unitario")) or None  # zero é preço ausente
        tot = numero(it.get("total")) or None

        if qtd is not None and unit is not None:
            calc = round(qtd * unit, 2)
            soma_calc_acum += qtd * unit
            qtd_com_calculo += 1
            if tot is not None:
                tot_arred = round(tot, 2)
                dif_cents = round(calc * 100) - round(tot_arred * 100)
                if abs(dif_cents) > max(5, abs(tot_arred) * 100 * FOLGA_LINHA):
                    linhas_divergentes.append({
                        "lote": lote,
                        "item": item_id,
                        "pagina": pagina,
                        "quantidade": qtd,
                        "preco_unitario": unit,
                        "calculado": calc,
                        "total_tr_linha": tot_arred,
                        "diferenca": round(dif_cents / 100, 2),
                    })
        elif tot is not None:
            soma_calc_acum += tot
            qtd_com_calculo += 1

        if tot is not None:
            soma_linhas_acum += tot
            qtd_com_total += 1

        if unit is None and tot is None:
            itens_sem_preco.append({"lote": lote, "item": item_id, "pagina": pagina})

    # Preço ausente em apenas parte dos itens (quando não é orçamento sigiloso)
    itens_sem_preco_parcial = (
        itens_sem_preco if (not sigiloso and qtd_com_calculo > 0 and itens_sem_preco) else []
    )

    soma_calculada = round(soma_calc_acum, 2) if qtd_com_calculo > 0 else None
    soma_linhas = round(soma_linhas_acum, 2) if qtd_com_total > 0 else None

    # Total: compara com a soma dos totais impressos quando todas as linhas têm total (senão com qtd × unitário).
    todas_com_total = bool(itens) and (qtd_com_total == len(itens))
    soma_comparada = soma_linhas if todas_com_total else soma_calculada
    tolerancia_total = round(folga_total(total_tr or 0.0), 2)
    tolerancia_total_cents = round(tolerancia_total * 100)
    fecha_exato = False

    diferenca_total: float | None = None
    total_diverge = False
    if total_tr is not None:
        total_tr_cents = round(round(total_tr, 2) * 100)
        if soma_comparada is not None:
            dif_total_cents = round(soma_comparada * 100) - total_tr_cents
            diferenca_total = round(dif_total_cents / 100, 2)
            total_diverge = abs(dif_total_cents) > tolerancia_total_cents
            fecha_exato = abs(dif_total_cents) <= max(1, len(itens))
        elif itens and not sigiloso:
            diferenca_total = round(-total_tr_cents / 100, 2)
            total_diverge = abs(total_tr_cents) > tolerancia_total_cents

    # Soma fechando no centavo por item: número pulado ou repetido é da numeração do órgão, não linha perdida.
    if fecha_exato:
        numeracao_faltando, numeracao_duplicada = [], []

    itens_no_anexo = bool(planilhas) and not sigiloso and len(itens_sem_preco) == len(itens)

    # 3. Mensagens legíveis para a skill e para o topo da planilha
    avisos: list[str] = []
    for err in erros_estrutura:
        avisos.append(f"Estrutura: {err}.")

    if itens_no_anexo:
        lista = "; ".join(
            f"{Path(p['arquivo']).name} ({p['itens']} itens, soma {moeda_br(p['soma'])})" for p in (planilhas or [])[:4]
        )
        avisos.append(f"O TR não traz preço. A lista de itens e preços está em planilha anexa do órgão: {lista}.")

    for grupo in numeracao_faltando:
        pref = f" ({grupo['lote']})" if grupo["lote"] else ""
        avisos.append(f"Numeração faltando{pref}: itens {_formatar_lista_itens(grupo['itens'])}.")

    for grupo in numeracao_duplicada:
        pref = f" ({grupo['lote']})" if grupo["lote"] else ""
        avisos.append(f"Numeração repetida{pref}: itens {_formatar_lista_itens(grupo['itens'])}.")

    for d in linhas_divergentes:
        pref = f"{d['lote']} · " if d["lote"] else ""
        pag = f" (p. {d['pagina']})" if d["pagina"] is not None else ""
        avisos.append(
            f"Item {pref}{d['item']}{pag}: Qtd. × Unitário = {moeda_br(d['calculado'])}, "
            f"mas o TR informa {moeda_br(d['total_tr_linha'])} (diferença de {moeda_br(d['diferenca'])})."
        )

    if total_diverge and total_tr is not None:
        soma_txt = moeda_br(soma_comparada) if soma_comparada is not None else "sem preços"
        avisos.append(
            f"Soma dos itens ({soma_txt}) difere do total do TR ({moeda_br(total_tr)}) "
            f"em {moeda_br(diferenca_total or 0.0)}."
        )

    if itens_sem_preco_parcial:
        rotulos = [
            f"{s['lote'] + ' · ' if s['lote'] else ''}{s['item']}" for s in itens_sem_preco_parcial
        ]
        avisos.append(f"Itens sem preço informado no TR: {_formatar_lista_itens(rotulos)}.")

    ok = not (
        erros_estrutura
        or numeracao_faltando
        or numeracao_duplicada
        or linhas_divergentes
        or itens_sem_preco_parcial
        or total_diverge
        or itens_no_anexo
    )

    return {
        "ok": ok,
        "planilhas_do_orgao": planilhas[:4] if planilhas and itens_no_anexo else [],
        "itens": len(itens),
        "lotes": len(lotes),
        "sigiloso": sigiloso,
        "sem_tabela": sem_tabela,
        "soma_calculada": soma_calculada,
        "soma_linhas": soma_linhas,
        "total_tr": round(total_tr, 2) if total_tr is not None else None,
        "diferenca_total": diferenca_total,
        "tolerancia_total": tolerancia_total,
        "numeracao_faltando": numeracao_faltando,
        "numeracao_duplicada": numeracao_duplicada,
        "linhas_divergentes": linhas_divergentes,
        "itens_sem_preco": itens_sem_preco_parcial,
        "erros_estrutura": erros_estrutura,
        "avisos": avisos,
    }


def _px(texto: str) -> float:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sum(LETRAS.get(c, 556) for c in sem_acento) * CORPO * 96 / 72 / 1000


def _largura_coluna(textos: list[object], minimo: float, maximo: float) -> float:
    """Largura (na unidade do Excel, ~7 px) em que o maior texto cabe numa linha, entre `minimo` e `maximo`."""
    maior = max((_px(par) for x in textos if x is not None for par in str(x).split("\n")), default=0)
    return min(max(math.ceil((maior * 1.05 + 16) / 7), minimo), maximo)


def _altura(celulas: list[tuple[str | None, float]], minimo: float = 18) -> float:
    """Altura da linha para o texto mais alto de `[(texto, largura da coluna)]`, quebrando por palavra como a planilha."""
    linhas = 1
    for texto, largura in celulas:
        cabe = largura * 7 - 14
        total = 0
        for par in str(texto or "").split("\n"):
            total, usado = total + 1, 0.0
            for palavra in par.split(" "):
                tamanho = _px(palavra + " ") * 1.03
                if usado and usado + tamanho > cabe:
                    total, usado = total + 1, 0.0
                total += int(tamanho // cabe)
                usado += tamanho % cabe
        linhas = max(linhas, total)
    return min(max(ALTURA_LINHA * linhas + 7, minimo), ALTURA_MAXIMA)


def _titulo_planilha(dados: dict[str, Any], pasta_agente: Path | None = None) -> str:
    titulo = dados.get("titulo")
    if isinstance(titulo, str) and titulo.strip():
        return titulo.strip()
    if pasta_agente is not None:
        edital_path = pasta_agente / "analise" / "edital.json"
        if edital_path.is_file():
            try:
                edital = json.loads(edital_path.read_text(encoding="utf-8"))
                cab = edital.get("cabecalho") or {}
                partes = [
                    str(cab[k]).strip()
                    for k in ("modalidade", "orgao")
                    if isinstance(cab.get(k), str) and cab[k].strip()
                ]
                if partes:
                    return " · ".join(partes)
            except (OSError, ValueError):
                pass
    return "Termo de Referência"


def _coletar_avisos_planilha(dados: dict[str, Any], conf: dict[str, Any]) -> list[str]:
    avisos: list[str] = []

    def add(msg: object) -> None:
        if not isinstance(msg, str):
            return
        limpo = msg.strip()
        if limpo and limpo not in avisos:
            avisos.append(limpo)

    if dados.get("sem_tabela") and not (dados.get("itens") or []):
        obs = dados.get("observacao")
        if isinstance(obs, str) and obs.strip():
            add(f"TR sem tabela de itens: {obs.strip()}")
        else:
            add("TR sem tabela de itens.")
    elif dados.get("sigiloso") and conf["soma_calculada"] is None:
        add("Orçamento sigiloso no TR.")

    for a in conf["avisos"]:
        add(a)

    # Avisos adicionais registrados pela skill após as voltas de conferência
    conf_reg = dados.get("conferencia") if isinstance(dados.get("conferencia"), dict) else {}
    for origem in (dados.get("avisos"), conf_reg.get("avisos")):
        if isinstance(origem, list):
            for a in origem:
                add(a)

    obs_conf = conf_reg.get("observacao")
    if isinstance(obs_conf, str) and obs_conf.strip():
        add(obs_conf)
    elif not dados.get("sem_tabela"):
        obs = dados.get("observacao")
        if isinstance(obs, str) and obs.strip():
            add(obs)

    return avisos


def gerar_planilha(
    dados: dict[str, Any],
    destino: Path,
    pasta_agente: Path | None = None,
    planilhas: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Gera termo-de-referencia.xlsx em Arial 10, com colunas e linhas do tamanho do conteúdo, sem bloqueio e sem mescla."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.page import PageMargins

    conf = conferir_tr(dados, planilhas)
    itens = [it for it in (dados.get("itens") or []) if isinstance(it, dict)]
    condicoes = [c for c in (dados.get("condicoes") or []) if isinstance(c, dict)]
    lotes = lotes_distintos(itens)
    multi_lote = len(lotes) > 1
    avisos = _coletar_avisos_planilha(dados, conf)

    lado = Side(style="thin", color=COR_BORDA)
    borda = Border(left=lado, right=lado, top=lado, bottom=lado)

    def fonte(tam: int = CORPO, negrito: bool = False, cor: str = "000000") -> Font:
        return Font(name=FONTE, size=tam, bold=negrito, color=cor)

    def fundo(cor: str) -> PatternFill:
        return PatternFill("solid", fgColor=cor)

    wb = Workbook()
    # A fonte padrão do arquivo mede as colunas e vale para o que a pessoa digita ao lado da tabela.
    normal = next(estilo for estilo in wb._named_styles if estilo.name == "Normal")
    normal.font = Font(name=FONTE, size=CORPO)
    ws = wb.active
    ws.title = "Itens do TR"

    def dinheiro(chave: str) -> list[object]:
        return [f"R$ {valor:,.2f}" for it in itens if (valor := numero(it.get(chave))) is not None]

    descricoes = [texto_excel(it.get("descricao")) for it in itens]
    larg_desc = _largura_coluna(descricoes + avisos, *LARGURA_DESCRICAO)
    if any(_altura([(d, larg_desc)]) >= ALTURA_MAXIMA for d in descricoes):
        larg_desc = LARGURA_DESCRICAO_LONGA
    soma = sum(numero(it.get("total")) or (numero(it.get("quantidade")) or 0) * (numero(it.get("preco_unitario")) or 0) for it in itens)
    colunas = [
        ("Item", _largura_coluna([it.get("item") for it in itens], 8, 14)),
        ("Descrição no TR", larg_desc),
        ("Unidade", _largura_coluna([it.get("unidade") for it in itens], 10, 18)),
        ("Qtd.", _largura_coluna([it.get("quantidade") for it in itens], 8, 14)),
        ("Preço unitário do órgão", _largura_coluna(dinheiro("preco_unitario"), 17, 22)),
        ("Total do órgão", _largura_coluna([*dinheiro("total"), f"R$ {soma:,.2f}"], 16, 24)),
    ]
    if multi_lote:
        colunas.insert(0, ("Lote", _largura_coluna(lotes, 8, 28)))
    col_desc, col_qtd, col_unit, col_tot = (n + multi_lote for n in (2, 4, 5, 6))

    n_cols = len(colunas)
    letra_desc = get_column_letter(col_desc)
    letra_qtd = get_column_letter(col_qtd)
    letra_unit = get_column_letter(col_unit)
    letra_tot = get_column_letter(col_tot)

    for idx, (_, largura) in enumerate(colunas, 1):
        ws.column_dimensions[get_column_letter(idx)].width = largura

    # Linha 1: Título (sem célula mesclada)
    cel_titulo = _escrever_texto(ws, 1, 1, _titulo_planilha(dados, pasta_agente))
    cel_titulo.font = fonte(12, True)
    cel_titulo.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 24

    linha_atual = 2
    no_topo = avisos
    if sum(_altura([(aviso, larg_desc)]) for aviso in avisos) > ALTURA_AVISOS_NO_TOPO:
        if len(avisos) > 1 and _altura([(avisos[0], larg_desc)]) <= ALTURA_AVISOS_NO_TOPO / 2:
            no_topo = [avisos[0], f"Mais {len(avisos) - 1} na aba Avisos."]
        else:
            no_topo = [f"Leia {'o aviso' if len(avisos) == 1 else f'os {len(avisos)} avisos'} na aba Avisos."]

    # Avisos no topo (sem mescla: rótulo AVISO na col A e texto na coluna larga de Descrição)
    for aviso in no_topo:
        for c_idx in range(1, n_cols + 1):
            cel = ws.cell(linha_atual, c_idx)
            cel.fill = fundo(COR_AVISO_FUNDO)
            cel.border = Border(top=lado, bottom=lado)
        cel_rot = _escrever_texto(ws, linha_atual, 1, "AVISO")
        cel_rot.font = fonte(negrito=True)
        cel_rot.fill = fundo(COR_AVISO_ROTULO)
        cel_rot.alignment = Alignment(horizontal="center", vertical="center")
        cel_txt = _escrever_texto(ws, linha_atual, col_desc, aviso)
        cel_txt.font = fonte()
        cel_txt.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
        ws.row_dimensions[linha_atual].height = _altura([(aviso, larg_desc)])
        linha_atual += 1

    # Linha TOTAL
    linha_total = linha_atual
    linha_cab = linha_total + 1
    n0 = linha_cab + 1
    n1 = n0 + len(itens) - 1

    sigiloso = bool(dados.get("sigiloso"))
    tem_preco = any(
        (numero(it.get("quantidade")) is not None and numero(it.get("preco_unitario")))
        or (not sigiloso and numero(it.get("total")))
        for it in itens
    )

    cel_rot_total = ws[f"{letra_unit}{linha_total}"]
    cel_rot_total.value = "TOTAL"
    cel_rot_total.alignment = Alignment(horizontal="right", vertical="center", indent=1)
    cel_rot_total.font = fonte(negrito=True)
    cel_rot_total.border = borda
    cel_total = ws[f"{letra_tot}{linha_total}"]
    if itens and tem_preco:
        cel_total.value = f"=SUM({letra_tot}{n0}:{letra_tot}{n1})"
    cel_total.font = fonte(negrito=True)
    cel_total.number_format = FORMATO_MOEDA
    cel_total.border = borda
    cel_total.alignment = Alignment(horizontal="right", vertical="center", indent=1)
    ws.row_dimensions[linha_total].height = 20

    # Linha do cabeçalho da tabela
    for idx, (rotulo, _) in enumerate(colunas, 1):
        cel = _escrever_texto(ws, linha_cab, idx, rotulo)
        cel.font = fonte(negrito=True, cor="FFFFFF")
        cel.fill = fundo(COR_CABECALHO)
        cel.border = borda
        cel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[linha_cab].height = 32

    # Linhas dos itens
    for r, it in enumerate(itens, n0):
        item_bruto = it.get("item")
        if isinstance(item_bruto, int) and not isinstance(item_bruto, bool):
            val_item: Any = item_bruto
        elif isinstance(item_bruto, str) and item_bruto.strip().isdigit():
            val_item = int(item_bruto.strip())
        else:
            val_item = texto_excel(item_bruto)

        desc_txt = texto_excel(it.get("descricao") or "") or ""
        un_txt = texto_excel(it.get("unidade"))
        qtd = numero(it.get("quantidade"))
        unit = numero(it.get("preco_unitario")) or None
        tot = numero(it.get("total")) or None

        if qtd is not None and float(qtd).is_integer():
            val_qtd: int | float | None = int(qtd)
            fmt_qtd = "#,##0"
        else:
            val_qtd = qtd
            fmt_qtd = "#,##0.##"

        eh_unit_sigiloso = sigiloso and unit is None
        val_unit: Any = "Sigiloso" if eh_unit_sigiloso else unit

        if eh_unit_sigiloso:
            val_tot: Any = None
            eh_formula_tot = False
        elif qtd is not None and unit is not None:
            val_tot = f"={letra_qtd}{r}*{letra_unit}{r}"
            eh_formula_tot = True
        elif tot is not None:
            val_tot = tot
            eh_formula_tot = False
        else:
            val_tot = None
            eh_formula_tot = False

        if multi_lote:
            valores = [normalizar_lote(it.get("lote")), val_item, desc_txt, un_txt, val_qtd, val_unit, val_tot]
            col_item = 2
        else:
            valores = [val_item, desc_txt, un_txt, val_qtd, val_unit, val_tot]
            col_item = 1

        for idx, val in enumerate(valores, 1):
            if idx == col_tot and eh_formula_tot:
                cel = ws.cell(r, idx, val)
            elif isinstance(val, str):
                cel = _escrever_texto(ws, r, idx, val)
            else:
                cel = ws.cell(r, idx, val)
            cel.font = fonte(negrito=idx == col_item)
            cel.border = borda
            if idx == col_desc:
                cel.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
            elif idx == col_unit and eh_unit_sigiloso:
                cel.alignment = Alignment(horizontal="center", vertical="center")
            elif idx in (col_unit, col_tot):
                cel.alignment = Alignment(horizontal="right", vertical="center", indent=1)
                cel.number_format = FORMATO_MOEDA
            elif idx == col_qtd:
                cel.alignment = Alignment(horizontal="center", vertical="center")
                cel.number_format = fmt_qtd
            else:
                cel.alignment = Alignment(horizontal="center", vertical="center", wrap_text=(idx != col_item))

        ws.row_dimensions[r].height = _altura(
            [(desc_txt, larg_desc), (un_txt, colunas[col_desc][1])] + ([(valores[0], colunas[0][1])] if multi_lote else []))

    # Congela só até o item: com a descrição junto, sobrava pouca tela para as colunas de conta ao lado da tabela.
    ws.freeze_panes = f"{letra_desc}{n0}"
    ws.print_title_rows = f"{linha_cab}:{linha_cab}"

    # Aba 2: Condições do TR
    ws_cond = wb.create_sheet("Condições do TR")
    larg_cond = (
        _largura_coluna([c.get("assunto") for c in condicoes], 16, 28),
        _largura_coluna([c.get("texto") for c in condicoes], 40, 100),
        _largura_coluna([c.get("item_tr") for c in condicoes], 12, 18),
        _largura_coluna([c.get("pagina") for c in condicoes], 9, 14),
    )
    for letra, largura in zip("ABCD", larg_cond, strict=True):
        ws_cond.column_dimensions[letra].width = largura
    for idx, rotulo in enumerate(["Assunto", "O que o TR diz", "Item do TR", "Página"], 1):
        cel = _escrever_texto(ws_cond, 1, idx, rotulo)
        cel.font = fonte(negrito=True, cor="FFFFFF")
        cel.fill = fundo(COR_CABECALHO)
        cel.border = borda
        cel.alignment = Alignment(horizontal="center", vertical="center")
    ws_cond.row_dimensions[1].height = 24

    for r, cond in enumerate(condicoes, 2):
        assunto = texto_excel(cond.get("assunto") or "") or ""
        texto = texto_excel(cond.get("texto") or "") or ""
        item_tr = texto_excel(cond.get("item_tr"))
        pag_bruta = cond.get("pagina")
        if isinstance(pag_bruta, int) and not isinstance(pag_bruta, bool):
            pag_val: Any = pag_bruta
        elif isinstance(pag_bruta, str) and pag_bruta.strip().isdigit():
            pag_val = int(pag_bruta.strip())
        else:
            pag_val = texto_excel(pag_bruta)

        for idx, val in enumerate([assunto, texto, item_tr, pag_val], 1):
            if isinstance(val, str):
                cel = _escrever_texto(ws_cond, r, idx, val)
            else:
                cel = ws_cond.cell(r, idx, val)
            cel.font = fonte(negrito=idx == 1)
            cel.border = borda
            cel.alignment = Alignment(
                horizontal="left" if idx < 3 else "center",
                vertical="center",
                wrap_text=True,
                indent=1 if idx < 3 else 0,
            )
        ws_cond.row_dimensions[r].height = _altura(
            [(valor, largura) for valor, largura in zip((assunto, texto, item_tr, pag_val), larg_cond, strict=True)])

    ws_cond.freeze_panes = "A2"
    ws_cond.print_title_rows = "1:1"

    abas = [ws, ws_cond]
    if no_topo is not avisos:
        ws_avisos = wb.create_sheet("Avisos")
        abas.append(ws_avisos)
        ws_avisos.column_dimensions["A"].width = 120
        for r, aviso in enumerate(avisos, 1):
            cel = _escrever_texto(ws_avisos, r, 1, aviso)
            cel.font = fonte()
            cel.border = borda
            cel.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
            ws_avisos.row_dimensions[r].height = _altura([(aviso, 120)])

    for aba in abas:
        aba.sheet_view.zoomScale = 100
        aba.page_setup.orientation = "landscape"
        aba.page_setup.paperSize = 9
        aba.page_setup.fitToWidth = 1
        aba.page_setup.fitToHeight = 0
        aba.sheet_properties.pageSetUpPr.fitToPage = True
        aba.page_margins = PageMargins(left=0.3, right=0.3, top=0.4, bottom=0.4)

    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(f".{destino.name}.{os.getpid()}.tmp.xlsx")
    wb.save(temporario)
    os.replace(temporario, destino)

    return {
        "saida": str(destino),
        "itens": len(itens),
        "lotes": len(lotes),
        "condicoes": len(condicoes),
        "ok": conf["ok"],
        "avisos": avisos,
        "soma_calculada": conf["soma_calculada"],
        "total_tr": conf["total_tr"],
        "diferenca_total": conf["diferenca_total"],
    }


def _resolver_caminhos(args: argparse.Namespace) -> tuple[Path, Path, Path | None]:
    if args.licitacao_id is not None and not chave_segura(args.licitacao_id):
        raise SystemExit(f"licitacao_id inválido: {args.licitacao_id!r}")

    pasta_agente: Path | None = None
    if args.dados is not None:
        pasta_agente = args.dados
    elif args.licitacao_id is not None:
        pasta_agente = PASTA_LICITACOES / args.licitacao_id / "agents" / NOME_AGENTE

    if args.entrada is not None:
        entrada = args.entrada
    elif pasta_agente is not None:
        entrada = pasta_agente / "analise" / "tr.json"
    else:
        raise SystemExit("informe licitacao_id, --dados ou --entrada")

    if args.saida is not None:
        saida = args.saida
    elif pasta_agente is not None:
        saida = pasta_agente / "analise" / "termo-de-referencia.xlsx"
    else:
        saida = entrada.parent / "termo-de-referencia.xlsx"

    return entrada, saida, pasta_agente


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("licitacao_id", nargs="?")
    parser.add_argument("--dados", type=Path, help="pasta do agente na licitação (com analise/)")
    parser.add_argument("--entrada", type=Path, help="caminho para tr.json")
    parser.add_argument("--saida", type=Path, help="caminho de saída para termo-de-referencia.xlsx")
    parser.add_argument(
        "--conferir",
        action="store_true",
        help="confere tr.json sem gerar planilha; sai 0 se tudo fecha e 1 se houver divergência",
    )
    args = parser.parse_args(argv)
    entrada, saida, pasta_agente = _resolver_caminhos(args)

    try:
        dados = json.loads(entrada.read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        print(json.dumps({"ok": False, "erro": f"{entrada}: {erro}"}, ensure_ascii=False))
        return 1

    if args.conferir:
        res = conferir_tr(dados, planilhas_do_orgao(entrada))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["ok"] else 1

    if not isinstance(dados, dict):
        print(json.dumps({"ok": False, "erro": f"{entrada}: raiz deve ser objeto JSON"}, ensure_ascii=False))
        return 1

    res = gerar_planilha(dados, saida, pasta_agente=pasta_agente, planilhas=planilhas_do_orgao(entrada))
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
