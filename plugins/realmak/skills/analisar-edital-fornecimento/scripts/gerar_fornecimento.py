#!/usr/bin/env python3
"""Gera analise-fornecimento.html (e analise-fornecimento.xlsx quando openpyxl existir) a partir de JSON.

Uso:
    python3 gerar_fornecimento.py dados-fornecimento.json pasta_de_saida

Saídas na pasta:
    - analise-fornecimento.html (autocontido, layout fixo do modelo, com links de fontes do CRM)
    - analise-fornecimento.xlsx (a partir de assets/modelo-analise-fornecimento.xlsx, quando openpyxl estiver disponível)

Requer Python 3.10+. O HTML usa só biblioteca padrão.
"""

from __future__ import annotations

import html as _html
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

PASTA_SKILL = Path(__file__).resolve().parents[1]
MODELO_XLSX = PASTA_SKILL / "assets" / "modelo-analise-fornecimento.xlsx"
SCRIPTS_MANUTENCAO = PASTA_SKILL.parent / "analisar-edital-manutencao" / "scripts"

if str(SCRIPTS_MANUTENCAO) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_MANUTENCAO))

import fontes  # noqa: E402
from relatorio import encontrar_marcadores_html  # noqa: E402

CONCLUSOES_MAP = {
    "atende": ("Atende", "atende"),
    "atende com condicoes": ("Atende com condições", "condicoes"),
    "atende com condições": ("Atende com condições", "condicoes"),
    "com_ressalvas": ("Atende com condições", "condicoes"),
    "nao atende": ("Não atende", "nao"),
    "não atende": ("Não atende", "nao"),
    "nao": ("Não atende", "nao"),
    "sim": ("Atende", "atende"),
}

CONDICOES_PADRAO = [
    "Vigência da ata ou do contrato",
    "Quantidade mínima por pedido",
    "Adesão de outros órgãos (carona)",
    "Cota reservada ou exclusividade para ME/EPP",
    "Margem de preferência",
    "Prazo de pagamento",
    "Reajuste",
    "Garantia contratual",
    "Multa por atraso na entrega",
    "Outras penalidades",
    "Troca de marca ou modelo durante a execução",
    "Subcontratação",
]

CSS = """  :root{--ink:#1f2937;--muted:#6b7280;--line:#d1d5db;--head:#1f3864;--soft:#f3f4f6}
  *{box-sizing:border-box}
  body{margin:0;background:#e5e7eb;color:var(--ink);font:14px/1.55 -apple-system,"Segoe UI",Arial,sans-serif}
  .page{max-width:1000px;margin:24px auto;background:#fff;padding:40px 48px;box-shadow:0 1px 4px rgba(0,0,0,.15)}
  h1{font-size:22px;margin:0 0 4px;color:var(--head)}
  h2{font-size:17px;margin:36px 0 10px;padding-bottom:6px;border-bottom:2px solid var(--head);color:var(--head)}
  h3{font-size:14px;margin:22px 0 8px}
  p{margin:8px 0}
  .sub{color:var(--muted);margin:0 0 20px}
  table{width:100%;border-collapse:collapse;margin:8px 0 14px;font-size:13px}
  th,td{border:1px solid var(--line);padding:6px 8px;text-align:left;vertical-align:top}
  th{background:var(--head);color:#fff;font-weight:600}
  table.kv th{background:var(--soft);color:var(--ink);width:260px}
  tr.total td{font-weight:700;background:var(--soft)}
  .rec{display:inline-block;padding:10px 18px;border-radius:6px;font-size:16px;font-weight:700;color:#fff;margin:6px 0 10px}
  .rec.atende{background:#15803d}
  .rec.condicoes{background:#b45309}
  .rec.nao{background:#b91c1c}
  .cards{display:flex;gap:12px;flex-wrap:wrap;margin:12px 0}
  .card{flex:1;min-width:160px;border:1px solid var(--line);border-radius:6px;padding:10px 14px}
  .card b{display:block;font-size:20px;color:var(--head)}
  .card span{color:var(--muted);font-size:12px}
  .risco-alto{color:#b91c1c;font-weight:700}
  .risco-medio{color:#b45309;font-weight:700}
  .risco-baixo{color:#15803d;font-weight:700}
  .legenda{font-size:12px;color:var(--muted)}
  @media print{
    body{background:#fff}
    .page{box-shadow:none;margin:0;padding:0;max-width:none}
    h2{break-after:avoid}
    tr{break-inside:avoid}
    @page{size:A4;margin:16mm}
  }"""


