#!/usr/bin/env python3
"""Monta o relatório "Radar de competidores em licitações".

Uso:
    python3 montar_relatorio.py dados.json saida.html
    python3 montar_relatorio.py --expandido dados.json saida.html
    python3 montar_relatorio.py --versoes dados.json saida.html
    python3 montar_relatorio.py --validar dados.json

Sem opção, o relatório sai recolhido: cada bloco mostra o principal no título e abre
com um clique. Com --expandido, sai com os blocos abertos (fontes, legendas e custo
da execução continuam recolhidos). Com --versoes, saem as duas: saida.html e
saida-expandido.html, cada uma com um link para a outra.

Lê um dados.json no formato de references/dados-do-relatorio.md, confere os
dados e escreve um HTML único usando o modelo fixo assets/modelo-relatorio.html.
Erros de validação impedem a montagem; avisos não.

Só biblioteca padrão. Python 3.9 ou mais novo. Funciona em Windows, macOS e Linux.

Onde mexer:
- Visual (cores, tipos, espaçamentos, títulos de seção): só no modelo HTML.
- Textos fixos dos blocos gerados aqui: dicionário TEXTOS, logo abaixo.
- Marcação de cada bloco: funções "bloco_..." e "ficha_...", uma por bloco.
- Geometria dos gráficos: funções "svg_...". As cores dos gráficos ficam no modelo.
"""

import argparse
import datetime
import html
import json
import math
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlsplit

sys.path.append(str(Path(__file__).resolve().parents[2] / "radar-competencias" / "scripts"))
import dados_pessoais  # noqa: E402  (regra de CPF, a mesma da radar-competencias)

# ---------------------------------------------------------------------------
# Ajustes do relatório
# ---------------------------------------------------------------------------

MODELO_PADRAO = Path(__file__).resolve().parent.parent / "assets" / "modelo-relatorio.html"

LINHAS_VISIVEIS = {          # quantas linhas aparecem antes do "ver mais"
    "ranking": 10,
    "maiores_compras": 5,
    "compradores": 8,
    "carteira": 6,
    "oportunidades": 6,
    "disputas": 8,
    "parametros": 6,         # percentuais à vista quando nenhum vem com destaque
    "participantes": 10,     # propostas de uma disputa; eliminadas, a empresa da ficha e as do grupo ficam sempre à vista
    "estados_ficha": 8,
    "agentes": 15,
}
LINHAS_EXPANDIDO = 15        # na versão expandida, cada tabela mostra pelo menos isto antes do "ver mais"
FOLGA_VER_MAIS = 2           # não esconde só uma ou duas linhas
MAX_PARTES_COR = 7           # cores distintas na barra de composição do preço
NOTA_LONGA = 220             # nota maior que isso mostra só o começo; o resto fica em "ver detalhe"
NOTA_COMECO_MIN = 60         # o começo à vista termina em fim de frase, se houver um entre estes dois limites
NOTA_COMECO_MAX = 200
VALOR_LONGO = 90             # valor maior que isso perde o negrito e cai para texto normal
TEXTO_CORTADO = 150          # linha secundária de tabela maior que isso fica em duas linhas (um clique mostra tudo)
AGRUPAR_A_PARTIR_DE = 6      # lacunas e fontes só viram grupos recolhidos a partir desta quantidade
PAGINA_LONGA = 30            # referência de página maior que isso vai para linha própria e pode quebrar

STATUS_VALIDOS = ("ok", "estimativa", "lacuna")
TONS_VALIDOS = ("alerta", "oportunidade", "neutro")
SITUACOES_EXEQ = ("acima", "zona_de_atencao", "abaixo", "sem_estimado")
DISPONIBILIDADES = ("planilha", "parcial", "so_preco")
SANCOES = ("nenhuma", "ha", "nao_verificado")
USOS = ("interno", "externo")
BLOCOS_ESSENCIAIS = ("exequibilidade", "custo", "margem")
STATUS_DISPUTA = ("ok", "parcial", "lacuna")
SITUACOES_PROPOSTA = ("Vencedora", "Classificada", "Desclassificada", "Inabilitada", "Desistiu", "Não analisada")
PROPOSTAS_ELIMINADAS = ("Desclassificada", "Inabilitada", "Desistiu")
RESULTADOS_ATUACAO = ("Venceu", "Perdeu", "Desclassificada", "Inabilitada", "Desistiu")
TIPOS_DE_SOCIO = ("Pessoa física", "Empresa")
TERMOS_DE_BASTIDOR = ("API", "endpoint", "JSON", "204", "captcha", "decodifica")   # não deveriam aparecer em texto exibido (aviso)
CAMPOS_NAO_EXIBIDOS = ("url", "link", "id", "id_compra", "chave", "lacuna", "fonte", "status", "situacao", "disponibilidade", "tom", "modo",
                       "uso", "cnpj", "mes", "consultado_em", "data", "inicio", "fim", "ultima_vitoria", "ultima_fatura", "periodo_inicio",
                       "periodo_fim", "gerado_em")

MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")

TEXTOS = {
    "nao_levantado": "Não levantado",
    "estimativa": "Estimativa",
    "do_grupo": "Do grupo",
    "motivo_ausente": "Motivo não informado.",
    "ver_detalhe": "Ver detalhe",
    "ocultar_detalhe": "Ocultar detalhe",
    "abrir_compra": "Abrir a compra",
    "abrir_contrato": "Abrir o contrato",
    "abrir_ata": "Abrir a ata",

    "tom": {"alerta": "Atenção", "oportunidade": "Oportunidade", "neutro": "Fato"},
    "modo": {"ramo": "Recorte por ramo", "cnpj": "Recorte por empresa"},
    "uso_interno": "Uso interno",
    "registro_de_precos": "Registro de preços: teto, não gasto",
    "registro_de_precos_dica": "Em registro de preços, o valor é o máximo que o órgão pode contratar, não o que foi gasto.",
    "base_interna": "Usa a base de custos do grupo",
    "execucao_nao_informada": "execução não informada",
    "postos_legenda": "Salário é o que o trabalhador recebe por mês. Preço do posto é o que o órgão paga por mês por cada posto, já com encargos, benefícios, lucro e tributos.",
    "postos_legenda_so_preco": "Preço do posto é o que o órgão paga por mês por cada posto, já com encargos, benefícios, lucro e tributos. Não é o salário do trabalhador.",

    "situacao_exeq": {
        "acima": ("ok", "Sem alerta de preço baixo"),
        "zona_de_atencao": ("atencao", "Perto do limite da lei"),
        "abaixo": ("risco", "Abaixo do limite da lei"),
        "sem_estimado": ("lacuna", "Sem valor estimado público"),
    },
    "disponibilidade": {
        "planilha": ("ok", "Planilha de custos lida"),
        "parcial": ("atencao", "Dados parciais"),
        "so_preco": ("lacuna", "Só o preço final é público"),
    },

    "situacao_curta": {
        "acima": ("ok", "Sem alerta de preço"),
        "zona_de_atencao": ("atencao", "Perto do limite da lei"),
        "abaixo": ("risco", "Abaixo do limite da lei"),
        "sem_estimado": ("lacuna", "Sem estimado público"),
    },
    "disponibilidade_curta": {
        "planilha": ("ok", "Planilha lida"),
        "parcial": ("atencao", "Dados parciais"),
        "so_preco": ("lacuna", "Só o preço"),
    },
    "quadro_nota": "Valor, desconto, margem e custo são da maior compra de cada empresa neste recorte.",
    "quadro_nota_ano": "O valor por ano é o valor da compra dividido pela duração do contrato: serve para comparar contratos de prazos diferentes.",
    "quadro_nota_fim": "As fontes de cada número estão na ficha.",
    "fontes_grupos": {
        "base": ("Bases do recorte e cadastros", "dados abertos e cadastros usados no relatório todo"),
        "leis": ("Leis e normas", "regras citadas nas réguas de preço"),
        "empresa": ("", "editais, atas, planilhas e contratos lidos para esta empresa"),
        "carteira": ("Carteira e oportunidades", "portais de contratos e atas em vigor"),
    },

    "identidade_sub": "Quem é a empresa e se há registro de punição nos cadastros públicos.",
    "presenca_sub": "Tudo o que a mesma empresa venceu no país no período, em qualquer tipo de serviço.",
    "maiores_compras": "Maiores vitórias no país no período",
    "ofertas_sub": "As compras mais relevantes da empresa neste recorte, abertas em três partes: se o preço se sustenta, de que ele é feito e quanto sobra.",
    "ofertas_sub_disputa": "As compras mais relevantes da empresa neste recorte, abertas em partes: se o preço se sustenta, como foram as outras propostas, de que o preço é feito e quanto sobra.",
    "disputa_titulo": "Como foram as outras propostas",
    "disputa_sub": "Quem mais disputou esta compra, com que preço, quem foi eliminado e por quê. Quando a planilha de preços de um concorrente é pública, os números dela aparecem aqui.",
    "disputa_vazia": "A lista de participantes e as propostas desta compra não foram lidas nesta rodada.",
    "atuacao_sub": "Disputas em que a empresa entrou e o que venceu no período, por estado e mês a mês. A lista de participantes de uma compra nem sempre é pública: as participações mostradas são as que foi possível confirmar.",
    "estados_sub": "Os estados com mais valor ganho no recorte. “Fatia das 5 maiores” é quanto do valor do estado ficou com as cinco empresas que mais venceram ali.",
    "ritmo_sub": "Valor homologado e quantidade de compras em cada mês do período. Em cada gráfico, a coluna mais escura é o maior mês.",
    "execucao_legenda": "Token é a unidade em que os modelos de IA contam texto (cerca de quatro letras). Entrada: texto novo enviado ao modelo. Saída: texto escrito pelo modelo. Leitura de cache: texto já enviado antes e reaproveitado. Gravação de cache: texto guardado para reaproveitar depois.",
    "ver_expandida": "Ver versão expandida",
    "ver_recolhida": "Ver versão recolhida",
    "exeq_titulo": "O preço se sustenta?",
    "exeq_sub": "A régua mostra o preço vencedor como parte do valor estimado pelo órgão, ao lado dos limites que a lei usa para desconfiar de preço baixo demais.",
    "regua_legenda": "Cada linha é um limite da lei: abaixo dela, o órgão desconfia do preço e pode pedir prova ou garantia. A lei chama de exequibilidade a capacidade de entregar o serviço pelo preço ofertado.",
    "custo_titulo": "Custo: de que é feito o preço",
    "custo_sub": "Como o preço vencedor se divide, a equipe prevista e os percentuais usados na planilha da empresa, quando ela é pública.",
    "margem_titulo": "Margem: quanto sobra para a empresa",
    "margem_sub": "A margem de lucro não é pública. Quando há base para calcular, mostramos uma faixa, sempre marcada como estimativa.",
    "carteira_sub": "Contratos em vigor e quanto de cada um já andou. Faturado é o que a empresa já cobrou do órgão em notas; empenhado é o dinheiro que o órgão já reservou para pagar; pago é o que a empresa já recebeu. Tudo aparece como parte do valor contratado.",
    "preco_sub": "Como a empresa se comporta no preço: onde dá desconto grande e onde ganha com desconto pequeno.",
    "confronto_sub": "Disputas em que a empresa enfrentou empresas do grupo neste recorte.",
    "leitura_sub": "Interpretação nossa a partir dos dados acima.",
}


# ---------------------------------------------------------------------------
# Leitura segura de valores
# ---------------------------------------------------------------------------

def eh_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and not (isinstance(v, float) and (math.isnan(v) or math.isinf(v)))


def num(v):
    return float(v) if eh_num(v) else None


def lista(v):
    return v if isinstance(v, list) else []


def dic(v):
    return v if isinstance(v, dict) else {}


def txt(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v.strip()
    if eh_num(v):
        return fmt_num(v, 0 if float(v).is_integer() else 2)
    return str(v)


def vazio_valor(v):
    return v is None or (isinstance(v, str) and not v.strip())


def ler_data(s):
    if not isinstance(s, str):
        return None
    try:
        return datetime.date.fromisoformat(s.strip()[:10])
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# Formatação em português do Brasil
# ---------------------------------------------------------------------------

NBSP = " "


def fmt_num(v, casas=0):
    s = "{:,.{c}f}".format(float(v), c=casas)
    return s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def fmt_int(v):
    return fmt_num(round(float(v)), 0)


def fmt_moeda(v, centavos=None):
    """R$ 19.753.081 (sem centavos a partir de mil reais, salvo pedido)."""
    v = float(v)
    if centavos is None:
        centavos = abs(v) < 1000
    sinal = "-" if v < 0 else ""
    return sinal + "R$" + NBSP + fmt_num(abs(v), 2 if centavos else 0)


def fmt_moeda_curta(v, casas=1):
    """R$ 19,8 mi; R$ 736 mil; R$ 1,2 bi. Com casas=2: R$ 19,75 mi."""
    v = float(v)
    a = abs(v)
    sinal = "-" if v < 0 else ""
    if a >= 999_500_000:
        corpo = fmt_num(a / 1e9, casas) + NBSP + "bi"
    elif a >= 999_500:
        corpo = fmt_num(a / 1e6, casas) + NBSP + "mi"
    elif a >= 10_000:
        corpo = fmt_num(a / 1e3, 0) + NBSP + "mil"
    else:
        return fmt_moeda(v)
    return sinal + "R$" + NBSP + corpo


def fmt_pct(v, casas=1):
    s = fmt_num(float(v), casas)
    if casas and s.endswith("," + "0" * casas):
        s = s[: -(casas + 1)]
    return s + "%"


def fmt_data(s):
    d = ler_data(s)
    if d is None:
        return txt(s)
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d}"


def fmt_qtd_curta(v):
    """Contagem grande em formato curto: 1,2 mi; 340 mil; 9.800."""
    v = float(v)
    a = abs(v)
    if a >= 999_500_000:
        return fmt_num(v / 1e9, 1) + NBSP + "bi"
    if a >= 999_500:
        return fmt_num(v / 1e6, 1) + NBSP + "mi"
    if a >= 10_000:
        return fmt_num(v / 1e3, 0) + NBSP + "mil"
    return fmt_int(v)


def fmt_duracao(minutos):
    """190 -> "3 h 10 min"; 45 -> "45 min"."""
    m = int(round(float(minutos)))
    if m < 60:
        return str(m) + " min"
    h, r = divmod(m, 60)
    return str(h) + " h" + (" " + str(r) + " min" if r else "")


def ler_momento(s):
    """Data e hora no formato AAAA-MM-DDTHH:MM."""
    if not isinstance(s, str):
        return None
    try:
        return datetime.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        return None


def fmt_momento(s):
    d = ler_momento(s)
    if d is None:
        return txt(s)
    return f"{d.day:02d}/{d.month:02d}/{d.year:04d} {d.hour:02d}:{d.minute:02d}"


def lista_de_ufs(ufs, limite=8):
    """["SP", "RJ", "MG"] -> "SP, RJ e MG"; lista longa termina em "e mais N"."""
    us = [txt(u) for u in lista(ufs) if txt(u)]
    if not us:
        return ""
    if len(us) > limite:
        return ", ".join(us[:limite]) + " e mais " + str(len(us) - limite)
    return (", ".join(us[:-1]) + " e " if len(us) > 1 else "") + us[-1]


def plural(n, um, varios):
    n = int(n)
    return f"{fmt_int(n)} {um if n == 1 else varios}"


def prazo_ate(fim, ref):
    """Texto curto do prazo até uma data e se ela cai nos próximos 12 meses."""
    d = ler_data(fim)
    r = ler_data(ref)
    if d is None or r is None:
        return None, False
    dias = (d - r).days
    if dias < 0:
        return "já terminou", False
    if dias <= 45:
        return "termina em " + plural(max(dias, 1), "dia", "dias"), True
    meses = int(round(dias / 30.44))
    return "termina em " + plural(meses, "mês", "meses"), meses <= 12


# ---------------------------------------------------------------------------
# Peças de marcação
# ---------------------------------------------------------------------------

def e(v):
    """Escapa todo texto vindo do JSON."""
    return html.escape(txt(v), quote=True)


def url_segura(u):
    if not isinstance(u, str):
        return None
    u = u.strip()
    try:
        p = urlsplit(u)
    except ValueError:
        return None
    if p.scheme.lower() in ("http", "https") and p.netloc:
        return u
    return None


def ancora(prefixo, ident):
    return prefixo + "-" + re.sub(r"[^A-Za-z0-9_-]+", "-", str(ident)).strip("-")


def ico(nome):
    return '<svg class="ico" aria-hidden="true" focusable="false"><use href="#i-' + nome + '"/></svg>'


def selo(tipo, texto, icone=None, href=None, titulo=None):
    dentro = (ico(icone) if icone else "") + e(texto)
    attr = ' title="' + e(titulo) + '"' if titulo else ""
    if href:
        return '<a class="selo selo--' + tipo + '" href="' + e(href) + '"' + attr + ">" + dentro + "</a>"
    return '<span class="selo selo--' + tipo + '"' + attr + ">" + dentro + "</span>"


def link_externo(url, texto):
    u = url_segura(url)
    if not u:
        return ""
    return ('<a href="' + e(u) + '" target="_blank" rel="noopener noreferrer">' + e(texto)
            + " " + ico("abrir") + "</a>")


class Contexto:
    """O que as peças precisam saber do relatório inteiro."""

    def __init__(self, dados):
        self.dados = dados
        self.meta = dic(dados.get("meta"))
        self.gerado_em = self.meta.get("gerado_em")
        self.expandido = False        # versão com os blocos abertos
        self.outra_versao = None      # nome do arquivo da outra versão, quando as duas são geradas
        self.fontes = {}
        for f in lista(dados.get("fontes")):
            if isinstance(f, dict) and f.get("id") is not None:
                self.fontes[str(f.get("id"))] = f
        self.lacunas = {}
        for i, l in enumerate(lista(dados.get("lacunas")), 1):
            if isinstance(l, dict) and l.get("id") is not None:
                self.lacunas[str(l.get("id"))] = i

    def visiveis(self, chave):
        """Quantas linhas de uma tabela ficam à vista antes do "ver mais"."""
        n = LINHAS_VISIVEIS[chave]
        return max(n, LINHAS_EXPANDIDO) if self.expandido else n

    def marcas(self, ids):
        """Marcas numeradas de fonte, cada uma leva à lista do fim."""
        partes = []
        vistos = set()
        for i in lista(ids) if isinstance(ids, list) else ([ids] if ids is not None else []):
            chave = str(i)
            f = self.fontes.get(chave)
            if f is None or chave in vistos:
                continue
            vistos.add(chave)
            nome = "Fonte " + chave + ": " + txt(f.get("nome"))
            partes.append('<a class="fonte" href="#' + ancora("fonte", chave) + '" title="' + e(nome)
                          + '" aria-label="' + e(nome) + '">' + e(chave) + "</a>")
        if not partes:
            return ""
        return '<span class="fontes">' + "".join(partes) + "</span>"

    def selo_lacuna(self, item=None, texto=None):
        """Selo "não levantado"; leva à lacuna correspondente quando há referência."""
        ref = dic(item).get("lacuna") if item is not None else None
        href = "#lacunas"
        if ref is not None and str(ref) in self.lacunas:
            href = "#" + ancora("lacuna", ref)
        return selo("lacuna", texto or TEXTOS["nao_levantado"], "lacuna", href=href,
                    titulo="Ver o que falta e como obter")


def selo_estimativa():
    return selo("estimativa", TEXTOS["estimativa"], "estimativa",
                titulo="Cálculo nosso a partir de dados públicos; não é número oficial")


def selo_grupo():
    return selo("grupo", TEXTOS["do_grupo"], "grupo", titulo="Empresa do nosso grupo")


def pagina_html(item):
    """Onde está na fonte, discreto, ao lado da marca numerada. O trecho citado vai na dica.

    Número (ou "12 a 14") sai como "p. 12". Texto de localização ("aba BDI, linha 10")
    sai como veio; quando é comprido, vai para linha própria e pode quebrar.
    """
    item = dic(item)
    pg, trecho = item.get("pagina"), txt(item.get("trecho"))
    if vazio_valor(pg):
        return ""
    if eh_num(pg):
        pg = fmt_int(pg) if float(pg) == int(pg) else fmt_num(pg, 1)
    pg = txt(pg)
    if re.match(r"^\d+(\s*(-|\u2013|a|e|,)\s*\d+)*$", pg):
        pg = "p.\u00a0" + pg
    classe = "pag-fonte pag-fonte--longa" if len(pg) > PAGINA_LONGA else "pag-fonte"
    return ' <span class="' + classe + '"' + (' title="' + e(trecho) + '"' if trecho else "") + ">" + e(pg) + "</span>"


def trecho_html(item):
    """Citação literal curta da fonte, em linha pequena."""
    trecho = txt(dic(item).get("trecho"))
    if not trecho:
        return ""
    return '<p class="trecho">\u201c' + e(trecho.strip("\u201c\u201d\"")) + "\u201d</p>"


_ABREVIACOES = ("art", "arts", "inc", "al", "cf", "ex", "fl", "fls", "pag", "pág", "págs", "nº", "no", "num", "ltda", "cia", "dr", "dra", "sr", "sra", "av", "obs", "tel", "etc")


def partir_nota(nota):
    """Divide uma nota longa em (começo à vista, resto, cortou no meio da frase?)."""
    nota = txt(nota)
    if len(nota) <= NOTA_LONGA:
        return nota, "", False
    for m in re.finditer(r"[.!?](?=\s+[A-ZÀ-Ý\u201c\"(])", nota[:NOTA_COMECO_MAX + 1]):
        if m.end() < NOTA_COMECO_MIN:
            continue
        antes = re.findall(r"[\wº]+$", nota[:m.start()])
        palavra = antes[0].lower() if antes else ""
        if nota[m.start()] == "." and palavra.isalpha() and (len(palavra) == 1 or palavra in _ABREVIACOES):
            continue      # ponto de abreviação ("art.", "n.", "S.A."), não fim de frase
        return nota[:m.end()], nota[m.end():].strip(), False
    corte = nota.rfind(" ", NOTA_COMECO_MIN, NOTA_COMECO_MAX)
    if corte < 0:
        corte = NOTA_COMECO_MAX
    return nota[:corte].rstrip(" ,;:"), nota[corte:].strip(), True


def nota_html(nota, item=None, classe="dado-nota", depois="", inteira=False):
    """Nota de um item, com a citação da fonte. Nota longa: começo à vista e o resto em "ver detalhe".

    O texto inteiro fica no HTML e sai na impressão; o <details> só liga e desliga o resto na tela.
    Com inteira=True (versão expandida) a nota longa sai toda à vista e só o trecho citado fica atrás do clique.
    """
    nota = txt(nota)
    trecho = trecho_html(item) if item is not None else ""
    if not nota:
        return trecho
    comeco, resto, cortada = partir_nota(nota)
    if not resto:
        return '<p class="' + classe + '">' + e(nota) + depois + "</p>" + trecho
    if inteira:
        if not trecho:
            return '<p class="' + classe + '">' + e(nota) + depois + "</p>"
        return ('<div class="nota-longa"><p class="' + classe + '">' + e(nota) + depois + "</p>" + trecho
                + '<details class="detalhe"><summary><span class="quando-fechado">Ver trecho citado</span>'
                + '<span class="quando-aberto">Ocultar trecho citado</span></summary></details></div>')
    return ('<div class="nota-longa"><p class="' + classe + '">' + e(comeco)
            + ('<span class="reticencias" aria-hidden="true">\u2026</span>' if cortada else "")
            + '<span class="nota-resto"> ' + e(resto) + "</span>" + depois + "</p>" + trecho
            + '<details class="detalhe"><summary><span class="quando-fechado">' + e(TEXTOS["ver_detalhe"])
            + '</span><span class="quando-aberto">' + e(TEXTOS["ocultar_detalhe"]) + "</span></summary></details></div>")


def dobra(titulo, resumo_html, corpo, classe="", ident=None, aberto=False):
    """Bloco recolhido (<details>) cujo título já diz o principal. Sem corpo, não sai nada.

    aberto=True é para a versão expandida: o bloco já nasce aberto.
    """
    if not corpo:
        return ""
    return ('<details class="dobra' + (" " + classe if classe else "") + '"' + (' id="' + ident + '"' if ident else "") + (" open" if aberto else "") + ">"
            + '<summary><span class="dobra-seta" aria-hidden="true"></span><span class="dobra-titulo">' + e(titulo) + "</span>"
            + ('<span class="dobra-resumo">' + resumo_html + "</span>" if resumo_html else "")
            + '</summary><div class="dobra-corpo">' + corpo + "</div></details>")


def menor(texto, limite=TEXTO_CORTADO, linhas=2):
    """Linha secundária de uma célula de tabela. Texto comprido fica em uma ou duas linhas; um clique mostra tudo."""
    t = txt(texto)
    if not t:
        return ""
    if len(t) <= limite:
        return '<span class="menor">' + e(t) + "</span>"
    return ('<span class="menor corta' + (" corta--1" if linhas == 1 else "") + '" tabindex="0" title="Clique para ver o texto inteiro">'
            + e(t) + "</span>")