def _esc(valor: Any) -> str:
    if valor is None:
        return "—"
    texto = str(valor).strip()
    return _html.escape(texto) if texto else "—"


def _num(valor: Any) -> float | None:
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    if isinstance(valor, str):
        limpo = valor.strip().replace("R$", "").replace(" ", "")
        if not limpo:
            return None
        if "," in limpo and "." in limpo:
            limpo = limpo.replace(".", "").replace(",", ".")
        elif "," in limpo:
            limpo = limpo.replace(",", ".")
        try:
            return float(limpo)
        except ValueError:
            return None
    return None


def _moeda(valor: float | None) -> str:
    if valor is None:
        return "—"
    formatado = f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatado}"


def _qtd_str(valor: Any) -> str:
    n = _num(valor)
    if n is None:
        return _esc(valor)
    if n.is_integer():
        return f"{int(n):,}".replace(",", ".")
    return f"{n:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _classe_risco(texto: Any) -> str:
    t = str(texto or "").strip().lower()
    if t.startswith(("alto", "alta", "não", "nao")):
        return "risco-alto"
    if t.startswith(("baixo", "baixa", "sim")):
        return "risco-baixo"
    return "risco-medio"


def _normalizar_conclusao(valor: Any) -> tuple[str, str]:
    bruto = str(valor or "").strip()
    chave = bruto.lower()
    if chave in CONCLUSOES_MAP:
        return CONCLUSOES_MAP[chave]
    if "não" in chave or "nao" in chave or "invi" in chave:
        return ("Não atende", "nao")
    if "condi" in chave or "ressalv" in chave:
        return ("Atende com condições", "condicoes")
    if "atende" in chave:
        return ("Atende", "atende")
    return ("Atende com condições", "condicoes")


def _link_seguro(url: Any, rotulo: Any) -> str:
    u = str(url or "").strip()
    r = _esc(rotulo or u)
    if u:
        partes = urlsplit(u)
        if partes.scheme in ("http", "https") and partes.netloc:
            href = _html.escape(u, quote=True)
            return f'<a href="{href}" target="_blank" rel="noopener noreferrer">{r}</a>'
    return r


def validar(dados: Any) -> None:
    if not isinstance(dados, dict):
        raise ValueError("dados: esperado um objeto JSON.")
    ident = dados.get("ident")
    if not isinstance(ident, dict):
        raise ValueError("ident: esperado um objeto com orgao, edital e objeto.")
    for campo in ("orgao", "objeto"):
        if not isinstance(ident.get(campo), str) or not ident[campo].strip():
            raise ValueError(f"ident.{campo}: obrigatório (texto não vazio).")
    if not isinstance(dados.get("conclusao"), str) or not dados["conclusao"].strip():
        raise ValueError("conclusao: obrigatória ('Atende', 'Atende com condições' ou 'Não atende').")
    if not isinstance(dados.get("justificativa"), str) or not dados["justificativa"].strip():
        raise ValueError("justificativa: obrigatória (texto não vazio).")
    for lista in ("itens", "cotacoes_online", "exigencias", "entregas", "condicoes_comerciais", "pendencias", "documentos"):
        if lista in dados and not isinstance(dados[lista], list):
            raise ValueError(f"{lista}: esperado uma lista.")


def _resumo_itens(itens: list[dict[str, Any]]) -> tuple[int, int, int, int, float]:
    total_est = 0.0
    sim = nao = confirmar = 0
    for it in itens:
        qtd = _num(it.get("quantidade")) or 0.0
        unit = _num(it.get("valor_unitario"))
        tot = _num(it.get("valor_total"))
        if tot is None and unit is not None:
            tot = qtd * unit
        if tot is not None:
            total_est += tot
        at = str(it.get("atendemos") or "A confirmar").strip().lower()
        if at == "sim":
            sim += 1
        elif at in ("não", "nao"):
            nao += 1
        else:
            confirmar += 1
    return len(itens), sim, nao, confirmar, total_est


def construir_html(dados: dict[str, Any], rota: str = "") -> str:
    ident = dados["ident"]
    orgao = str(ident.get("orgao") or "").strip()
    edital_proc = str(ident.get("edital") or ident.get("modalidade") or "").strip()
    subtitulo = f"{orgao} · {edital_proc}" if edital_proc else orgao
    rotulo_rec, classe_rec = _normalizar_conclusao(dados["conclusao"])

    itens: list[dict[str, Any]] = dados.get("itens") or []
    n_itens, n_sim, _n_nao, n_conf, total_est = _resumo_itens(itens)
    valor_est_exibir = _num(ident.get("valor_estimado"))
    if valor_est_exibir is None and total_est > 0:
        valor_est_exibir = total_est

    condicoes = dados.get("condicoes") or []
    condicoes_html = (
        "".join(f"<li>{_esc(c)}</li>" for c in condicoes)
        if condicoes
        else "<li>Nenhuma</li>"
    )

    riscos = dados.get("riscos") or []
    if riscos:
        riscos_rows = "".join(
            f"<tr><td>{_esc(r.get('ponto'))}</td><td>{_esc(r.get('referencia'))}</td>"
            f"<td>{_esc(r.get('motivo'))}</td><td>{_esc(r.get('medida'))}</td></tr>"
            for r in riscos
        )
    else:
        riscos_rows = '<tr><td colspan="4">Não se aplica — nenhum risco crítico registrado.</td></tr>'

    decisoes = dados.get("decisoes") or []
    decisoes_html = (
        "".join(f"<li>{_esc(d)}</li>" for d in decisoes)
        if decisoes
        else "<li>Nenhuma decisão pendente registrada.</li>"
    )

    if itens:
        itens_rows = []
        for it in itens:
            qtd = _num(it.get("quantidade"))
            unit = _num(it.get("valor_unitario"))
            tot = _num(it.get("valor_total"))
            if tot is None and qtd is not None and unit is not None:
                tot = qtd * unit
            atend = str(it.get("atendemos") or "A confirmar").strip() or "A confirmar"
            itens_rows.append(
                f"<tr><td>{_esc(it.get('lote', '—'))}</td><td>{_esc(it.get('item'))}</td>"
                f"<td>{_esc(it.get('descricao'))}</td><td>{_esc(it.get('especificacao_restritiva'))}</td>"
                f"<td>{_esc(it.get('marca_referencia'))}</td><td>{_esc(it.get('unidade'))}</td>"
                f"<td>{_qtd_str(it.get('quantidade'))}</td><td>{_moeda(unit)}</td>"
                f"<td>{_moeda(tot)}</td><td class=\"{_classe_risco(atend)}\">{_esc(atend)}</td>"
                f"<td>{_esc(it.get('fonte'))}</td></tr>"
            )
        itens_rows.append(
            f'<tr class="total"><td colspan="8">Total estimado</td><td>{_moeda(valor_est_exibir)}</td><td></td><td></td></tr>'
        )
        itens_html = "".join(itens_rows)
    else:
        itens_html = '<tr><td colspan="11">Não se aplica — nenhum item lançado.</td></tr>'

    cotacoes: list[dict[str, Any]] = dados.get("cotacoes_online") or []
    if cotacoes:
        cot_rows = []
        qtd_por_item = {str(it.get("item")): _num(it.get("quantidade")) or 0.0 for it in itens}
        menor_por_item: dict[str, float] = {}
        for c in cotacoes:
            chave_it = str(c.get("item") or "")
            pu = _num(c.get("preco_unit"))
            if pu is not None and (chave_it not in menor_por_item or pu < menor_por_item[chave_it]):
                menor_por_item[chave_it] = pu
            cot_rows.append(
                f"<tr><td>{_esc(c.get('lote', '—'))}</td><td>{_esc(c.get('item'))}</td>"
                f"<td>{_esc(c.get('produto') or c.get('descricao'))}</td><td>{_esc(c.get('vendedor') or c.get('fornecedor'))}</td>"
                f"<td>{_moeda(pu)}</td><td>{_esc(c.get('unidade'))}</td>"
                f"<td>{_esc(c.get('condicao') or c.get('observacao'))}</td><td>{_esc(c.get('data'))}</td>"
                f"<td>{_link_seguro(c.get('link'), c.get('vendedor') or c.get('fornecedor') or 'Oferta')}</td></tr>"
            )
        custo_total = sum(preco * qtd_por_item.get(item_k, 1.0) for item_k, preco in menor_por_item.items())
        cot_rows.append(
            f'<tr class="total"><td colspan="4">Custo de compra dos itens com preço (preço × quantidade)</td>'
            f"<td>{_moeda(custo_total if menor_por_item else None)}</td>"
            f'<td colspan="4">{len(menor_por_item)} de {n_itens} itens com preço</td></tr>'
        )
        cot_html = "".join(cot_rows)
    else:
        cot_html = '<tr><td colspan="9">Sem ofertas online confirmadas nesta rodada; ver pendências.</td></tr>'

    exigencias = dados.get("exigencias") or []
    if exigencias:
        exig_html = "".join(
            f"<tr><td>{_esc(e.get('id'))}</td><td>{_esc(e.get('tipo'))}</td><td>{_esc(e.get('exigencia'))}</td>"
            f"<td>{_esc(e.get('itens'))}</td><td>{_esc(e.get('fonte'))}</td><td>{_esc(e.get('quando'))}</td>"
            f"<td>{_esc(e.get('prazo'))}</td><td class=\"{_classe_risco(e.get('risco'))}\">{_esc(e.get('risco'))}</td>"
            f"<td>{_esc(e.get('pendencia'))}</td></tr>"
            for e in exigencias
        )
    else:
        exig_html = '<tr><td colspan="9">Não se aplica — nenhuma exigência técnica específica registrada.</td></tr>'

    entregas = dados.get("entregas") or []
    if entregas:
        ent_html = "".join(
            f"<tr><td>{_esc(e.get('local'))}</td><td>{_esc(e.get('cidade_uf'))}</td><td>{_esc(e.get('itens'))}</td>"
            f"<td>{_esc(e.get('prazo_dias'))}</td><td>{_esc(e.get('conta_de'))}</td><td>{_esc(e.get('parcelada'))}</td>"
            f"<td>{_esc(e.get('frete_descarga'))}</td><td>{_esc(e.get('instalacao'))}</td>"
            f"<td>{_esc(e.get('recebimento'))}</td><td>{_esc(e.get('fonte'))}</td></tr>"
            for e in entregas
        )
    else:
        ent_html = '<tr><td colspan="10">Não se aplica — nenhum local de entrega informado.</td></tr>'

    cond_com = dados.get("condicoes_comerciais") or []
    if cond_com:
        cond_com_html = "".join(
            f"<tr><td>{_esc(c.get('condicao'))}</td><td>{_esc(c.get('texto'))}</td>"
            f"<td>{_esc(c.get('fonte'))}</td><td class=\"{_classe_risco(c.get('risco'))}\">{_esc(c.get('risco'))}</td></tr>"
            for c in cond_com
        )
    else:
        cond_com_html = "".join(
            f"<tr><td>{_esc(nome)}</td><td>Não informado / ver edital</td><td>—</td><td>—</td></tr>"
            for nome in CONDICOES_PADRAO
        )

    pendencias = dados.get("pendencias") or []
    if pendencias:
        pend_html = "".join(
            f"<tr><td>{_esc(p.get('id'))}</td><td>{_esc(p.get('tipo'))}</td><td>{_esc(p.get('descricao'))}</td>"
            f"<td>{_esc(p.get('fonte'))}</td><td>{_esc(p.get('impacto'))}</td><td>{_esc(p.get('acao'))}</td>"
            f"<td>{_esc(p.get('prazo'))}</td></tr>"
            for p in pendencias
        )
    else:
        pend_html = '<tr><td colspan="7">Nenhuma pendência registrada.</td></tr>'

    documentos = dados.get("documentos") or []
    if documentos:
        doc_html = "".join(
            f"<tr><td>{_esc(d.get('id'))}</td><td>{_esc(d.get('arquivo'))}</td>"
            f"<td>{_esc(d.get('tipo'))}</td><td>{_esc(d.get('versao_data'))}</td></tr>"
            for d in documentos
        )
    else:
        doc_html = '<tr><td colspan="4">Nenhum documento listado.</td></tr>'

    nota_itens = (
        f"<p class=\"legenda\">{_esc(dados.get('nota_itens'))}</p>"
        if dados.get("nota_itens")
        else ""
    )

    empresa_row = (
        f'\n  <tr><th>Empresa avaliada</th><td>{_esc(ident.get("empresa"))}</td></tr>'
        if str(ident.get("empresa") or "").strip()
        else ""
    )

    pagina = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Análise de fornecimento: {_esc(subtitulo)}</title>