def encurta(texto, limite):
    """Texto de uma linha para títulos de blocos recolhidos."""
    t = " ".join(txt(texto).split())
    if len(t) <= limite:
        return t
    corte = t.rfind(" ", 0, limite)
    return t[:corte if corte > limite // 2 else limite].rstrip(" ,;:.") + "\u2026"


def nome_curto(f):
    """Nome curto da empresa, quando veio; senão, a razão social."""
    return txt(dic(f).get("nome_curto")) or txt(dic(f).get("nome"))


def so_digitos(v):
    return re.sub(r"\D", "", txt(v))


def fmt_meses(p):
    return plural(p, "mês", "meses") if float(p) == int(p) else fmt_num(p, 1) + " meses"


def prazo_da_oferta(o):
    """(duração em meses, valor por ano) de uma compra; (None, None) sem prazo_meses."""
    p, v = num(dic(o).get("prazo_meses")), num(dic(o).get("vencedor"))
    if p is None or p <= 0:
        return None, None
    return p, (v / p * 12.0 if v is not None and abs(p - 12.0) > 0.01 else None)


def ids_citados(obj, chave):
    """Todos os ids guardados numa chave ("fonte" ou "lacuna") dentro de um pedaço dos dados."""
    achados = set()

    def anda(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == chave:
                    for i in (v if isinstance(v, list) else [v]):
                        if i is not None and not isinstance(i, (dict, list, bool)):
                            achados.add(str(i))
                else:
                    anda(v)
        elif isinstance(o, list):
            for v in o:
                anda(v)

    anda(obj)
    return achados


def nd(texto="não levantado"):
    """Célula de tabela sem dado: nunca um traço mudo."""
    return '<span class="nd">' + e(texto) + "</span>"


def dado(ctx, item, rotulo=None):
    """Um par rótulo/valor com seus três estados possíveis."""
    item = dic(item)
    status = item.get("status") or "ok"
    valor = item.get("valor")
    nota = txt(item.get("nota"))
    r = rotulo if rotulo is not None else item.get("rotulo")
    if status == "lacuna" or vazio_valor(valor):
        corpo = ctx.selo_lacuna(item) + nota_html(nota or TEXTOS["motivo_ausente"], inteira=ctx.expandido)
        classe = "dado dado--lacuna"
    else:
        longo = len(txt(valor)) > VALOR_LONGO
        corpo = ('<span class="dado-valor' + (" dado-valor--longo" if longo else "") + '">' + e(valor) + "</span>"
                 + ctx.marcas(item.get("fonte")) + pagina_html(item))
        if status == "estimativa":
            corpo += " " + selo_estimativa()
        corpo += nota_html(nota, item, inteira=ctx.expandido)
        classe = "dado dado--estimativa" if status == "estimativa" else "dado"
    return '<div class="' + classe + '"><dt>' + e(r) + "</dt><dd>" + corpo + "</dd></div>"


def lista_dados(ctx, itens, colunas=3):
    itens = [i for i in lista(itens) if isinstance(i, dict)]
    if not itens:
        return ""
    classe = "dados" if colunas == 3 else "dados dados--" + str(colunas)
    return '<dl class="' + classe + '">' + "".join(dado(ctx, i) for i in itens) + "</dl>"


def estado_vazio(ctx, titulo, texto, item=None, simples=False):
    """Bloco inteiro sem dados: diz o que falta e por quê."""
    if simples:
        return ('<div class="vazio vazio--simples">' + ico("fato") + '<div><p class="vazio-texto">'
                + e(texto) + "</p></div></div>")
    return ('<div class="vazio">' + ico("lacuna") + '<div><p class="vazio-titulo">' + e(titulo) + " "
            + ctx.selo_lacuna(item) + '</p><p class="vazio-texto">' + e(texto or TEXTOS["motivo_ausente"])
            + "</p></div></div>")


def bloco_em_lacuna(v):
    """Um bloco pode vir como {"status": "lacuna", "nota": ..., "lacuna": id}."""
    return isinstance(v, dict) and v.get("status") == "lacuna" and set(v.keys()) <= {"status", "nota", "lacuna", "fonte"}


def tabela(colunas, linhas, visiveis=None, resto=("linha", "linhas"), pe="", classe="", mostrar=None):
    """Tabela com as primeiras linhas à vista e o resto em <details>.

    colunas: lista de (título, classe, largura em px ou None). Um título "Longo|Curto" usa o longo no cabeçalho
             e o curto no cartão do celular, onde o rótulo tem pouco espaço.
    linhas:  lista de (lista de células em HTML, classe da linha)
    mostrar: opcional, um True/False por linha; quando vem, decide o que fica à vista no lugar de "visiveis"
    """
    def colgroup():
        partes = []
        for _t, _c, larg in colunas:
            partes.append('<col style="--larg:' + str(larg) + 'px">' if larg else "<col>")
        return "<colgroup>" + "".join(partes) + "</colgroup>"

    def cabecalho():
        ths = "".join('<th scope="col"' + (' class="' + c + '"' if c else "") + ">" + e(t.split("|")[0]) + "</th>"
                      for t, c, _l in colunas)
        return "<thead><tr>" + ths + "</tr></thead>"

    def corpo(ls):
        out = []
        for celulas, classe_linha in ls:
            tds = []
            for (titulo, c, _l), cel in zip(colunas, celulas):
                cl = c
                if cel is None or cel == "":
                    cl = (c + " vazia").strip()
                    cel = ""
                tds.append("<td" + (' class="' + cl + '"' if cl else "") + ' data-th="' + e(titulo.split("|")[-1]) + '">' + cel + "</td>")
            out.append("<tr" + (' class="' + classe_linha + '"' if classe_linha else "") + ">" + "".join(tds) + "</tr>")
        return "<tbody>" + "".join(out) + "</tbody>"

    cls = ("tabela " + classe).strip()
    if mostrar is not None:
        primeiras = [l for l, m in zip(linhas, mostrar) if m]
        demais = [l for l, m in zip(linhas, mostrar) if not m]
        if len(demais) <= FOLGA_VER_MAIS:
            primeiras, demais = linhas, []
    elif visiveis is None or len(linhas) <= visiveis + FOLGA_VER_MAIS:
        primeiras, demais = linhas, []
    else:
        primeiras, demais = linhas[:visiveis], linhas[visiveis:]
    out = ['<div class="tabela-caixa">', '<table class="' + cls + '">', colgroup(), cabecalho(), corpo(primeiras), "</table>"]
    if demais:
        n = len(demais)
        nome = resto[0] if n == 1 else resto[1]
        out.append('<details class="mais"><summary><span class="quando-fechado">Ver mais ' + fmt_int(n) + " " + e(nome)
                   + '</span><span class="quando-aberto">Ocultar ' + fmt_int(n) + " " + e(nome) + "</span></summary>")
        out.append('<table class="' + cls + ' tabela--sem-cab">' + colgroup() + cabecalho() + corpo(demais) + "</table></details>")
    if pe:
        out.append('<div class="tabela-pe">' + pe + "</div>")
    out.append("</div>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Gráficos em SVG (sem viewBox: posições em % e alturas em px, então o texto
# não encolhe em tela estreita). As cores vêm das classes do modelo.
# ---------------------------------------------------------------------------

def p100(v):
    """Número de 0 a 100 como texto de atributo SVG."""
    return f"{max(0.0, min(100.0, float(v))):.3f}".rstrip("0").rstrip(".") + "%"


def svg_barra(pct_valor, classe="", altura=8):
    h = str(altura)
    r = str(altura // 2)
    return ('<svg class="barra ' + classe + '" width="100%" height="' + h + '" aria-hidden="true" focusable="false">'
            '<rect class="barra-trilho" width="100%" height="' + h + '" rx="' + r + '"/>'
            '<rect class="barra-valor" width="' + p100(pct_valor) + '" height="' + h + '" rx="' + r + '"/></svg>')


def svg_execucao(pct_empenhado, pct_pago, pct_faturado=None):
    """Barra de execução. Com faturado, só ele é desenhado; sem ele, empenhado e pago."""
    partes = ['<svg class="barra" width="100%" height="8" aria-hidden="true" focusable="false">',
              '<rect class="barra-trilho" width="100%" height="8" rx="4"/>']
    if pct_faturado is not None:
        partes.append('<rect class="exec-faturado" width="' + p100(pct_faturado) + '" height="8" rx="4"/></svg>')
        return "".join(partes)
    if pct_empenhado is not None:
        partes.append('<rect class="exec-empenhado" width="' + p100(pct_empenhado) + '" height="8" rx="4"/>')
    if pct_pago is not None:
        partes.append('<rect class="exec-pago" width="' + p100(pct_pago) + '" height="8" rx="4"/>')
    partes.append("</svg>")
    return "".join(partes)


def svg_empilhada(segmentos, altura=22, rotulo="", com_rotulos=False):
    """segmentos: lista de (pct, classe, título, rótulo curto ou None, rótulo escuro?)."""
    h = str(altura)
    partes = ['<svg width="100%" height="' + h + '" role="img" aria-label="' + e(rotulo) + '">']
    x = 0.0
    for seg in segmentos:
        pct_seg, classe, titulo = seg[0], seg[1], seg[2]
        if pct_seg <= 0:
            continue
        larg = min(pct_seg, 100.0 - x)
        if larg <= 0:
            break
        partes.append('<rect class="' + classe + '" x="' + p100(x) + '" width="' + p100(larg) + '" height="' + h
                      + '" rx="3"><title>' + e(titulo) + "</title></rect>")
        if com_rotulos and len(seg) > 3 and seg[3] and larg >= 5.5:
            escuro = " fatia-rotulo--escuro" if (len(seg) > 4 and seg[4]) else ""
            partes.append('<text class="fatia-rotulo' + escuro + '" x="' + p100(x + larg / 2) + '" y="'
                          + str(altura // 2 + 4) + '">' + e(seg[3]) + "</text>")
        x += larg
    partes.append("</svg>")
    return "".join(partes)


def tons_da_regua(n):
    """Cor da faixa logo abaixo de cada linha, da mais baixa para a mais alta."""
    if n <= 0:
        return []
    if n == 1:
        return ["risco"]
    return ["risco"] + ["alerta"] * (n - 2) + ["atencao"]


def svg_regua(pct_preco, limites):
    """Régua do preço: preço vencedor como % do estimado e as linhas da lei."""
    lims = sorted([float(l["pct"]) for l in limites if eh_num(dic(l).get("pct")) and 0 < l["pct"] < 100])
    pontos = lims + [100.0, float(pct_preco)]
    lo = min(50.0, math.floor((min(pontos) - 8) / 10.0) * 10.0)
    lo = max(0.0, lo)
    hi = max(110.0, math.ceil((max(pontos) + 5) / 10.0) * 10.0)

    def x(p):
        return (p - lo) / (hi - lo) * 100.0

    # faixas: abaixo da primeira linha = risco; entre linhas = atenção; até 100% = sem alerta
    cortes = [lo] + lims + [100.0, hi]
    classes = tons_da_regua(len(lims)) + (["ok", "acima"] if lims else ["acima", "acima"])
    alt = 96
    y_trilho, h_trilho = 42, 14
    partes = ['<svg class="regua" width="100%" height="' + str(alt) + '" role="img" aria-label="'
              + e("Preço vencedor em " + fmt_pct(pct_preco) + " do valor estimado pelo órgão.") + '">']
    for i, classe in enumerate(classes):
        a, b = cortes[i], cortes[i + 1]
        if b <= a:
            continue
        partes.append('<rect class="regua-zona regua-zona--' + classe + '" x="' + p100(x(a)) + '" y="' + str(y_trilho)
                      + '" width="' + p100(x(b) - x(a)) + '" height="' + str(h_trilho) + '" rx="2"/>')
    # linhas da lei e a marca de 100%
    y1, y2, y_txt = y_trilho - 6, y_trilho + h_trilho + 6, y_trilho + h_trilho + 22
    usados = []
    for p in lims + [100.0]:
        extra = " regua-linha--cem" if p == 100.0 else ""
        partes.append('<line class="regua-linha' + extra + '" x1="' + p100(x(p)) + '" x2="' + p100(x(p)) + '" y1="'
                      + str(y1) + '" y2="' + str(y2) + '"/>')
        if all(abs(x(p) - u) >= 6 for u in usados):
            partes.append('<text class="regua-marca" x="' + p100(x(p)) + '" y="' + str(y_txt) + '">' + fmt_pct(p) + "</text>")
            usados.append(x(p))
    # pontas da escala
    if all(u >= 16 for u in usados):
        partes.append('<text class="regua-ponta" x="0" y="' + str(y_txt) + '">' + fmt_pct(lo) + "</text>")
    if all(u <= 84 for u in usados):
        partes.append('<text class="regua-ponta" x="100%" y="' + str(y_txt) + '" text-anchor="end">' + fmt_pct(hi) + "</text>")
    # preço vencedor
    xp = x(float(pct_preco))
    if xp < 30:
        anc, dx = "start", "-4"
    elif xp > 66:
        anc, dx = "end", "4"
    else:
        anc, dx = "middle", "0"
    partes.append('<line class="regua-preco-haste" x1="' + p100(xp) + '" x2="' + p100(xp) + '" y1="' + str(y_trilho - 12)
                  + '" y2="' + str(y_trilho + h_trilho + 3) + '"/>')
    partes.append('<circle class="regua-preco-ponto" cx="' + p100(xp) + '" cy="' + str(y_trilho - 13) + '" r="5.5"/>')
    # rótulo longo em tela larga e curto em tela estreita (o modelo mostra um ou outro)
    for classe, texto in (("regua-rotulo-longo", "Preço vencedor: " + fmt_pct(pct_preco) + " do estimado"),
                          ("regua-rotulo-curto", "Preço vencedor: " + fmt_pct(pct_preco))):
        partes.append('<text class="regua-preco-rotulo ' + classe + '" x="' + p100(xp) + '" y="15" dx="' + dx + '" text-anchor="' + anc + '">'
                      + e(texto) + "</text>")
    partes.append("</svg>")
    return "".join(partes)


def teto_redondo(v):
    if v <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(v))
    for m in (1, 1.5, 2, 3, 4, 5, 6, 8, 10):
        if m * mag >= v:
            return m * mag
    return 10 * mag


def teto_de_contagem(v):
    """Teto do eixo para contagens: par, para a linha do meio cair em número inteiro."""
    t = max(2.0, teto_redondo(v))
    return t + 1 if (t < 20 and int(t) % 2) else t


def fmt_contagem(v):
    return fmt_num(v, 0 if float(v).is_integer() else 1)


def svg_colunas(pontos, fmt=None, rotulo="Valor homologado por mês. Os números estão na tabela logo abaixo.", classe="", contagem=False):
    """Colunas por mês. pontos: lista de (mês, ano ou "", valor, título). Com contagem=True o eixo é de quantidades."""
    fmt = fmt or (fmt_contagem if contagem else fmt_moeda_curta)
    n = len(pontos)
    alt, topo, base = 204, 28, 156
    vmax = max([p[2] for p in pontos] + [0])
    teto = teto_de_contagem(vmax) if contagem else teto_redondo(vmax)
    larg = 22 if n <= 14 else (10 if n <= 30 else 6)
    passo = 1 if n <= 14 else (2 if n <= 30 else 3)
    ipico = max(range(n), key=lambda i: pontos[i][2]) if n else -1

    eixo = ['<svg class="colunas-eixo-y" width="' + ("34" if contagem else "64") + '" height="' + str(alt) + '" aria-hidden="true" focusable="false">']
    plot = ['<svg class="colunas-plot" width="100%" height="' + str(alt) + '" role="img" aria-label="' + e(rotulo) + '">']
    for fr in (1.0, 0.5, 0.0):
        y = base - (base - topo) * fr
        linha = "colunas-base" if fr == 0.0 else "colunas-grade"
        plot.append('<line class="' + linha + '" x1="0" x2="100%" y1="' + f"{y:.1f}" + '" y2="' + f"{y:.1f}" + '"/>')
        eixo.append('<text class="colunas-eixo" x="0" y="' + f"{y + 4:.1f}" + '">'
                    + (fmt(teto * fr) if fr else "0") + "</text>")
    eixo.append("</svg>")
    slot = 100.0 / max(n, 1)
    for i, (mes, ano, valor, titulo) in enumerate(pontos):
        h = (base - topo) * (valor / teto) if teto else 0
        if valor > 0:
            h = max(h, 2)
        y = base - h
        plot.append('<svg x="' + p100(i * slot) + '" width="' + p100(slot) + '" height="' + str(alt) + '" overflow="visible">')
        if valor > 0:
            plot.append('<rect class="coluna' + (" coluna--pico" if i == ipico else "") + '" x="50%" y="' + f"{y:.1f}"
                        + '" width="' + str(larg) + '" height="' + f"{h:.1f}" + '" rx="3" transform="translate(-'
                        + str(larg / 2) + ',0)"><title>' + e(titulo) + "</title></rect>")
            # a ponta arredondada fica só no topo: um retângulo reto cobre a base
            if h > 6:
                plot.append('<rect class="coluna' + (" coluna--pico" if i == ipico else "") + '" x="50%" y="' + f"{base - 4:.1f}"
                            + '" width="' + str(larg) + '" height="4" transform="translate(-' + str(larg / 2) + ',0)"/>')
        if i == ipico and valor > 0:
            plot.append('<text class="colunas-pico" x="50%" y="' + f"{y - 7:.1f}" + '">' + fmt(valor) + "</text>")
        if i % passo == 0:
            plot.append('<text class="colunas-mes" x="50%" y="' + str(base + 18) + '">' + e(mes) + "</text>")
            if ano:
                junto = i + 1 < n and bool(pontos[i + 1][1]) and (i + 1) % passo == 0
                plot.append('<text class="colunas-ano' + (" colunas-ano--junto" if junto else "") + '" x="50%" y="' + str(base + 34) + '">' + e(ano) + "</text>")
        plot.append("</svg>")
    plot.append("</svg>")
    if larg == 22 and n > 8:
        classe = (classe + " colunas--muitas").strip()
    return '<div class="grafico colunas' + (" " + classe if classe else "") + '">' + "".join(eixo) + "".join(plot) + "</div>"


def serie_mensal(itens, campo_qtd):
    """Série contínua de meses, do primeiro ao último, a partir de itens {mes: "AAAA-MM", valor, <campo_qtd>}."""
    mensal = sorted([x for x in lista(itens) if isinstance(x, dict) and re.match(r"^\d{4}-(0[1-9]|1[0-2])$", txt(x.get("mes")))],
                    key=lambda x: x["mes"])
    if not mensal:
        return []
    por_mes = dict((x["mes"], x) for x in mensal)
    a, mm = int(mensal[0]["mes"][:4]), int(mensal[0]["mes"][5:])
    a1, m1 = int(mensal[-1]["mes"][:4]), int(mensal[-1]["mes"][5:])
    serie = []
    while (a, mm) <= (a1, m1) and len(serie) < 120:
        chave = f"{a:04d}-{mm:02d}"
        x = por_mes.get(chave, {})
        serie.append((chave, num(x.get("valor")) or 0.0, int(num(x.get(campo_qtd)) or 0)))
        mm += 1
        if mm > 12:
            a, mm = a + 1, 1
    return serie


def nome_do_mes(chave):
    return MESES[int(chave[5:]) - 1] + "/" + chave[:4]


def graficos_mensais(serie, titulo_valor, titulo_qtd, um, varios):
    """As duas visões do mês a mês, lado a lado: valor e quantidade. serie: lista de (AAAA-MM, valor, quantidade)."""
    pv, pq = [], []
    for i, (chave, valor, qtd) in enumerate(serie):
        mes = MESES[int(chave[5:]) - 1]
        ano = chave[:4] if (i == 0 or chave[5:] == "01") else ""
        dica = nome_do_mes(chave) + ": " + fmt_moeda(valor, False) + " em " + plural(qtd, um, varios)
        pv.append((mes, ano, valor, dica))
        pq.append((mes, ano, float(qtd), dica))
    return ('<div class="graficos-2"><figure><figcaption class="grafico-titulo">' + e(titulo_valor) + "</figcaption>"
            + svg_colunas(pv, rotulo=titulo_valor + ". Os números estão na tabela logo abaixo.") + "</figure>"
            + '<figure><figcaption class="grafico-titulo">' + e(titulo_qtd) + "</figcaption>"
            + svg_colunas(pq, rotulo=titulo_qtd + ". Os números estão na tabela logo abaixo.", classe="colunas--qtd", contagem=True)
            + "</figure></div>")


def tabela_mensal(serie, col_valor, col_qtd, aberta=False):
    trs = "".join("<tr><td>" + nome_do_mes(c) + '</td><td class="dir">' + fmt_moeda(v, False)
                  + '</td><td class="dir">' + fmt_int(n) + "</td></tr>" for c, v, n in serie)
    return ('<details class="mais mais--solta"' + (" open" if aberta else "") + '><summary><span class="quando-fechado">Ver os números mês a mês</span>'
            '<span class="quando-aberto">Ocultar os números mês a mês</span></summary>'
            '<table class="mini-tabela"><thead><tr><th scope="col">Mês</th><th scope="col" class="dir">' + e(col_valor) + "</th>"
            '<th scope="col" class="dir">' + e(col_qtd) + "</th></tr></thead><tbody>" + trs + "</tbody></table></details>")


def barras_h(linhas, classe=""):
    """Barras deitadas. linhas: lista de (rótulo, % da barra, valor em HTML)."""
    partes = ['<dl class="barras-h">']
    for rot, pct_barra, valor_html in linhas:
        partes.append("<dt>" + e(rot) + '</dt><dd class="barras-h-barra">' + svg_barra(pct_barra, classe, 10) + "</dd><dd>" + valor_html + "</dd>")
    partes.append("</dl>")
    return "".join(partes)


# ---------------------------------------------------------------------------
# Blocos do relatório
# ---------------------------------------------------------------------------

def bloco_capa(ctx):
    m = ctx.meta
    modo = m.get("modo") if m.get("modo") in TEXTOS["modo"] else "ramo"
    titulo = txt(m.get("titulo")) or "Radar de competidores"
    if "licita" not in titulo.lower():
        titulo += " em licitações"
    uso = '<span class="capa-uso">' + ico("cadeado") + e(TEXTOS["uso_interno"]) + "</span>" if m.get("uso") == "interno" else ""
    versao = ""
    if ctx.outra_versao:
        versao = ('<a class="capa-versao" href="' + e(quote(ctx.outra_versao)) + '">'
                  + e(TEXTOS["ver_recolhida"] if ctx.expandido else TEXTOS["ver_expandida"]) + "</a>")
    out = ['<p class="capa-sobre">' + e(titulo) + ' <span class="capa-modo">' + e(TEXTOS["modo"][modo]) + "</span>" + uso + versao + "</p>",
           '<div class="capa-topo"><h1>' + e(m.get("ramo") or "Recorte sem nome") + '</h1><dl class="capa-fatos">']
    fatos = []
    if txt(m.get("regiao")):
        fatos.append(("Região", e(m.get("regiao"))))
    if m.get("periodo_inicio") or m.get("periodo_fim"):
        fatos.append(("Período", e(fmt_data(m.get("periodo_inicio"))) + " a " + e(fmt_data(m.get("periodo_fim")))))
    if m.get("gerado_em"):
        fatos.append(("Gerado em", e(fmt_data(m.get("gerado_em")))))
    for dt, dd in fatos:
        out.append("<div><dt>" + dt + '</dt><dd class="num">' + dd + "</dd></div>")
    out.append("</dl></div>")
    filtros = [f for f in lista(m.get("filtros")) if txt(f)]
    if filtros:
        out.append('<div class="capa-filtros"><p class="capa-filtros-titulo">Filtros aplicados</p><ul>'
                   + "".join("<li>" + e(f) + "</li>" for f in filtros) + "</ul></div>")
    if txt(m.get("recorte_nota")):
        out.append('<p class="capa-recorte">' + e(m.get("recorte_nota")) + "</p>")
    return "\n".join(out)


def bloco_resumo(ctx):
    r = dic(ctx.dados.get("resumo"))
    inds = [i for i in lista(r.get("indicadores")) if isinstance(i, dict)]
    out = []
    if inds:
        out.append('<div class="indicadores" data-n="' + str(len(inds)) + '">')
        for i in inds:
            status = i.get("status") or "ok"
            if status == "lacuna" or vazio_valor(i.get("valor")):
                out.append('<div class="indicador indicador--lacuna"><p class="indicador-rotulo">' + e(i.get("rotulo"))
                           + '</p><p class="indicador-pe">' + ctx.selo_lacuna(i) + '</p><p class="indicador-detalhe">'
                           + e(i.get("nota") or i.get("detalhe") or TEXTOS["motivo_ausente"]) + "</p></div>")
                continue
            pe = selo_estimativa() if status == "estimativa" else ""
            out.append('<div class="indicador"><p class="indicador-rotulo">' + e(i.get("rotulo")) + ctx.marcas(i.get("fonte"))
                       + '</p><p class="indicador-valor">' + e(i.get("valor")) + "</p>"
                       + ('<p class="indicador-detalhe">' + e(i.get("detalhe")) + "</p>" if txt(i.get("detalhe")) else "")
                       + ('<p class="indicador-pe">' + pe + "</p>" if pe else "") + "</div>")
        out.append("</div>")
    achados = [a for a in lista(r.get("achados")) if isinstance(a, dict)]
    if achados:
        icones = {"alerta": "alerta", "oportunidade": "oportunidade", "neutro": "fato"}
        out.append('<ul class="achados">')
        for a in achados:
            tom = a.get("tom") if a.get("tom") in TONS_VALIDOS else "neutro"
            out.append('<li class="achado achado--' + tom + '"><p class="achado-tom">' + ico(icones[tom]) + e(TEXTOS["tom"][tom])
                       + "</p><h3>" + e(a.get("titulo")) + ctx.marcas(a.get("fonte")) + "</h3><p>" + e(a.get("texto")) + "</p></li>")
        out.append("</ul>")
    if not out:
        return estado_vazio(ctx, "", "O resumo não foi preenchido nesta rodada.", simples=True)
    return "\n".join(out)


def fontes_da_linha(linha, bloco):
    f = lista(dic(linha).get("fonte"))
    return f if f else lista(dic(bloco).get("fonte"))


def bloco_ranking(ctx):
    rk = dic(ctx.dados.get("ranking"))
    linhas = [l for l in lista(rk.get("linhas")) if isinstance(l, dict)]
    if not linhas:
        return estado_vazio(ctx, "", "Nenhuma empresa venceu compras neste recorte.", simples=True)
    valores = [num(l.get("valor")) or 0.0 for l in linhas]
    total = num(rk.get("total")) or sum(valores)
    maior = max(valores) or 1.0

    def parte_pct(l):
        p = num(l.get("participacao_pct"))
        if p is None and total:
            p = (num(l.get("valor")) or 0.0) / total * 100.0
        return p

    out = []
    curtos = dict((so_digitos(f.get("cnpj")), txt(f.get("nome_curto"))) for f in lista(ctx.dados.get("fichas"))
                  if isinstance(f, dict) and so_digitos(f.get("cnpj")) and txt(f.get("nome_curto")))
    # divisão do mercado: os 5 primeiros e os demais
    topo = linhas[:5]
    segs, leg = [], []
    soma = 0.0
    for i, l in enumerate(topo, 1):
        p = parte_pct(l) or 0.0
        soma += p
        nome = curtos.get(so_digitos(l.get("cnpj"))) or txt(l.get("nome"))
        segs.append((p, "fatia fatia-" + str(i), nome + ": " + fmt_pct(p), str(i) + "º", i >= 4))
        leg.append('<li><span class="amostra-cor cor-fatia-' + str(i) + '"></span><span class="nome">' + str(i) + "º " + e(nome)
                   + "</span> <b>" + fmt_pct(p) + "</b></li>")
    resto = max(0.0, 100.0 - soma)
    n_resto = len(linhas) - len(topo)
    if resto > 0.05:
        rot = "Demais " + plural(n_resto, "empresa", "empresas") if n_resto > 0 else "Demais"
        segs.append((resto, "fatia fatia-demais", rot + ": " + fmt_pct(resto), None, True))
        leg.append('<li><span class="amostra-cor cor-fatia-demais"></span><span class="nome">' + e(rot) + "</span> <b>" + fmt_pct(resto) + "</b></li>")
    out.append('<figure class="fatias"><figcaption class="fatias-titulo">Como o valor do recorte se divide entre as '
               + ("primeiras e as demais" if n_resto > 0 else "empresas") + "</figcaption>"
               + svg_empilhada(segs, 26, "Divisão do valor entre as maiores empresas", com_rotulos=True)
               + '<ul class="legenda">' + "".join(leg) + "</ul></figure>")

    conj = [tuple(str(x) for x in fontes_da_linha(l, rk)) for l in linhas]
    fonte_unica = len(set(conj)) == 1
    colunas = [("Pos.", "pos", 62), ("Empresa", "principal", None), ("Valor ganho", "dir", 172), ("Parte do total", "dir", 126),
               ("Compras", "dir", 88), ("Desconto", "dir", 100), ("Última vitória", "dir", 136)]
    trs = []
    for i, l in enumerate(linhas, 1):
        grupo = l.get("grupo") is True
        v = num(l.get("valor"))
        p = parte_pct(l)
        sub = " · ".join(x for x in [txt(l.get("cnpj")), txt(l.get("porte"))] if x)
        empresa = "<strong>" + e(l.get("nome")) + "</strong>" + (" " + selo_grupo() if grupo else "") \
                  + ('<span class="menor">' + e(sub) + "</span>" if sub else "") \
                  + ('<span class="menor">Venceu em ' + e(lista_de_ufs(l.get("ufs"))) + "</span>" if lista_de_ufs(l.get("ufs")) else "") + menor(l.get("nota"))
        if v is not None:
            valor = '<strong class="num">' + fmt_moeda(v, False) + "</strong>" + ("" if fonte_unica else ctx.marcas(fontes_da_linha(l, rk))) \
                    + svg_barra(v / maior * 100.0, "barra--grupo" if grupo else "")
        else:
            valor = nd()
        d = num(l.get("desconto_pct"))
        trs.append(([
            e(l.get("pos") if l.get("pos") is not None else i),
            empresa, valor,
            fmt_pct(p) if p is not None else nd(),
            fmt_int(l.get("compras")) if eh_num(l.get("compras")) else nd(),
            fmt_pct(d) if d is not None else nd("sem estimado"),
            e(fmt_data(l.get("ultima_vitoria"))) if l.get("ultima_vitoria") else nd(),
        ], "do-grupo" if grupo else ""))
    pe = "Total do recorte: <strong>" + fmt_moeda(total, False) + "</strong> em " + plural(len(linhas), "empresa", "empresas") + "."
    if fonte_unica and conj[0]:
        pe += " Fonte de todas as linhas:" + ctx.marcas(list(conj[0])) + "."
    if txt(rk.get("nota")):
        pe += " " + e(rk.get("nota"))
    out.append(tabela(colunas, trs, ctx.visiveis("ranking"), ("empresa", "empresas"), pe))
    return "\n".join(out)


def etiqueta_uf(uf):
    return ' <span class="uf">' + e(uf) + "</span>" if txt(uf) else ""


def bloco_estados(ctx, est):
    """Quadro por estado (rodada nacional): os estados detalhados, quem mais venceu em cada um e os demais estados."""
    est = dic(est)
    linhas = [x for x in lista(est.get("linhas")) if isinstance(x, dict)]
    outros = [x for x in lista(est.get("outros")) if isinstance(x, dict)]
    if not linhas and not outros:
        return ""

    def nome_uf(x):
        nome, uf = txt(x.get("nome")), txt(x.get("uf"))
        return "<strong>" + e(nome or uf or "Estado não informado") + "</strong>" + (etiqueta_uf(uf) if nome else "")

    maior = max([num(x.get("valor")) or 0.0 for x in linhas + outros]) or 1.0

    def celula_valor(x):
        v = num(x.get("valor"))
        return ('<strong class="num">' + fmt_moeda(v, False) + "</strong>" + svg_barra(v / maior * 100.0, "barra--suave")) if v is not None else nd()

    def inteiro(x, campo):
        return fmt_int(x.get(campo)) if eh_num(x.get(campo)) else nd()

    colunas = [("Estado", "principal", None), ("Valor ganho", "dir", 176), ("Parte do total", "dir", 112), ("Compras", "dir", 92),
               ("Empresas vencedoras|Vencedoras", "dir", 118), ("Fatia das 5 maiores|Das 5 maiores", "dir", 112), ("Desconto do meio", "dir", 112)]
    trs = []
    for x in linhas:
        p, c5, d = num(x.get("participacao_pct")), num(x.get("concentracao_top5_pct")), num(x.get("desconto_mediano_pct"))
        trs.append(([nome_uf(x), celula_valor(x), fmt_pct(p) if p is not None else nd(), inteiro(x, "compras"), inteiro(x, "empresas"),
                     fmt_pct(c5, 0) if c5 is not None else nd(), fmt_pct(d) if d is not None else nd("sem estimado")], ""))
    for x in outros:
        p = num(x.get("participacao_pct"))
        trs.append(([nome_uf(x), celula_valor(x), fmt_pct(p) if p is not None else None, inteiro(x, "compras"), None, None, None], ""))
    pe = " ".join(t for t in [e(est.get("outros_nota")) if txt(est.get("outros_nota")) else "",
                              "Fontes:" + ctx.marcas(est.get("fonte")) + "." if ctx.marcas(est.get("fonte")) else ""] if t)
    visiveis = max(len(linhas), LINHAS_EXPANDIDO) if ctx.expandido else (len(linhas) or LINHAS_VISIVEIS["compradores"])
    out = ['<div id="estados"><h3 class="sub-titulo">Por estado</h3><p class="sub-texto">' + e(TEXTOS["estados_sub"]) + "</p>"
           + ('<p class="nota-lista">' + e(est.get("nota")) + "</p>" if txt(est.get("nota")) else "")
           + tabela(colunas, trs, visiveis, ("estado", "estados"), pe)]

    cartoes, lideres = [], []
    for x in linhas:
        maiores = [m for m in lista(x.get("maiores")) if isinstance(m, dict)]
        if not maiores:
            continue
        vmax = max([num(m.get("valor")) or 0.0 for m in maiores]) or 1.0
        itens = []
        for i, m in enumerate(maiores, 1):
            grupo = m.get("grupo") is True
            v, p = num(m.get("valor")), num(m.get("participacao_pct"))
            sub = [txt(m.get("cnpj"))] if txt(m.get("cnpj")) else []
            if eh_num(m.get("compras")):
                sub.append(plural(m.get("compras"), "compra", "compras"))
            if p is not None:
                sub.append(fmt_pct(p) + " do estado")
            itens.append("<li" + (' class="do-grupo"' if grupo else "") + '><span class="estado-pos">' + str(i) + "º</span><div><p><strong>"
                         + e(m.get("nome")) + "</strong>" + (" " + selo_grupo() if grupo else "") + "</p>"
                         + ('<p class="estado-menor">' + e(" · ".join(sub)) + "</p>" if sub else "")
                         + (svg_barra(v / vmax * 100.0, "barra--grupo" if grupo else "barra--suave", 6) if v is not None else "") + "</div>"
                         + (('<span class="num">' + fmt_moeda_curta(v) + "</span>") if v is not None else nd()) + "</li>")
        total = []
        if num(x.get("valor")) is not None:
            total.append(fmt_moeda_curta(num(x.get("valor"))))
        if eh_num(x.get("compras")):
            total.append(plural(x.get("compras"), "compra", "compras"))
        cartoes.append('<article class="estado-cartao"><h4>' + e(txt(x.get("nome")) or txt(x.get("uf"))) + (etiqueta_uf(x.get("uf")) if txt(x.get("nome")) else "") + "</h4>"
                       + ('<p class="estado-menor">' + e(" em ".join(total)) + "</p>" if total else "") + "<ol>" + "".join(itens) + "</ol></article>")
        lideres.append((txt(x.get("uf")) or txt(x.get("nome"))) + ": " + encurta(maiores[0].get("nome"), 30))
    if cartoes:
        out.append(dobra("As 5 maiores de cada estado", e(" · ".join(lideres)), '<div class="estados-cartoes">' + "".join(cartoes) + "</div>",
                         "dobra--grupo dobra--claro dobra--fixo", aberto=ctx.expandido))
    out.append("</div>")
    return "".join(out)


def bloco_mercado(ctx):
    m = dic(ctx.dados.get("mercado"))
    out = []

    # por estado (só quando o recorte cobre mais de um estado)
    estados = bloco_estados(ctx, m.get("estados"))
    if estados:
        out.append(estados)

    # compradores
    comp = [c for c in lista(m.get("compradores")) if isinstance(c, dict)]
    if comp:
        corpo = ['<p class="bloco-sub">Órgãos ordenados pelo valor comprado, com o fornecedor que ficou com a maior parte de cada um.</p>']
        maior = max([num(c.get("valor")) or 0.0 for c in comp]) or 1.0
        com_uf = any(txt(c.get("uf")) for c in comp)
        colunas = [("Órgão comprador", "principal", None)] + ([("Estado", "", 78)] if com_uf else []) \
                  + [("Valor comprado", "dir", 180), ("Compras", "dir", 90), ("Principal fornecedor", "", 300 if com_uf else 340)]
        trs = []
        for c in comp:
            v = num(c.get("valor"))
            pp = num(c.get("participacao_principal_pct"))
            forn = e(c.get("principal_fornecedor")) if txt(c.get("principal_fornecedor")) else nd()
            if pp is not None and txt(c.get("principal_fornecedor")):
                forn += '<span class="menor">ficou com ' + fmt_pct(pp, 0) + " do valor deste órgão</span>"
            trs.append((["<strong>" + e(c.get("nome")) + "</strong>" + menor(c.get("unidade"))]
                        + ([e(c.get("uf")) if txt(c.get("uf")) else None] if com_uf else [])
                        + [('<strong class="num">' + fmt_moeda(v, False) + "</strong>" + svg_barra(v / maior * 100.0, "barra--suave")) if v is not None else nd(),
                           fmt_int(c.get("compras")) if eh_num(c.get("compras")) else nd(), forn], ""))
        corpo.append(tabela(colunas, trs, ctx.visiveis("compradores"), ("órgão", "órgãos")))
        ordem = sorted(comp, key=lambda c: -(num(c.get("valor")) or 0.0))
        partes = []
        for c in ordem[:2]:
            if txt(c.get("nome")) and num(c.get("valor")) is not None:
                partes.append(encurta(c.get("nome"), 38) + ", " + fmt_moeda_curta(num(c.get("valor"))))
        resumo = ("Maior comprador: " + " \u00b7 depois ".join(partes) + " \u00b7 " if partes else "") + plural(len(comp), "órgão", "órgãos") + " no recorte"
        out.append(dobra("Quem mais compra", e(resumo), "".join(corpo), "dobra--grupo dobra--claro dobra--fixo", aberto=ctx.expandido))
    else:
        out.append('<div><h3 class="sub-titulo">Quem mais compra</h3>' + estado_vazio(ctx, "", "Sem dados de compradores neste recorte.", simples=True) + "</div>")

    # formas de contratação e descontos: recolhidos, com o principal no título
    mods = [x for x in lista(m.get("modalidades")) if isinstance(x, dict)]
    if mods:
        maior = max([num(x.get("valor")) or 0.0 for x in mods]) or 1.0
        total = sum(num(x.get("valor")) or 0.0 for x in mods)
        linhas = []
        for x in mods:
            v = num(x.get("valor"))
            comp_txt = '<span class="menor">' + plural(x.get("compras"), "compra", "compras") + "</span>" if eh_num(x.get("compras")) else ""
            linhas.append((txt(x.get("nome")), (v or 0.0) / maior * 100.0, (fmt_moeda_curta(v) if v is not None else nd()) + comp_txt))
        topo = max(mods, key=lambda x: num(x.get("valor")) or 0.0)
        resumo = txt(topo.get("nome")) + (" concentra " + fmt_pct((num(topo.get("valor")) or 0.0) / total * 100.0, 0) + " do valor" if total else "")
        if len(mods) > 1:
            resumo += " \u00b7 " + plural(len(mods), "forma", "formas") + " no recorte"
        out.append(dobra("Formas de contratação", e(resumo), '<p class="bloco-sub">Por qual tipo de processo o dinheiro foi contratado.</p>' + barras_h(linhas),
                         "dobra--grupo dobra--claro dobra--fixo", aberto=ctx.expandido))

    desc = dic(m.get("descontos"))
    faixas = [x for x in lista(desc.get("faixas")) if isinstance(x, dict)]
    med, mx = num(desc.get("mediana_pct")), num(desc.get("maximo_pct"))
    if faixas or med is not None or mx is not None:
        corpo = ['<p class="bloco-sub">Quanto o preço vencedor ficou abaixo do valor estimado pelo órgão. Não é margem de lucro.</p>']
        nums, partes = [], []
        if med is not None:
            nums.append("<div><dt>Desconto do meio (mediana)</dt><dd>" + fmt_pct(med) + "</dd></div>")
            partes.append("desconto do meio de " + fmt_pct(med))
        if mx is not None:
            nums.append("<div><dt>Maior desconto</dt><dd>" + fmt_pct(mx) + "</dd></div>")
            partes.append("maior de " + fmt_pct(mx))
        if nums:
            corpo.append('<dl class="numeros">' + "".join(nums) + "</dl>")
        if faixas:
            maior = max([num(x.get("compras")) or 0.0 for x in faixas]) or 1.0
            corpo.append('<p class="rotulo-menor">Compras por faixa de desconto</p>')
            corpo.append(barras_h([(txt(x.get("faixa")), (num(x.get("compras")) or 0.0) / maior * 100.0,
                                    plural(x.get("compras"), "compra", "compras") if eh_num(x.get("compras")) else nd()) for x in faixas]))
            partes.append(plural(len(faixas), "faixa", "faixas"))
        if txt(desc.get("nota")):
            corpo.append('<p class="nota">' + e(desc.get("nota")) + "</p>")
        resumo = " \u00b7 ".join(partes)
        out.append(dobra("Tamanho dos descontos", e(resumo[:1].upper() + resumo[1:]), "".join(corpo), "dobra--grupo dobra--claro dobra--fixo", aberto=ctx.expandido))

    # evolução mensal: valor e quantidade de compras, as duas visões juntas
    serie = serie_mensal(m.get("mensal"), "compras")
    if serie:
        corpo = ['<p class="bloco-sub">' + e(TEXTOS["ritmo_sub"]) + "</p>",
                 graficos_mensais(serie, "Valor homologado por mês", "Quantidade de compras por mês", "compra", "compras"),
                 tabela_mensal(serie, "Valor homologado", "Compras", ctx.expandido)]
        pico = max(serie, key=lambda t: t[1])
        cheio = max(serie, key=lambda t: t[2])
        resumo = "Maior valor: " + nome_do_mes(pico[0]) + ", " + fmt_moeda_curta(pico[1]) + " em " + plural(pico[2], "compra", "compras")
        if cheio[2] > 0:
            resumo += " · mês com mais compras: " + nome_do_mes(cheio[0]) + " (" + fmt_int(cheio[2]) + ")"
        resumo += " · " + plural(len(serie), "mês", "meses")
        out.append(dobra("Ritmo das compras, mês a mês", e(resumo), "".join(corpo), "dobra--grupo dobra--claro dobra--fixo", aberto=ctx.expandido))
    else:
        out.append('<div><h3 class="sub-titulo">Ritmo das compras, mês a mês</h3>' + estado_vazio(ctx, "", "Sem dados mês a mês neste recorte.", simples=True) + "</div>")

    marcas = ctx.marcas(m.get("fonte"))
    if marcas:
        out.append('<p class="nota-fontes">Fontes desta seção:' + marcas + "</p>")
    return '<div class="empilha">' + "\n".join(out) + "</div>"


# ----------------------------- fichas ---------------------------------------

def tabela_socios(ctx, ident):
    """Sócios e administradores: nome completo, papel, desde quando, documento como a Receita publica e estado."""
    socios = [x for x in lista(ident.get("socios")) if isinstance(x, dict)]
    nota = '<p class="nota">' + e(ident.get("socios_nota")) + "</p>" if txt(ident.get("socios_nota")) else ""
    if not socios:
        return ('<div class="socios"><p class="rotulo-menor">Sócios e administradores</p>' + nota + "</div>") if nota else ""

    def celula(x, campo):
        if campo == "estado":
            est = x.get("estado")
            if not isinstance(est, dict):
                return e(est) if txt(est) else None
            obs = '<span class="menor">' + e(est.get("nota")) + "</span>" if txt(est.get("nota")) else ""
            if est.get("status") == "lacuna" or vazio_valor(est.get("valor")):
                return ctx.selo_lacuna(est) + obs
            return e(est.get("valor")) + obs
        if campo == "desde":
            return e(fmt_data(x.get("desde"))) if txt(x.get("desde")) else None
        if campo == "documento":
            return '<span class="num">' + e(x.get("documento")) + "</span>" if txt(x.get("documento")) else None
        return e(x.get(campo)) if txt(x.get(campo)) else None

    cols = [c for c in (("papel", "Papel"), ("desde", "Na empresa desde"), ("documento", "CPF ou CNPJ"),
                        ("faixa_etaria", "Faixa de idade"), ("estado", "Estado"))
            if any(celula(x, c[0]) is not None for x in socios)]
    trs = []
    for x in socios:
        tds = ["<td><strong>" + e(x.get("nome")) + "</strong>" + ctx.marcas(x.get("fonte"))
               + ('<span class="menor">' + e(x.get("tipo")) + "</span>" if txt(x.get("tipo")) else "") + "</td>"]
        for campo, titulo in cols:
            v = celula(x, campo)
            tds.append('<td data-th="' + e(titulo) + '">' + (v if v is not None else nd("não consta")) + "</td>")
        trs.append("<tr>" + "".join(tds) + "</tr>")
    return ('<div class="socios"><p class="rotulo-menor">Sócios e administradores</p><table class="mini-tabela mini-tabela--cartoes"><thead><tr>'
            '<th scope="col">Nome</th>' + "".join('<th scope="col">' + e(t) + "</th>" for _c, t in cols) + "</tr></thead><tbody>"
            + "".join(trs) + "</tbody></table>" + nota + "</div>")


def ficha_identidade(ctx, ident):
    ident = dic(ident)
    out = [lista_dados(ctx, ident.get("itens")), tabela_socios(ctx, ident)]
    s = dic(ident.get("sancoes"))
    sit = s.get("situacao")
    texto = txt(s.get("texto"))
    if sit == "nenhuma":
        out.append('<div class="aviso aviso--ok">' + ico("ok") + "<p><b>Sem punição registrada.</b> " + e(texto) + ctx.marcas(s.get("fonte")) + "</p></div>")
    elif sit == "ha":
        out.append('<div class="aviso aviso--risco">' + ico("risco") + "<p><b>Há punição registrada.</b> " + e(texto) + ctx.marcas(s.get("fonte")) + "</p></div>")
    else:
        out.append('<div class="aviso aviso--lacuna">' + ico("lacuna") + "<p><b>Punições: </b>" + ctx.selo_lacuna(s) + " "
                   + e(texto or "Os cadastros de empresas punidas não foram consultados nesta rodada.") + "</p></div>")
    return "".join(out)


def ficha_presenca(ctx, p, sem_estados=False):
    out = []
    bv, bc = num(p.get("brasil_valor")), num(p.get("brasil_compras"))
    if bv is not None or bc is not None:
        out.append('<dl class="numeros">')
        if bv is not None:
            out.append("<div><dt>Vencido no Brasil no período</dt><dd>" + fmt_moeda_curta(bv) + ctx.marcas(p.get("fonte")) + "</dd></div>")
        if bc is not None:
            out.append("<div><dt>Compras vencidas</dt><dd>" + fmt_int(bc) + "</dd></div>")
        out.append("</dl>")
    ufs = [] if sem_estados else [u for u in lista(p.get("ufs")) if isinstance(u, dict) and num(u.get("valor")) is not None]
    partes = []
    if ufs:
        maior = max(num(u.get("valor")) for u in ufs) or 1.0
        partes.append('<div><p class="rotulo-menor">Onde vence, por estado</p>'
                      + barras_h([(txt(u.get("uf")), num(u.get("valor")) / maior * 100.0, fmt_moeda_curta(num(u.get("valor")))) for u in ufs], "barra--suave") + "</div>")
    etiquetas = ""
    for rot, chave in (("Órgãos onde mais venceu", "orgaos_recorrentes"), ("Outros serviços que vence", "outros_servicos")):
        itens = [x for x in lista(p.get(chave)) if txt(x)]
        if itens:
            etiquetas += '<p class="rotulo-menor">' + rot + '</p><ul class="etiquetas">' + "".join("<li>" + e(x) + "</li>" for x in itens) + "</ul>"
    if etiquetas:
        partes.append("<div>" + etiquetas + "</div>")
    if len(partes) == 2:
        out.append('<div class="duas">' + "".join(partes) + "</div>")
    else:
        out.extend(partes)
    maiores = [x for x in lista(p.get("maiores_compras")) if isinstance(x, dict)]
    if maiores:
        colunas = [("Compra e órgão", "principal", None), ("Valor", "dir", 170)]
        trs = []
        for x in maiores:
            v = num(x.get("valor"))
            lk = link_externo(x.get("link"), TEXTOS["abrir_compra"])
            quem = "<strong>" + e(" · ".join(t for t in [txt(x.get("compra")), txt(x.get("orgao"))] if t) or "Compra sem identificação") + "</strong>" \
                   + ctx.marcas(x.get("fonte")) \
                   + menor(x.get("objeto")) \
                   + ('<span class="menor">' + lk + "</span>" if lk else "")
            trs.append(([quem, '<span class="num">' + fmt_moeda(v, False) + "</span>" if v is not None else nd()], ""))
        out.append('<p class="rotulo-menor">' + e(TEXTOS["maiores_compras"]) + "</p>"
                   + tabela(colunas, trs, ctx.visiveis("maiores_compras"), ("compra", "compras")))
    if txt(p.get("nota")):
        out.append('<p class="nota">' + e(p.get("nota")) + "</p>")
    return "".join(out)


def selo_de_resultado(texto):
    """Selo do resultado de uma empresa numa disputa (listas RESULTADOS_ATUACAO e SITUACOES_PROPOSTA)."""
    t = txt(texto)
    if not t:
        return nd()
    tipo, icone = {"Venceu": ("ok", "ok"), "Vencedora": ("ok", "ok"), "Desclassificada": ("risco", "risco"),
                   "Inabilitada": ("risco", "risco"), "Desistiu": ("atencao", "alerta")}.get(t, ("neutro", None))
    return selo(tipo, t, icone)


def ficha_atuacao(ctx, a):
    """O que a empresa disputou e venceu no período: indicadores, estados, mês a mês e a lista de disputas."""
    out = []
    inds = [i for i in lista(a.get("indicadores")) if isinstance(i, dict)]
    if inds:
        tiles = []
        for i in inds:
            status = i.get("status") or "ok"
            nota = "<small>" + e(i.get("nota")) + "</small>" if txt(i.get("nota")) else ""
            if status == "lacuna" or vazio_valor(i.get("valor")):
                corpo = ctx.selo_lacuna(i) + (nota or "<small>" + e(i.get("detalhe") or TEXTOS["motivo_ausente"]) + "</small>")
            else:
                corpo = ('<span class="num">' + e(i.get("valor")) + "</span>" + ctx.marcas(i.get("fonte"))
                         + ('<span class="sintese-selo">' + selo_estimativa() + "</span>" if status == "estimativa" else "")
                         + ("<small>" + e(i.get("detalhe")) + "</small>" if txt(i.get("detalhe")) else "") + nota)
            tiles.append("<div><dt>" + e(i.get("rotulo")) + "</dt><dd>" + corpo + "</dd></div>")
        out.append('<dl class="ficha-chaves ficha-chaves--bloco">' + "".join(tiles) + "</dl>")

    estados = [x for x in lista(a.get("estados")) if isinstance(x, dict)]
    if estados:
        maior = max([num(x.get("valor")) or 0.0 for x in estados]) or 1.0
        com_vig = any("contratos_vigentes" in x for x in estados)
        colunas = [("Estado", "principal", None), ("Vitórias", "dir", 120), ("Valor ganho", "dir", 230)] \
                  + ([("Contratos em vigor|Em vigor", "dir", 170)] if com_vig else [])
        trs = []
        for x in estados:
            v = num(x.get("valor"))
            nome, uf = txt(x.get("nome")), txt(x.get("uf"))
            trs.append((["<strong>" + e(nome or uf) + "</strong>" + (etiqueta_uf(uf) if nome else ""),
                         fmt_int(x.get("vitorias")) if eh_num(x.get("vitorias")) else nd(),
                         ('<strong class="num">' + fmt_moeda(v, False) + "</strong>" + svg_barra(v / maior * 100.0, "barra--suave")) if v is not None else nd()]
                        + ([fmt_int(x.get("contratos_vigentes")) if eh_num(x.get("contratos_vigentes")) else nd()] if com_vig else []), ""))
        out.append('<p class="rotulo-menor">Onde venceu, por estado</p>' + tabela(colunas, trs, ctx.visiveis("estados_ficha"), ("estado", "estados")))

    serie = serie_mensal(a.get("por_mes"), "vitorias")
    if serie:
        out.append('<p class="rotulo-menor">Vitórias mês a mês</p>'
                   + graficos_mensais(serie, "Valor ganho por mês", "Vitórias por mês", "vitória", "vitórias")
                   + tabela_mensal(serie, "Valor ganho", "Vitórias", ctx.expandido))

    disputas = [x for x in lista(a.get("disputas")) if isinstance(x, dict)]
    if disputas or txt(a.get("disputas_nota")):
        out.append('<p class="rotulo-menor">Disputas em que a empresa entrou</p>'
                   + ('<p class="nota-lista nota-lista--solta">' + e(a.get("disputas_nota")) + "</p>" if txt(a.get("disputas_nota")) else ""))
    if disputas:
        com_uf = any(txt(x.get("uf")) for x in disputas)
        colunas = [("Disputa", "principal", None)] + ([("Estado", "", 78)] if com_uf else []) \
                  + [("Resultado", "", 176), ("Preço da empresa", "dir", 150), ("Quem venceu", "", 230)]
        trs = []
        for x in disputas:
            lk = link_externo(x.get("link"), TEXTOS["abrir_compra"])
            sub = " · ".join(t for t in [txt(x.get("orgao")), fmt_data(x.get("data")) if x.get("data") else ""] if t)
            quem = ("<strong>" + e(x.get("compra") or "Compra sem identificação") + "</strong>" + ctx.marcas(x.get("fonte"))
                    + (' <span class="abrir">' + lk + "</span>" if lk else "")
                    + ('<span class="menor">' + e(sub) + "</span>" if sub else "") + menor(x.get("nota")))
            res = selo_de_resultado(x.get("resultado")) + ('<span class="menor">' + e(x.get("posicao")) + "</span>" if txt(x.get("posicao")) else "")
            p = num(x.get("preco"))
            if txt(x.get("resultado")) == "Venceu":
                vencedor = '<span class="menor">a própria empresa</span>'
            else:
                vencedor = e(x.get("vencedor")) if txt(x.get("vencedor")) else nd()
            trs.append(([quem] + ([e(x.get("uf")) if txt(x.get("uf")) else None] if com_uf else [])
                        + [res, '<span class="num">' + fmt_moeda(p, False) + "</span>" if p is not None else nd(), vencedor], ""))
        out.append(tabela(colunas, trs, ctx.visiveis("disputas"), ("disputa", "disputas")))
    if ctx.marcas(a.get("fonte")):
        out.append('<p class="nota-fontes">Fontes:' + ctx.marcas(a.get("fonte")) + "</p>")
    return "".join(out)


def resumo_atuacao(a):
    partes = []
    estados = [x for x in lista(a.get("estados")) if isinstance(x, dict)]
    vit = [num(x.get("vitorias")) for x in estados]
    if estados and all(v is not None for v in vit):
        partes.append(plural(sum(vit), "vitória", "vitórias") + " em " + plural(len(estados), "estado", "estados"))
    elif estados:
        partes.append(plural(len(estados), "estado", "estados"))
    disputas = [x for x in lista(a.get("disputas")) if isinstance(x, dict)]
    if disputas:
        ganhas = len([x for x in disputas if txt(x.get("resultado")) == "Venceu"])
        partes.append(plural(len(disputas), "disputa conhecida", "disputas conhecidas") + (", " + plural(ganhas, "vencida", "vencidas") if ganhas else ""))
    if not partes:
        for i in lista(a.get("indicadores")):
            if isinstance(i, dict) and not vazio_valor(i.get("valor")) and (i.get("status") or "ok") != "lacuna":
                partes.append(txt(i.get("rotulo")) + ": " + txt(i.get("valor")))
    return encurta(" · ".join(partes[:3]), 130) or "participações não levantadas"


def oferta_disputa(ctx, o, letra):
    """Como foram as outras propostas da mesma compra: classificação, eliminadas, planilhas dos concorrentes e o que aconteceu."""
    d = dic(o.get("disputa"))
    part = [x for x in lista(d.get("participantes")) if isinstance(x, dict)]
    plan = [x for x in lista(d.get("planilhas")) if isinstance(x, dict)]
    evs = [x for x in lista(d.get("eventos")) if isinstance(x, dict)]
    if d.get("status") == "lacuna" or not (part or plan or evs):
        linha = ('<div class="aviso aviso--lacuna">' + ico("lacuna") + "<p>" + ctx.selo_lacuna(d) + " "
                 + e(d.get("nota") or d.get("resumo") or TEXTOS["disputa_vazia"]) + "</p></div>")
        return painel(letra, TEXTOS["disputa_titulo"], TEXTOS["disputa_sub"], "", linha)
    selo_html = selo("atencao", "Lista parcial", "alerta") if d.get("status") == "parcial" else selo("ok", "Lista completa", "ok")
    corpo = []
    if txt(d.get("resumo")):
        corpo.append('<p class="painel-leitura painel-leitura--topo">' + e(d.get("resumo")) + ctx.marcas(d.get("fonte")) + "</p>")

    if part:
        est = num(o.get("estimado"))
        com_prop = any(eh_num(p.get("proposta")) for p in part)
        com_lance = any(eh_num(p.get("lance_final")) for p in part)
        colunas = [("Pos.", "pos", 68), ("Empresa", "principal", None)] + ([("Proposta inicial", "dir", 134)] if com_prop else []) \
                  + ([("Lance final", "dir", 134)] if com_lance else []) + [("Sobre o estimado", "dir", 104), ("Situação", "", 236)]
        limite = ctx.visiveis("participantes")
        trs, mostrar = [], []
        tem_grupo = tem_eliminada = False
        for i, p in enumerate(part):
            alvo, grupo = p.get("alvo") is True, p.get("grupo") is True
            tem_grupo = tem_grupo or grupo
            sit = txt(p.get("situacao"))
            eliminada = sit in PROPOSTAS_ELIMINADAS
            sub = " · ".join(x for x in [txt(p.get("cnpj")), txt(p.get("porte"))] if x)
            quem = ("<strong>" + e(p.get("empresa")) + "</strong>" + (" " + selo("alvo", "Esta empresa") if alvo else "")
                    + (" " + selo_grupo() if grupo else "") + ctx.marcas(p.get("fonte")))
            pag = pagina_html(p).strip()   # a página vai na linha pequena, para não quebrar sozinha depois de um nome comprido
            if sub or pag:
                quem += '<span class="menor">' + e(sub) + (" · " if sub and pag else "") + pag + "</span>"
            prop, lance = num(p.get("proposta")), num(p.get("lance_final"))
            pe_ = num(p.get("pct_estimado"))
            ultimo = lance if lance is not None else prop
            if pe_ is None and est and ultimo is not None:
                pe_ = ultimo / est * 100.0
            situ = selo_de_resultado(sit)
            if txt(p.get("motivo")):
                situ += menor(p.get("motivo"))
            elif sit in ("Desclassificada", "Inabilitada"):
                situ += '<span class="menor">motivo não informado</span>'
            celulas = [fmt_int(p.get("pos")) + "º" if eh_num(p.get("pos")) else None, quem]
            if com_prop:
                celulas.append('<span class="num">' + fmt_moeda(prop, False) + "</span>" if prop is not None else nd())
            if com_lance:
                celulas.append('<span class="num">' + fmt_moeda(lance, False) + "</span>" if lance is not None else nd())
            if pe_ is not None:
                celulas.append(fmt_pct(pe_))
            else:
                celulas.append(nd("sem estimado") if ultimo is not None else None)
            celulas.append(situ)
            tem_eliminada = tem_eliminada or eliminada
            trs.append((celulas, "alvo" if alvo else ("do-grupo" if grupo else ("eliminada" if eliminada else ""))))
            mostrar.append(i < limite or eliminada or alvo or grupo)
        pe = ("Linha azul: a empresa desta ficha." + (" Linha verde-água: empresa do grupo." if tem_grupo else "")
              + " “Sobre o estimado” é o último preço de cada empresa como parte do valor estimado pelo órgão."
              + (" As eliminadas ficam sempre à vista, com o motivo." if tem_eliminada else ""))
        corpo.append(tabela(colunas, trs, resto=("participante", "participantes"), pe=e(pe), classe="tabela--disputa", mostrar=mostrar))
    if txt(d.get("nota")):
        corpo.append(nota_html(d.get("nota"), None, "painel-legenda", inteira=ctx.expandido))

    if plan:
        cart = []
        for x in plan:
            itens = [i for i in lista(x.get("itens")) if isinstance(i, dict) and txt(i.get("rotulo"))]
            lk = link_externo(x.get("link"), "Abrir a planilha")
            cart.append('<article class="planilha"><p class="planilha-nome">' + e(x.get("empresa")) + ctx.marcas(x.get("fonte")) + pagina_html(x) + "</p>"
                        + ('<p class="planilha-sub">' + e(x.get("o_que_mostra")) + "</p>" if txt(x.get("o_que_mostra")) else "")
                        + ("<dl>" + "".join("<div><dt>" + e(i.get("rotulo")) + "</dt><dd>" + (e(i.get("valor")) if not vazio_valor(i.get("valor")) else nd("não consta"))
                                            + "</dd></div>" for i in itens) + "</dl>" if itens else "")
                        + ('<p class="planilha-link">' + lk + "</p>" if lk else "") + "</article>")
        resumo = plural(len(plan), "planilha", "planilhas") + ": " + encurta(", ".join(txt(x.get("empresa")) for x in plan if txt(x.get("empresa"))), 90)
        corpo.append(dobra("Planilhas dos concorrentes", e(resumo), '<div class="planilhas">' + "".join(cart) + "</div>",
                           "dobra--sub", aberto=ctx.expandido))
    if evs:
        lis = "".join('<li><span class="evento-data">' + (e(fmt_data(x.get("data"))) if x.get("data") else "sem data") + "</span><span>"
                      + e(x.get("texto")) + ctx.marcas(x.get("fonte")) + "</span></li>" for x in evs)
        datas = sorted(txt(x.get("data"))[:10] for x in evs if ler_data(x.get("data")))
        resumo = plural(len(evs), "registro", "registros")
        if datas:
            resumo += ", de " + fmt_data(datas[0]) + " a " + fmt_data(datas[-1]) if datas[0] != datas[-1] else ", em " + fmt_data(datas[0])
        corpo.append(dobra("O que aconteceu na disputa", e(resumo), '<ol class="eventos">' + lis + "</ol>", "dobra--sub", aberto=ctx.expandido))
    return painel(letra, TEXTOS["disputa_titulo"], TEXTOS["disputa_sub"], selo_html, "".join(corpo))


def painel(letra, titulo, sub, selo_html, corpo):
    return ('<section class="painel"><header class="painel-cab"><h6><span class="painel-letra" aria-hidden="true">' + letra + "</span>"
            + e(titulo) + "</h6>" + selo_html + '</header><p class="painel-sub">' + e(sub) + "</p>" + corpo + "</section>")


def oferta_exequibilidade(ctx, o):
    ex = o.get("exequibilidade")
    if not isinstance(ex, dict) or bloco_em_lacuna(ex):
        return painel("A", TEXTOS["exeq_titulo"], TEXTOS["exeq_sub"], "",
                      estado_vazio(ctx, "Análise do preço não levantada", dic(ex).get("nota") or "Não foi possível ler os dados desta disputa nesta rodada.", dic(ex)))
    pct_preco, sit = preco_sobre_estimado(o)
    selo_html = ""
    if sit:
        tipo, rot = TEXTOS["situacao_exeq"][sit]
        icone = {"ok": "ok", "atencao": "alerta", "risco": "risco", "lacuna": "lacuna"}[tipo]
        selo_html = ctx.selo_lacuna(ex, rot) if tipo == "lacuna" else selo(tipo, rot, icone)
    corpo = []
    legenda = ""
    limites = [l for l in lista(ex.get("limites")) if isinstance(l, dict)]
    if pct_preco is not None and pct_preco > 0:
        corpo.append(svg_regua(pct_preco, limites))
        leg = []
        ordenados = sorted([l for l in limites if eh_num(l.get("pct")) and 0 < l["pct"] < 100], key=lambda l: l["pct"])
        tons = tons_da_regua(len(ordenados))
        for i, l in enumerate(ordenados):
            cor = "cor-" + tons[i]
            leg.append('<li><span class="amostra-cor ' + cor + '"></span><span><b>' + e(l.get("rotulo") or fmt_pct(l["pct"])) + ".</b> "
                       + e(l.get("explicacao")) + "</span></li>")
        leg.append('<li><span class="amostra-linha"></span><span><b>100%.</b> Valor estimado pelo órgão para esta compra.</span></li>')
        legenda = '<p class="regua-legenda-intro">' + e(TEXTOS["regua_legenda"]) + '</p><ul class="regua-legenda">' + "".join(leg) + "</ul>"
    else:
        corpo.append(estado_vazio(ctx, "Não dá para montar a régua",
                                  ex.get("nota") or "O órgão não divulgou o valor estimado desta compra, então não há como comparar o preço vencedor com as linhas da lei.", ex))
    if txt(ex.get("leitura")):
        corpo.append('<p class="painel-leitura">' + e(ex.get("leitura")) + "</p>")
    corpo.append(dobra("O que significa cada linha da régua", "", legenda, "dobra--sub"))
    fatos = [i for i in lista(ex.get("itens")) if isinstance(i, dict)]
    corpo.append(dobra("Fatos da disputa", e(conta_lidos(fatos)), lista_dados(ctx, fatos, 2), "dobra--sub", aberto=ctx.expandido))
    return painel("A", TEXTOS["exeq_titulo"], TEXTOS["exeq_sub"], selo_html, "".join(corpo))


def oferta_custo(ctx, o, letra="B"):
    c = o.get("custo")
    if not isinstance(c, dict) or bloco_em_lacuna(c):
        return painel(letra, TEXTOS["custo_titulo"], TEXTOS["custo_sub"], "",
                      estado_vazio(ctx, "Custo não levantado", dic(c).get("nota") or "A planilha de custos desta oferta não foi lida nesta rodada.", dic(c)))
    disp = c.get("disponibilidade") if c.get("disponibilidade") in DISPONIBILIDADES else None
    selo_html = ""
    if disp:
        tipo, rot = TEXTOS["disponibilidade"][disp]
        selo_html = ctx.selo_lacuna(c, rot) if tipo == "lacuna" else selo(tipo, rot, "ok" if tipo == "ok" else "alerta")
    comp = [x for x in lista(c.get("composicao")) if isinstance(x, dict)]
    postos = [x for x in lista(c.get("postos")) if isinstance(x, dict)]
    params = [x for x in lista(c.get("parametros")) if isinstance(x, dict)]
    corpo = []
    if not comp and not postos and not params:
        corpo.append(estado_vazio(ctx, "Planilha de custos não publicada" if disp == "so_preco" else "Custo não levantado",
                                  c.get("nota") or "A planilha de custos do vencedor não foi publicada.", c))
        return painel(letra, TEXTOS["custo_titulo"], TEXTOS["custo_sub"], selo_html, "".join(corpo))
    if txt(c.get("nota")):
        corpo.append(nota_html(c.get("nota"), c, "painel-leitura", ctx.marcas(c.get("fonte")) + pagina_html(c), inteira=ctx.expandido))

    if comp:
        ven = num(o.get("vencedor"))
        conhecidas, faltas = [], []
        for x in comp:
            v, p = num(x.get("valor")), num(x.get("pct"))
            if (x.get("status") or "ok") == "lacuna" or (v is None and p is None):
                faltas.append(x)
                continue
            if p is None and ven:
                p = v / ven * 100.0
            conhecidas.append((x, v, p))
        soma = sum(p for _x, _v, p in conhecidas if p is not None)
        escala = 100.0 / soma if soma > 100.0 else 1.0
        segs, trs = [], []
        for i, (x, v, p) in enumerate(conhecidas, 1):
            cor = "parte-" + str(i) if i <= MAX_PARTES_COR else "parte-outras"
            if p is not None:
                segs.append((p * escala, "parte " + cor, txt(x.get("rubrica")) + ": " + fmt_pct(p)))
            est = " " + selo_estimativa() if x.get("status") == "estimativa" else ""
            trs.append('<tr><td><div class="rubrica"><span class="amostra-cor cor-' + cor + '"></span><div>' + e(x.get("rubrica"))
                       + ctx.marcas(x.get("fonte")) + pagina_html(x) + est + nota_html(x.get("nota"), x, inteira=ctx.expandido) + '</div></div></td><td class="dir">' + (fmt_moeda(v, False) if v is not None else "")
                       + '</td><td class="dir">' + (fmt_pct(p) if p is not None else "") + "</td></tr>")
        falta_pct = max(0.0, 100.0 - soma)
        if falta_pct > 0.5:
            segs.append((falta_pct, "parte-falta", "Sem detalhe: " + fmt_pct(falta_pct)))
        for x in faltas:
            trs.append('<tr><td><div class="rubrica"><span class="amostra-cor cor-falta"></span><div>' + e(x.get("rubrica")) + " "
                       + ctx.selo_lacuna(x) + nota_html(x.get("nota") or TEXTOS["motivo_ausente"], inteira=ctx.expandido)
                       + '</div></div></td><td class="dir"></td><td class="dir"></td></tr>')
        if falta_pct > 0.5 and conhecidas:
            trs.append('<tr><td><div class="rubrica"><span class="amostra-cor cor-falta"></span><div>Parte do preço sem detalhe</div></div></td>'
                       '<td class="dir">' + (fmt_moeda(ven * falta_pct / 100.0, False) if ven else "") + '</td><td class="dir">' + fmt_pct(falta_pct) + "</td></tr>")
        bloco = '<div class="painel-parte"><p class="rotulo-menor">Composição do preço vencedor</p>'
        if conhecidas:
            bloco += svg_empilhada(segs, 22, "Composição do preço vencedor por parte do custo")
        bloco += '<table class="composicao"><tbody>' + "".join(trs) + "</tbody></table></div>"
        corpo.append(bloco)

    if postos:
        # coluna sem valor em nenhuma linha some
        cols = [("quantidade", "Pessoas", "dir"), ("salario", "Salário mensal", "dir"),
                ("preco_posto", "Preço mensal do posto", "dir"), ("jornada", "Jornada semanal", "")]

        def celula_posto(x, campo):
            if campo == "jornada":
                return e(x.get(campo)) if txt(x.get(campo)) else None
            if not eh_num(x.get(campo)):
                return None
            return fmt_int(x.get(campo)) if campo == "quantidade" else fmt_moeda(x.get(campo), True)

        cols = [c for c in cols if any(celula_posto(x, c[0]) is not None for x in postos)]
        ths = "".join('<th scope="col"' + (' class="' + cl + '"' if cl else "") + ">" + e(t) + "</th>" for _c, t, cl in cols)
        trs = []
        for x in postos:
            tds = ["<td>" + e(x.get("funcao")) + ctx.marcas(x.get("fonte")) + pagina_html(x) + trecho_html(x) + "</td>"]
            for campo, titulo, cl in cols:
                v = celula_posto(x, campo)
                tds.append("<td" + (' class="' + cl + '"' if cl else "") + ' data-th="' + e(titulo) + '">' + (v if v is not None else nd()) + "</td>")
            trs.append("<tr>" + "".join(tds) + "</tr>")
        campos = [c[0] for c in cols]
        legenda = ""
        if "preco_posto" in campos:
            legenda = '<p class="painel-legenda">' + e(TEXTOS["postos_legenda"] if "salario" in campos else TEXTOS["postos_legenda_so_preco"]) + "</p>"
        pessoas = [num(x.get("quantidade")) for x in postos]
        resumo = plural(len(postos), "função", "funções")
        if all(q is not None for q in pessoas):
            resumo += " \u00b7 " + plural(sum(pessoas), "pessoa", "pessoas")
        corpo.append(dobra("Equipe prevista", e(resumo), '<table class="mini-tabela mini-tabela--cartoes"><thead><tr>'
                           '<th scope="col">Função</th>' + ths + "</tr></thead><tbody>" + "".join(trs) + "</tbody></table>" + legenda, "dobra--sub", aberto=ctx.expandido))
    if params:
        # à vista: os marcados com destaque; sem nenhum destaque, os primeiros
        marcados = [x for x in params if x.get("destaque") is True]
        if marcados:
            resto = [x for x in params if x.get("destaque") is not True]
        elif len(params) > ctx.visiveis("parametros") + FOLGA_VER_MAIS:
            marcados, resto = params[:ctx.visiveis("parametros")], params[ctx.visiveis("parametros"):]
        else:
            marcados, resto = params, []
        corpo.append('<div class="painel-parte"><p class="rotulo-menor">Percentuais e regras usados na planilha</p>' + lista_dados(ctx, marcados, 3)
                     + dobra("Mais " + plural(len(resto), "item", "itens"), e(encurta("; ".join(txt(x.get("rotulo")) for x in resto), 110)),
                             lista_dados(ctx, resto, 3), "dobra--sub", aberto=ctx.expandido) + "</div>")
    return painel(letra, TEXTOS["custo_titulo"], TEXTOS["custo_sub"], selo_html, "".join(corpo))


def oferta_margem(ctx, o, letra="C"):
    mg = o.get("margem")
    if not isinstance(mg, dict):
        return painel(letra, TEXTOS["margem_titulo"], TEXTOS["margem_sub"], "",
                      estado_vazio(ctx, "Margem não estimada", "Não houve base para estimar a margem desta oferta nesta rodada."))
    if mg.get("status") == "lacuna" or vazio_valor(mg.get("faixa")):
        return painel(letra, TEXTOS["margem_titulo"], TEXTOS["margem_sub"], "",
                      estado_vazio(ctx, "Margem não estimada", mg.get("base") or mg.get("nota") or "Sem planilha de custos, não há base para estimar.", mg))
    corpo = ('<div class="estimativa-caixa"><p class="estimativa-numero">' + e(mg.get("faixa")) + "<small>do preço vencedor</small></p>"
             + "<p>" + selo_estimativa() + ctx.marcas(mg.get("fonte"))
             + (" " + selo("neutro", TEXTOS["base_interna"], "cadeado") if mg.get("base_interna") is True else "") + "</p>"
             + '<p class="estimativa-base">' + e(mg.get("base") or "Base do cálculo não informada.") + "</p></div>")
    return painel(letra, TEXTOS["margem_titulo"], TEXTOS["margem_sub"], "", corpo)


def oferta_contrato(ctx, o):
    """Linha discreta com o contrato que saiu da compra: número, valor inicial e atual, aditivos e fim."""
    k = o.get("contrato")
    if not isinstance(k, dict):
        return ""
    vi, va, ad = num(k.get("valor_inicial")), num(k.get("valor_atual")), num(k.get("aditivos"))
    partes = ["<b>Contrato" + (" " + e(k.get("numero")) if txt(k.get("numero")) else "") + "</b>"]
    ad_txt = plural(ad, "aditivo", "aditivos") if ad else ""
    dica = []
    if vi is not None:
        dica.append("Valor inicial: " + fmt_moeda(vi, False))
    if va is not None:
        dica.append("Valor atual: " + fmt_moeda(va, False))
    valor = ""
    if vi is not None and va is not None and abs(va - vi) >= 0.005:
        valor = fmt_moeda_curta(vi, 2) + " → " + fmt_moeda_curta(va, 2) + (" após " + ad_txt if ad_txt else "")
    elif vi is not None or va is not None:
        valor = fmt_moeda_curta(va if va is not None else vi, 2) + (", " + ad_txt if ad_txt else (", sem aditivos" if ad == 0 else ""))
    elif ad is not None:
        valor = ad_txt or "sem aditivos"
    if valor:
        partes.append('<span title="' + e(" · ".join(dica)) + '">' + e(valor) + "</span>" if dica else e(valor))
    ini, fim = k.get("inicio"), k.get("fim")
    if ini and fim:
        partes.append("de " + e(fmt_data(ini)) + " até " + e(fmt_data(fim)))
    elif fim:
        partes.append("até " + e(fmt_data(fim)))
    elif ini:
        partes.append("desde " + e(fmt_data(ini)))
    lk = link_externo(k.get("link"), TEXTOS["abrir_contrato"])
    out = ('<p class="oferta-meta oferta-contrato"><span>' + " · ".join(partes) + ctx.marcas(k.get("fonte")) + "</span>"
           + ("<span>" + lk + "</span>" if lk else "") + "</p>")
    if txt(k.get("nota")):
        out += '<p class="oferta-contrato-nota">' + e(k.get("nota")) + "</p>"
    return out


def preco_sobre_estimado(o):
    """(preço vencedor como % do estimado, situação da régua) de uma oferta; None quando não dá para saber."""
    ex = dic(o).get("exequibilidade")
    if not isinstance(ex, dict) or bloco_em_lacuna(ex):
        return None, None
    sit = ex.get("situacao") if ex.get("situacao") in SITUACOES_EXEQ else None
    pct = num(ex.get("preco_pct_do_estimado"))
    est, ven = num(o.get("estimado")), num(o.get("vencedor"))
    if pct is None and est and ven is not None:
        pct = ven / est * 100.0
    if sit == "sem_estimado":
        pct = None
    return pct, sit


def conta_lidos(itens):
    """"5 lidos, 1 não levantado" para o título de um bloco recolhido."""
    faltam = len([i for i in itens if (i.get("status") or "ok") == "lacuna" or vazio_valor(i.get("valor"))])
    lidos = len(itens) - faltam
    partes = []
    if lidos:
        partes.append(plural(lidos, "lido", "lidos"))
    if faltam:
        partes.append(plural(faltam, "não levantado", "não levantados"))
    return " \u00b7 ".join(partes)


def sintese_ficha(f):
    """O essencial de uma ficha, tirado da maior compra e da carteira."""
    ofertas = [o for o in lista(f.get("ofertas")) if isinstance(o, dict)]
    o = max(ofertas, key=lambda x: num(x.get("vencedor")) or -1.0) if ofertas else None
    s = {"oferta": o, "n_ofertas": len(ofertas), "pct": None, "sit": None, "desconto": None, "margem": None, "custo": None, "cart": None}
    if o is not None:
        s["pct"], s["sit"] = preco_sobre_estimado(o)
        est, ven, desc = num(o.get("estimado")), num(o.get("vencedor")), num(o.get("desconto_pct"))
        if desc is None and est and ven is not None:
            desc = (1.0 - ven / est) * 100.0
        s["desconto"] = desc
        mg = o.get("margem")
        if isinstance(mg, dict) and mg.get("status") == "estimativa" and not vazio_valor(mg.get("faixa")):
            s["margem"] = txt(mg.get("faixa"))
        cu = o.get("custo")
        if isinstance(cu, dict) and not bloco_em_lacuna(cu) and cu.get("disponibilidade") in DISPONIBILIDADES:
            s["custo"] = cu.get("disponibilidade")
    cart = f.get("carteira")
    if isinstance(cart, dict) and not bloco_em_lacuna(cart):
        s["cart"] = cart
    return s


def selo_do_preco(s):
    tipo, rot = TEXTOS["situacao_curta"].get(s["sit"], (None, None))
    icone = {"ok": "ok", "atencao": "alerta", "risco": "risco"}.get(tipo)
    return '<span class="sintese-selo">' + selo(tipo, rot, icone) + "</span>" if icone else ""


def sintese_preco(s):
    """Cartão da ficha: preço como parte do estimado, com o desconto ao lado."""
    if s["pct"] is not None:
        return ('<span class="num">' + fmt_pct(s["pct"]) + "</span> <small>do estimado"
                + (" \u00b7 desconto de " + fmt_pct(s["desconto"]) if s["desconto"] is not None else "") + "</small>" + selo_do_preco(s))
    if s["sit"] == "sem_estimado":
        return nd("sem estimado público")
    return nd()


def sintese_desconto(s):
    """Quadro lado a lado: o desconto e o preço sobre o estimado são o mesmo dado; ficam na mesma célula."""
    if s["pct"] is None and s["desconto"] is None:
        return nd("sem estimado público") if s["sit"] == "sem_estimado" else nd()
    out = ""
    if s["desconto"] is not None:
        out += '<span class="num">' + fmt_pct(s["desconto"]) + "</span> <small>de desconto</small>"
    if s["pct"] is not None:
        out += '<span class="menor">preço a ' + fmt_pct(s["pct"]) + " do estimado</span>"
    return out + selo_do_preco(s)


def sintese_valor(o):
    """Valor da compra com a duração do contrato e o valor por ano, quando o prazo veio."""
    ven = num(dic(o).get("vencedor"))
    if ven is None:
        return nd()
    prazo, por_ano = prazo_da_oferta(o)
    out = '<span class="num">' + fmt_moeda_curta(ven) + "</span>" + (" <small>em " + fmt_meses(prazo) + "</small>" if prazo else "")
    if por_ano is not None:
        out += '<span class="menor">cerca de ' + fmt_moeda_curta(por_ano) + " por ano</span>"
    if dic(o).get("registro_de_precos") is True:
        out += '<span class="menor">registro de preços: teto, não gasto</span>'
    return out


def sintese_custo(s):
    if s["custo"] is None:
        return nd()
    tipo, rot = TEXTOS["disponibilidade_curta"][s["custo"]]
    return selo(tipo, rot, {"ok": "ok", "atencao": "alerta", "lacuna": "lacuna"}[tipo])


def ficha_chaves(ctx, s):
    """Os números-chave do cartão da ficha: o que dá para ler sem abrir nada."""
    itens = []
    o = s["oferta"]
    if o is not None:
        itens.append(("Preço na maior compra" if s["n_ofertas"] > 1 else "Preço na compra analisada",
                      sintese_preco(s) + "<small>" + e(encurta(o.get("compra"), 44)) + ctx.marcas(o.get("fonte")) + "</small>"))
        mg = dic(o.get("margem"))
        if s["margem"]:
            itens.append(("Margem estimada", '<span class="' + ("num" if len(s["margem"]) <= 12 else "chave-texto") + '">' + e(s["margem"]) + "</span>" + ctx.marcas(mg.get("fonte"))
                          + '<span class="sintese-selo">' + selo_estimativa() + "</span>"))
        else:
            itens.append(("Margem estimada", ctx.selo_lacuna(mg)))
        itens.append(("Custo da oferta", sintese_custo(s) if s["custo"] else ctx.selo_lacuna(dic(o.get("custo")))))
    cart = s["cart"]
    if cart is not None and eh_num(cart.get("vigentes")):
        extra = [fmt_int(cart.get("do_ramo")) + " do ramo"] if eh_num(cart.get("do_ramo")) else []
        if eh_num(cart.get("valor_vigente")):
            extra.append(fmt_moeda_curta(cart.get("valor_vigente")))
        itens.append(("Contratos em vigor", '<span class="num">' + fmt_int(cart.get("vigentes")) + "</span>" + ctx.marcas(cart.get("fonte"))
                      + ("<small>" + " \u00b7 ".join(extra) + "</small>" if extra else "")))
    else:
        itens.append(("Contratos em vigor", ctx.selo_lacuna(dic(cart) if cart is not None else None)))
    if cart is not None and eh_num(cart.get("vencem_12m")):
        itens.append(("Terminam em 12 meses", '<span class="num">' + fmt_int(cart.get("vencem_12m")) + "</span><small>"
                      + ("contrato" if int(cart.get("vencem_12m")) == 1 else "contratos") + " em vigor</small>"))
    return '<dl class="ficha-chaves">' + "".join("<div><dt>" + e(r) + "</dt><dd>" + v + "</dd></div>" for r, v in itens) + "</dl>"


def resumo_identidade(ident):
    ident = dic(ident)
    itens = [i for i in lista(ident.get("itens")) if isinstance(i, dict)]
    partes = []
    for inicio in ("porte", "sede"):
        for i in itens:
            if txt(i.get("rotulo")).lower().startswith(inicio) and not vazio_valor(i.get("valor")) and len(txt(i.get("valor"))) <= 40:
                partes.append(txt(i.get("valor")))
                break
    sit = dic(ident.get("sancoes")).get("situacao")
    partes.append({"nenhuma": "sem punição registrada", "ha": "há punição registrada"}.get(sit, "punições não verificadas"))
    socios = [x for x in lista(ident.get("socios")) if isinstance(x, dict)]
    if socios:
        partes.append(plural(len(socios), "sócio", "sócios"))
    faltam = len([i for i in itens if (i.get("status") or "ok") == "lacuna" or vazio_valor(i.get("valor"))])
    if faltam:
        partes.append(plural(faltam, "dado não levantado", "dados não levantados"))
    return " \u00b7 ".join(partes)


def resumo_presenca(p, sem_estados=False):
    partes = []
    bv, bc = num(p.get("brasil_valor")), num(p.get("brasil_compras"))
    if bv is not None:
        partes.append(fmt_moeda_curta(bv) + (" em " + plural(bc, "compra", "compras") if bc is not None else "") + " no país")
    elif bc is not None:
        partes.append(plural(bc, "compra vencida", "compras vencidas") + " no país")
    ufs = [] if sem_estados else [u for u in lista(p.get("ufs")) if isinstance(u, dict)]
    if ufs:
        partes.append(plural(len(ufs), "estado", "estados"))
    if not partes:
        n = len([x for x in lista(p.get("maiores_compras")) if isinstance(x, dict)])
        partes.append(plural(n, "maior vitória listada", "maiores vitórias listadas") if n else "órgãos e outros serviços")
    return " \u00b7 ".join(partes)


def resumo_ofertas(s):
    o = s["oferta"]
    if o is None:
        return "não levantada"
    partes = [encurta(o.get("compra"), 48)] if s["n_ofertas"] == 1 else [plural(s["n_ofertas"], "compra", "compras") + "; a maior, " + encurta(o.get("compra"), 40)]
    if s["pct"] is not None:
        partes.append("preço a " + fmt_pct(s["pct"]) + " do estimado")
    if s["custo"]:
        partes.append(TEXTOS["disponibilidade_curta"][s["custo"]][1].lower())
    partes.append("margem " + s["margem"] if s["margem"] else "margem não levantada")
    return " \u00b7 ".join(partes)


def resumo_carteira(cart):
    if not isinstance(cart, dict) or bloco_em_lacuna(cart):
        return "não levantada"
    partes = []
    if eh_num(cart.get("vigentes")):
        partes.append(plural(cart.get("vigentes"), "contrato em vigor", "contratos em vigor")
                      + (" (" + fmt_int(cart.get("do_ramo")) + " do ramo)" if eh_num(cart.get("do_ramo")) else ""))
    if eh_num(cart.get("valor_vigente")):
        partes.append(fmt_moeda_curta(cart.get("valor_vigente")))
    if eh_num(cart.get("vencem_12m")):
        partes.append(plural(cart.get("vencem_12m"), "termina em 12 meses", "terminam em 12 meses"))
    if not partes:
        n = len([c for c in lista(cart.get("contratos")) if isinstance(c, dict)])
        partes.append(plural(n, "contrato listado", "contratos listados") if n else "não levantada")
    return " \u00b7 ".join(partes)


def resumo_preco(p):
    linhas = [l for l in lista(p.get("linhas")) if isinstance(l, dict)]
    descs = [num(l.get("desconto_mediano_pct")) for l in linhas if num(l.get("desconto_mediano_pct")) is not None]
    partes = [plural(len(linhas), "recorte", "recortes")] if linhas else []
    if descs:
        partes.append("desconto do meio de " + fmt_pct(min(descs)) + (" a " + fmt_pct(max(descs)) if max(descs) != min(descs) else ""))
    return " \u00b7 ".join(partes) or encurta(p.get("leitura"), 110)


def resumo_confronto(c):
    if (c.get("status") or "ok") == "lacuna" or not txt(c.get("texto")):
        return "não levantado"
    return encurta(c.get("texto"), 110)


def ficha_oferta(ctx, o, i, n):
    est, ven, desc = num(o.get("estimado")), num(o.get("vencedor")), num(o.get("desconto_pct"))
    if desc is None and est and ven is not None:
        desc = (1.0 - ven / est) * 100.0
    titulo = " · ".join(x for x in [txt(o.get("compra")), txt(o.get("orgao"))] if x) or "Compra sem identificação"
    meta = []
    if o.get("data"):
        meta.append("<span>Resultado em " + e(fmt_data(o.get("data"))) + "</span>")
    lk = link_externo(o.get("link"), TEXTOS["abrir_compra"])
    if lk:
        meta.append("<span>" + lk + "</span>")
    marcas = ctx.marcas(o.get("fonte"))
    prazo, por_ano = prazo_da_oferta(o)
    duracao = ""
    if prazo and ven is not None:
        duracao = "<small>em " + fmt_meses(prazo) + "</small>" + ("<small>cerca de " + fmt_moeda_curta(por_ano) + " por ano</small>" if por_ano is not None else "")
    nums = ["<div><dt>Estimado pelo órgão</dt><dd>" + (fmt_moeda(est, False) if est is not None else nd("não divulgado")) + "</dd></div>",
            "<div><dt>Preço vencedor</dt><dd>" + (fmt_moeda(ven, False) + marcas + duracao if ven is not None else nd()) + "</dd></div>",
            "<div><dt>Desconto</dt><dd>" + (fmt_pct(desc) if desc is not None else nd("sem estimado")) + "</dd></div>"]
    rp = ""
    if o.get("registro_de_precos") is True:
        rp = '<p class="oferta-selos">' + selo("atencao", TEXTOS["registro_de_precos"], "alerta", titulo=TEXTOS["registro_de_precos_dica"]) + "</p>"
    cab = ('<header class="oferta-cab"><div><p class="oferta-ordem">Compra ' + str(i) + " de " + str(n) + "</p><h5>" + e(titulo) + etiqueta_uf(o.get("uf")) + "</h5>" + rp
           + ('<p class="oferta-objeto">' + e(o.get("objeto")) + "</p>" if txt(o.get("objeto")) else "")
           + ('<p class="oferta-meta">' + "".join(meta) + "</p>" if meta else "") + oferta_contrato(ctx, o) + '</div><dl class="oferta-numeros">' + "".join(nums) + "</dl></header>")
    com_disputa = isinstance(o.get("disputa"), dict)
    return ('<article class="oferta">' + cab + '<div class="oferta-corpo">' + oferta_exequibilidade(ctx, o)
            + (oferta_disputa(ctx, o, "B") if com_disputa else "")
            + oferta_custo(ctx, o, "C" if com_disputa else "B") + oferta_margem(ctx, o, "D" if com_disputa else "C") + "</div></article>")


def celula_execucao(valor, empenhado, pago, faturado=None, ultima_fatura=None):
    """Execução de um contrato contra o valor contratado.

    Com faturado, ele é a medida principal e empenhado/pago ficam em segunda linha.
    Sem faturado, a barra mostra empenhado e pago. Sem nada, "execução não informada".
    """
    if empenhado is None and pago is None and faturado is None:
        return nd(TEXTOS["execucao_nao_informada"])

    def pct(v):
        return v / valor * 100.0 if (v is not None and valor) else None

    def parte(v):
        return fmt_pct(pct(v), 0) if valor else fmt_moeda_curta(v)

    titulo = []
    for rot, v in (("Faturado", faturado), ("Pago", pago), ("Empenhado", empenhado)):
        if v is not None:
            titulo.append(rot + ": " + fmt_moeda(v, False))
    abre = '<div class="execucao" title="' + e(" · ".join(titulo)) + '">'
    if faturado is not None:
        sec = []
        if empenhado is not None:
            sec.append(parte(empenhado) + " empenhado")
        if pago is not None:
            sec.append(parte(pago) + " pago")
        return (abre + svg_execucao(None, None, pct(faturado)) + '<p class="execucao-texto"><b>' + parte(faturado) + "</b> faturado</p>"
                + ('<p class="execucao-sec">última fatura em ' + e(fmt_data(ultima_fatura)) + "</p>" if ultima_fatura else "")
                + ('<p class="execucao-sec">' + " · ".join(sec) + "</p>" if sec else "") + "</div>")
    partes = []
    partes.append("<b>" + parte(pago) + "</b> pago" if pago is not None else "pago não informado")
    partes.append("<b>" + parte(empenhado) + "</b> empenhado" if empenhado is not None else "empenhado não informado")
    return abre + svg_execucao(pct(empenhado), pct(pago)) + '<p class="execucao-texto">' + " · ".join(partes) + "</p></div>"


def celula_prazo(ctx, fim, inicio=None):
    if not fim:
        return nd()
    texto = (e(fmt_data(inicio)) + " a " if inicio else "") + e(fmt_data(fim))
    prazo, perto = prazo_ate(fim, ctx.gerado_em)
    if prazo:
        texto += '<span class="prazo">' + (selo("ok", prazo) if perto else '<span class="menor">' + e(prazo) + "</span>") + "</span>"
    return texto


def ficha_carteira(ctx, cart):
    if not isinstance(cart, dict) or bloco_em_lacuna(cart):
        return estado_vazio(ctx, "Carteira de contratos não levantada",
                            dic(cart).get("nota") or "A busca de contratos em vigor desta empresa não foi feita nesta rodada.", dic(cart))
    out = []
    nums = []
    do_ramo = " <small>· " + fmt_int(cart.get("do_ramo")) + " do ramo</small>" if eh_num(cart.get("do_ramo")) else ""
    if eh_num(cart.get("vigentes")):
        nums.append("<div><dt>Contratos em vigor</dt><dd>" + fmt_int(cart.get("vigentes")) + ctx.marcas(cart.get("fonte")) + do_ramo + "</dd></div>")
    elif do_ramo:
        nums.append("<div><dt>Contratos em vigor do ramo</dt><dd>" + fmt_int(cart.get("do_ramo")) + ctx.marcas(cart.get("fonte")) + "</dd></div>")
    if eh_num(cart.get("valor_vigente")):
        nums.append("<div><dt>Valor em vigor</dt><dd>" + fmt_moeda_curta(cart.get("valor_vigente")) + "</dd></div>")
    if eh_num(cart.get("vencem_12m")):
        nums.append("<div><dt>Terminam em 12 meses</dt><dd>" + fmt_int(cart.get("vencem_12m")) + "</dd></div>")
    if nums:
        out.append('<dl class="numeros">' + "".join(nums) + "</dl>")
    contratos = [c for c in lista(cart.get("contratos")) if isinstance(c, dict)]
    if contratos:
        colunas = [("Órgão e objeto", "principal", None), ("Valor contratado", "dir", 150), ("Vigência", "", 200),
                   ("Execução", "", 210), ("Aditivos", "dir", 104)]
        trs = []
        for c in contratos:
            v = num(c.get("valor"))
            lk = link_externo(c.get("link"), TEXTOS["abrir_contrato"])
            quem = "<strong>" + e(c.get("orgao")) + "</strong>" + ctx.marcas(c.get("fonte")) \
                   + menor(c.get("objeto")) \
                   + ('<span class="menor">' + lk + "</span>" if lk else "")
            trs.append(([quem, '<span class="num">' + fmt_moeda(v, False) + "</span>" if v is not None else nd(),
                         celula_prazo(ctx, c.get("fim"), c.get("inicio")),
                         celula_execucao(v, num(c.get("empenhado")), num(c.get("pago")), num(c.get("faturado")), c.get("ultima_fatura")),
                         fmt_int(c.get("aditivos")) if eh_num(c.get("aditivos")) else nd()], ""))
        # a legenda só lista as medidas que aparecem em alguma barra
        com_fat = [c for c in contratos if eh_num(c.get("faturado"))]
        sem_fat = [c for c in contratos if not eh_num(c.get("faturado"))]
        itens = []
        if com_fat:
            itens.append('<span><span class="amostra-cor cor-faturado"></span>Faturado (já cobrado em notas)</span>')
        if any(eh_num(c.get("pago")) for c in sem_fat):
            itens.append('<span><span class="amostra-cor cor-pago"></span>Pago</span>')
        if any(eh_num(c.get("empenhado")) for c in sem_fat):
            itens.append('<span><span class="amostra-cor cor-empenhado"></span>Empenhado (reservado para pagar)</span>')
        legenda = ""
        if itens:
            legenda = ('<p class="execucao-legenda">' + "".join(itens)
                       + '<span><span class="amostra-cor cor-trilho"></span>Valor contratado</span></p>')
        pe = e(cart.get("nota")) if txt(cart.get("nota")) else ""
        out.append(tabela(colunas, trs, ctx.visiveis("carteira"), ("contrato", "contratos"), pe))
        out.append(legenda)
    elif not nums:
        # nem contagem nem lista: a carteira não foi levantada
        out.append(estado_vazio(ctx, "Carteira de contratos não levantada",
                                cart.get("nota") or "A busca de contratos em vigor não trouxe resultado nesta rodada.", cart))
    else:
        out.append(estado_vazio(ctx, "", cart.get("nota") or "Nenhum contrato em vigor foi encontrado nas fontes consultadas.", simples=True))
    return "".join(out)


def ficha_preco(ctx, p):
    linhas = [l for l in lista(p.get("linhas")) if isinstance(l, dict)]
    out = []
    if linhas:
        descs = [num(l.get("desconto_mediano_pct")) or 0.0 for l in linhas]
        maior = max(descs + [1.0])
        colunas = [("Onde disputou", "principal", None), ("Compras", "dir", 100), ("Desconto do meio (mediana)", "", 300)]
        trs = []
        for l in linhas:
            d = num(l.get("desconto_mediano_pct"))
            cel = ('<strong class="num">' + fmt_pct(d) + "</strong>" + svg_barra(d / maior * 100.0, "barra--suave")) if d is not None else nd("sem estimado")
            trs.append((["<strong>" + e(l.get("recorte")) + "</strong>", fmt_int(l.get("compras")) if eh_num(l.get("compras")) else nd(), cel], ""))
        out.append(tabela(colunas, trs))
    if txt(p.get("leitura")):
        out.append('<p class="painel-leitura">' + e(p.get("leitura")) + ctx.marcas(p.get("fonte")) + "</p>")
    elif linhas and ctx.marcas(p.get("fonte")):
        out.append('<p class="nota-fontes">Fontes:' + ctx.marcas(p.get("fonte")) + "</p>")
    return "".join(out)


def ficha_confronto(ctx, c):
    status = c.get("status") or "ok"
    if status == "lacuna" or not txt(c.get("texto")):
        return ('<div class="aviso aviso--lacuna">' + ico("lacuna") + "<p>" + ctx.selo_lacuna(c) + " "
                + e(c.get("nota") or c.get("texto") or TEXTOS["motivo_ausente"]) + "</p></div>")
    return ('<p class="painel-leitura">' + e(c.get("texto")) + ctx.marcas(c.get("fonte"))
            + (" " + selo_estimativa() if status == "estimativa" else "") + "</p>")


def ficha_leitura(ctx, l):
    cols = []
    for chave, titulo, icone, extra in (("fortes", "Pontos fortes", "mais", ""), ("fracos", "Pontos fracos", "menos", ""),
                                        ("como_competir", "Como competir", "alvo", " leitura-col--competir")):
        itens = [x for x in lista(l.get(chave)) if txt(x)]
        if not itens:
            continue
        cols.append('<div class="leitura-col' + extra + '"><h5>' + ico(icone) + titulo + "</h5><ul>" + "".join("<li>" + e(x) + "</li>" for x in itens) + "</ul></div>")
    return '<div class="leitura">' + "".join(cols) + "</div>" if cols else ""


def bloco_ficha(ctx, f, ordem):
    pos = f.get("pos") if eh_num(f.get("pos")) else ordem
    fid = "ficha-" + str(ordem)
    grupo = f.get("grupo") is True
    nums = []
    if eh_num(f.get("valor")):
        nums.append("<div><dt>Valor ganho no recorte</dt><dd>" + fmt_moeda_curta(f.get("valor")) + ctx.marcas(f.get("fonte")) + "</dd></div>")
    if eh_num(f.get("participacao_pct")):
        nums.append("<div><dt>Parte do total</dt><dd>" + fmt_pct(f.get("participacao_pct")) + "</dd></div>")
    if eh_num(f.get("compras")):
        nums.append("<div><dt>Compras vencidas</dt><dd>" + fmt_int(f.get("compras")) + "</dd></div>")
    cab = ('<header class="ficha-cab"><div class="ficha-pos" aria-hidden="true">' + fmt_int(pos) + 'º</div><div class="ficha-quem"><h3><span class="so-leitor">'
           + fmt_int(pos) + "º lugar: </span>" + e(f.get("nome")) + '</h3><p class="ficha-id">'
           + ("<span>CNPJ " + e(f.get("cnpj")) + "</span>" if txt(f.get("cnpj")) else "") + (selo_grupo() if grupo else "") + "</p></div>"
           + ('<dl class="ficha-numeros">' + "".join(nums) + "</dl>" if nums else "") + "</header>")

    s = sintese_ficha(f)
    blocos = []

    def junta(chave, titulo, resumo, sub, corpo):
        blocos.append(dobra(titulo, e(resumo), ('<p class="bloco-sub">' + e(sub) + "</p>" if sub else "") + corpo if corpo else "",
                            "dobra--bloco", fid + "-" + chave, aberto=ctx.expandido))

    if isinstance(f.get("identidade"), dict):
        junta("identidade", "Identidade e riscos", resumo_identidade(f.get("identidade")), TEXTOS["identidade_sub"], ficha_identidade(ctx, f.get("identidade")))
    atu = f.get("atuacao") if isinstance(f.get("atuacao"), dict) else None
    if atu is not None:
        sub = TEXTOS["atuacao_sub"] + (" Período: " + txt(atu.get("periodo")) + "." if txt(atu.get("periodo")) else "")
        junta("atuacao", "Atuação no período", resumo_atuacao(atu), sub, ficha_atuacao(ctx, atu))
    if isinstance(f.get("presenca"), dict):
        # a lista de estados da presença sai quando a atuação já traz a sua
        sem_estados = atu is not None and any(isinstance(x, dict) for x in lista(atu.get("estados")))
        junta("presenca", "Presença no país", resumo_presenca(f.get("presenca"), sem_estados), TEXTOS["presenca_sub"],
              ficha_presenca(ctx, f.get("presenca"), sem_estados))
    ofertas = [o for o in lista(f.get("ofertas")) if isinstance(o, dict)]
    if ofertas:
        corpo = "".join(ficha_oferta(ctx, o, i, len(ofertas)) for i, o in enumerate(ofertas, 1))
    else:
        corpo = estado_vazio(ctx, "Ofertas não levantadas", "Nenhuma compra desta empresa foi aberta em detalhe nesta rodada.")
    junta("ofertas", "Oferta destrinchada", resumo_ofertas(s),
          TEXTOS["ofertas_sub_disputa"] if any(isinstance(o.get("disputa"), dict) for o in ofertas) else TEXTOS["ofertas_sub"], corpo)
    junta("carteira", "Carteira de contratos", resumo_carteira(f.get("carteira")), TEXTOS["carteira_sub"], ficha_carteira(ctx, f.get("carteira")))
    if isinstance(f.get("preco"), dict):
        junta("preco", "Comportamento de preço", resumo_preco(f.get("preco")), TEXTOS["preco_sub"], ficha_preco(ctx, f.get("preco")))
    if isinstance(f.get("confronto"), dict):
        junta("confronto", "Confronto com o grupo", resumo_confronto(f.get("confronto")), TEXTOS["confronto_sub"], ficha_confronto(ctx, f.get("confronto")))

    leitura = ficha_leitura(ctx, f.get("leitura")) if isinstance(f.get("leitura"), dict) else ""
    return ('<article class="ficha' + (" ficha--grupo" if grupo else "") + '" id="' + fid + '">' + cab
            + ('<p class="ficha-resumo">' + e(f.get("resumo")) + "</p>" if txt(f.get("resumo")) else "")
            + ficha_chaves(ctx, s)
            + ('<div class="ficha-leitura" id="' + fid + '-leitura"><p class="ficha-rotulo">Leitura: fortes, fracos e como competir <span class="ficha-nota">' + e(TEXTOS["leitura_sub"]) + "</span></p>"
               + leitura + "</div>" if leitura else "")
            + '<div class="ficha-blocos"><p class="ficha-rotulo">O detalhe, parte por parte</p>' + "".join(blocos) + "</div></article>")


def quadro_dos_maiores(ctx, fichas):
    """Os maiores lado a lado: uma linha por empresa, com link para a ficha."""
    colunas = [("Empresa", "principal", None), ("Maior compra", "", 204), ("Valor e duração", "", 166), ("Desconto sobre o estimado", "", 188),
               ("Margem estimada", "", 108), ("Custo da oferta", "", 138), ("Contratos em vigor", "", 130)]
    trs = []
    for i, f in enumerate(fichas, 1):
        s = sintese_ficha(f)
        o, cart = s["oferta"], s["cart"]
        pos = f.get("pos") if eh_num(f.get("pos")) else i
        curto = nome_curto(f)
        quem = ('<a class="quadro-nome" href="#ficha-' + str(i) + '"' + (' title="' + e(f.get("nome")) + '"' if curto != txt(f.get("nome")) else "")
                + '><span class="quadro-pos">' + fmt_int(pos) + "º</span><strong>" + e(curto) + "</strong></a>"
                + (selo_grupo() if f.get("grupo") is True else ""))
        if eh_num(f.get("valor")):
            quem += ('<span class="menor quadro-ganho">ganhou ' + fmt_moeda_curta(f.get("valor")) + " no recorte"
                     + (", em " + plural(f.get("compras"), "compra", "compras") if eh_num(f.get("compras")) and f.get("compras") > 1 else "") + "</span>")
        if cart is not None and eh_num(cart.get("vigentes")):
            contratos = '<span class="num">' + fmt_int(cart.get("vigentes")) + "</span> <small>em vigor</small>"
            if eh_num(cart.get("vencem_12m")):
                contratos += '<span class="menor">' + plural(cart.get("vencem_12m"), "termina", "terminam") + " em 12 meses</span>"
            if eh_num(cart.get("do_ramo")):
                contratos += '<span class="menor">' + fmt_int(cart.get("do_ramo")) + " do ramo</span>"
        else:
            contratos = nd()
        trs.append(([quem,
                     ("<strong>" + e(o.get("compra")) + "</strong>"
                      + ('<span class="menor">' + e(" · ".join(t for t in [txt(o.get("orgao")), txt(o.get("uf"))] if t)) + "</span>" if txt(o.get("orgao")) or txt(o.get("uf")) else "")
                      if o is not None and txt(o.get("compra")) else nd()),
                     sintese_valor(o) if o is not None else nd(),
                     sintese_desconto(s),
                     ('<span class="quadro-margem">' + e(s["margem"]) + '</span><span class="sintese-selo">' + selo_estimativa() + "</span>") if s["margem"] else nd(),
                     sintese_custo(s), contratos],
                    "do-grupo" if f.get("grupo") is True else ""))
    com_prazo = any(prazo_da_oferta(sintese_ficha(f)["oferta"])[0] for f in fichas)
    pe = " ".join([TEXTOS["quadro_nota"]] + ([TEXTOS["quadro_nota_ano"]] if com_prazo else []) + [TEXTOS["quadro_nota_fim"]])
    return tabela(colunas, trs, pe=e(pe), classe="tabela--quadro")


def bloco_fichas(ctx):
    fichas = [f for f in lista(ctx.dados.get("fichas")) if isinstance(f, dict)]
    if not fichas:
        return estado_vazio(ctx, "Fichas não levantadas", "Nenhuma empresa foi aberta em detalhe nesta rodada.")
    out = []
    if len(fichas) > 1:
        out.append('<div class="quadro" id="quadro"><h3 class="sub-titulo">Lado a lado</h3>' + quadro_dos_maiores(ctx, fichas) + "</div>")
    out.extend(bloco_ficha(ctx, f, i) for i, f in enumerate(fichas, 1))
    return "\n".join(out)


# ----------------------- grupo, oportunidades e o resto ---------------------

def selo_resultado(texto):
    t = txt(texto).lower()
    if not t:
        return nd()
    if "venc" in t or "ganh" in t:
        return selo("ok", texto, "ok")
    if "perd" in t or "desclass" in t or "inabilit" in t:
        return selo("risco", texto, "risco")
    return selo("neutro", texto)


def bloco_grupo(ctx):
    g = dic(ctx.dados.get("grupo"))
    empresas = [x for x in lista(g.get("empresas")) if isinstance(x, dict)]
    disputas = [x for x in lista(g.get("disputas")) if isinstance(x, dict)]
    out = []
    if empresas:
        out.append('<div class="grupo-cartoes">')
        for x in empresas:
            nums = []
            if eh_num(x.get("pos")):
                nums.append("<div><dt>Posição no ranking</dt><dd>" + fmt_int(x.get("pos")) + "º</dd></div>")
            if eh_num(x.get("valor")):
                nums.append("<div><dt>Valor ganho</dt><dd>" + fmt_moeda_curta(x.get("valor")) + "</dd></div>")
            if eh_num(x.get("compras")):
                nums.append("<div><dt>Compras</dt><dd>" + fmt_int(x.get("compras")) + "</dd></div>")
            out.append('<div class="grupo-cartao">' + selo_grupo() + "<h3>" + e(x.get("nome")) + "</h3>"
                       + ('<p class="suave">CNPJ ' + e(x.get("cnpj")) + "</p>" if txt(x.get("cnpj")) else "")
                       + ('<dl class="numeros">' + "".join(nums) + "</dl>" if nums else "") + "</div>")
        out.append("</div>")
    else:
        out.append(estado_vazio(ctx, "", "Nenhuma empresa do grupo venceu compras neste recorte.", simples=True))
    if disputas:
        out.append('<h3 class="sub-titulo">Disputas com os maiores</h3><p class="sub-texto">Compras em que uma empresa do grupo e um dos maiores estiveram na mesma disputa.</p>')
        colunas = [("Compra", "principal", None), ("Empresa do grupo", "", 210), ("Resultado do grupo", "", 170), ("Competidor", "", 230), ("Observação", "", 250)]
        trs = []
        for d in disputas:
            trs.append((["<strong>" + e(d.get("compra")) + "</strong>" + ('<span class="menor">' + e(d.get("orgao")) + "</span>" if txt(d.get("orgao")) else ""),
                         e(d.get("empresa_grupo")) if txt(d.get("empresa_grupo")) else nd(), selo_resultado(d.get("resultado_grupo")),
                         e(d.get("competidor")) if txt(d.get("competidor")) else nd(), e(d.get("nota")) if txt(d.get("nota")) else None], ""))
        out.append(tabela(colunas, trs, ctx.visiveis("disputas"), ("disputa", "disputas")))
    if txt(g.get("nota")) or ctx.marcas(g.get("fonte")):
        out.append('<p class="nota">' + e(g.get("nota")) + ctx.marcas(g.get("fonte")) + "</p>")
    return "\n".join(out)


def bloco_oportunidades(ctx):
    o = dic(ctx.dados.get("oportunidades"))
    out = []
    venc = [x for x in lista(o.get("contratos_vencendo")) if isinstance(x, dict)]
    atas = [x for x in lista(o.get("atas")) if isinstance(x, dict)]
    espacos = [x for x in lista(o.get("espacos")) if isinstance(x, dict)]

    def tabela_de(itens, rot_link, col_quem, col_valor, col_fim, resto):
        com_tipo = any(txt(x.get("tipo")) for x in itens)
        # a coluna acompanha a etiqueta mais longa, para ela caber em uma linha (até 30 letras)
        larg_tipo = min(232, max(120, int(6.4 * max([len(txt(x.get("tipo")) or "") for x in itens] or [0])) + 42))
        com_uf = any(txt(x.get("uf")) for x in itens)
        colunas = [("Órgão e objeto", "principal", None)] + ([("Estado", "", 72)] if com_uf else []) + ([("Tipo", "", larg_tipo)] if com_tipo else []) \
                  + [(col_quem, "", 208 if com_tipo else 260), (col_valor, "dir", 146 if com_tipo else 160), (col_fim, "", 168 if com_tipo else 170)]
        trs = []
        for x in itens:
            v = num(x.get("valor"))
            lk = link_externo(x.get("link"), rot_link)
            quem = "<strong>" + e(x.get("orgao")) + "</strong>" + ctx.marcas(x.get("fonte")) \
                   + (' <span class="abrir">' + lk + "</span>" if lk else "") \
                   + menor(x.get("objeto"), 70, 1) + menor(x.get("nota"), 70, 1)
            tipo = ['<span class="tipo">' + e(x.get("tipo")) + "</span>" if txt(x.get("tipo")) else None] if com_tipo else []
            trs.append(([quem] + ([e(x.get("uf")) if txt(x.get("uf")) else None] if com_uf else []) + tipo + [e(x.get("fornecedor")) if txt(x.get("fornecedor")) else nd(),
                                         '<span class="num">' + fmt_moeda(v, False) + "</span>" if v is not None else nd(), celula_prazo(ctx, x.get("fim"))], ""))
        return tabela(colunas, trs, ctx.visiveis("oportunidades"), resto)

    def nota_da_lista(chave):
        return '<p class="nota-lista">' + e(o.get(chave)) + "</p>" if txt(o.get(chave)) else ""

    out.append('<div><h3 class="sub-titulo">Contratos que terminam em breve</h3><p class="sub-texto">Quando um contrato chega ao fim, o órgão prorroga ou abre nova licitação para o mesmo serviço.</p>'
               + nota_da_lista("contratos_nota"))
    if venc:
        out.append(tabela_de(venc, TEXTOS["abrir_contrato"], "Quem atende hoje", "Valor do contrato", "Termina em", ("contrato", "contratos")))
    else:
        out.append(estado_vazio(ctx, "", "Nenhum contrato perto do fim foi encontrado neste recorte.", simples=True))
    out.append("</div>")

    out.append('<div><h3 class="sub-titulo">Atas de registro de preços em vigor</h3><p class="sub-texto">Ata de registro de preços é um preço já licitado que o órgão pode contratar aos poucos. O valor é o teto da ata, não o que foi contratado.</p>'
               + nota_da_lista("atas_nota"))
    if atas:
        out.append(tabela_de(atas, TEXTOS["abrir_ata"], "Fornecedor da ata", "Teto da ata", "Vale até", ("ata", "atas")))
    else:
        out.append(estado_vazio(ctx, "", "Nenhuma ata em vigor foi encontrada neste recorte.", simples=True))
    out.append("</div>")

    if espacos:
        out.append('<div><h3 class="sub-titulo">Espaços abertos no mercado</h3><p class="sub-texto">Situações do recorte que favorecem a entrada de um novo fornecedor.</p><ul class="espacos">')
        for x in espacos:
            out.append('<li class="espaco"><h4>' + e(x.get("titulo")) + ctx.marcas(x.get("fonte")) + "</h4><p>" + e(x.get("texto")) + "</p></li>")
        out.append("</ul></div>")
    return '<div class="empilha">' + "\n".join(out) + "</div>"


def nomes_das_fichas(ctx):
    return [(i, f) for i, f in enumerate([f for f in lista(ctx.dados.get("fichas")) if isinstance(f, dict)], 1)]


def bloco_lacunas(ctx):
    lacs = [l for l in lista(ctx.dados.get("lacunas")) if isinstance(l, dict)]
    if not lacs:
        return ('<div class="aviso aviso--ok">' + ico("ok") + "<p><b>Nada ficou de fora.</b> Todos os dados previstos para este relatório foram levantados.</p></div>")

    def item(i, l):
        ident = ancora("lacuna", l.get("id")) if l.get("id") is not None else "lacuna-n" + str(i)
        return ('<li class="lacuna-item" id="' + ident + '"><span class="lacuna-num" aria-hidden="true">' + str(i) + "</span><h3>" + e(l.get("tema")) + "</h3>"
                + '<div><p class="lacuna-rot">O que falta</p><p class="lacuna-txt">' + e(l.get("o_que_falta") or "Não informado.") + "</p></div>"
                + '<div><p class="lacuna-rot">Como obter</p><p class="lacuna-txt">' + e(l.get("como_obter") or "Caminho ainda não definido.") + "</p></div></li>")

    numerados = list(enumerate(lacs, 1))
    if len(lacs) < AGRUPAR_A_PARTIR_DE:
        return '<ol class="lacunas">' + "".join(item(i, l) for i, l in numerados) + "</ol>"

    # cada lacuna vai para a empresa cuja ficha a cita; citada por nenhuma ou por mais de uma, fica no grupo geral
    fichas = nomes_das_fichas(ctx)
    citam = {}
    for n, f in fichas:
        for lid in ids_citados(f, "lacuna"):
            citam.setdefault(lid, []).append(n)
    grupos = [("Geral", "valem para o recorte todo ou para mais de uma empresa", [])] + [(nome_curto(f) or "Empresa " + str(n), "", []) for n, f in fichas]
    for i, l in numerados:
        donos = citam.get(str(l.get("id")), []) if l.get("id") is not None else []
        grupos[donos[0] if len(donos) == 1 else 0][2].append((i, l))
    out = []
    for titulo, dica, itens in grupos[1:] + grupos[:1]:
        if not itens:
            continue
        temas = []
        for _i, l in itens:
            if txt(l.get("tema")) and txt(l.get("tema")) not in temas:
                temas.append(txt(l.get("tema")))
        resumo = plural(len(itens), "item", "itens") + ": " + encurta("; ".join(temas), 150)
        out.append(dobra(titulo, e(resumo), '<ol class="lacunas">' + "".join(item(i, l) for i, l in itens) + "</ol>", "dobra--grupo", aberto=ctx.expandido))
    return "\n".join(out)


def grupos_de_fontes(ctx, fontes):
    """Separa as fontes em: bases do recorte, leis, uma por empresa e carteira/oportunidades."""
    d = ctx.dados
    geral = set()
    for chave in ("resumo", "ranking", "mercado", "grupo"):
        geral |= ids_citados(d.get(chave), "fonte")
    fichas = nomes_das_fichas(ctx)
    por_ficha = {}
    carteira = ids_citados(d.get("oportunidades"), "fonte")
    for n, f in fichas:
        carteira |= ids_citados(f.get("carteira"), "fonte")
        for fid in ids_citados(dict((k, v) for k, v in f.items() if k != "carteira"), "fonte"):
            por_ficha.setdefault(fid, set()).add(n)
    lei = re.compile(r"^\s*(lei|decreto|instru[cç][aã]o normativa|in |portaria|medida provis[oó]ria|constitui[cç][aã]o|ac[oó]rd[aã]o|s[uú]mula)\b", re.I)
    grupos = {"base": [], "leis": [], "carteira": []}
    for f in fontes:
        fid = str(f.get("id"))
        donos = por_ficha.get(fid, set())
        if lei.match(txt(f.get("nome"))):
            grupos["leis"].append(f)
        elif fid in geral or len(donos) > 1:
            grupos["base"].append(f)
        elif len(donos) == 1:
            grupos.setdefault(("empresa", list(donos)[0]), []).append(f)
        elif fid in carteira:
            grupos["carteira"].append(f)
        else:
            grupos["base"].append(f)
    ordem = [("base", TEXTOS["fontes_grupos"]["base"]), ("leis", TEXTOS["fontes_grupos"]["leis"])]
    ordem += [(("empresa", n), (nome_curto(f) or "Empresa " + str(n), TEXTOS["fontes_grupos"]["empresa"][1])) for n, f in fichas]
    ordem.append(("carteira", TEXTOS["fontes_grupos"]["carteira"]))
    return [(titulo, dica, grupos.get(chave, [])) for chave, (titulo, dica) in ordem if grupos.get(chave)]


def bloco_fontes(ctx):
    fontes = [f for f in lista(ctx.dados.get("fontes")) if isinstance(f, dict)]
    if not fontes:
        return estado_vazio(ctx, "", "Nenhuma fonte foi registrada.", simples=True)

    def item(f):
        u = url_segura(f.get("url"))
        return ('<li class="fonte-item" id="' + ancora("fonte", f.get("id")) + '"><span class="fonte-num">' + e(f.get("id")) + "</span>"
                + '<span class="fonte-nome">' + e(f.get("nome")) + "</span>"
                + '<span class="fonte-data">Consulta em ' + e(fmt_data(f.get("consultado_em"))) + "</span>"
                + ('<a class="fonte-url" href="' + e(u) + '" target="_blank" rel="noopener noreferrer">' + e(u) + "</a>" if u else "")
                + ('<span class="fonte-obs">' + e(f.get("nota")) + "</span>" if txt(f.get("nota")) else "") + "</li>")

    if len(fontes) < AGRUPAR_A_PARTIR_DE:
        return '<ol class="fontes-lista">' + "".join(item(f) for f in fontes) + "</ol>"
    out = []
    for titulo, dica, itens in grupos_de_fontes(ctx, fontes):
        resumo = plural(len(itens), "fonte", "fontes") + ": " + dica
        out.append(dobra(titulo, e(resumo), '<ol class="fontes-lista">' + "".join(item(f) for f in itens) + "</ol>", "dobra--grupo"))
    return "\n".join(out)


def bloco_execucao(ctx):
    """Custo da execução: tempo, modelos e tokens do agente principal e dos subagentes. Sempre recolhido. Sem preço em dinheiro."""
    x = dic(ctx.dados.get("execucao"))
    tot = dic(x.get("totais"))
    modelos = [m for m in lista(x.get("modelos")) if isinstance(m, dict)]
    agentes = [a for a in lista(x.get("agentes")) if isinstance(a, dict)]
    etapas = [t for t in lista(x.get("etapas")) if isinstance(t, dict)]
    campos = (("entrada", "Entrada"), ("saida", "Saída"), ("cache_leitura", "Leitura de cache"), ("cache_escrita", "Gravação de cache"))
    curto = {"Leitura de cache": "|Cache lido", "Gravação de cache": "|Cache gravado"}  # rótulo do cartão no celular

    def tok(v):
        return '<span title="' + fmt_int(v) + ' tokens">' + fmt_qtd_curta(v) + "</span>" if eh_num(v) else nd("não medido")

    def qtd(v):
        return fmt_int(v) if eh_num(v) else nd("não medido")

    corpo, resumo = [], []
    nums = []
    dur = num(x.get("duracao_min"))
    if dur is not None:
        quando = " a ".join(fmt_momento(t) for t in (x.get("inicio"), x.get("fim")) if txt(t))
        nums.append("<div><dt>Tempo de execução</dt><dd>" + fmt_duracao(dur) + ("<small>" + e(quando) + "</small>" if quando else "") + "</dd></div>")
        resumo.append(fmt_duracao(dur))
    if eh_num(tot.get("chamadas")):
        nums.append("<div><dt>Chamadas aos modelos</dt><dd>" + fmt_int(tot.get("chamadas")) + "</dd></div>")
    for campo, rot in campos:
        if eh_num(tot.get(campo)):
            nums.append("<div><dt>" + rot + "</dt><dd>" + tok(tot.get(campo)) + "</dd></div>")
    if nums:
        corpo.append('<dl class="numeros numeros--execucao">' + "".join(nums) + "</dl>")
    corpo.append('<p class="painel-legenda">' + e(TEXTOS["execucao_legenda"]) + "</p>")
    if txt(x.get("nota")):
        corpo.append('<p class="nota">' + e(x.get("nota")) + "</p>")
    if modelos:
        resumo.append(plural(len(modelos), "modelo", "modelos"))
        colunas = [("Modelo", "principal", None), ("Chamadas", "dir", 110)] + [(rot + curto.get(rot, ""), "dir", 150) for _c, rot in campos]
        trs = [(["<strong>" + e(m.get("modelo")) + "</strong>" + ('<span class="menor">' + e(m.get("papel")) + "</span>" if txt(m.get("papel")) else ""),
                 qtd(m.get("chamadas"))] + [tok(m.get(c)) for c, _r in campos], "") for m in modelos]
        corpo.append('<h3 class="sub-titulo sub-titulo--menor">Por modelo</h3>' + tabela(colunas, trs))
    if agentes:
        resumo.append(plural(len(agentes), "agente", "agentes"))
        colunas = [("Agente", "principal", None), ("Chamadas", "dir", 100)] + [(rot + curto.get(rot, ""), "dir", 132) for _c, rot in campos] + [("Tempo", "dir", 104)]
        trs = []
        for a in agentes:
            sub = " · ".join(t for t in [txt(a.get("modelo")), "esforço " + txt(a.get("esforco")) if txt(a.get("esforco")) else ""] if t)
            trs.append((["<strong>" + e(a.get("nome")) + "</strong>" + ('<span class="menor">' + e(sub) + "</span>" if sub else ""), qtd(a.get("chamadas"))]
                        + [tok(a.get(c)) for c, _r in campos] + [fmt_duracao(a.get("duracao_min")) if eh_num(a.get("duracao_min")) else nd("não medido")], ""))
        corpo.append('<h3 class="sub-titulo sub-titulo--menor">Por agente</h3>' + tabela(colunas, trs, LINHAS_VISIVEIS["agentes"], ("agente", "agentes")))
    com_tempo = [t for t in etapas if eh_num(t.get("duracao_min"))]
    if com_tempo:
        maior = max(t.get("duracao_min") for t in com_tempo) or 1.0
        corpo.append('<h3 class="sub-titulo sub-titulo--menor">Tempo por etapa</h3>'
                     + barras_h([(txt(t.get("nome")), t.get("duracao_min") / maior * 100.0, fmt_duracao(t.get("duracao_min"))) for t in com_tempo], "barra--suave"))
    if txt(x.get("custo_nota")):
        corpo.append('<p class="nota">' + e(x.get("custo_nota")) + "</p>")
    total = sum(tot.get(c) for c, _r in campos if eh_num(tot.get(c)))
    if total:
        resumo.append(fmt_qtd_curta(total) + " de tokens, somando entrada, saída e cache")
    return dobra("Tempo, modelos e tokens", e(" · ".join(resumo)), "".join(corpo), "dobra--grupo dobra--claro dobra--fixo", "execucao-detalhe")


def bloco_rodape(ctx):
    m = ctx.meta
    partes = ["<p>" + e(txt(m.get("titulo")) or "Radar de competidores") + " · " + e(m.get("ramo")) + " · " + e(m.get("regiao"))
              + " · gerado em " + e(fmt_data(m.get("gerado_em"))) + ".</p>",
              "<p>Feito só com dados públicos. Os números marcados vêm das fontes listadas acima; estimativas e dados não levantados estão sempre indicados.</p>",
              '<p><a href="#resumo">Voltar ao início</a></p>']
    if m.get("uso") == "interno":
        partes.insert(0, '<p class="rodape-uso">' + selo("neutro", TEXTOS["uso_interno"], "cadeado") + " Este relatório traz dados e estimativas do grupo. Não repassar a terceiros.</p>")
    return "\n".join(partes)


# ---------------------------------------------------------------------------
# Validação
# ---------------------------------------------------------------------------

class Validacao:
    def __init__(self, dados):
        self.erros = []
        self.avisos = []
        self.d = dados
        self.fontes = set()
        self.lacunas = set()
        self.fontes_usadas = set()
        self.url_da_fonte = {}

    def erro(self, caminho, msg):
        self.erros.append((caminho, msg))

    def aviso(self, caminho, msg):
        self.avisos.append((caminho, msg))

    # ---- peças ----
    def lista_em(self, pai, chave, caminho, obrigatoria=False):
        v = pai.get(chave) if isinstance(pai, dict) else None
        if v is None:
            if obrigatoria:
                self.erro(caminho, "lista obrigatória ausente")
            return []
        if not isinstance(v, list):
            self.erro(caminho, "deveria ser uma lista")
            return []
        out = []
        for i, x in enumerate(v):
            out.append((caminho + "[" + str(i) + "]", x))
        return out

    def dicts_em(self, pai, chave, caminho, obrigatoria=False):
        out = []
        for c, x in self.lista_em(pai, chave, caminho, obrigatoria):
            if isinstance(x, dict):
                out.append((c, x))
            else:
                self.erro(c, "deveria ser um objeto com campos")
        return out

    def dict_em(self, pai, chave, caminho):
        v = pai.get(chave) if isinstance(pai, dict) else None
        if v is None:
            return None
        if not isinstance(v, dict):
            self.erro(caminho, "deveria ser um objeto com campos")
            return None
        return v

    def numero(self, obj, campo, caminho, pct=False):
        v = obj.get(campo)
        if v is None:
            return
        if not eh_num(v):
            self.erro(caminho + "." + campo, "deveria ser número ou null (veio " + json.dumps(v, ensure_ascii=False)[:40] + ")")
        elif pct and not (0 <= v <= 100):
            self.aviso(caminho + "." + campo, "percentual fora de 0 a 100: " + str(v))
        elif not pct and v < 0:
            self.aviso(caminho + "." + campo, "valor negativo: " + str(v))

    def data(self, obj, campo, caminho, obrigatoria=False):
        v = obj.get(campo)
        if v is None or v == "":
            if obrigatoria:
                self.erro(caminho + "." + campo, "data obrigatória ausente")
            return
        if ler_data(v) is None or not re.match(r"^\d{4}-\d{2}-\d{2}$", str(v)):
            self.erro(caminho + "." + campo, "data deveria estar como AAAA-MM-DD (veio " + json.dumps(v, ensure_ascii=False)[:30] + ")")

    def link(self, obj, campo, caminho):
        v = obj.get(campo)
        if v is None or v == "":
            return
        if url_segura(v) is None:
            self.erro(caminho + "." + campo, "link deveria começar com http:// ou https://")
        elif "/api/" in str(v).lower():
            self.aviso(caminho + "." + campo, 'link com "/api/": abre dados brutos, não a página que o leitor consegue ler; troque pelo endereço da página')

    def texto(self, obj, campo, caminho):
        v = obj.get(campo)
        if v is not None and not isinstance(v, str):
            self.erro(caminho + "." + campo, "deveria ser um texto (veio " + json.dumps(v, ensure_ascii=False)[:40] + ")")

    def booleano(self, obj, campo, caminho):
        v = obj.get(campo)
        if v is not None and not isinstance(v, bool):
            self.erro(caminho + "." + campo, "deveria ser true ou false")

    def um_de(self, obj, campo, caminho, validos, obrigatorio=True):
        v = obj.get(campo)
        if v is None and not obrigatorio:
            return
        if v not in validos:
            self.erro(caminho + "." + campo, "deveria ser um destes: " + ", ".join('"' + x + '"' for x in validos)
                      + " (veio " + json.dumps(v, ensure_ascii=False)[:40] + ")")

    def momento(self, obj, campo, caminho):
        v = obj.get(campo)
        if v is not None and v != "" and ler_momento(v) is None:
            self.erro(caminho + "." + campo, "data e hora deveriam estar como AAAA-MM-DDTHH:MM (veio " + json.dumps(v, ensure_ascii=False)[:30] + ")")

    def herdadas(self, obj):
        return [i for i in lista(dic(obj).get("fonte")) if str(i) in self.fontes]

    def fonte(self, obj, caminho, exigida=True, herdada=None, o_que="número exibido"):
        """Confere a lista de fontes de um item. Devolve True se há fonte válida."""
        v = obj.get("fonte") if isinstance(obj, dict) else None
        ids = []
        if v is None:
            ids = []
        elif isinstance(v, list):
            ids = v
        else:
            self.erro(caminho + ".fonte", "deveria ser uma lista de ids de fontes, ex.: [1, 4]")
            return False
        ok = False
        for i in ids:
            if str(i) in self.fontes:
                ok = True
                self.fontes_usadas.add(str(i))
            else:
                self.erro(caminho + ".fonte", "id de fonte inexistente: " + json.dumps(i, ensure_ascii=False))
        if not ok and herdada:
            for i in herdada:
                self.fontes_usadas.add(str(i))
            ok = True
        if not ok and exigida:
            self.erro(caminho, o_que + " sem fonte")
        return ok

    def citacao(self, item, caminho):
        pg = item.get("pagina")
        if pg is not None and not (eh_num(pg) or isinstance(pg, str)):
            self.erro(caminho + ".pagina", "deveria ser o número da página")
        if item.get("trecho") is not None and not isinstance(item.get("trecho"), str):
            self.erro(caminho + ".trecho", "deveria ser um texto curto")
        elif isinstance(item.get("trecho"), str) and len(item.get("trecho")) > 300:
            self.aviso(caminho + ".trecho", "trecho longo (mais de 300 letras): use uma citação curta")

    def item_status(self, item, caminho, campos=("valor",), na_ficha=False, exige_fonte=True, herdada=None):
        """Item com status ok | estimativa | lacuna."""
        self.citacao(item, caminho)
        status = item.get("status")
        if status is None:
            status = "ok"
        if status not in STATUS_VALIDOS:
            self.erro(caminho + ".status", 'status deveria ser "ok", "estimativa" ou "lacuna" (veio ' + json.dumps(status, ensure_ascii=False) + ")")
            return
        preenchidos = [c for c in campos if not vazio_valor(item.get(c))]
        if status == "lacuna":
            for c in preenchidos:
                self.erro(caminho + "." + c, 'status "lacuna" com valor preenchido: lacuna nunca leva número')
            if not txt(item.get("nota")) and not txt(item.get("base")):
                self.aviso(caminho, "lacuna sem motivo (campo nota)")
            self.ref_lacuna(item, caminho, na_ficha)
            self.fonte(item, caminho, exigida=False)
        else:
            if not preenchidos:
                self.erro(caminho, 'valor vazio sem status "lacuna": use status "lacuna" e diga o motivo em nota')
            self.fonte(item, caminho, exigida=exige_fonte, herdada=herdada,
                       o_que="estimativa exibida" if status == "estimativa" else "número exibido")

    def ref_lacuna(self, item, caminho, na_ficha=True):
        ref = item.get("lacuna") if isinstance(item, dict) else None
        if ref is None:
            if na_ficha:
                self.aviso(caminho, "item em lacuna sem lacuna correspondente em lacunas[] (falta o campo lacuna com o id)")
        elif str(ref) not in self.lacunas:
            self.erro(caminho + ".lacuna", "id de lacuna inexistente em lacunas[]: " + json.dumps(ref, ensure_ascii=False))

    # ---- seções ----
    def rodar(self):
        d = self.d
        if not isinstance(d, dict):
            self.erro("(raiz)", "o arquivo deveria conter um objeto JSON")
            return self
        self.v_fontes()
        self.v_cpf()
        self.v_lacunas()
        self.v_meta()
        self.v_resumo()
        self.v_ranking()
        self.v_mercado()
        self.v_fichas()
        self.v_grupo()
        self.v_oportunidades()
        self.v_execucao()
        self.v_cnpj_nas_fontes()
        self.v_termos_de_bastidor()
        sobra = sorted(self.fontes - self.fontes_usadas, key=lambda s: (len(s), s))
        if sobra:
            self.aviso("fontes", "fontes listadas mas não usadas em nenhum dado: " + ", ".join(sobra))
        return self

    def v_fontes(self):
        itens = self.dicts_em(self.d, "fontes", "fontes", obrigatoria=True)
        if not itens and "fontes" in self.d:
            self.erro("fontes", "nenhuma fonte listada")
        for c, f in itens:
            fid = f.get("id")
            if fid is None or isinstance(fid, (dict, list, bool)):
                self.erro(c + ".id", "fonte sem id")
                continue
            if str(fid) in self.fontes:
                self.erro(c + ".id", "id de fonte repetido: " + str(fid))
            self.fontes.add(str(fid))
            self.url_da_fonte[str(fid)] = txt(f.get("url"))
            if not txt(f.get("nome")):
                self.erro(c + ".nome", "fonte sem nome")
            if not txt(f.get("url")):
                self.erro(c + ".url", "fonte sem url")
            elif url_segura(f.get("url")) is None:
                self.erro(c + ".url", "url da fonte deveria começar com http:// ou https://")
            if not txt(f.get("consultado_em")):
                self.erro(c + ".consultado_em", "fonte sem data de consulta")
            else:
                self.data(f, "consultado_em", c)

    def v_lacunas(self):
        for c, l in self.dicts_em(self.d, "lacunas", "lacunas"):
            lid = l.get("id")
            if lid is not None:
                if str(lid) in self.lacunas:
                    self.erro(c + ".id", "id de lacuna repetido: " + str(lid))
                self.lacunas.add(str(lid))
            if not txt(l.get("tema")):
                self.erro(c + ".tema", "lacuna sem tema")
            if not txt(l.get("o_que_falta")):
                self.aviso(c + ".o_que_falta", "lacuna sem dizer o que falta")
            if not txt(l.get("como_obter")):
                self.aviso(c + ".como_obter", "lacuna sem caminho para obter")

    def v_meta(self):
        m = self.dict_em(self.d, "meta", "meta")
        if m is None:
            self.erro("meta", "bloco obrigatório ausente")
            return
        if not txt(m.get("ramo")):
            self.erro("meta.ramo", "falta o ramo (ou o nome da empresa, no modo cnpj)")
        if not txt(m.get("regiao")):
            self.aviso("meta.regiao", "região não informada")
        for campo in ("periodo_inicio", "periodo_fim", "gerado_em"):
            self.data(m, campo, "meta", obrigatoria=True)
        if m.get("modo") is not None and m.get("modo") not in TEXTOS["modo"]:
            self.aviso("meta.modo", 'modo deveria ser "ramo" ou "cnpj"; tratado como "ramo"')
        if m.get("filtros") is not None and not isinstance(m.get("filtros"), list):
            self.erro("meta.filtros", "deveria ser uma lista de textos")
        if m.get("uso") is not None and m.get("uso") not in USOS:
            self.erro("meta.uso", 'uso deveria ser "interno" ou "externo"')

    def v_resumo(self):
        r = self.dict_em(self.d, "resumo", "resumo")
        if r is None:
            self.aviso("resumo", "bloco ausente: o resumo sairá vazio")
            return
        inds = self.dicts_em(r, "indicadores", "resumo.indicadores")
        if not 4 <= len(inds) <= 6:
            self.aviso("resumo.indicadores", "esperados de 4 a 6 indicadores (há " + str(len(inds)) + ")")
        for c, i in inds:
            if not txt(i.get("rotulo")):
                self.erro(c + ".rotulo", "indicador sem rótulo")
            self.item_status(i, c)
        achados = self.dicts_em(r, "achados", "resumo.achados")
        if achados and not 3 <= len(achados) <= 6:
            self.aviso("resumo.achados", "esperados de 3 a 6 achados (há " + str(len(achados)) + ")")
        for c, a in achados:
            if a.get("tom") not in TONS_VALIDOS:
                self.aviso(c + ".tom", 'tom deveria ser "alerta", "oportunidade" ou "neutro"; tratado como "neutro"')
            if not txt(a.get("texto")) and not txt(a.get("titulo")):
                self.erro(c, "achado sem título e sem texto")
            self.fonte(a, c, exigida=False)

    def v_ranking(self):
        rk = self.dict_em(self.d, "ranking", "ranking")
        if rk is None:
            self.aviso("ranking", "bloco ausente: o ranking sairá vazio")
            return
        self.numero(rk, "total", "ranking")
        self.fonte(rk, "ranking", exigida=False)
        herdada = [i for i in lista(rk.get("fonte")) if str(i) in self.fontes]
        for c, l in self.dicts_em(rk, "linhas", "ranking.linhas"):
            if not txt(l.get("nome")):
                self.erro(c + ".nome", "linha do ranking sem nome da empresa")
            if not eh_num(l.get("valor")):
                self.erro(c + ".valor", "linha do ranking sem valor numérico")
            for campo in ("valor", "compras"):
                self.numero(l, campo, c)
            for campo in ("participacao_pct", "desconto_pct"):
                self.numero(l, campo, c, pct=True)
            self.data(l, "ultima_vitoria", c)
            self.texto(l, "nota", c)
            if l.get("grupo") is not None and not isinstance(l.get("grupo"), bool):
                self.erro(c + ".grupo", "deveria ser true ou false")
            if l.get("ufs") is not None and not (isinstance(l.get("ufs"), list) and all(isinstance(u, str) for u in l.get("ufs"))):
                self.erro(c + ".ufs", 'deveria ser uma lista de siglas de estado, ex.: ["SP", "RJ"]')
            self.fonte(l, c, herdada=herdada)

    def v_mercado(self):
        m = self.dict_em(self.d, "mercado", "mercado")
        if m is None:
            self.aviso("mercado", "bloco ausente: a seção de mercado sairá vazia")
            return
        tem = False
        for c, x in self.dicts_em(m, "compradores", "mercado.compradores"):
            tem = True
            self.numero(x, "valor", c)
            self.numero(x, "compras", c)
            self.numero(x, "participacao_principal_pct", c, pct=True)
            self.texto(x, "unidade", c)
            self.texto(x, "uf", c)
        for c, x in self.dicts_em(m, "modalidades", "mercado.modalidades"):
            tem = True
            self.numero(x, "valor", c)
            self.numero(x, "compras", c)
        desc = self.dict_em(m, "descontos", "mercado.descontos")
        if desc is not None:
            tem = True
            self.numero(desc, "mediana_pct", "mercado.descontos", pct=True)
            self.numero(desc, "maximo_pct", "mercado.descontos", pct=True)
            for c, x in self.dicts_em(desc, "faixas", "mercado.descontos.faixas"):
                self.numero(x, "compras", c)
        for c, x in self.dicts_em(m, "mensal", "mercado.mensal"):
            tem = True
            if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", txt(x.get("mes"))):
                self.erro(c + ".mes", "mês deveria estar como AAAA-MM")
            self.numero(x, "valor", c)
            self.numero(x, "compras", c)
        self.fonte(m, "mercado", exigida=tem, o_que="números do mercado exibidos")
        est = self.dict_em(m, "estados", "mercado.estados")
        if est is not None:
            ce = "mercado.estados"
            self.texto(est, "nota", ce)
            self.texto(est, "outros_nota", ce)
            linhas = self.dicts_em(est, "linhas", ce + ".linhas")
            outros = self.dicts_em(est, "outros", ce + ".outros")
            if len(linhas) > 5:
                self.aviso(ce + ".linhas", "mais de 5 estados detalhados (há " + str(len(linhas)) + "): os demais cabem em outros[]")
            for c, x in linhas + outros:
                self.texto(x, "uf", c)
                self.texto(x, "nome", c)
                if not txt(x.get("uf")) and not txt(x.get("nome")):
                    self.erro(c, "estado sem sigla (uf) e sem nome")
                for campo in ("valor", "compras", "empresas"):
                    self.numero(x, campo, c)
                for campo in ("participacao_pct", "concentracao_top5_pct", "desconto_mediano_pct"):
                    self.numero(x, campo, c, pct=True)
                for cm, mz in self.dicts_em(x, "maiores", c + ".maiores"):
                    if not txt(mz.get("nome")):
                        self.erro(cm + ".nome", "empresa sem nome")
                    self.numero(mz, "valor", cm)
                    self.numero(mz, "compras", cm)
                    self.numero(mz, "participacao_pct", cm, pct=True)
                    self.booleano(mz, "grupo", cm)
            self.fonte(est, ce, exigida=bool(linhas) or bool(outros), herdada=self.herdadas(m), o_que="números por estado exibidos")

    def v_fichas(self):
        fichas = self.dicts_em(self.d, "fichas", "fichas")
        if not fichas:
            self.aviso("fichas", "nenhuma ficha: a seção sairá como não levantada")
        if len(fichas) > 5:
            self.aviso("fichas", "mais de 5 fichas (há " + str(len(fichas)) + ")")
        rk = dic(self.d.get("ranking"))
        fontes_rk = {}
        for l in lista(rk.get("linhas")):
            if isinstance(l, dict) and txt(l.get("cnpj")):
                fontes_rk[txt(l.get("cnpj"))] = [i for i in fontes_da_linha(l, rk) if str(i) in self.fontes]
        for c, f in fichas:
            if not txt(f.get("nome")):
                self.erro(c + ".nome", "ficha sem nome da empresa")
            self.texto(f, "nome_curto", c)
            for campo in ("valor", "compras", "pos"):
                self.numero(f, campo, c)
            self.numero(f, "participacao_pct", c, pct=True)
            if eh_num(f.get("valor")) or eh_num(f.get("compras")):
                self.fonte(f, c, herdada=fontes_rk.get(txt(f.get("cnpj"))), o_que="números do topo da ficha exibidos")

            ident = self.dict_em(f, "identidade", c + ".identidade")
            if ident is not None:
                for ci, it in self.dicts_em(ident, "itens", c + ".identidade.itens"):
                    self.item_status(it, ci, na_ficha=True)
                self.texto(ident, "socios_nota", c + ".identidade")
                for cs_, sc in self.dicts_em(ident, "socios", c + ".identidade.socios"):
                    if not txt(sc.get("nome")):
                        self.erro(cs_ + ".nome", "sócio sem nome")
                    for campo in ("nome", "tipo", "papel", "documento", "faixa_etaria"):
                        self.texto(sc, campo, cs_)
                    if sc.get("tipo") is not None and sc.get("tipo") not in TIPOS_DE_SOCIO:
                        self.aviso(cs_ + ".tipo", 'tipo de sócio fora do esperado ("Pessoa física" ou "Empresa"): ' + json.dumps(sc.get("tipo"), ensure_ascii=False)[:40])
                    self.data(sc, "desde", cs_)
                    doc = txt(sc.get("documento"))
                    if sc.get("tipo") != "Empresa" and "*" not in doc and len(so_digitos(doc)) == 11:
                        self.aviso(cs_ + ".documento", "CPF completo: a Receita publica o CPF de sócio com parte oculta (***.123.456-**); confira antes de exibir")
                    est_ = sc.get("estado")
                    if est_ is not None and not isinstance(est_, dict):
                        self.erro(cs_ + ".estado", 'deveria ser um objeto: {"valor": "DF", "status": "ok"} ou {"valor": null, "status": "lacuna", "nota": ..., "lacuna": id}')
                    elif isinstance(est_, dict):
                        self.um_de(est_, "status", cs_ + ".estado", ("ok", "lacuna"), obrigatorio=False)
                        self.texto(est_, "valor", cs_ + ".estado")
                        self.texto(est_, "nota", cs_ + ".estado")
                        if est_.get("status") == "lacuna":
                            if not vazio_valor(est_.get("valor")):
                                self.erro(cs_ + ".estado.valor", 'status "lacuna" com valor preenchido: lacuna nunca leva valor')
                            self.ref_lacuna(est_, cs_ + ".estado")
                        elif vazio_valor(est_.get("valor")):
                            self.erro(cs_ + ".estado", 'estado vazio sem status "lacuna": use status "lacuna" e diga o motivo em nota')
                    self.fonte(sc, cs_, o_que="sócio exibido")
                s = self.dict_em(ident, "sancoes", c + ".identidade.sancoes")
                if s is None:
                    self.aviso(c + ".identidade.sancoes", "sem informação de punições: aparecerá como não levantado")
                else:
                    cs = c + ".identidade.sancoes"
                    if s.get("situacao") not in SANCOES:
                        self.erro(cs + ".situacao", 'situacao deveria ser "nenhuma", "ha" ou "nao_verificado"')
                    elif s.get("situacao") == "nao_verificado":
                        self.ref_lacuna(s, cs)
                        self.fonte(s, cs, exigida=False)
                    else:
                        self.fonte(s, cs, o_que="situação de punições exibida")

            atu = self.dict_em(f, "atuacao", c + ".atuacao")
            if atu is not None:
                self.v_atuacao(atu, c + ".atuacao")

            p = self.dict_em(f, "presenca", c + ".presenca")
            if p is not None:
                cp = c + ".presenca"
                self.numero(p, "brasil_valor", cp)
                self.numero(p, "brasil_compras", cp)
                ufs = self.dicts_em(p, "ufs", cp + ".ufs")
                for cu, u in ufs:
                    self.numero(u, "valor", cu)
                for campo in ("orgaos_recorrentes", "outros_servicos"):
                    self.lista_em(p, campo, cp + "." + campo)
                maiores = self.dicts_em(p, "maiores_compras", cp + ".maiores_compras")
                for cm, x in maiores:
                    self.numero(x, "valor", cm)
                    self.link(x, "link", cm)
                    self.fonte(x, cm, exigida=False)
                self.fonte(p, cp, exigida=bool(ufs) or bool(maiores) or eh_num(p.get("brasil_valor")) or eh_num(p.get("brasil_compras")))

            ofertas = self.dicts_em(f, "ofertas", c + ".ofertas")
            if not ofertas:
                self.erro(c + ".ofertas", "ficha sem ofertas: cada ficha precisa de 1 a 3 compras destrinchadas")
            elif len(ofertas) > 3:
                self.aviso(c + ".ofertas", "mais de 3 ofertas (há " + str(len(ofertas)) + ")")
            for co, o in ofertas:
                self.v_oferta(o, co)

            cart = f.get("carteira")
            cc = c + ".carteira"
            if cart is None:
                self.aviso(cc, "bloco essencial ausente: aparecerá como não levantado, sem motivo")
            elif not isinstance(cart, dict):
                self.erro(cc, "deveria ser um objeto com campos")
            elif cart.get("status") == "lacuna":
                self.v_bloco_lacuna(cart, cc, ("vigentes", "valor_vigente", "vencem_12m", "do_ramo", "contratos"))
            else:
                for campo in ("vigentes", "valor_vigente", "vencem_12m", "do_ramo"):
                    self.numero(cart, campo, cc)
                self.fonte(cart, cc, exigida=False)
                herdada = [i for i in lista(cart.get("fonte")) if str(i) in self.fontes]
                contratos = self.dicts_em(cart, "contratos", cc + ".contratos")
                if not contratos and not any(eh_num(cart.get(k)) for k in ("vigentes", "valor_vigente", "vencem_12m", "do_ramo")):
                    self.ref_lacuna(cart, cc)
                    if not txt(cart.get("nota")):
                        self.aviso(cc, "carteira vazia sem motivo (campo nota)")
                if not herdada and any(eh_num(cart.get(k)) for k in ("vigentes", "valor_vigente", "vencem_12m", "do_ramo")):
                    self.erro(cc, "números da carteira exibidos sem fonte")
                for ck, k in contratos:
                    for campo in ("valor", "aditivos", "empenhado", "pago", "faturado"):
                        self.numero(k, campo, ck)
                    self.data(k, "inicio", ck)
                    self.data(k, "fim", ck)
                    self.data(k, "ultima_fatura", ck)
                    if eh_num(k.get("valor")) and k.get("valor") > 0:
                        for campo in ("faturado", "empenhado", "pago"):
                            if eh_num(k.get(campo)) and k.get(campo) > k.get("valor") * 1.05:
                                self.aviso(ck + "." + campo, campo + " maior que o valor do contrato (" + fmt_pct(k.get(campo) / k.get("valor") * 100.0, 0)
                                           + "): confira se valor já inclui os aditivos")
                    self.link(k, "link", ck)
                    self.fonte(k, ck, herdada=herdada)

            pr = self.dict_em(f, "preco", c + ".preco")
            if pr is not None:
                linhas = self.dicts_em(pr, "linhas", c + ".preco.linhas")
                for cl, l in linhas:
                    self.numero(l, "compras", cl)
                    self.numero(l, "desconto_mediano_pct", cl, pct=True)
                self.fonte(pr, c + ".preco", exigida=bool(linhas))

            cf = self.dict_em(f, "confronto", c + ".confronto")
            if cf is not None:
                self.item_status(cf, c + ".confronto", campos=("texto",), na_ficha=True)

            lt = self.dict_em(f, "leitura", c + ".leitura")
            if lt is not None:
                for campo in ("fortes", "fracos", "como_competir"):
                    self.lista_em(lt, campo, c + ".leitura." + campo)

    def v_atuacao(self, a, c):
        """Atuação da empresa no período: indicadores, estados, mês a mês e disputas."""
        self.texto(a, "periodo", c)
        self.texto(a, "disputas_nota", c)
        self.fonte(a, c, exigida=False)
        herdada = self.herdadas(a)
        for ci, it in self.dicts_em(a, "indicadores", c + ".indicadores"):
            if not txt(it.get("rotulo")):
                self.erro(ci + ".rotulo", "indicador sem rótulo")
            self.item_status(it, ci, na_ficha=True, herdada=herdada)
        com_numero = False
        for ci, x in self.dicts_em(a, "estados", c + ".estados"):
            com_numero = True
            self.texto(x, "uf", ci)
            self.texto(x, "nome", ci)
            if not txt(x.get("uf")) and not txt(x.get("nome")):
                self.erro(ci, "estado sem sigla (uf) e sem nome")
            for campo in ("vitorias", "valor", "contratos_vigentes"):
                self.numero(x, campo, ci)
        for ci, x in self.dicts_em(a, "por_mes", c + ".por_mes"):
            com_numero = True
            if not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", txt(x.get("mes"))):
                self.erro(ci + ".mes", "mês deveria estar como AAAA-MM")
            self.numero(x, "vitorias", ci)
            self.numero(x, "valor", ci)
        if com_numero and not herdada:
            self.erro(c, "estados e meses da atuação exibidos sem fonte (campo fonte da atuação)")
        for ci, x in self.dicts_em(a, "disputas", c + ".disputas"):
            if not txt(x.get("compra")):
                self.erro(ci + ".compra", "disputa sem identificação da compra")
            for campo in ("compra", "orgao", "uf", "posicao", "vencedor", "nota"):
                self.texto(x, campo, ci)
            self.um_de(x, "resultado", ci, RESULTADOS_ATUACAO)
            self.numero(x, "preco", ci)
            self.data(x, "data", ci)
            self.link(x, "link", ci)
            self.fonte(x, ci, herdada=herdada, o_que="disputa exibida")

    def v_disputa(self, d, c, fontes_da_oferta):
        """Como foram as outras propostas de uma compra."""
        self.um_de(d, "status", c, STATUS_DISPUTA)
        self.texto(d, "resumo", c)
        self.texto(d, "nota", c)
        if d.get("status") == "lacuna":
            self.v_bloco_lacuna(d, c, ("participantes", "planilhas", "eventos"))
            self.fonte(d, c, exigida=False)
            return
        self.fonte(d, c, exigida=False)
        herdada = self.herdadas(d) or fontes_da_oferta
        part = self.dicts_em(d, "participantes", c + ".participantes")
        plan = self.dicts_em(d, "planilhas", c + ".planilhas")
        evs = self.dicts_em(d, "eventos", c + ".eventos")
        if not part and not plan and not evs:
            self.aviso(c, 'disputa sem participantes, planilhas nem eventos: use status "lacuna" e diga o motivo em nota')
        alvos = 0
        for ci, x in part:
            if not txt(x.get("empresa")):
                self.erro(ci + ".empresa", "participante sem nome da empresa")
            for campo in ("empresa", "cnpj", "porte", "motivo"):
                self.texto(x, campo, ci)
            for campo in ("pos", "proposta", "lance_final", "pct_estimado"):
                self.numero(x, campo, ci)
            self.um_de(x, "situacao", ci, SITUACOES_PROPOSTA)
            self.booleano(x, "grupo", ci)
            self.booleano(x, "alvo", ci)
            alvos += 1 if x.get("alvo") is True else 0
            self.citacao(x, ci)
            self.fonte(x, ci, herdada=herdada, o_que="proposta exibida")
        if alvos > 1:
            self.aviso(c + ".participantes", "mais de um participante marcado como alvo (a empresa da ficha)")
        for ci, x in plan:
            if not txt(x.get("empresa")):
                self.erro(ci + ".empresa", "planilha sem nome da empresa")
            self.texto(x, "o_que_mostra", ci)
            for cj, it in self.dicts_em(x, "itens", ci + ".itens"):
                if not txt(it.get("rotulo")):
                    self.erro(cj + ".rotulo", "item da planilha sem rótulo")
            self.link(x, "link", ci)
            self.citacao(x, ci)
            self.fonte(x, ci, herdada=herdada, o_que="planilha de concorrente exibida")
        for ci, x in evs:
            if not txt(x.get("texto")):
                self.erro(ci + ".texto", "evento sem texto")
            self.data(x, "data", ci)
            self.fonte(x, ci, herdada=herdada, o_que="evento da disputa exibido")

    def v_bloco_lacuna(self, bloco, caminho, campos):
        """Bloco inteiro declarado como lacuna: {"status": "lacuna", "nota": ..., "lacuna": id}."""
        for campo in campos:
            v = bloco.get(campo)
            if not (v is None or v == [] or v == ""):
                self.erro(caminho + "." + campo, 'status "lacuna" com valor preenchido: lacuna nunca leva número')
        if not txt(bloco.get("nota")):
            self.aviso(caminho, "lacuna sem motivo (campo nota)")
        self.ref_lacuna(bloco, caminho)

    def v_oferta(self, o, c):
        if not txt(o.get("compra")):
            self.erro(c + ".compra", "oferta sem identificação da compra")
        for campo in ("estimado", "vencedor"):
            self.numero(o, campo, c)
        self.numero(o, "desconto_pct", c, pct=True)
        self.numero(o, "prazo_meses", c)
        if eh_num(o.get("prazo_meses")) and o.get("prazo_meses") == 0:
            self.aviso(c + ".prazo_meses", "prazo zero: o valor por ano não será mostrado")
        self.data(o, "data", c)
        self.link(o, "link", c)
        self.texto(o, "uf", c)
        if o.get("disputa") is not None and not isinstance(o.get("disputa"), dict):
            self.erro(c + ".disputa", "deveria ser um objeto com campos")
        elif isinstance(o.get("disputa"), dict):
            self.v_disputa(o.get("disputa"), c + ".disputa", self.herdadas(o))
        if o.get("registro_de_precos") is not None and not isinstance(o.get("registro_de_precos"), bool):
            self.erro(c + ".registro_de_precos", "deveria ser true ou false")
        self.fonte(o, c, exigida=any(eh_num(o.get(k)) for k in ("estimado", "vencedor", "desconto_pct")), o_que="preços da oferta exibidos")

        k = o.get("contrato")
        if k is not None and not isinstance(k, dict):
            self.erro(c + ".contrato", "deveria ser um objeto com campos")
        elif isinstance(k, dict):
            ck = c + ".contrato"
            for campo in ("valor_inicial", "valor_atual", "aditivos"):
                self.numero(k, campo, ck)
            self.data(k, "inicio", ck)
            self.data(k, "fim", ck)
            self.link(k, "link", ck)
            herdada = [i for i in lista(o.get("fonte")) if str(i) in self.fontes]
            self.fonte(k, ck, exigida=any(eh_num(k.get(x)) for x in ("valor_inicial", "valor_atual", "aditivos")) or bool(k.get("fim")),
                       herdada=herdada, o_que="dados do contrato exibidos")

        for essencial in BLOCOS_ESSENCIAIS:
            if o.get(essencial) is None:
                self.aviso(c + "." + essencial, "bloco essencial ausente: aparecerá como não levantado, sem motivo")
            elif not isinstance(o.get(essencial), dict):
                self.erro(c + "." + essencial, "deveria ser um objeto com campos")

        ex = o.get("exequibilidade")
        if isinstance(ex, dict):
            ce = c + ".exequibilidade"
            if ex.get("status") == "lacuna":
                self.v_bloco_lacuna(ex, ce, ("preco_pct_do_estimado", "itens", "limites"))
            else:
                sit = ex.get("situacao")
                if sit not in SITUACOES_EXEQ:
                    self.erro(ce + ".situacao", 'situacao deveria ser "acima", "zona_de_atencao", "abaixo" ou "sem_estimado"')
                self.numero(ex, "preco_pct_do_estimado", ce)
                if sit == "sem_estimado":
                    if eh_num(ex.get("preco_pct_do_estimado")):
                        self.erro(ce + ".preco_pct_do_estimado", 'situacao "sem_estimado" com percentual preenchido')
                    self.ref_lacuna(ex, ce)
                elif sit in SITUACOES_EXEQ and not eh_num(ex.get("preco_pct_do_estimado")) and not (eh_num(o.get("estimado")) and o.get("estimado") and eh_num(o.get("vencedor"))):
                    self.erro(ce, "sem preco_pct_do_estimado e sem estimado/vencedor para calcular a régua")
                lims = self.dicts_em(ex, "limites", ce + ".limites")
                for cl, l in lims:
                    if not eh_num(l.get("pct")):
                        self.erro(cl + ".pct", "linha da régua sem percentual numérico")
                    elif not 0 < l.get("pct") < 100:
                        self.aviso(cl + ".pct", "linha da régua fora de 0 a 100: não será desenhada")
                    if not txt(l.get("explicacao")):
                        self.aviso(cl + ".explicacao", "linha da régua sem explicação")
                if sit in ("acima", "zona_de_atencao", "abaixo") and not lims:
                    self.aviso(ce + ".limites", "régua sem as linhas da lei")
                for ci, it in self.dicts_em(ex, "itens", ce + ".itens"):
                    self.item_status(it, ci, na_ficha=True)

        cu = o.get("custo")
        if isinstance(cu, dict):
            cc = c + ".custo"
            if cu.get("status") == "lacuna":
                self.v_bloco_lacuna(cu, cc, ("composicao", "postos", "parametros"))
            else:
                disp = cu.get("disponibilidade")
                self.citacao(cu, cc)
                self.fonte(cu, cc, exigida=False)
                if disp not in DISPONIBILIDADES:
                    self.erro(cc + ".disponibilidade", 'disponibilidade deveria ser "planilha", "parcial" ou "so_preco"')
                comp = self.dicts_em(cu, "composicao", cc + ".composicao")
                soma = 0.0
                for ci, it in comp:
                    if not txt(it.get("rubrica")):
                        self.erro(ci + ".rubrica", "parte do custo sem nome")
                    self.numero(it, "valor", ci)
                    self.numero(it, "pct", ci, pct=True)
                    self.item_status(it, ci, campos=("valor", "pct"), na_ficha=True)
                    if eh_num(it.get("pct")) and it.get("status") != "lacuna":
                        soma += it.get("pct")
                if soma > 100.5:
                    self.aviso(cc + ".composicao", "as partes somam mais de 100% (" + fmt_num(soma, 1) + "%): a barra será ajustada")
                postos = self.dicts_em(cu, "postos", cc + ".postos")
                for ci, it in postos:
                    self.numero(it, "quantidade", ci)
                    self.numero(it, "salario", ci)
                    self.numero(it, "preco_posto", ci)
                    self.citacao(it, ci)
                    self.fonte(it, ci, o_que="posto de trabalho exibido")
                params = self.dicts_em(cu, "parametros", cc + ".parametros")
                for ci, it in params:
                    self.item_status(it, ci, na_ficha=True)
                    if it.get("destaque") is not None and not isinstance(it.get("destaque"), bool):
                        self.erro(ci + ".destaque", "deveria ser true ou false")
                if disp == "so_preco":
                    if any((it.get("status") or "ok") != "lacuna" for _c, it in comp):
                        self.aviso(cc, 'disponibilidade "so_preco" mas há partes do custo com número')
                    if not comp and not postos and not params:
                        self.ref_lacuna(cu, cc)
                        if not txt(cu.get("nota")):
                            self.aviso(cc, "custo sem dados e sem motivo (campo nota)")

        mg = o.get("margem")
        if isinstance(mg, dict):
            cm = c + ".margem"
            status = mg.get("status")
            faixa = mg.get("faixa")
            if mg.get("base_interna") is not None and not isinstance(mg.get("base_interna"), bool):
                self.erro(cm + ".base_interna", "deveria ser true ou false")
            elif mg.get("base_interna") is True and dic(self.d.get("meta")).get("uso") == "externo":
                self.erro(cm + ".base_interna", 'relatório de uso "externo" não pode trazer margem calculada com a base de custos do grupo')
            if status not in ("estimativa", "lacuna"):
                if not vazio_valor(faixa):
                    self.erro(cm + ".status", 'margem com faixa precisa de status "estimativa"')
                else:
                    self.erro(cm + ".status", 'status da margem deveria ser "estimativa" ou "lacuna"')
            elif status == "estimativa":
                if vazio_valor(faixa):
                    self.erro(cm + ".faixa", 'margem com status "estimativa" sem faixa')
                if not txt(mg.get("base")):
                    self.aviso(cm + ".base", "estimativa de margem sem dizer como foi calculada")
                self.fonte(mg, cm, o_que="estimativa de margem exibida")
            else:
                if not vazio_valor(faixa):
                    self.erro(cm + ".faixa", 'status "lacuna" com valor preenchido: lacuna nunca leva número')
                if not txt(mg.get("base")) and not txt(mg.get("nota")):
                    self.aviso(cm, "lacuna sem motivo (campo base)")
                self.ref_lacuna(mg, cm)
                self.fonte(mg, cm, exigida=False)

    def v_grupo(self):
        g = self.dict_em(self.d, "grupo", "grupo")
        if g is None:
            self.aviso("grupo", "bloco ausente: a seção sairá sem empresas do grupo")
            return
        emp = self.dicts_em(g, "empresas", "grupo.empresas")
        for c, x in emp:
            for campo in ("pos", "valor", "compras"):
                self.numero(x, campo, c)
        disp = self.dicts_em(g, "disputas", "grupo.disputas")
        self.fonte(g, "grupo", exigida=bool(emp) or bool(disp), o_que="dados das empresas do grupo exibidos")

    def v_oportunidades(self):
        o = self.dict_em(self.d, "oportunidades", "oportunidades")
        if o is None:
            self.aviso("oportunidades", "bloco ausente: a seção sairá vazia")
            return
        self.texto(o, "contratos_nota", "oportunidades")
        self.texto(o, "atas_nota", "oportunidades")
        for chave in ("contratos_vencendo", "atas"):
            for c, x in self.dicts_em(o, chave, "oportunidades." + chave):
                self.texto(x, "tipo", c)
                self.texto(x, "uf", c)
                self.numero(x, "valor", c)
                self.data(x, "fim", c)
                self.link(x, "link", c)
                self.fonte(x, c)
        for c, x in self.dicts_em(o, "espacos", "oportunidades.espacos"):
            if not self.fonte(x, c, exigida=False):
                self.aviso(c, "espaço de mercado sem fonte")

    def v_execucao(self):
        """Custo da execução: tempo, modelos e tokens. Só números de contagem; não há preço em dinheiro."""
        x = self.dict_em(self.d, "execucao", "execucao")
        if x is None:
            return
        campos = ("chamadas", "entrada", "saida", "cache_leitura", "cache_escrita")
        self.texto(x, "nota", "execucao")
        self.texto(x, "custo_nota", "execucao")
        self.momento(x, "inicio", "execucao")
        self.momento(x, "fim", "execucao")
        self.numero(x, "duracao_min", "execucao")
        tot = self.dict_em(x, "totais", "execucao.totais")
        if tot is not None:
            for campo in campos:
                self.numero(tot, campo, "execucao.totais")
        for c, m in self.dicts_em(x, "modelos", "execucao.modelos"):
            if not txt(m.get("modelo")):
                self.erro(c + ".modelo", "linha sem o nome do modelo")
            self.texto(m, "papel", c)
            for campo in campos:
                self.numero(m, campo, c)
        for c, a in self.dicts_em(x, "agentes", "execucao.agentes"):
            if not txt(a.get("nome")):
                self.erro(c + ".nome", "agente sem nome")
            for campo in ("modelo", "esforco"):
                self.texto(a, campo, c)
            for campo in campos + ("duracao_min",):
                self.numero(a, campo, c)
        for c, t in self.dicts_em(x, "etapas", "execucao.etapas"):
            if not txt(t.get("nome")):
                self.erro(c + ".nome", "etapa sem nome")
            self.numero(t, "duracao_min", c)
        if not (tot or x.get("modelos") or x.get("agentes") or x.get("etapas") or eh_num(x.get("duracao_min"))):
            self.aviso("execucao", "bloco sem números: a seção sairá só com a legenda")

    def v_cpf(self):
        """CPF nunca vai para o relatório: nem com pontos, nem 11 dígitos seguidos com dígito verificador (nome de MEI)."""
        for caminho in dados_pessoais.varrer_cpf(self.d):
            self.erro(caminho.strip("/").replace("/", "."), "tem um CPF: tire do texto (CNPJ e número dentro de endereço não contam)")

    def v_cnpj_nas_fontes(self):
        """Fonte cuja URL traz o CNPJ de uma empresa, citada na ficha de outra: quase sempre é fonte trocada."""
        d = self.d
        conhecidos = set()
        for bloco, chave in ((d.get("fichas"), None), (dic(d.get("ranking")).get("linhas"), None), (dic(d.get("grupo")).get("empresas"), None)):
            for x in lista(bloco):
                if isinstance(x, dict) and len(so_digitos(x.get("cnpj"))) == 14:
                    conhecidos.add(so_digitos(x.get("cnpj")))
        for i, f in enumerate(lista(d.get("fichas"))):
            if not isinstance(f, dict) or len(so_digitos(f.get("cnpj"))) != 14:
                continue
            proprio = so_digitos(f.get("cnpj"))
            sem_disputa = dict(f)
            sem_disputa["ofertas"] = [dict((k, v) for k, v in o.items() if k != "disputa") if isinstance(o, dict) else o for o in lista(f.get("ofertas"))]
            for fid in sorted(ids_citados(sem_disputa, "fonte"), key=lambda x: (len(x), x)):
                url = self.url_da_fonte.get(fid, "")
                na_url = set(re.findall(r"(?<!\d)\d{14}(?!\d)", url))
                na_url |= set(so_digitos(m) for m in re.findall(r"\d{2}\.\d{3}\.\d{3}(?:/|%2[Ff])\d{4}-\d{2}", url))
                if not na_url or proprio in na_url:
                    continue
                consulta_de_empresa = re.search(r"cnpj|fornecedor", url, re.I) is not None
                alheios = sorted(c for c in na_url if c in conhecidos or consulta_de_empresa)
                if alheios:
                    self.aviso("fichas[" + str(i) + "]", "cita a fonte " + fid + ", cuja URL traz o CNPJ " + ", ".join(alheios)
                               + ", que não é o desta empresa (" + proprio + "): confira se a fonte é a certa ou use um endereço sem CNPJ")

    def v_termos_de_bastidor(self):
        """Texto exibido com palavra de bastidor da coleta (API, JSON, captcha...): o leitor não é da área."""
        padroes = []
        for t in TERMOS_DE_BASTIDOR:
            if t.isdigit():
                padrao = r"(?<![\w/$-])(?<!\d[.,])(?<!R\$ )(?<!R\$\u00a0)" + t + r"(?![\w/%-]|[.,]\d)"
            elif len(t) <= 4:
                padrao = r"(?<![^\W_])" + re.escape(t) + r"(?![^\W_])"
            else:
                padrao = re.escape(t)
            padroes.append((t, re.compile(padrao, re.I)))

        def anda(o, caminho):
            if isinstance(o, dict):
                for k, v in o.items():
                    if k not in CAMPOS_NAO_EXIBIDOS:
                        anda(v, caminho + "." + str(k) if caminho else str(k))
            elif isinstance(o, list):
                for n, v in enumerate(o):
                    anda(v, caminho + "[" + str(n) + "]")
            elif isinstance(o, str):
                achados = [t for t, r in padroes if r.search(o)]
                if achados:
                    self.aviso(caminho, "texto exibido com termo de bastidor (" + ", ".join(achados) + "): diga o mesmo em palavras do leitor")

        anda(dict((k, v) for k, v in self.d.items() if k != "execucao"), "")


def validar(dados):
    return Validacao(dados).rodar()


# ---------------------------------------------------------------------------
# Montagem
# ---------------------------------------------------------------------------

def preencher_modelo(modelo, valores, condicoes):
    """Encaixa os blocos no modelo. Uma passada só: texto dos dados nunca é reinterpretado."""
    def condicional(m):
        return m.group(2) if condicoes.get(m.group(1)) else ""

    # o comentário de instruções do modelo não vai para o relatório
    modelo = re.sub(r"<!--\s*MODELO FIXO.*?-->\s*", "", modelo, count=1, flags=re.S)
    modelo = re.sub(r"<!--SE:([A-Z_0-9]+)-->(.*?)<!--FIM:\1-->", condicional, modelo, flags=re.S)
    faltando = set()

    def troca(m):
        nome = m.group(1)
        if nome not in valores:
            faltando.add(nome)
            return ""
        return valores[nome]

    saida = re.sub(r"\{\{([A-Z_0-9]+)\}\}", troca, modelo)
    if faltando:
        raise ValueError("o modelo pede marcadores que o script não conhece: " + ", ".join(sorted(faltando)))
    return saida


def montar(dados, modelo, expandido=False, outra_versao=None):
    """Monta a página. expandido=True abre os blocos; outra_versao é o nome do arquivo da outra versão (vira link no topo)."""
    ctx = Contexto(dados)
    ctx.expandido = bool(expandido)
    ctx.outra_versao = outra_versao
    m = ctx.meta
    fichas = [f for f in lista(dados.get("fichas")) if isinstance(f, dict)]
    n = len(fichas)
    if m.get("modo") == "cnpj" and n <= 1:
        titulo_fichas = "A empresa em detalhe"
        rotulo_fichas = "A empresa"
        texto_fichas = "O cartão traz o essencial e a leitura; o detalhe de cada parte (identidade, ofertas, carteira, preço) abre com um clique."
        texto_fichas_exp = "O cartão traz o essencial e a leitura; abaixo dele vem o detalhe de cada parte (identidade, ofertas, carteira, preço)."
    elif n == 1:
        titulo_fichas = "A maior empresa, em detalhe"
        rotulo_fichas = "A maior"
        texto_fichas = "O cartão traz o essencial e a leitura; o detalhe de cada parte (identidade, ofertas, carteira, preço) abre com um clique."
        texto_fichas_exp = "O cartão traz o essencial e a leitura; abaixo dele vem o detalhe de cada parte (identidade, ofertas, carteira, preço)."
    else:
        qtd = str(n) if n else "5"
        titulo_fichas = "Os " + qtd + " maiores, um a um"
        rotulo_fichas = "Os " + qtd + " maiores"
        texto_fichas = "Primeiro, as empresas lado a lado. Depois, um cartão por empresa com o essencial e a leitura; o detalhe de cada parte abre com um clique."
        texto_fichas_exp = "Primeiro, as empresas lado a lado. Depois, um cartão por empresa com o essencial, a leitura e o detalhe de cada parte."
    n_lac = len([l for l in lista(dados.get("lacunas")) if isinstance(l, dict)])
    partes_titulo = [txt(m.get("titulo")) or "Radar de competidores", txt(m.get("ramo")), txt(m.get("regiao"))]
    valores = {
        "TITULO_PAGINA": e(" · ".join(p for p in partes_titulo if p)),
        "CAPA": bloco_capa(ctx),
        "ROTULO_FICHAS_INDICE": e(rotulo_fichas),
        "CONTA_LACUNAS": '<span class="indice-conta">' + str(n_lac) + "</span>" if n_lac else "",
        "RESUMO": bloco_resumo(ctx),
        "RANKING": bloco_ranking(ctx),
        "MERCADO": bloco_mercado(ctx),
        "TITULO_FICHAS": e(titulo_fichas),
        "TEXTO_FICHAS": e(texto_fichas_exp if ctx.expandido else texto_fichas),
        "CLASSE_PAGINA": "versao-expandida" if ctx.expandido else "versao-recolhida",
        "EXECUCAO": bloco_execucao(ctx) if isinstance(dados.get("execucao"), dict) else "",
        "FICHAS": bloco_fichas(ctx),
        "GRUPO": bloco_grupo(ctx),
        "OPORTUNIDADES": bloco_oportunidades(ctx),
        "LACUNAS": bloco_lacunas(ctx),
        "FONTES": bloco_fontes(ctx),
        "RODAPE": bloco_rodape(ctx),
    }
    return preencher_modelo(modelo, valores, {"USO_INTERNO": m.get("uso") == "interno", "EXECUCAO": bool(valores["EXECUCAO"])})


# ---------------------------------------------------------------------------
# Linha de comando
# ---------------------------------------------------------------------------

def imprimir_validacao(v, arquivo):
    for caminho, msg in v.erros:
        print("ERRO   " + caminho + ": " + msg)
    for caminho, msg in v.avisos:
        print("AVISO  " + caminho + ": " + msg)
    print(str(arquivo) + ": " + plural(len(v.erros), "erro", "erros") + ", " + plural(len(v.avisos), "aviso", "avisos") + ".")


def main(argv=None):
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Monta o relatório Radar de competidores a partir de um dados.json.")
    ap.add_argument("dados", help="arquivo dados.json no formato do contrato")
    ap.add_argument("saida", nargs="?", help="arquivo HTML a escrever")
    ap.add_argument("--validar", action="store_true", help="só confere os dados, sem escrever o HTML")
    ap.add_argument("--modelo", default=str(MODELO_PADRAO), help="modelo HTML (padrão: assets/modelo-relatorio.html)")
    ap.add_argument("--expandido", action="store_true",
                    help="gera o relatório com os blocos abertos; fontes, legendas e custo da execução continuam recolhidos")
    ap.add_argument("--versoes", action="store_true",
                    help="gera as duas versões: SAIDA (recolhida) e SAIDA-expandido, cada uma com link para a outra")
    args = ap.parse_args(argv)

    if not args.validar and not args.saida:
        ap.error("informe o arquivo de saída ou use --validar")

    caminho_dados = Path(args.dados)
    try:
        with open(caminho_dados, encoding="utf-8-sig") as fh:
            dados = json.load(fh)
    except OSError as ex:
        print("ERRO   não foi possível abrir " + str(caminho_dados) + ": " + str(ex.strerror or ex), file=sys.stderr)
        return 2
    except ValueError as ex:
        print("ERRO   " + str(caminho_dados) + " não é um JSON válido: " + str(ex), file=sys.stderr)
        return 2

    v = validar(dados)
    imprimir_validacao(v, caminho_dados)
    if v.erros:
        if not args.validar:
            print("Relatório não montado: corrija os erros acima.", file=sys.stderr)
        return 1
    if args.validar:
        return 0

    caminho_modelo = Path(args.modelo)
    try:
        with open(caminho_modelo, encoding="utf-8") as fh:
            modelo = fh.read()
    except OSError as ex:
        print("ERRO   não foi possível abrir o modelo " + str(caminho_modelo) + ": " + str(ex.strerror or ex), file=sys.stderr)
        return 2
    caminho_saida = Path(args.saida)
    if args.versoes:
        outra = caminho_saida.with_name(caminho_saida.stem + "-expandido" + (caminho_saida.suffix or ".html"))
        saidas = [(caminho_saida, False, outra.name), (outra, True, caminho_saida.name)]
    else:
        saidas = [(caminho_saida, args.expandido, None)]
    for caminho, expandido, outra_versao in saidas:
        try:
            pagina = montar(dados, modelo, expandido=expandido, outra_versao=outra_versao)
        except ValueError as ex:
            print("ERRO   " + str(ex), file=sys.stderr)
            return 2
        try:
            if caminho.parent and not caminho.parent.exists():
                caminho.parent.mkdir(parents=True, exist_ok=True)
            with open(caminho, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(pagina)
        except OSError as ex:
            print("ERRO   não foi possível escrever " + str(caminho) + ": " + str(ex.strerror or ex), file=sys.stderr)
            return 2
        print("Relatório escrito em " + str(caminho) + " (" + fmt_int(len(pagina.encode("utf-8")) / 1024) + " KB"
              + (", versão expandida" if expandido else "") + ").")
    return 0


if __name__ == "__main__":
    sys.exit(main())