<style>
{CSS}
</style>
</head>
<body>
<div class="page">

<h1>Análise de fornecimento</h1>
<p class="sub">{_esc(subtitulo)}</p>

<table class="kv">
  <tr><th>Órgão / unidade</th><td>{_esc(ident.get("orgao"))}</td></tr>
  <tr><th>Edital e processo</th><td>{_esc(edital_proc)}</td></tr>
  <tr><th>Objeto</th><td>{_esc(ident.get("objeto"))}</td></tr>
  <tr><th>Critério de julgamento</th><td>{_esc(ident.get("criterio"))}</td></tr>
  <tr><th>Registro de preços</th><td>{_esc(ident.get("registro_precos"))}</td></tr>
  <tr><th>Data desta análise</th><td>{_esc(ident.get("data"))}</td></tr>{empresa_row}
</table>
<p class="legenda">Prazos do certame, habilitação jurídica, fiscal e econômica, declarações e impugnação estão na análise geral do edital, não aqui.</p>

<h2>1. Conclusão de atendimento ao objeto</h2>

<div class="rec {classe_rec}">{_esc(rotulo_rec)}</div>
<p>{_esc(dados.get("justificativa"))}</p>

<div class="cards">
  <div class="card"><b>{n_itens}</b><span>Itens do edital</span></div>
  <div class="card"><b>{n_sim}</b><span>Itens que atendemos</span></div>
  <div class="card"><b>{n_conf}</b><span>Itens a confirmar</span></div>
  <div class="card"><b>{_moeda(valor_est_exibir)}</b><span>Valor estimado total</span></div>
</div>

<h3>Condições para atender</h3>
<ul>{condicoes_html}</ul>

<h3>Pontos de maior risco</h3>
<table>
  <tr><th>Ponto</th><th>Exigência ou item</th><th>Por que é risco</th><th>Como reduzir</th></tr>
  {riscos_rows}
</table>

<h3>Pontos para a analista decidir</h3>
<ul>{decisoes_html}</ul>

<h2>2. Itens</h2>
<table>
  <tr><th>Lote</th><th>Item</th><th>Descrição</th><th>Especificação que restringe</th><th>Marca ou modelo de referência</th><th>Unidade</th><th>Quantidade</th><th>Valor unitário estimado</th><th>Valor total estimado</th><th>Atendemos?</th><th>Fonte</th></tr>
  {itens_html}
</table>
{nota_itens}

<h3>Preço online por item</h3>
<table>
  <tr><th>Lote</th><th>Item</th><th>Produto pesquisado</th><th>Vendedor</th><th>Preço unitário</th><th>Unidade de venda</th><th>Condição comercial</th><th>Data</th><th>Link da oferta</th></tr>
  {cot_html}
</table>

<h2>3. Exigências técnicas do objeto</h2>
<table>
  <tr><th>ID</th><th>Tipo</th><th>Exigência</th><th>Itens ou lotes</th><th>Fonte</th><th>Quando é exigida</th><th>Prazo</th><th>Risco</th><th>Pendência</th></tr>
  {exig_html}
</table>

<h2>4. Entrega</h2>
<table>
  <tr><th>Local</th><th>Cidade / UF</th><th>Itens ou lotes</th><th>Prazo (dias)</th><th>Conta a partir de</th><th>Parcelada?</th><th>Frete e descarga</th><th>Instalação, montagem ou treinamento</th><th>Recebimento</th><th>Fonte</th></tr>
  {ent_html}
</table>

<h2>5. Condições comerciais</h2>
<table>
  <tr><th>Condição</th><th>O que o edital diz</th><th>Fonte</th><th>Risco</th></tr>
  {cond_com_html}
</table>

<h2>6. Pendências</h2>
<table>
  <tr><th>ID</th><th>Tipo</th><th>Descrição</th><th>Fonte</th><th>Impacto</th><th>Ação sugerida</th><th>Prazo</th></tr>
  {pend_html}
</table>

<h2>7. Documentos analisados</h2>
<table>
  <tr><th>ID</th><th>Arquivo</th><th>Tipo de documento</th><th>Versão ou data</th></tr>
  {doc_html}
</table>

</div>
</body>
</html>
"""
    return fontes.vincular_html(pagina, rota) if rota else pagina


def gerar_xlsx(dados: dict[str, Any], destino: Path) -> bool:
    try:
        import openpyxl  # noqa: PLC0415
    except ImportError:
        return False
    if not MODELO_XLSX.is_file():
        return False

    wb = openpyxl.load_workbook(MODELO_XLSX)
    ident = dados["ident"]
    rotulo_rec, _ = _normalizar_conclusao(dados["conclusao"])

    ws_res = wb["Resumo"]
    ws_res["B2"] = ident.get("orgao") or ""
    ws_res["B3"] = ident.get("edital") or ident.get("modalidade") or ""
    ws_res["B4"] = ident.get("objeto") or ""
    ws_res["B5"] = ident.get("criterio") or ""
    ws_res["B6"] = ident.get("registro_precos") or ""
    ws_res["B7"] = ident.get("data") or ""
    ws_res["B10"] = rotulo_rec
    ws_res["B11"] = dados.get("justificativa") or ""
    for idx, cond in enumerate((dados.get("condicoes") or [])[:6], start=20):
        ws_res.cell(idx, 1, str(cond))

    ws_doc = wb["Documentos"]
    for idx, d in enumerate(dados.get("documentos") or [], start=2):
        ws_doc.cell(idx, 1, d.get("id") or f"D-{idx - 1:02d}")
        ws_doc.cell(idx, 2, d.get("arquivo") or "")
        ws_doc.cell(idx, 3, d.get("tipo") or "")
        ws_doc.cell(idx, 4, d.get("versao_data") or "")

    ws_it = wb["Itens"]
    for idx, it in enumerate(dados.get("itens") or [], start=2):
        ws_it.cell(idx, 1, it.get("lote") or "")
        ws_it.cell(idx, 2, it.get("item") or "")
        ws_it.cell(idx, 3, it.get("descricao") or "")
        ws_it.cell(idx, 4, it.get("especificacao_restritiva") or "—")
        ws_it.cell(idx, 5, it.get("marca_referencia") or "—")
        ws_it.cell(idx, 6, it.get("unidade") or "")
        qtd = _num(it.get("quantidade"))
        unit = _num(it.get("valor_unitario"))
        if qtd is not None:
            ws_it.cell(idx, 7, qtd)
        if unit is not None:
            ws_it.cell(idx, 8, unit)
        # Coluna 9 (I) preserva a fórmula do modelo (=IF(COUNT(G2,H2)=2,G2*H2,0)).
        ws_it.cell(idx, 10, it.get("catmat") or "")
        ws_it.cell(idx, 11, it.get("fonte") or "")
        ws_it.cell(idx, 12, it.get("atendemos") or "A confirmar")

    if dados.get("cotacoes_online"):
        pos_itens = wb.sheetnames.index("Itens") + 1
        ws_cot = wb.create_sheet("Preço online", pos_itens)
        ws_cot.append([
            "Lote", "Item", "Produto pesquisado", "Vendedor", "Preço unitário",
            "Unidade de venda", "Condição comercial", "Data", "Link da oferta",
        ])
        for c in dados["cotacoes_online"]:
            pu = _num(c.get("preco_unit"))
            ws_cot.append([
                c.get("lote") or "",
                c.get("item") or "",
                c.get("produto") or c.get("descricao") or "",
                c.get("vendedor") or c.get("fornecedor") or "",
                pu if pu is not None else "",
                c.get("unidade") or "",
                c.get("condicao") or c.get("observacao") or "",
                c.get("data") or "",
                c.get("link") or "",
            ])
            link = str(c.get("link") or "").strip()
            if link.startswith(("http://", "https://")):
                ws_cot.cell(ws_cot.max_row, 9).hyperlink = link

    ws_ex = wb["Exigências técnicas"]
    for idx, e in enumerate(dados.get("exigencias") or [], start=2):
        ws_ex.cell(idx, 1, e.get("id") or f"E-{idx - 1:02d}")
        ws_ex.cell(idx, 2, e.get("tipo") or "")
        ws_ex.cell(idx, 3, e.get("exigencia") or "")
        ws_ex.cell(idx, 4, e.get("itens") or "")
        ws_ex.cell(idx, 5, e.get("documento_id") or e.get("fonte") or "")
        ws_ex.cell(idx, 6, e.get("fonte") or "")
        ws_ex.cell(idx, 7, e.get("quando") or "")
        ws_ex.cell(idx, 8, e.get("prazo") or "")
        ws_ex.cell(idx, 9, e.get("risco") or "")
        ws_ex.cell(idx, 10, e.get("pendencia") or "—")

    ws_ent = wb["Entrega"]
    for idx, e in enumerate(dados.get("entregas") or [], start=2):
        ws_ent.cell(idx, 1, e.get("local") or "")
        ws_ent.cell(idx, 2, e.get("cidade_uf") or "")
        ws_ent.cell(idx, 3, e.get("itens") or "")
        ws_ent.cell(idx, 4, e.get("prazo_dias") if e.get("prazo_dias") is not None else "")
        ws_ent.cell(idx, 5, e.get("conta_de") or "")
        ws_ent.cell(idx, 6, e.get("parcelada") or "")
        ws_ent.cell(idx, 7, e.get("frete_descarga") or "")
        ws_ent.cell(idx, 8, e.get("instalacao") or "—")
        ws_ent.cell(idx, 9, e.get("recebimento") or "")
        ws_ent.cell(idx, 10, e.get("fonte") or "")

    ws_cc = wb["Condições comerciais"]
    linhas_modelo = {str(ws_cc.cell(r, 1).value or "").strip().lower(): r for r in range(2, ws_cc.max_row + 1)}
    proxima = max(linhas_modelo.values(), default=1) + 1
    for c in dados.get("condicoes_comerciais") or []:
        nome = str(c.get("condicao") or "").strip()
        if not nome:
            continue
        row = linhas_modelo.get(nome.lower())
        if row is None:
            row = proxima
            proxima += 1
            ws_cc.cell(row, 1, nome)
        ws_cc.cell(row, 2, c.get("texto") or "")
        ws_cc.cell(row, 3, c.get("fonte") or "")
        ws_cc.cell(row, 4, c.get("risco") or "")

    ws_pen = wb["Pendências"]
    for idx, p in enumerate(dados.get("pendencias") or [], start=2):
        ws_pen.cell(idx, 1, p.get("id") or f"P-{idx - 1:02d}")
        ws_pen.cell(idx, 2, p.get("tipo") or "")
        ws_pen.cell(idx, 3, p.get("descricao") or "")
        ws_pen.cell(idx, 4, p.get("fonte") or "")
        ws_pen.cell(idx, 5, p.get("impacto") or "")
        ws_pen.cell(idx, 6, p.get("acao") or "")
        ws_pen.cell(idx, 7, p.get("prazo") or "")

    wb.save(destino)
    return destino.is_file()


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    try:
        dados = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        validar(dados)
    except (OSError, ValueError) as exc:
        print(f"Dados de fornecimento inválidos: {exc}", file=sys.stderr)
        return 2

    saida = Path(argv[2])
    rota = fontes.contexto(saida)
    html_texto = construir_html(dados, rota=rota)
    colchetes = re.findall(r"\[[A-ZÁÉÍÓÚÂÊÔÃÕÇ /|_-]{3,}\]", html_texto)
    if colchetes:
        print(f"Erro: placeholders não preenchidos no HTML: {', '.join(sorted(set(colchetes)))}", file=sys.stderr)
        return 2
    marcadores = encontrar_marcadores_html(html_texto)
    if marcadores:
        print(f"Erro: marcadores não preenchidos no HTML: {', '.join(marcadores)}", file=sys.stderr)
        return 2

    saida.mkdir(parents=True, exist_ok=True)
    arq_html = saida / "analise-fornecimento.html"
    arq_html.write_text(html_texto, encoding="utf-8")
    arq_xlsx = saida / "analise-fornecimento.xlsx"
    xlsx_ok = gerar_xlsx(dados, arq_xlsx)

    n_itens, n_sim, _, n_conf, total_est = _resumo_itens(dados.get("itens") or [])
    n_cot = len(dados.get("cotacoes_online") or [])
    print(f"itens: {n_itens} (atendemos {n_sim}, a confirmar {n_conf}) · total estimado {_moeda(total_est if total_est else None)} · cotações {n_cot}")
    print(f"html: {arq_html}")
    print("xlsx: " + (str(arq_xlsx) if xlsx_ok else "não gerado (openpyxl indisponível ou modelo ausente)"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
