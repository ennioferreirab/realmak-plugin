"""Conteúdo das 14 abas da planilha de proposta e exequibilidade, a partir de `dados.json`.

`montar(dados)` devolve `(abas, nomes)`. «nome» dentro de uma fórmula vira o endereço da célula ou do intervalo.
Cada aba abre com a resposta (linha 2), as contas acompanham o lance, e o que se preenche fica em amarelo.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xl_base import Aba, E, L  # noqa: E402

NOMES_ABAS = [
    "Resumo Executivo", "Proposta Comercial", "Itens do Edital", "Premissas", "Tempo Parque e Carga", "Custos MO",
    "Custos Operacionais", "BDI e Preço", "Exequibilidade", "Obrigações e SLA", "Peças Preventiva", "Equipamentos",
    "Fontes", "Checks",
]
ORIGENS = dict(e="edital", b="base de custos", g="parâmetro do grupo", n="anotação de Ennio", a="análise", s="estimativa",
               c="cotado", p="a confirmar")
TIPOS_LINHA = ("Equipamento", "Rotina", "Serviço", "Corretiva", "Início")
VISITAS = {"mensal": "m", "bimestral": "m", "trimestral": "m", "quadrimestral": "m", "semestral": "s", "anual": "a"}
SITUACAO_TEMA = {"igual": "✓ igual", "diverge": "✕ diverge", "só um fala": "! só um fala", "nenhum fala": "! nenhum fala"}
RISCO = {"Alto": "✕ alto", "Médio": "! médio", "Baixo": "✓ baixo"}
PADRAO_PARAMETROS = {
    "preventiva.mensal_min": 25, "preventiva.semestral_min": 55, "preventiva.anual_min": 90,
    "preventiva.mensal_dia_pessoa": 16, "preventiva.semestral_dia_pessoa": 7, "preventiva.anual_dia_pessoa": 4,
    "corretiva.falha_mensal_pct": 5, "corretiva.horas": 8, "deslocamento.km_por_litro": 12,
}


def reais(x, d=0):
    return f'"R$ "&FIXED(ABS({x}),{d})'


def sit(ok, alerta=None, tok="cabe", tal="conferir", tru="não fecha"):
    """Situação com marca: ✓ ! ✕."""
    if alerta is None:
        return f'=IF({ok},"✓ {tok}","✕ {tru}")'
    return f'=IF({ok},"✓ {tok}",IF({alerta},"! {tal}","✕ {tru}"))'


def valor(x):
    """Valor de uma entrada que pode vir como `{valor, fonte}`."""
    return x.get("valor") if isinstance(x, dict) else x


def fonte(x):
    return (x.get("fonte") or "") if isinstance(x, dict) else ""


def br(v, d=2):
    return f"{v:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def numero(x, padrao=0):
    x = valor(x)
    return padrao if x is None else x


def protege(o):
    """Texto dos dados que começa com = + @ - viraria fórmula ao abrir: entra com apóstrofo na frente."""
    if isinstance(o, str):
        return "'" + o if o[:1] in ("=", "+", "@", "-") else o
    if isinstance(o, list):
        return [protege(x) for x in o]
    if isinstance(o, dict):
        return {k: protege(v) for k, v in o.items()}
    return o


def revisao(dados):
    return hashlib.sha256(json.dumps(dados, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def montar(dados):
    rev = revisao(dados)
    D = protege(dados)
    prem = D.get("premissas") or {}
    par = {k: valor(v) for k, v in (D.get("parametros") or {}).items()}
    NM: dict[str, str] = {}
    ABAS: list[Aba] = []

    def nova(*a):
        x = Aba(*a)
        ABAS.append(x)
        if a[0] not in ("Resumo Executivo", "Proposta Comercial"):
            x.volta()
        return x

    def nm(a, nome, c):
        assert nome not in NM, nome
        NM[nome] = ":".join(
            re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", p) if i else a.q() + re.sub(r"([A-Z]+)(\d+)", r"$\1$\2", p)
            for i, p in enumerate(c.split(":")))

    def P(chave, padrao=None):
        return valor(prem.get(chave)) if prem.get(chave) is not None else padrao

    def F(chave):
        return fonte(prem.get(chave))

    def PAR(chave):
        v = par.get(chave)
        return PADRAO_PARAMETROS.get(chave) if v is None else v

    def origem_par(chave):
        if chave in par:
            e = (D.get("parametros") or {})[chave]
            return (e.get("origem") if isinstance(e, dict) else None) or "g"
        return "p"

    meses = int(P("vigencia_meses", 12) or 12)
    teto = P("teto_mensal")
    lance0 = P("preco_mensal", teto if teto is not None else 0)
    titulo = " · ".join(x for x in (P("contratante"), P("edital"), P("objeto")) if x) or "Proposta de manutenção"
    carga = D.get("carga") if isinstance(D.get("carga"), dict) else {}
    familias_carga = carga.get("familias") or []
    eqs = [list(x) + [None] * (14 - len(x)) for x in (D.get("equipamentos") or [])]
    mo_rows = [list(x) + [None] * (10 - len(x)) for x in (D.get("mao_de_obra") or [])]
    campo = [i for i, x in enumerate(mo_rows) if papel_mo(x) == "campo"]
    funcoes = [(i, x) for i, x in enumerate(mo_rows) if (x[1] or 0)]
    com_jornada = {j for j, (_i, x) in enumerate(funcoes) if x[8] is not None or x[9] is not None}  # jornada ou aproveitamento próprios (B-80)
    ops = D.get("operacao") or {}
    pecas = [list(x) + [None] * (12 - len(x)) for x in (D.get("pecas") or [])]
    itens = [list(x) + [None] * (8 - len(x)) for x in (D.get("itens_edital") or [])]
    ferr = D.get("ferramentas") or {}
    tem_ferr = bool(ferr.get("compra"))
    verba_valor = P("verba_pecas_sob_demanda", 0) or 0
    # Modo "lance com peças": o edital manda somar a verba de peças no lance (valor mensal no sistema = (serviços × 12 + verba) ÷ meses).
    # Então `preco_mensal` e `teto_mensal` são os TOTAIS no sistema do órgão; os números dos serviços viram detalhe (`.srv`).
    inclui = bool(P("lance_inclui_pecas", False))
    if inclui and not verba_valor:
        raise ValueError("premissas.lance_inclui_pecas: informe premissas.verba_pecas_sob_demanda (a verba de peças que entra no lance).")
    lance_srv0 = (lance0 - verba_valor / meses) if inclui else lance0

    def tot(x):
        """Nos textos e fórmulas que mostram o resultado, lance, teto, lucro, margem, zero e piso passam a ser os do sistema do órgão."""
        if not inclui:
            return x
        if isinstance(x, str):
            return re.sub(r"«(lance|teto|lucro|margem|zero|piso)»", lambda m: f"«{m[1]}.sis»", x)
        if isinstance(x, list):
            return [tot(y) for y in x]
        if isinstance(x, tuple):
            return tuple(tot(y) for y in x)
        return x

    LAN = "lance.sis" if inclui else "lance"
    parque_ref = next((x for x in eqs if x[7] == "Equipamento"), None)
    garantidas = [x[7] for x in itens]

    # ------------------------------------------------------------------ 1 Resumo Executivo
    r1 = nova("Resumo Executivo", "res", [34, 20, 17, 17, 22, 31], titulo,
              tot('=IF(«lance»<=0,"Digite um lance",IF(AND(«teto»>0,«lance»>«teto»),"O lance passa do teto do edital",'
                  'IF(«lucro»<0,"Não disputar neste preço: o contrato perde ",IF(«margem»<«marg.min»,"Abaixo da margem mínima: o contrato ganha ","Dá para disputar: o contrato ganha "))&'
                  + reais("«lucro»") + '&" por mês, margem de "&FIXED(«margem»*100,1)&"%"))'))
    r1.cartoes(tot([
        (1, 1, "Resultado por mês", "=«lucro»", "R", '=IF(«lucro»<0,"prejuízo neste lance","sobra depois de custos e tributos")'),
        (2, 3, "Margem", "=«margem»", "p", '="mínimo do grupo: "&FIXED(«marg.min»*100,0)&"%"'),
        (4, 5, "Menor lance com a margem mínima", "=«piso»", "R", '=IF(«teto»>0,"teto do edital: R$ "&FIXED(«teto»,0),"teto do edital não informado")'),
        (6, 6, "Equipe em campo", "=«pessoas»", '0" pessoas"', '=IF(«cob»>=1,"sobram ","faltam ")&FIXED(ABS(«h.tem»-«h.tot»),0)&" horas por mês"'),
    ]))
    r1.secao("Teste aqui")
    por_tras_lance = f"O teto do edital é R$ {br(teto)}" if teto else "Teto do edital não informado"
    if inclui:
        por_tras_lance += f", com a verba de peças de R$ {br(verba_valor / meses)} por mês dentro do lance"
    teste = [["Lance no sistema do órgão (serviços + verba de peças), por mês, em R$" if inclui else "Lance por mês, em R$", E(lance0), "", "", "", por_tras_lance]]
    if tem_ferr:
        teste.append(tot(["A empresa já tem as ferramentas?", E("Não", lista=["Sim", "Não"]),
                          '=IF(B{r}="Sim",0,«ferr.lista»/«meses»*(1+«cont.pct»))',
                          '=IF(B{r}="Sim",«margem»,«margem»+C{r}/«lance»)',
                          '=IF(B{r}="Sim","sem compra","compra de R$ "&FIXED(«ferr.lista»,0))', "Lista de ferramentas do edital, sem cotação"]))
    if inclui:
        teste.append(["Peças e materiais, multiplicador", E(1), "=(B{r}-1)*(«op.pec»*(1+«cont.pct»)+«vbc.m»)", "=«margem.sis»-C{r}/«lance.sis»",
                      '=IF(B{r}=1,"como está","peças x"&FIXED(B{r},1))', "1 mantém, 2 dobra. Muda o custo das peças da mensalidade e o das peças da verba"])
    else:
        teste.append(["Peças e materiais, multiplicador", E(1), "=(B{r}-1)*«op.pec»*(1+«cont.pct»)", "=«margem»-C{r}/«lance»",
                      '=IF(B{r}=1,"como está","peças x"&FIXED(B{r},1))', "1 mantém, 2 dobra. Muda o custo de peças e materiais"])
    teste.append(["Corretivas, multiplicador", E(1), "", "", '="cobertura de "&FIXED(«cob»*100,0)&"% das horas"', "1 mantém, 2 dobra. Muda as horas, não o custo: a equipe é a mesma"])
    a, z, _ = r1.tab(["O que mudar", "Valor", "Efeito por mês", "Margem iria para", "Hoje na conta", "O que está por trás"], "tRRptt", teste)
    chaves = [LAN] + (["q.ferr"] if tem_ferr else []) + ["q.pec", "q.corr"]
    for i, k in enumerate(chaves):
        nm(r1, k, f"B{a + i}")
        r1.c[f"B{a + i}"]["f"] = "R" if k == LAN else ("s" if k == "q.ferr" else "1")
    r1.sel = f"B{a}"
    entradas_base = [(LAN, "Lance por mês, em R$", "numero")] + ([("q.ferr", "A empresa já tem as ferramentas?", "simnao")] if tem_ferr else []) \
        + [("q.pec", "Peças e materiais, multiplicador", "numero"), ("q.corr", "Corretivas, multiplicador", "numero")]
    r1.nota("Cada linha mostra o efeito dela sozinha. A margem é o que sobra de cada R$ 100 recebidos, depois de custos e tributos.")
    r1.secao("Os números do contrato")
    r1.tab(["Indicador", "Valor", "Referência", "Situação", "Onde ver"], "tRRsl", tot([
        ["Lucro por mês", "=«lucro»", None, sit("«lucro»>=0", tok="ganha", tru="perde"), L("BDI e Preço")],
        ["Lucro no contrato", "=«lucro»*«meses»", None, sit("«lucro»>=0", tok="ganha", tru="perde"), L("Exequibilidade")],
        ["Preço sem lucro nem prejuízo", "=«zero»", "=«teto»", sit("OR(«teto»=0,«zero»<=«teto»)", tok="cabe no teto", tru="acima do teto"), L("BDI e Preço")],
        ["Piso com a margem mínima", "=«piso»", "=«teto»", sit("OR(«teto»=0,«piso»<=«teto»)", tok="cabe no teto", tru="acima do teto"), L("BDI e Preço")],
        ["Maior falta de caixa", "=«cx.min»", "=«caixa»", sit("AND(«caixa»>0,«caixa»+«cx.min»>=0)", "«caixa»=0", tok="cabe", tal="informar o caixa livre", tru="falta caixa"), L("Exequibilidade")],
    ]))
    r1.r -= 1
    r1.tab(None, "tppsl", tot([
        ["Desconto sobre o teto", "=IF(«teto»=0,0,1-«lance»/«teto»)", "=«desc.max»", sit("OR(«teto»=0,«lance»<=«teto»)", tok="dentro", tru="acima do teto"), L("BDI e Preço")],
        ["Margem", "=«margem»", "=«marg.min»", sit("«margem»>=«marg.min»", "«margem»>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"), L("Exequibilidade")],
        ["Horas da equipe contra o necessário", "=«cob»", 1, sit("«cob»>=1", tok="cabe", tru="falta gente"), L("Tempo Parque e Carga")],
    ]))
    r1.r -= 1
    linhas = [["Equipamentos", "=«eq.total»", P("parque_total") or "=«eq.total»", sit("B{r}=C{r}", tok="igual ao edital", tru="diferente"), L("Equipamentos")],
              ["Testes com problema na conta", "=«chk.erros»", 0, sit("«chk.erros»=0", tok="conta certa", tru="corrigir"), L("Checks")],
              ["Custos exigidos e ainda sem valor", "=«sem.valor»", 0, sit("«sem.valor»=0", "TRUE", tok="nenhum", tal="completar"), L("Custos Operacionais")]]
    if any(garantidas):
        linhas.insert(1, ["Receita garantida pelo órgão", "=«garantida.pct»", 1, sit("«garantida.pct»>=1", "TRUE", tok="é a máxima", tal="menor que a máxima"), L("Itens do Edital")])
    a_, _, _ = r1.tab(None, "t00sl", linhas)
    for k in range(a_, a_ + len(linhas)):
        if r1.c[f"B{k}"]["v"] == "=«garantida.pct»":
            r1.c[f"B{k}"]["f"] = r1.c[f"C{k}"]["f"] = "p"
    if inclui:
        r1.secao("Do lance no sistema: o que é serviço e o que é verba de peças")
        r1.tab(["Parte do lance", "Por mês", "Margem", "Situação", "Observação"], "tRpst", [
            ["Serviços", "=«lance»", "=«margem»", sit("C{r}>=«marg.min»", "C{r}>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"), "Mensalidade dos serviços, sem a verba"],
            ["Verba de peças, toda usada", "=«verba.m»", "=IF(«verba.m»=0,0,(«verba.m»-«trib.pec»*«verba.m»-«vbc.m»)/«verba.m»)",
             sit("C{r}>=«marg.min»", "C{r}>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"), "Paga só com peça autorizada; custo de varejo pesquisado"],
            ["Lance no sistema do órgão", "=«lance.sis»", "=«margem.sis»", sit("C{r}>=«marg.min»", "C{r}>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"),
             "O que se digita no sistema: total de 12 meses ÷ 12"]])
    r1.secao("Três preços para comparar")
    a, z, _ = r1.tab(["Preço por mês", "R$"], "tR", tot([["Teto do edital", "=«teto»"], ["Sem lucro nem prejuízo", "=«zero»"], ["Piso com a margem mínima", "=«piso»"], ["Lance testado", "=«lance»"]]))
    r1.graf.append(dict(tipo="bar", nome="Três preços e o lance, em R$ por mês", cat=f"A{a}:A{z}", val=f"B{a}:B{z}", em=f"C{a - 1}", ate=z + 5, min=0,
                        cor=["#9AA3AD", "#C08008", "#514279", "#2F9E6A"]))
    r1.r += 5
    r1.secao("Para quem preenche")
    r1.tab(["Passo", "Aba"], "tl", [["1. Edital e parâmetros", L("Premissas")], ["2. Itens e preço máximo", L("Itens do Edital")], ["3. Equipamentos, tempos e falhas", L("Equipamentos")],
                                   ["4. Peças e cotações", L("Peças Preventiva")], ["5. Obrigações e cruzamentos", L("Obrigações e SLA")], ["6. Equipe e especialidades", L("Custos MO")],
                                   ["7. Outros custos", L("Custos Operacionais")], ["8. Testes e versões", L("Checks")]])
    r1.nota("Amarelo é célula para preencher. O resto é conta. ✓ está certo, ! pede atenção, ✕ precisa corrigir.")

    # ------------------------------------------------------------------ 2 Proposta Comercial
    prop = {k: re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", r"\3/\2/\1", v) if isinstance(v, str) else v for k, v in (D.get("proposta") or {}).items()}
    r2 = nova("Proposta Comercial", "res", [30, 16, 18, 18, 34], "Proposta comercial",
              '=IF(AND(«teto»>0,«lance»>«teto»),"Não enviar: o preço passa do teto",IF(«margem»<0,"Não enviar: neste lance há prejuízo",'
              'IF(«margem»<«marg.min»,"Conferir antes de enviar: margem abaixo do mínimo","Preço pronto. Falta preencher as células amarelas")))')
    r2.secao("Identificação")
    data_prop = P("data_proposta")
    if data_prop and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(data_prop)):
        data_prop = "{2}/{1}/{0}".format(*str(data_prop).split("-"))
    validade = P("validade_dias", 60)
    uasg = str(P("uasg_orgao") or "")
    uasg = uasg if re.match(r"\s*UASG\b", uasg, re.I) else (f"UASG {uasg}" if uasg else None)
    ident = [["Para", " ".join(str(x) for x in (P("contratante"), uasg) if x) or E()],
             ["Certame", " ".join(str(x) for x in (P("edital"), f"Processo {P('processo')}" if P("processo") else None) if x) or E()],
             ["Proponente", " ".join(str(x) for x in (P("proponente"), f"CNPJ {P('cnpj')}" if P("cnpj") else None) if x) or E()],
             ["Contato", P("contato") or E()], ["Local do serviço", P("local") or E()],
             ["Data e validade", f'="{data_prop}, válida por "&«validade»&" dias"' if data_prop else '="Válida por "&«validade»&" dias"']]
    r2.tab(None, "tt", ident)
    for k in range(5, 11):
        r2.m.append((k, 2, k, 5))
    r2.secao("Objeto e preço")
    if itens:
        # Todos os itens do edital, no modelo do órgão: valor unitário e total de cada um, lidos da aba Itens do Edital.
        linhas2 = [[f"=INDEX(«it.nome»,{k})", f"=INDEX(«it.qtd»,{k})", f"=INDEX(«it.prop»,{k})", f"=INDEX(«it.totp»,{k})", f"=INDEX(«it.un»,{k})"]
                   for k in range(1, len(itens) + 1)]
        if verba_valor and not any(x[6] == "verba" for x in itens):
            linhas2.append(["Verba de peças", 1, None, "=«verba»", prop.get("pecas") or "Paga por orçamento aprovado antes"])
        r2.tab(["Item", "Quantidade", "Valor unitário, R$", "Total, R$", "Unidade"], "t022t", linhas2, ["Total da proposta", None, None, "=SUM(D{a}:D{z})", None])
    else:
        linhas2 = [["Manutenção preventiva e corretiva", "=«meses»", "=«lance»", "=ROUND(«lance»*«meses»,2)", prop.get("preco") or P("objeto") or "Serviço de manutenção"]]
        if verba_valor:
            linhas2.append(["Verba de peças", 1, None, "=«verba»", prop.get("pecas") or "Paga por orçamento aprovado antes"])
        r2.tab(["Item", "Quantidade", "Por mês, R$", "Total, R$", "Descrição"], "t022t", linhas2, ["Total da proposta", None, None, "=SUM(D{a}:D{z})", None])
    nm(r2, "prop.total", f"D{r2.r - 2}")
    r2.secao("Condições")
    a0 = r2.r
    cond = [["Preço", prop.get("preco") or "Inclui mão de obra, materiais, ferramentas, deslocamento e tributos."],
            ["Peças", prop.get("pecas") or "Conforme o edital."], ["Atendimento", prop.get("atendimento") or E()],
            ["Início", prop.get("mobilizacao") or E()], ["Reajuste", prop.get("reajuste") or E()],
            ["Declaração", prop.get("observacoes") or "Conhecemos integralmente o edital e seus anexos. O preço abrange os custos necessários ao objeto."],
            ["Representante legal", P("representante_legal") or E()], ["Responsável técnico", P("responsavel_tecnico") or E()]]
    r2.tab(None, "tt", cond)
    for k in range(a0, a0 + 8):
        r2.m.append((k, 2, k, 5))
    r2.nota("Só esta aba vai ao órgão, e já sai em arquivo próprio, sem margem nem custo. Nunca envie a planilha inteira.")

    # ------------------------------------------------------------------ 3 Itens do Edital
    r3 = nova("Itens do Edital", "pre", [40, 12, 16, 17, 17, 18, 18, 20, 26], "Preço de cada item contra o máximo do edital",
              '=IF(«it.ruim»=0,"Todos os itens cabem no máximo","Há item acima do máximo: corrigir antes do lance")')
    ligado = next((i for i, x in enumerate(itens) if x[6] == "lance"), None)
    if ligado is None and itens:
        mensais = [i for i, x in enumerate(itens) if str(x[2]).lower() in ("mês", "mes", "mensal")]
        ligado = mensais[0] if len(mensais) == 1 else None
    com_verba = any(x[6] == "verba" for x in itens)
    if itens:
        linhas3 = []
        for i, (item, desc, un, qtd, maxu, prop_u, papel, _g) in enumerate(itens):
            if i == ligado:
                proposto = "=«lance»"
            elif ligado is None and prop_u is not None and lance_srv0:
                proposto = f"=ROUND({prop_u}*«lance»/{lance_srv0},2)"
            else:
                proposto = prop_u
            linhas3.append([f"{item}. {desc}" if desc else str(item), un, E(qtd), E(maxu), proposto, "=ROUND(C{r}*D{r},2)", "=ROUND(C{r}*E{r},2)",
                            '=IF(D{r}="","! sem máximo",IF(E{r}>D{r},"✕ acima do máximo",IF(E{r}=D{r},"✓ igual ao máximo","✓ abaixo")))',
                            "Edital" if papel in (None, "lance", "verba") else str(papel)])
        esperado = "=ROUND(«lance»*«meses»,2)" + ("+«verba»" if com_verba else "")
        a, z, t = r3.tab(["Item do edital", "Unidade", "Quantidade", "Máximo unitário", "Proposto unitário", "Total máximo", "Total proposto", "Situação", "Onde está"], "tt02222st",
                         linhas3, ["Total", None, None, None, None, "=SUM(F{a}:F{z})", "=SUM(G{a}:G{z})",
                                   '=IF(ABS(G{r}-«it.esperado»)<=«it.tol»,"✓ igual à proposta","✕ não bate")', None])
        nm(r3, "it.ruim2", f"H{a}:H{z}")
        nm(r3, "it.nome", f"A{a}:A{z}")
        nm(r3, "it.un", f"B{a}:B{z}")
        nm(r3, "it.prop", f"E{a}:E{z}")
        nm(r3, "it.totp", f"G{a}:G{z}")
        nm(r3, "it.total", f"G{t}")
        nm(r3, "it.max", f"F{t}")
        nm(r3, "it.qtd", f"C{a}:C{z}")
        if any(garantidas):
            r3.secao("Quantidade máxima e quantidade garantida")
            g0 = r3.r + 1
            rows = [[f"=A{a + i}", f"=C{a + i}", E(garantidas[i]), f"=G{a + i}", f'=IF(C{g0 + i}="","",ROUND(C{g0 + i}*E{a + i},2))'] for i in range(len(itens))]
            r3.tab(["Item", "Quantidade máxima", "Quantidade garantida", "Total na máxima", "Total na garantida"], "t0222", rows,
                   ["Total", None, None, "=SUM(D{a}:D{z})", "=SUM(E{a}:E{z})"])
            nm(r3, "gar.max", f"D{r3.r - 2}")
            nm(r3, "gar.min", f"E{r3.r - 2}")
            r3.r -= 1
            r3.tab(None, "tp", [["Parte da receita que o órgão garante", "=IF(«gar.max»=0,1,«gar.min»/«gar.max»)"]])
            nm(r3, "garantida.pct", f"B{r3.r - 2}")
            r3.nota("Em registro de preços, a conta usa a quantidade do edital. Aqui está o resultado com a que o órgão garante comprar. Coluna em branco: o edital não garante.")
        r3.secao("Conferências do item")
        x0, y0, _ = r3.tab(None, "t2", [["Itens acima do máximo", '=COUNTIF(«it.ruim2»,"✕*")'], ["Centavos movidos pelo arredondamento", "=«it.total»-«it.esperado»"],
                                        ["Total do edital publicado", E(P("valor_global_edital"))], ["Diferença para a soma dos itens", '=IF(B%d="",0,«it.max»-B%d)' % (r3.r + 2, r3.r + 2)]])
        r3.c[f"B{x0}"]["f"] = "0"
        nm(r3, "it.ruim", f"B{x0}")
        r3.nota("O preço de cada item cabe no máximo unitário e a soma dos itens fecha com o lance vezes os meses, ao centavo.")
        NM["it.esperado"] = esperado[1:]
        NM["it.tol"] = "MAX(0.01,0.005*SUM(%s))" % NM["it.qtd"]
    else:
        r3.tab(["Item do edital"], "t", [["Sem itens informados: preencha itens_edital com os itens da planilha de preços do edital"]])
        NM["it.ruim"] = "0"
        NM["it.total"] = "ROUND(%s*%s,2)" % ("«lance»", "«meses»")
        NM["it.max"] = NM["it.total"]
        NM["it.esperado"] = NM["it.total"]
        NM["it.tol"] = "0.01"
        NM["it.qtd"] = "0"
    # ------------------------------------------------------------------ 4 Premissas
    r4 = nova("Premissas", "pre", [42, 16, 20, 20, 40, 30], "Todos os números que alimentam as contas",
              "Mude aqui e as outras abas acompanham. O valor do edital vale mais que o parâmetro do grupo.")

    def bloco(t, itens_, cabeca=True):
        r4.secao(t)
        rows = [[n, v, u, ORIGENS.get(o, o), ft, ch] for n, v, _f, u, o, ft, _k, ch in itens_]
        a, z, _ = r4.tab(["Premissa", "Valor", "Unidade", "Origem", "Fonte", "Nome do parâmetro"] if cabeca else None, "t2tttt", rows)
        for i, (_n, _v, f, _u, _o, _ft, k, _ch) in enumerate(itens_):
            r4.c[f"B{a + i}"]["f"] = f
            if k:
                nm(r4, k, f"B{a + i}")

    bloco("Edital", [
        (("Teto no sistema do órgão (serviços + verba de peças ÷ meses)", E(teto), "2", "R$ por mês", "e", F("teto_mensal") or "Edital", "teto.sis", "") if inclui
         else ("Teto do serviço", E(teto), "2", "R$ por mês", "e", F("teto_mensal") or "Edital", "teto", "")),
        ("Verba de peças, dentro do lance (paga só com peça autorizada)" if inclui else "Verba de peças, fora do lance", E(verba_valor), "2", "R$ por ano", "e",
         F("verba_pecas_sob_demanda") or "Edital", "verba", ""),
        ("Duração do contrato", E(meses), "0", "meses", "e", F("vigencia_meses") or "Edital", "meses", ""),
        ("Redução máxima por desempenho", E(P("glosa_maxima", 0)), "p", "da fatura", "e", F("glosa_maxima") or "Edital", "glosa", ""),
        ("Meses até receber", E(P("meses_ate_receber", 1)), "0", "meses", "e", F("meses_ate_receber") or "Prazo de aceite e de pagamento do edital", "receb", ""),
        ("Validade da proposta", E(validade), "0", "dias", "e", F("validade_dias") or "Edital", "validade", ""),
        ("Lance baixo demais pelo edital", E(P("limite_desconto", P("inexequivel_pct", 0.5))), "p", "do orçado", "e", "Abaixo disso o órgão pode pedir prova", "inex", ""),
        ("Equipe mínima fixada pelo edital", E(P("equipe_minima", 0)), "0", "pessoas em campo", "e", F("equipe_minima") or "Se o edital fixar, ela vale no lugar da estimativa", "eq.min", "equipe.minima_edital"),
        ("Diferença mínima entre lances", E(P("diferenca_lances", 0)), "2", "R$", "e", F("diferenca_lances") or "Edital, para o item da mensalidade", "decr", ""),
    ])
    trib = P("tributos", 0)
    bloco("Preço", [
        *([("Lance no sistema do órgão", "=«lance.sis»", "2", "R$ por mês", "a", "Vem do Resumo Executivo", "", "")] if inclui else []),
        ("Lance dos serviços" if inclui else "Lance", "=«lance»", "2", "R$ por mês", "a", "Vem do Resumo Executivo", "", ""),
        ("Tributos", E(trib), "p2", "do preço", "b", F("tributos") or "Base de custos da empresa", "trib.pct", "tributos_pct"),
        *([("Custo das peças se a verba for toda usada", E(P("verba_pecas_custo") if P("verba_pecas_custo") is not None else "=«verba»"), "2", "R$ por ano",
            "c" if P("verba_pecas_custo") is not None else "s",
            F("verba_pecas_custo") or ("Custo de varejo pesquisado, com frete e perdas" if P("verba_pecas_custo") is not None
                                       else "Sem custo informado: igual à verba, peça sem lucro (estimativa)"), "vb.custo", ""),
           ("Tributos sobre a venda de peças", E(P("verba_pecas_tributos") if P("verba_pecas_tributos") is not None else "=«trib.pct»"), "p2", "da venda de peças",
            "b" if P("verba_pecas_tributos") is not None else "s", F("verba_pecas_tributos") or "Base de custos; sem alíquota própria vale a dos serviços", "trib.pec", "")] if inclui else []),
        ("Margem mínima", E(P("margem_minima", 0.05)), "p", "do preço", "g", F("margem_minima") or "Parâmetros do grupo", "marg.min", "margem_minima_pct"),
        ("Contingência", E(P("contingencia", 0)), "p", "do custo direto", "s", F("contingencia") or "Estimativa", "cont.pct", "contingencia_pct"),
        ("Caixa livre da empresa", E(P("caixa_livre")), "2", "R$", "p", "Financeiro. Sem ele, a falta de caixa só informa", "caixa", ""),
    ], False)
    bloco("Tempo por aparelho, ar-condicionado de pequeno e médio porte", [
        ("Preventiva mensal, bimestral e trimestral", E(PAR("preventiva.mensal_min")), "0", "minutos por aparelho", origem_par("preventiva.mensal_min"), "Serviço puro, sem deslocamento", "min.m", "preventiva.mensal_min"),
        ("Preventiva semestral", E(PAR("preventiva.semestral_min")), "0", "minutos por aparelho", origem_par("preventiva.semestral_min"), "Serviço puro", "min.s", "preventiva.semestral_min"),
        ("Preventiva anual", E(PAR("preventiva.anual_min")), "0", "minutos por aparelho", origem_par("preventiva.anual_min"), "Serviço puro", "min.a", "preventiva.anual_min"),
        ("Mensal, bimestral e trimestral", E(PAR("preventiva.mensal_dia_pessoa")), "0", "aparelhos por dia por pessoa", origem_par("preventiva.mensal_dia_pessoa"), "É o que a conta usa", "dia.m", "preventiva.mensal_dia_pessoa"),
        ("Semestral", E(PAR("preventiva.semestral_dia_pessoa")), "0", "aparelhos por dia por pessoa", origem_par("preventiva.semestral_dia_pessoa"), "É o que a conta usa", "dia.s", "preventiva.semestral_dia_pessoa"),
        ("Anual", E(PAR("preventiva.anual_dia_pessoa")), "0", "aparelhos por dia por pessoa", origem_par("preventiva.anual_dia_pessoa"), "É o que a conta usa", "dia.a", "preventiva.anual_dia_pessoa"),
        ("Aparelhos que falham por mês", E(PAR("corretiva.falha_mensal_pct") / 100), "p", "dos aparelhos", origem_par("corretiva.falha_mensal_pct"), "Pelo parâmetro do grupo", "falha", "corretiva.falha_mensal_pct"),
        ("Tempo de uma corretiva", E(PAR("corretiva.horas")), "1", "horas de trabalho", origem_par("corretiva.horas"), "Horas de trabalho por corretiva", "h.corr", "corretiva.horas"),
    ], False)
    bloco("Equipe e deslocamento", [
        ("Dias úteis por mês", E(P("dias_uteis", 21)), "0", "dias", "g", F("dias_uteis") or "Parâmetros do grupo", "dias", "dias_uteis_mes"),
        ("Jornada", E(P("horas_jornada", 8)), "0", "horas por dia", "g", F("horas_jornada") or "Parâmetros do grupo", "jorn", "jornada_horas"),
        ("Aproveitamento da jornada", E(P("fator_produtivo", 1)), "p", "da jornada", "s", F("fator_produtivo") or "1 = jornada inteira", "fator", ""),
        ("Férias, feriados e treinamento", E(P("ausencia_horas_mes", 0)), "0", "horas por pessoa por mês", "s", "Análise técnica", "desc.h", "ausencia_horas_mes"),
        ("Horas úteis por pessoa", "=«dias»*«jorn»*«fator»-«desc.h»", "0", "horas por mês", "a", "Dias x jornada x aproveitamento, menos ausências", "h.pes", ""),
        ("Consumo do carro", E(PAR("deslocamento.km_por_litro")), "0", "km por litro", "n" if origem_par("deslocamento.km_por_litro") == "n" else "b", "Base de custos (parametros.km_por_litro)", "kml", "deslocamento.km_por_litro"),
        ("Gasolina", E(P("gasolina_litro", 0)), "2", "R$ por litro", "c", F("gasolina_litro") or "Preço da região do serviço", "gasol", "deslocamento.preco_litro"),
        ("Rodagem", E(P("km_mes", 0)), "0", "km por mês", "s", F("km_mes") or "Soma dos locais atendidos", "km", ""),
    ], False)
    if P("primeiro_ciclo_horas") is not None or P("primeiro_ciclo_capacidade") is not None:
        bloco("Primeiro ciclo", [
            ("Carga do primeiro ciclo", E(P("primeiro_ciclo_horas")), "1", "horas", "a", F("primeiro_ciclo_horas") or "Primeira visita, inventário, plano e laudos", "pc.h", ""),
            ("Horas da equipe no primeiro ciclo", E(P("primeiro_ciclo_capacidade")), "1", "horas", "a", F("primeiro_ciclo_capacidade") or "Com o reforço inteiro", "pc.cap", ""),
        ], False)

    # ------------------------------------------------------------------ 5 Tempo Parque e Carga
    r5 = nova("Tempo Parque e Carga", "con", [42, 17, 17, 17, 17, 17, 24, 26], "As horas do serviço cabem na equipe?",
              '=IF(«cob»>=1,"Cabem: com ","Não cabem: com ")&«pessoas»&" pessoas em campo, "&IF(«cob»>=1,"sobram ","faltam ")&FIXED(ABS(«h.tem»-«h.tot»),0)&" horas por mês"')
    r5.secao("Horas por tipo de trabalho")
    a, z, t = r5.tab(["Trabalho", "Horas por mês", "No primeiro mês", "Parte do total"], "t11p", [
        ["Preventiva", '=SUMIF(«eq.tipo»,"Rotina",«eq.hm»)', "=B{r}", "=IF(«h.tot»=0,0,B{r}/«h.tot»)"],
        ["Corretivas e emergências", '=SUMIF(«eq.tipo»,"Corretiva",«eq.hm»)', "=B{r}", "=IF(«h.tot»=0,0,B{r}/«h.tot»)"],
        ["Relatórios, gestão e engenheiro", '=SUMIF(«eq.tipo»,"Serviço",«eq.hm»)', "=B{r}", "=IF(«h.tot»=0,0,B{r}/«h.tot»)"],
        ["Vistoria inicial e correções", '=SUMIF(«eq.tipo»,"Início",«eq.hm»)', "=SUM(«eq.h1»)", "=IF(«h.tot»=0,0,B{r}/«h.tot»)"]],
        ["Total necessário", "=SUM(B{a}:B{z})", "=SUM(C{a}:C{z})", "=SUM(D{a}:D{z})"])
    nm(r5, "h.tot", f"B{t}")
    nm(r5, "h.1", f"C{t}")
    nm(r5, "corr.hm", f"B{a + 1}")
    r5.graf.append(dict(tipo="bar", nome="Horas por mês, por tipo de trabalho", cat=f"A{a}:A{z}", val=f"B{a}:B{z}", em=f"E{a - 1}", ate=t + 3, dep=13))
    r5.r -= 1
    pc_h = "«pc.h»" if P("primeiro_ciclo_horas") is not None else None
    a, z, _ = r5.tab(None, "t11s", [
        ["Disponível", "=«pessoas»*«h.pes»" if not com_jornada else "=" + "+".join(f"«mo.n{j}»*«hp.{j}»" for j, (_i, x) in enumerate(funcoes) if papel_mo(x) == "campo"),
         "=B{r}" if P("primeiro_ciclo_capacidade") is None else "=«pc.cap»", ""],
        ["Folga", "=B%d-«h.tot»" % r5.r, "=C%d-%s" % (r5.r, pc_h or "«h.1»"), '=IF(AND(B{r}>=0,C{r}>=0),"✓ cabe",IF(B{r}>=0,"! aperta no início","✕ falta gente"))']])
    nm(r5, "h.tem", f"B{a}")
    nm(r5, "h.folga1", f"C{z}")
    r5.r -= 1
    a, _, _ = r5.tab(None, "tpps", [["Disponível dividido pelo necessário", "=IF(«h.tot»=0,0,«h.tem»/«h.tot»)", "=IF(%s=0,0,C%d/%s)" % (pc_h or "«h.1»", r5.r - 2, pc_h or "«h.1»"), ""]])
    nm(r5, "cob", f"B{a}")
    nm(r5, "cob1", f"C{a}")
    r5.secao("Por função")
    rows5 = []
    for j, (i, x) in enumerate(funcoes):
        if papel_mo(x) == "campo":
            dupla = f'+SUMIF(«eq.quem»,"Dupla",«eq.hm»)/{min(len(campo), 2)}' if campo.index(i) < 2 else ""
            hp = f"«hp.{j}»" if j in com_jornada else "«h.pes»"
            rows5.append([x[0], f"=«mo.n{j}»", f"=«mo.min{j}»", f'=SUMIF(«eq.quem»,"{x[0]}",«eq.hm»){dupla}', f"=B{{r}}*{hp}", "=E{r}-D{r}",
                          sit("AND(F{r}>=0,B{r}>=C{r})", tru="falta gente")])
        else:
            rows5.append([x[0], f"=«mo.n{j}»", f"=«mo.min{j}»", f'=SUMIF(«eq.quem»,"{x[0]}",«eq.hm»)', None, None, "fora da equipe de campo"])
    if funcoes:
        a, z, t = r5.tab(["Função", "Pessoas", "Mínimo do edital", "Horas que só ela faz", "Horas que tem", "Livre para a preventiva", "Situação"], "t00111s", rows5,
                         ["Trabalho que qualquer um faz", None, None, '=SUMIF(«eq.quem»,"Qualquer um",«eq.hm»)', None, None, None])
        campo_rows = [a + j for j, (_, x) in enumerate(funcoes) if papel_mo(x) == "campo"]
        r5.c[f"F{t}"]["v"] = ("=" + "+".join(f"F{k}" for k in campo_rows)) if campo_rows else None
        r5.c[f"G{t}"]["v"] = sit(f"F{t}>=D{t}", tru="falta gente") if campo_rows else None
        r5.c[f"G{t}"]["f"] = "s"
        nm(r5, "perf.sit", f"G{a}:G{t}")
        nm(r5, "eq.tab", f"A{a}:F{z}")
    else:
        a, z, _ = r5.tab(["Função", "Pessoas", "Mínimo do edital", "Horas que só ela faz", "Horas que tem", "Livre para a preventiva", "Situação"], "t00111s",
                         [["Nenhuma função informada em mao_de_obra", None, None, None, None, None, None]])
        nm(r5, "perf.sit", f"G{a}:G{z}")
    if funcoes:
        primeira_funcao = a  # primeira linha da tabela "Por função" acima
        r5.secao("Equipe por função: jornada, produtividade e pessoas que a carga pede")
        por_carga = {str(f.get("funcao", "")).lower(): f for f in carga.get("por_funcao") or []}

        def da_carga(nome):
            n = str(nome).lower()
            return next((v for k_, v in por_carga.items() if k_ and k_ in n), None)

        rows5b, nomes_hp = [], []
        for j, (_i, x) in enumerate(funcoes):
            c = da_carga(x[0])
            necessario = E(c["demanda_h_mes"]) if c else f"=D{primeira_funcao + j}"
            if papel_mo(x) == "campo":
                rows5b.append([x[0], E(x[8]) if x[8] is not None else "=«jorn»", E(x[9]) if x[9] is not None else "=«fator»", "=«dias»*B{r}*C{r}-«desc.h»",
                               necessario, "=IF(D{r}=0,0,E{r}/D{r})", f"=«mo.n{j}»", sit("G{r}>=F{r}-0.0000001", tru="REVER: falta gente", tok="cabe")])
                nomes_hp.append(j)
            elif c and c["demanda_h_mes"]:
                rows5b.append([x[0], None, None, None, E(c["demanda_h_mes"]), None, f"=«mo.n{j}»", "fora da equipe de campo: visita e laudo"])
                nomes_hp.append(None)
        a2, z2, _ = r5.tab(["Função", "Jornada, horas por dia", "Aproveitamento da jornada", "Horas por pessoa no mês", "Horas que a carga pede",
                            "Pessoas que a carga pede", "Pessoas que tem", "Situação"], "t0p1111s", rows5b or [["Nenhuma função de campo informada", None, None, None, None, None, None, None]])
        for off, j in enumerate(nomes_hp):
            if j is not None:
                nm(r5, f"hp.{j}", f"D{a2 + off}")
        for kk in range(a2, z2 + 1):
            r5.c[f"B{kk}"]["f"] = "1"
            r5.c[f"C{kk}"]["f"] = "p"
        nm(r5, "cap.sit", f"H{a2}:H{z2}")
        r5.nota("Pessoas que a carga pede = horas que a carga pede ÷ horas por pessoa no mês. "
                + ("As horas vêm da análise de carga: o trabalho de técnico ou ajudante já está dividido entre os dois. " if por_carga else "Sem a análise de carga, são as horas que só a função faz. ")
                + "Jornada e aproveitamento próprios de uma função entram em mao_de_obra e valem no lugar dos gerais.")
    r5.secao("Quantas pessoas bastam?")
    r5.tab(["Pessoas em campo", "Horas que têm", "Horas necessárias", "Tem dividido por necessário", "Situação"], "011ps",
           [[n, "=A{r}*«h.pes»", "=«h.tot»", "=IF(C{r}=0,0,B{r}/C{r})", sit("D{r}>=1", "D{r}>=0.95", tok="cabe", tal="muito justo", tru="não cabe")] for n in (2, 3, 4, 5)])
    for k in list(r5.c):
        if r5.c[k]["st"] == "n1" and isinstance(r5.c[k]["v"], int):
            r5.c[k]["f"] = "0"
    visitas = [x for x in eqs if x[11] in VISITAS]
    if visitas and parque_ref:
        r5.secao(f"Dias de serviço de uma dupla nos {int(parque_ref[2] or 0)} aparelhos de ar-condicionado")
        r5.tab(["Visita", "Aparelhos por dia, por pessoa", "Aparelhos por dia, por dupla", "Dias de uma dupla", "Minutos de serviço", "Serviço no dia, em horas"], "t00101",
               [[n, f"=«dia.{k}»", "=B{r}*2", "=«cass.n»/C{r}", f"=«min.{k}»", "=B{r}*E{r}/60"] for n, k in (("Mensal, bimestral ou trimestral", "m"), ("Semestral", "s"), ("Anual", "a"))])
        r5.nota("Cada pessoa da dupla faz um aparelho. A visita maior entra no lugar da mensal daquele mês, sem somar.")
        r5.secao("O mês mais pesado")
        r5.tab(["Como distribuir as visitas maiores", "Horas no mês", "Horas que tem", "Situação"], "t11s", [
            ["Espalhadas pelo ano", "=«h.tot»", "=«h.tem»", sit("C{r}>=B{r}", tru="não cabe")],
            ["Semestral de todos no mesmo mês", "=«h.tot»-«cass.hm»+«cass.n»*«jorn»/«dia.s»", "=«h.tem»", sit("C{r}>=B{r}", tru="não cabe")],
            ["Anual de todos no mesmo mês", "=«h.tot»-«cass.hm»+«cass.n»*«jorn»/«dia.a»", "=«h.tem»", sit("C{r}>=B{r}", tru="não cabe")]])
        r5.nota("A média do ano esconde o pico. Por isso a conta supõe as visitas semestrais e anuais espalhadas pelos meses.")

    meses_c = carga.get("meses") or []
    if meses_c:
        r5.secao("Horas mês a mês: o calendário de visitas da análise")
        linhas_m = [[m["mes"], ", ".join(m.get("visitas") or []) or "só a rotina", E(m.get("preventiva_h")), E(m.get("horas")), "=«h.tem»", "=E{r}-D{r}",
                     sit("E{r}>=D{r}", tru="não cabe", tok="cabe")] for m in meses_c]
        a3, z3, _ = r5.tab(["Mês", "Visita do mês", "Preventiva do mês", "Horas do mês", "Horas que tem", "Folga", "Situação"], "0t1111s", linhas_m)
        for kk in range(a3, z3 + 1):
            r5.c[f"A{kk}"]["f"] = "0"
        nm(r5, "mes.sit", f"G{a3}:G{z3}")
        nm(r5, "mes.pico", f"B{z3 + 2}")
        r5.tab(None, "t1", [["Horas do mês mais pesado", f"=MAX(D{a3}:D{z3})"]])
        r5.nota("As horas de cada mês vêm da análise: a visita maior (semestral, anual) entra no lugar da mensal, e o resto do escopo é igual todo mês. "
                "Se todos os aparelhos tiverem a visita maior no mesmo mês, o pico sobe; espalhar as visitas pelos meses resolve.")

    # ------------------------------------------------------------------ 6 Custos MO
    r6 = nova("Custos MO", "pre", [34, 11, 16, 16, 13, 15, 15, 15, 16, 38], "Quanto custa a equipe",
              '="R$ "&FIXED(«mo»,0)&" por mês, "&IF(«lance»=0,0,FIXED(«mo»/«lance»*100,1))&"% do lance"')
    r6.secao("Equipe")
    rows6 = []
    for x in mo_rows:
        funcao, pess, sal, enc, ben, obs, minimo = x[0], x[1], x[2], x[3], x[4], x[5], x[6]
        rows6.append([funcao, E(pess), E(minimo or 0), E(sal), E(enc), "=D{r}*E{r}", E(ben), "=D{r}+F{r}+G{r}", "=B{r}*H{r}", obs or ""])
    rows6.append(["Plantão fora do expediente", E(), E(), E(), E(), "=D{r}*E{r}", E(), "=D{r}+F{r}+G{r}", "=B{r}*H{r}", "Sem valor: informe se o edital exigir"])
    a, z, t = r6.tab(["Função", "Pessoas", "Mínimo do edital", "Salário", "Taxa de encargos", "Encargos", "Benefícios", "Por pessoa", "Por mês", "Cargo e origem"], "t00222222t",
                     rows6, ["Equipe por mês", None, None, None, None, None, None, None, "=SUM(I{a}:I{z})", "Pessoas contam só o campo. O valor inclui todas as funções"])
    for k in range(a, z + 1):
        r6.c[f"E{k}"]["f"] = "p2"
    campo_idx = [a + i for i, x in enumerate(mo_rows) if papel_mo(x) == "campo"]
    r6.c[f"B{t}"]["v"] = ("=" + "+".join(f"B{k}" for k in campo_idx)) if campo_idx else 0
    for j, (i, _x) in enumerate(funcoes):
        nm(r6, f"mo.n{j}", f"B{a + i}")
        nm(r6, f"mo.min{j}", f"C{a + i}")
    nm(r6, "mo", f"I{t}")
    nm(r6, "mo.tab", f"A{a}:I{z}")
    nm(r6, "pessoas", f"B{t}")
    nm(r6, "mo.unit.campo", f"H{campo_idx[-1] if campo_idx else a}")
    NM["mo.chk"] = "(" + "+".join(f"{r6.q()}B{k}*({r6.q()}D{k}*(1+{r6.q()}E{k})+{r6.q()}G{k})" for k in range(a, z + 1)) + ")"
    r6.nota("O custo de cada cargo vem da base de custos: salário com adicionais, mais encargos da empresa, mais benefícios. Nenhuma despesa da empresa entra aqui.")
    r6.secao("Profissionais e especialidades que o edital exige")
    esp = D.get("especialidades") or []
    if esp:
        a, z, _ = r6.tab(["Profissional", "Quantos", "Nível", "Especialidade", "Conselho", "Quando cobra", "Executa?", "Está no custo?", "Situação", "O que falta"], "t0ttttttst",
                         [[e[0], e[1], e[2], e[3], e[4], e[5], e[6], e[7], e[8], e[9]] for e in (list(x) + [""] * (10 - len(x)) for x in esp)])
        nm(r6, "esp.sit", f"I{a}:I{z}")
    else:
        a, z, _ = r6.tab(["Profissional", "Quantos", "Nível", "Especialidade", "Conselho", "Quando cobra", "Executa?", "Está no custo?", "Situação", "O que falta"], "t0ttttttst",
                         [["Nenhuma exigência de profissional informada", None, None, None, None, None, None, None, "✓ não exige", None]])
        nm(r6, "esp.sit", f"I{a}:I{z}")
    r6.nota("Profissional exigido só na habilitação não aumenta a equipe de campo. Equipe que o contrato obriga entra como mínimo e vale no lugar da estimativa.")

    # ------------------------------------------------------------------ 7 Custos Operacionais
    r7 = nova("Custos Operacionais", "pre", [34, 16, 18, 16, 16, 16, 18, 48], "Tudo que não é salário",
              '="R$ "&FIXED(«opt»,0)&" por mês, e R$ "&FIXED(«ini»,0)&" pagos antes de começar"')
    r7.secao("Custos com valor")
    ROTULOS = dict(pecas="Peças e materiais", cmms="Sistema de gestão", deslocamentos="Veículo e combustível", ferramentas="Ferramentas", ensaios="Ensaios e calibração",
                   epis="EPIs e uniformes", garantias="Garantias e seguros", treinamentos="Treinamento", residuos="Descarte de resíduos", subcontratacao="Subcontratação",
                   comunicacao="Celular e relatórios", mobilizacao="Implantação", capital_giro="Dinheiro parado até receber", bases="Base, oficina e depósito",
                   plantao="Plantão e sobreaviso", consumiveis="Material de consumo", instalacao="Instalação", outro="Outros")
    rows7 = []
    com_pecas = bool(pecas)
    for chave in ROTULOS:
        o = ops.get(chave) or {}
        if chave == "pecas" and com_pecas:
            rows7.append([ROTULOS[chave], E(None), "=«pec»", "=B{r}/«meses»+C{r}", "=D{r}*12", E(None), ORIGENS["s"], "Vem da aba Peças Preventiva"])
            continue
        if chave == "ferramentas" and tem_ferr:
            rows7.append([ROTULOS[chave], E('=IF(«q.ferr»="Sim",0,«ferr.lista»)'), E(None), "=B{r}/«meses»+C{r}", "=D{r}*12", E(o.get("volta_fim")), ORIGENS["p"],
                          "Compra dividida pelos meses do contrato" + (f". {o.get('fonte')}" if o.get("fonte") else "")])
            continue
        if not o and chave not in ("pecas",):
            continue
        rows7.append([ROTULOS[chave], E(o.get("inicio")), E(o.get("mensal")), "=B{r}/«meses»+C{r}", "=D{r}*12", E(o.get("volta_fim")), classe_fonte(o.get("fonte")), o.get("fonte") or ""])
    if not rows7:
        rows7.append(["Sem custo operacional informado", E(None), E(None), "=B{r}/«meses»+C{r}", "=D{r}*12", E(None), "", "Preencha dados.operacao"])
    a, z, t = r7.tab(["Custo", "Pago no início", "Gasto por mês", "Custo por mês", "12 meses", "Volta no fim", "Origem", "Como foi calculado"], "t22222tt", rows7,
                     ["Total", "=SUM(B{a}:B{z})", "=SUM(C{a}:C{z})", "=SUM(D{a}:D{z})", "=SUM(E{a}:E{z})", "=SUM(F{a}:F{z})", None, None])
    for k, c in (("ini", f"B{t}"), ("op.rec", f"C{t}"), ("opt", f"D{t}"), ("cau", f"F{t}")):
        nm(r7, k, c)
    nm(r7, "op.tab", f"A{a}:D{z}")
    pec_row = next((a + i for i, r in enumerate(rows7) if r[0] == ROTULOS["pecas"]), None)
    if pec_row:
        nm(r7, "op.pec", f"D{pec_row}")
    else:
        NM["op.pec"] = None
    r7.secao("O que o edital cobra e ainda está sem valor")
    rows7b = []
    for chave in ROTULOS:
        o = ops.get(chave) or {}
        if chave == "pecas" or not o:
            continue
        ft = str(o.get("fonte") or "")
        if o.get("pendente"):
            s_ = "! falta valor"
        elif ft.startswith("Não se aplica") or (o.get("mensal") == 0 and not o.get("inicio")):
            s_ = "✓ sem custo"
        else:
            s_ = "✓ na conta"
        rows7b.append([ROTULOS[chave], o.get("exigido", "Conferir"), s_, ft])
    if not rows7b:
        rows7b = [["Nenhum custo pendente informado", "", "✓ sem custo", ""]]
    a, z, _ = r7.tab(["Custo", "Exigido?", "Situação", "Por quê"], "ttst", rows7b)
    for k in range(a - 1, z + 1):
        r7.m.append((k, 4, k, 8))
    nm(r7, "sv", f"C{a}:C{z}")
    a, _, _ = r7.tab(None, "t0", [["Linhas sem valor", '=COUNTIF(«sv»,"! *")']])
    nm(r7, "sem.valor", f"B{a}")
    r7.secao("Ferramentas: comprar, alugar ou dividir")
    if tem_ferr:
        a, z, _ = r7.tab(["Opção", "Compra", "Vale no fim", "Meses de uso", "Parte deste contrato", "Custo por mês", "Situação"], "t220p2s", [
            ["Comprar só para este contrato", E(ferr["compra"]), E(ferr.get("vale_no_fim", 0)), "=«meses»", E(1), "=(B{r}-C{r})/D{r}*E{r}", "! é a conta de hoje"],
            ["Comprar e usar por 5 anos", "=B{a}", E(0), E(60), E(1), "=(B{r}-C{r})/D{r}*E{r}", "! se houver outro contrato depois"],
            ["Dividir com mais um contrato", "=B{a}", E(0), "=«meses»", E(ferr.get("parte_deste_contrato", 0.5)), "=(B{r}-C{r})/D{r}*E{r}", "! se houver outro contrato junto"],
            ["Alugar", None, None, None, None, E(ferr.get("aluguel_mes")), "! falta preço de aluguel" if not ferr.get("aluguel_mes") else "✓ cotado"]])
        nm(r7, "ferr.lista", f"B{a}")
        nm(r7, "ferr.tab", f"A{a}:F{z}")
        r7.nota("A compra sai inteira do caixa no início, mesmo quando o custo é dividido por mês. Por isso aparece na coluna Pago no início. A conta usa a opção mais barata que atende.")
    else:
        r7.tab(None, "t", [["Sem lista de ferramentas a comprar: nenhuma compra entra no preço"]])
        NM["ferr.lista"] = None

    # ------------------------------------------------------------------ 8 BDI e Preço
    r8 = nova("BDI e Preço", "con", [40, 18, 16, 16, 18, 24], "Do custo ao preço",
              tot('=IF(«lucro»<0,"O custo e os tributos passam do lance em R$ ","Depois do custo e dos tributos, sobram R$ ")&FIXED(ABS(«lucro»),0)&" por mês"'))
    r8.secao("Formação do preço dos serviços" if inclui else "Formação do preço")
    a, z, _ = r8.tab(["Parcela", "Por mês", "Do lance"], "t2p", [[n, f, "=IF(«lance»=0,0,B{r}/«lance»)"] for n, f in (
        ("Equipe", "=«mo»"), ("Operação", "=«opt»-«op.pec»"), ("Peças e materiais", "=«op.pec»"), ("Custo direto", None), ("Contingência", None), ("Custo", None),
        ("Tributos", "=«lance»*«trib.pct»"), ("Lucro", None), ("Lance", "=«lance»"))])
    r8.c[f"B{a + 3}"]["v"] = f"=SUM(B{a}:B{a + 2})"
    r8.c[f"B{a + 4}"]["v"] = f"=B{a + 3}*«cont.pct»"
    r8.c[f"B{a + 5}"]["v"] = f"=B{a + 3}+B{a + 4}"
    r8.c[f"B{a + 7}"]["v"] = f"=B{a + 8}-B{a + 5}-B{a + 6}"
    for i in (3, 5, 7, 8):
        for c in "ABC":
            r8.c[f"{c}{a + i}"]["st"] = "tot"
    for k, i in (("p.mo", 0), ("cd", 3), ("cont", 4), ("custo", 5), ("trib", 6), ("lucro", 7), ("p.lance", 8)):
        nm(r8, k, f"B{a + i}")
    nm(r8, "margem", f"C{a + 7}")
    nm(r8, "form.tab", f"A{a}:C{a + 8}")
    r8.graf.append(dict(tipo="bar", nome="Para onde vai o dinheiro, em R$ por mês", cat=f"A{a}:A{a + 7}", val=f"B{a}:B{a + 7}", em=f"D{a - 1}", ate=a + 8, dep=a + 8,
                        cor=["#9A8CC4", "#9A8CC4", "#9A8CC4", "#514279", "#9A8CC4", "#514279", "#9A8CC4", "#C08008"]))
    if inclui:
        r8.secao("No sistema do órgão: serviços mais verba de peças")
        a0 = r8.r + 1
        B = lambda k: f"B{a0 + k}"  # noqa: E731
        r8.tab(["Parcela", "Por mês", "Como é calculado"], "t2t", [
            ["Lance dos serviços", "=«lance»", "Lance no sistema menos a verba de peças por mês, em centavos"],
            ["Verba de peças por mês", "=«verba»/«meses»", "Verba por ano ÷ meses do contrato"],
            ["Lance no sistema do órgão", "=«lance.sis»", "O que se digita no sistema: total de 12 meses ÷ 12"],
            ["Tributos sobre a verba", f"={B(1)}*«trib.pec»", "Alíquota sobre a venda de peças"],
            ["Custo das peças se a verba for toda usada", "=«vb.custo»/«meses»", "Custo de varejo pesquisado, por mês"],
            ["Lucro dos serviços", "=«lucro»", "Da formação do preço dos serviços"],
            ["Lucro da verba de peças", f"={B(1)}-{B(3)}-{B(4)}", "Verba menos tributos e custo das peças"],
            ["Lucro no sistema", f"={B(5)}+{B(6)}", "Serviços mais verba de peças"],
            ["Margem no sistema", f"=IF({B(2)}=0,0,{B(7)}/{B(2)})", "Lucro no sistema ÷ lance no sistema"],
            ["Custo no sistema", f"=«custo»+{B(4)}", "Custo dos serviços mais custo das peças da verba"],
            ["Tributos no sistema", f"=«trib»+{B(3)}", "Tributos dos serviços mais os da verba"],
            ["Teto dos serviços", f"=«teto.sis»-{B(1)}", "Teto no sistema menos a verba de peças por mês"],
            ["Sem lucro nem prejuízo no sistema", f"=ROUNDUP(MAX(0,(«custo»-{B(6)})/(1-«trib.pct»))+{B(1)},2)", "Preço total em que o lucro no sistema é zero"],
            ["Piso com a margem mínima no sistema", f"=ROUNDUP(MAX(0,(«custo»-{B(6)}+«marg.min»*{B(1)})/(1-«trib.pct»-«marg.min»))+{B(1)},2)",
             "Menor lance total que ainda atinge a margem mínima"],
            ["Limite do edital: abaixo dele o preço é inexequível", "=«inex»*«teto.sis»", "Fração do teto no sistema; é o único limite de preço mínimo do edital"]])
        r8.c[B(8)]["f"] = "p"
        for k, nome in ((0, "lance.srv"), (1, "verba.m"), (4, "vbc.m"), (3, "trib.vb"), (6, "lucro.vb"), (7, "lucro.sis"), (8, "margem.sis"), (9, "custo.sis"),
                        (10, "trib.sis"), (11, "teto.srv"), (12, "zero.sis"), (13, "piso.sis"), (14, "lim.sis")):
            nm(r8, nome, B(k))
        r8.nota("Os serviços e a verba de peças aparecem juntos porque o edital manda lançar o total no sistema. A verba só é paga com peça autorizada pelo fiscal: "
                "a margem do sistema supõe a verba toda usada ao custo de varejo informado.")
    r8.secao("Limites dos serviços" if inclui else "Limites")
    a, z, _ = r8.tab(["Limite", "Por mês", "Situação"], "t2s", [
        ["Teto do edital", "=«teto»", ""],
        ["Sem lucro nem prejuízo", "=ROUNDUP(«custo»/(1-«trib.pct»),2)", sit("OR(«teto»=0,B{r}<=«teto»)", tok="cabe no teto", tru="acima do teto")],
        ["Piso com a margem mínima", "=ROUNDUP(«custo»/(1-«trib.pct»-«marg.min»),2)", sit("OR(«teto»=0,B{r}<=«teto»)", tok="cabe no teto", tru="acima do teto")],
        ["Um centavo abaixo do piso", "=«piso»-0.01", sit("(B{r}*(1-«trib.pct»)-«custo»)/B{r}<«marg.min»", tok="já não atinge", tru="rever o arredondamento")],
        ["Lance seguinte, abaixo do piso", "=«piso»-«decr»", '=IF(«decr»=0,"! informar a diferença entre lances","! margem de "&FIXED((B{r}*(1-«trib.pct»)-«custo»)/B{r}*100,1)&"%")'],
        ["Quanto o custo precisa cair no teto", "=IF(«teto»=0,0,MAX(0,«custo»-«teto»*(1-«trib.pct»-«marg.min»)))", sit("B{r}=0", "TRUE", tok="nada", tal="para a margem mínima")],
        ["Economia para o órgão", "=«teto»-«lance»", ""]])
    nm(r8, "zero", f"B{a + 1}")
    nm(r8, "piso", f"B{a + 2}")
    r8.r -= 1
    a, _, _ = r8.tab(None, "tps", [["Maior desconto possível com a margem mínima", tot("=IF(«teto»=0,0,1-«piso»/«teto»)"), sit("B{r}>=0", tok="há espaço", tru="sem espaço")],
                                   ["Acréscimo sobre o custo direto (BDI): lance ÷ (equipe + operação + peças) − 1", "=IF(«cd»=0,0,«lance»/«cd»-1)", ""]])
    nm(r8, "desc.max", f"B{a}")
    r8.secao("Tabela de lances")
    if inclui:
        lucro_lance = "=(B{r}-«verba.m»)*(1-«trib.pct»)-«custo»+«verba.m»*(1-«trib.pec»)-«vbc.m»"
    else:
        lucro_lance = "=B{r}*(1-«trib.pct»)-«custo»"
    r8.tab(["Desconto sobre o teto", "Lance por mês" + (" no sistema" if inclui else ""), "Margem", "Lucro por mês", "Total do contrato", "Situação"], "p2p22s",
           [[E(x / 1000), tot("=ROUNDDOWN(«teto»*(1-A{r}),2)"), "=IF(B{r}=0,0,D{r}/B{r})", lucro_lance, "=ROUND(B{r}*«meses»,2)",
             sit("C{r}>=«marg.min»", "C{r}>=0", tok="atinge a margem", tal="lucro abaixo do mínimo", tru="prejuízo")] for x in (0, 10, 25, 50, 75, 100, 125, 150, 200, 250, 300)])
    nm(r8, "tab.lances", f"A{r8.r - 12}:E{r8.r - 2}")
    r8.nota("Antes de cada lance: o preço unitário cabe no máximo, a equipe continua a mesma e o total por 12 meses fecha ao centavo. O piso é arredondado para cima, para a margem nunca ficar abaixo da mínima.")

    # ------------------------------------------------------------------ 9 Exequibilidade
    r9 = nova("Exequibilidade", "con", [36, 17, 17, 17, 17, 21, 17, 17, 22], "O contrato se paga?",
              tot('=IF(«lucro»>=0,"Sim: sobram R$ ","Não neste lance: faltam R$ ")&FIXED(ABS(«lucro»*«meses»),0)&" no contrato. O caixa chega a faltar R$ "&FIXED(-«cx.min»,0)&" no mês "&«cx.mes»'))
    r9.secao("Resultado")
    r9.tab(["Parcela", "Por mês", "12 meses", "No contrato", "Da receita", "De onde vem"], "t222pl",
           [[n, f"=«{k}»", "=B{r}*12", "=B{r}*«meses»", "=IF(«lance»=0,0,B{r}/«lance»)", L(o)] for n, k, o in (
               ("Receita", "p.lance", "Resumo Executivo"), ("Equipe", "mo", "Custos MO"), ("Operação e peças", "opt", "Custos Operacionais"),
               ("Contingência", "cont", "BDI e Preço"), ("Tributos", "trib", "BDI e Preço"), ("Lucro", "lucro", "BDI e Preço"))])
    if inclui:
        r9.nota("Esta tabela e o caixa mês a mês são só dos serviços. A verba de peças, os limites do edital e a margem no sistema do órgão estão em BDI e Preço e nos testes abaixo.")
        r9.r -= 1
    r9.secao("Testes")
    ta = r9.r + 1
    hd = ["Teste", "Resultado", "Limite", "Situação", "O que fazer"]
    r9.tab(hd, "t22st", tot([
        ["Preço dentro do teto", "=«lance»", "=«teto»", sit("OR(C{r}=0,B{r}<=C{r})", tok="dentro", tru="acima"), "Não passar do teto"],
        ["Lance baixo demais pelo edital", "=«lance»", "=«teto»*«inex»", sit("B{r}>=C{r}", "TRUE", tok="acima", tal="o órgão pode pedir prova"), "Guardar esta planilha como prova"],
        ["Caixa no pior mês", "=-«cx.min»", "=«caixa»", sit("AND(C{r}>0,B{r}<=C{r})", "C{r}=0", tok="cabe", tal="informar o caixa livre", tru="falta caixa"), "Reservar antes do início"],
        ["Redução máxima por desempenho", "=«lance»*«glosa»", "=MAX(0,«lucro»)", sit("B{r}<=C{r}", "TRUE", tok="o lucro cobre", tal="passa do lucro"), "Guardar prova de cada atendimento"],
        ["Peças compradas antes de receber", "=«verba»/12", "=«caixa»", sit("AND(C{r}>0,B{r}<=C{r})", "TRUE", tok="cabe", tal="adianta a compra"), "Aprovar o orçamento e faturar junto"]]))
    r9.r -= 1
    extra = [["Margem", "=«margem.sis»" if inclui else "=«margem»", "=«marg.min»", sit("B{r}>=C{r}", "B{r}>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"), "Responder às perguntas do Resumo"],
             ["Horas da equipe", "=«cob»", 1, sit("B{r}>=C{r}", tru="falta gente"), "Rever a equipe"],
             ["Horas no primeiro mês", "=«cob1»", 1, sit("B{r}>=C{r}", "B{r}>=0.9", tal="aperta", tru="falta gente"), "Reforçar a vistoria inicial"]]
    if any(garantidas):
        extra.append(["Margem com a quantidade garantida", "=IF(«lance»*«garantida.pct»=0,0,(«lance»*«garantida.pct»*(1-«trib.pct»)-«custo»)/(«lance»*«garantida.pct»))", "=«marg.min»",
                      sit("B{r}>=C{r}", "B{r}>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"), "Mostra o risco se o órgão comprar só o garantido"])
    r9.tab(None, "tppst", extra)
    for k in range(ta - 1, r9.r - 1):
        r9.m.append((k, 5, k, 9))
    for k in range(ta, r9.r - 1):
        if str(r9.c.get(f"A{k}", {}).get("v", "")).startswith("Margem com a quantidade garantida"):
            r9.c[f"B{k}"]["f"] = "p"
            r9.c[f"C{k}"]["f"] = "p"
    r9.secao("Caixa mês a mês")
    r9.nota("Mês 0 é antes do início. O órgão paga no prazo da aba Premissas e retém os tributos no pagamento. A compra de ferramentas e a implantação saem do caixa no mês 0; a caução volta no fim.")
    r9.r -= 1
    a, z, _ = r9.tab(["Mês", "Entra", "Sai", "Saldo do mês", "Saldo acumulado"], "02222", [
        [m, "=IF(AND(A{r}>«receb»,A{r}<=«meses»+«receb»),«lance»-«trib»,0)+IF(A{r}=«meses»+«receb»,«cau»,0)",
         "=IF(A{r}=0,«ini»+«cau»,IF(A{r}<=«meses»,«custo»-«ini»/«meses»,0))", "=B{r}-C{r}", "=SUM(D${a}:D{r})"] for m in range(0, 16)])
    for k in range(a, z + 1):
        r9.c[f"A{k}"]["f"] = "0"
    nm(r9, "cx", f"E{a}:E{z}")
    nm(r9, "cx.m", f"A{a}:A{z}")
    nm(r9, "cx.tab", f"A{a}:E{z}")
    r9.graf.append(dict(tipo="column", nome="Saldo acumulado no caixa", cat=f"A{a}:A{z}", val=f"E{a}:E{z}", em=f"F{a - 1}", ate=a + 12))
    a_cx = r9.r
    a, _, _ = r9.tab(None, "t2", [["Ponto mais baixo", "=MIN(«cx»)"], ["Saldo final", "=INDEX(«cx»,«meses»+«receb»+1)"], ["Diferença para o lucro do contrato", "=ROUND(B%d-«lucro»*«meses»,2)" % (r9.r + 1)], ["Dinheiro que precisa estar disponível (giro)", "=MAX(0,-B%d)" % a_cx]])
    nm(r9, "giro", f"B{a + 3}")
    nm(r9, "cx.min", f"B{a}")
    nm(r9, "cx.fim", f"B{a + 1}")
    nm(r9, "cx.dif", f"B{a + 2}")
    r9.r -= 1
    a, _, _ = r9.tab(None, "t0", [["Mês do ponto mais baixo", "=INDEX(«cx.m»,MATCH(«cx.min»,«cx»,0))"]])
    nm(r9, "cx.mes", f"B{a}")
    r9.secao("Cenários")
    r9.nota("As células amarelas multiplicam a base: 1 mantém, 2 dobra. Corretivas e produtividade mudam as horas. Peças mudam o custo.")
    r9.r -= 1
    cens = D.get("cenarios") or [
        {"nome": "Difícil", "corretivas": 2, "pecas": 1.5, "produtividade": 0.9, "atraso": 1},
        {"nome": "Como está", "corretivas": 1, "pecas": 1, "produtividade": 1, "atraso": 0},
        {"nome": "Favorável", "corretivas": 0.6, "pecas": 0.6, "produtividade": 1, "atraso": 0}]

    def cen(c):
        custo_cen = "=«custo»+«op.pec»*(1+«cont.pct»)*(C{r}-1)" + ("+«vbc.m»*C{r}" if inclui else "")
        margem_cen = ("=IF(«lance.sis»=0,0,(«lance»*(1-«trib.pct»)+«verba.m»*(1-«trib.pec»)-F{r})/«lance.sis»)" if inclui
                      else "=IF(«lance»=0,0,(«lance»*(1-«trib.pct»)-F{r})/«lance»)")
        return [c.get("nome", "Cenário"), E(c.get("corretivas", 1)), E(c.get("pecas", 1)), E(c.get("produtividade", 1)), E(c.get("atraso", 0)),
                custo_cen, margem_cen,
                "=IF(«h.tot»+«corr.hm»*(B{r}-1)=0,0,«h.tem»*D{r}/(«h.tot»+«corr.hm»*(B{r}-1)))",
                '=IF(H{r}<1,"✕ falta gente",IF(G{r}<0,"✕ prejuízo",IF(G{r}<«marg.min»,"! abaixo do mínimo","✓ fecha")))']

    a, z, _ = r9.tab(["Cenário", "Corretivas ×", "Peças ×", "Produtividade ×", "Meses a mais para receber", "Custo por mês", "Margem", "Tem ÷ necessário", "Situação"], "t11102pps", [cen(c) for c in cens])
    for k in range(a, z + 1):
        for c in "BCD":
            r9.c[f"{c}{k}"]["f"] = "1"
    nm(r9, "cen.tab", f"A{a}:I{z}")
    def fk(k):  # custo do cenário só dos serviços: o caixa mês a mês não inclui a verba de peças
        return f"(F{k}-«vbc.m»*C{k})" if inclui else f"F{k}"

    r9.tab(["Caixa no pior mês", *[c.get("nome", "Cenário") for c in cens]], "t" + "2" * len(cens), [
        ["Ponto mais baixo, em R$"] + [f"=MIN(-«ini»-(«receb»+E{k})*({fk(k)}-«ini»/«meses»),-«ini»+«meses»*(«lance»-«trib»-{fk(k)}+«ini»/«meses»))" for k in range(a, z + 1)],
        ["Se o órgão atrasar mais um mês"] + [f"=MIN(-«ini»-(«receb»+E{k}+1)*({fk(k)}-«ini»/«meses»),-«ini»+«meses»*(«lance»-«trib»-{fk(k)}+«ini»/«meses»))" for k in range(a, z + 1)]])
    r9.nota("No limite do edital, aceite e pagamento somam mais de um mês. Conte com a segunda linha para reservar dinheiro.")
    r9.secao("O que mais mexe na margem")

    def sen(n, d):
        return [n, d, tot("=«margem»-B{r}*(1+«cont.pct»)/«lance»"), tot("=C{r}-«margem»")]

    sens = [sen("Uma pessoa a mais em campo", "=«mo.unit.campo»"), sen("Peças e materiais em dobro", "=«op.pec»"), sen("Equipe 5% mais cara", "=«mo»*0.05"),
            sen("Plantão de R$ 1.000 por mês", 1000), sen("Gasolina 20% mais cara", "=«km»/«kml»*«gasol»*0.2"), sen("Peças e materiais pela metade", "=-«op.pec»/2")]
    if tem_ferr:
        sens.insert(2, sen("Ferramentas em dobro", "=«ferr.lista»/«meses»"))
        sens.append(sen("Ferramentas já existentes", '=-IF(«q.ferr»="Sim",0,«ferr.lista»/«meses»)'))
    if inclui:
        sens += [["Custo das peças da verba 20% mais caro", "=«vbc.m»*0.2", "=«margem.sis»-B{r}/«lance.sis»", "=C{r}-«margem.sis»"],
                 ["Verba de peças usada pela metade", "=-«vbc.m»/2", "=(«lucro.sis»-(«verba.m»*(1-«trib.pec»)-«vbc.m»)/2)/(«lance.sis»-«verba.m»/2)", "=C{r}-«margem.sis»"],
                 ["Nenhuma peça da verba usada", "=-«vbc.m»", "=«margem»", "=C{r}-«margem.sis»"]]
    s0 = r9.r + 1
    if inclui:  # a contingência não incide sobre o custo das peças da verba
        sens.append(["Todos os custos que sobem, juntos", f'=SUMIF(B{s0}:B{s0 + len(sens) - 1},">0")',
                     "=«margem.sis»-((B{r}-«vbc.m»*0.2)*(1+«cont.pct»)+«vbc.m»*0.2)/«lance.sis»", "=C{r}-«margem.sis»"])
    else:
        sens.append(["Todos os custos que sobem, juntos", f'=SUMIF(B{s0}:B{s0 + len(sens) - 1},">0")', "=«margem»-B{r}*(1+«cont.pct»)/«lance»", "=C{r}-«margem»"])
    a, z, _ = r9.tab(["Se mudar só isto", "Custo a mais por mês", "Margem fica em", "Diferença"], "t2pp", sens)
    nm(r9, "sen.tab", f"A{a}:D{z}")
    r9.graf.append(dict(tipo="bar", nome="Quanto a margem sobe ou desce", cat=f"A{a}:A{z}", val=f"D{a}:D{z}", em=f"E{a - 1}", ate=z, nf="+0.0%;-0.0%"))
    r9.secao("Valor de ruptura")
    r9.tab(["Item", "Multiplicador em que o lucro chega a zero", "Situação"], "t1s", [
        ["Peças e materiais", tot("=IF(«op.pec»=0,0,1+«lucro»/(«op.pec»*(1+«cont.pct»)))"), sit("OR(B{r}=0,B{r}>=1)", "TRUE", tok="aguenta além do previsto", tal="já está acima da ruptura")],
        ["Custo total", ("=IF(«custo.sis»=0,0,(«lance»*(1-«trib.pct»)+«verba.m»*(1-«trib.pec»))/«custo.sis»)" if inclui
                         else "=IF(«custo»=0,0,«lance»*(1-«trib.pct»)/«custo»)"), sit("B{r}>=1", tok="aguenta além do previsto", tru="já está acima da ruptura")]])
    r9.nota("Sem evidência para dizer quanto um custo varia, esta tabela mostra até onde ele pode subir antes de o contrato dar prejuízo.")
    r9.secao("Até onde cada item aguenta")
    r9.tab(["Item", "Hoje", "Limite para não ter prejuízo", "Limite para a margem mínima"], "t222", [
        (["Custo por mês no sistema", "=«custo.sis»", "=«lance»*(1-«trib.pct»)+«verba.m»*(1-«trib.pec»)", "=«lance»*(1-«trib.pct»)+«verba.m»*(1-«trib.pec»)-«lance.sis»*«marg.min»"]
         if inclui else ["Custo por mês", "=«custo»", "=«lance»*(1-«trib.pct»)", "=«lance»*(1-«trib.pct»-«marg.min»)"]),
        *tot([["Equipe por mês", "=«mo»", "=«mo»+«lucro»/(1+«cont.pct»)", "=«mo»+(«lucro»-«lance»*«marg.min»)/(1+«cont.pct»)"],
              ["Operação e peças por mês", "=«opt»", "=«opt»+«lucro»/(1+«cont.pct»)", "=«opt»+(«lucro»-«lance»*«marg.min»)/(1+«cont.pct»)"]])])

    # ------------------------------------------------------------------ 10 Obrigações e SLA
    r10 = nova("Obrigações e SLA", "pre", [22, 38, 16, 18, 18, 26, 26, 22, 14, 14], "O que o edital cobra e onde está o custo",
               '=COUNTA(«ob.tema»)&" obrigações. "&«sem.valor»&" custos ainda sem valor e "&«tc.div»&" temas em que os documentos divergem"')
    r10.secao("Obrigações")
    obs = [list(x) + [None] * (11 - len(x)) for x in (D.get("obrigacoes") or [])]
    if not obs:
        obs = [["Nenhuma obrigação informada", "Preencha dados.obrigacoes", None, None, None, None, None, None, None, None, None]]
    a, z, _ = r10.tab(["Obrigação", "O que pede", "Prazo", "O que o prazo mede", "Como conta", "Como comprovar", "Onde está o custo", "Termo", "Risco"], "tt0ttttts",
                      [[x[0], E(x[1]), E(x[2]), x[7] or "", x[8] or "", x[3] or "", x[4] or "", x[5] or "", RISCO.get(x[6], x[6] or "")] for x in obs])
    for k in range(a, z + 1):
        r10.c[f"C{k}"]["f"] = "t"
    nm(r10, "ob.tema", f"A{a}:A{z}")
    ex_c = [x for x in (carga.get("exigencias") or []) if x.get("precisa_de_custo")]
    custo_ref = D.get("custo_ref") if isinstance(D.get("custo_ref"), dict) else None
    if ex_c:
        r10.secao("Exigências de execução: a atividade que a cumpre e a linha de custo que a paga")
        linhas_e = []
        for x in ex_c:
            ativ = "; ".join(str(y) for y in x.get("atividades") or [])
            if x["situacao"] in ("na conta", "horas parciais"):
                s_ativ = "✓ tem atividade" if x["situacao"] == "na conta" else "! atividade sem duração"
            elif x["situacao"] == "justificada":
                s_ativ = "! sem atividade, com motivo"
                ativ = ativ or x.get("motivo", "")
            else:
                s_ativ = "✕ sem atividade"
            custos = [str(c) for c in (custo_ref or {}).get(x["id"]) or []]
            s_custo = "! falta ligar ao custo" if custo_ref is None else ("✓ tem linha de custo" if custos else "✕ sem linha de custo")
            linhas_e.append([x["id"], x["texto"], ativ, x.get("horas_mes") or 0, s_ativ, ", ".join(custos), s_custo])
        a4, z4, _ = r10.tab(["Exigência", "O que pede", "Atividade que a cumpre", "Horas por mês", "Situação da atividade", "Linha de custo", "Situação do custo"], "ttt1sts", linhas_e)
        nm(r10, "el.ativ", f"E{a4}:E{z4}")
        nm(r10, "el.custo", f"G{a4}:G{z4}")
        r10.nota("Margem positiva não prova que a exigência está paga: cada exigência de execução precisa de uma atividade e de uma linha de custo. "
                 "Sem atividade, com motivo, vale a justificativa registrada na análise.")
    r10.secao("Termo de referência contra minuta do contrato: 14 temas")
    temas = D.get("temas") or []
    if temas:
        a, z, _ = r10.tab(["Tema", "O termo diz", "Situação", "O contrato diz", "", "O que muda no custo ou no prazo", "O que a conta usa"], "ttstttt",
                          [[x.get("tema"), x.get("termo") or x.get("tr"), SITUACAO_TEMA.get(x.get("situacao"), x.get("situacao")), x.get("contrato") or x.get("min"), None, x.get("efeito"), x.get("uso")] for x in temas])
        for k in range(a - 1, z + 1):
            r10.m.append((k, 4, k, 5))
            r10.c.pop(f"E{k}", None)
    else:
        a, z, _ = r10.tab(["Tema", "O termo diz", "Situação", "O contrato diz", "", "O que muda no custo ou no prazo", "O que a conta usa"], "ttstttt",
                          [["Nenhum tema comparado", None, "! nenhum fala", None, None, None, None]])
        r10.c.pop(f"E{a}", None)
    nm(r10, "tc.sit", f"C{a}:C{z}")
    a, _, _ = r10.tab(None, "t0", [["Temas que divergem", '=COUNTIF(«tc.sit»,"✕*")']])
    nm(r10, "tc.div", f"B{a}")

    # ------------------------------------------------------------------ 11 Peças Preventiva
    r11 = nova("Peças Preventiva", "pre", [38, 12, 15, 14, 14, 14, 16, 15, 12, 13, 24, 15, 16, 34], "Peças e materiais dentro da mensalidade",
               '="R$ "&FIXED(«pec»,0)&" por mês. O que sai da verba do órgão aparece embaixo e não entra no preço"')
    r11.secao("Na mensalidade")
    rows11 = []
    for x in pecas:
        desc, anual, unit, trat, estq, prazo, un_pac, frete, imp, loja, data, certeza = x[:12]
        rows11.append([desc, E(anual), E(unit), E(imp or 0), E(un_pac or 1), E(frete or 0), "=(C{r}*(1+D{r})+F{r})/E{r}", "=B{r}*G{r}/12", E(estq), E(prazo), loja or "", data or "", certeza or "estimativa",
                       x[12] if len(x) > 12 else ""])
    if not rows11:
        rows11 = [["Nenhuma peça informada", E(None), E(None), E(0), E(1), E(0), "=(C{r}*(1+D{r})+F{r})/E{r}", "=B{r}*G{r}/12", E(None), E(None), "", "", "", ""]]
    a, z, t = r11.tab(["Item", "Por ano", "Preço do pacote", "Impostos", "Unidades no pacote", "Frete do pacote", "Custo unitário", "Por mês", "Estoque mínimo", "Reposição, dias", "Loja", "Data", "Quão certo", "Link"],
                      "t022020200" + "tttt", rows11,
                      ["Total", None, None, None, None, None, None, "=SUM(H{a}:H{z})*«q.pec»", None, None, None, None, None, None])
    for k in range(a, z + 1):
        r11.c[f"D{k}"]["f"] = "p"
        r11.c[f"E{k}"]["f"] = "0"
        r11.c[f"G{k}"]["f"] = "2"
        r11.c[f"I{k}"]["f"] = "0"
        r11.c[f"J{k}"]["f"] = "0"
    nm(r11, "pec", f"H{t}")
    r11.nota("Custo unitário é o preço do pacote, mais impostos e frete, dividido pelas unidades: o custo posto no local. Peça sem cotação entra como estimativa.")
    r11.secao("Na verba do órgão: preços pesquisados e um exemplo de uso")
    verba_rows = []
    cot = ((D.get("cotacoes") or {}).get("pecas") or [])
    trocas = {t_["peca"]: t_["quantidade"] for t_ in ((D.get("verba_pecas") or {}).get("trocas") or [])}
    for c in cot:
        if c["peca"] not in trocas:
            continue
        lj = sorted(c.get("lojas") or [], key=lambda x: x["preco"])
        onde = (lj[0]["loja"].split(",")[0] + (f" e mais {len(lj) - 1}" if len(lj) > 1 else "")) if lj else "a cotar"
        est = c.get("estimativa") or (lj and sorted(x["preco"] for x in lj)[len(lj) // 2]) or 0
        verba_rows.append([c["peca"], E(trocas[c["peca"]]), c.get("menor_preco") or 0, est, E(0), "=D{r}+E{r}", "=B{r}*F{r}", c.get("quantidade") or "", len(lj), onde,
                           (lj[0].get("data") or (D.get("cotacoes") or {}).get("data") or "") if lj else "", {"exata": "peça exata", "parecida": "parecida", "a_cotar": "a cotar"}.get(c.get("tipo"), c.get("tipo") or "")])
    if verba_rows:
        a, z, t = r11.tab(["Peça", "Trocas no ano", "Menor preço", "Estimativa", "Frete", "Custo posto", "Total no ano", "No local", "Lojas", "Onde achar", "Data", "Quão certo"], "t02222200ttt",
                          verba_rows, ["Total", None, None, None, None, None, "=SUM(G{a}:G{z})", None, None, None, None, None])
        nm(r11, "vb.uso", f"G{t}")
        r11.r -= 1
        r11.tab(None, "tp", [["Uso da verba no exemplo", "=IF(«verba»=0,0,«vb.uso»/«verba»)"]])
        r11.r -= 1
        r11.tab(None, "t2", [["Dinheiro adiantado em peças, por mês", "=«vb.uso»/12"], ["Sobra da verba no exemplo", "=«verba»-«vb.uso»"]])
        r11.nota("As trocas são exemplo, porque o edital não traz histórico. A lista completa de peças pesquisadas, com lojas e links, está no painel.")
    else:
        NM["vb.uso"] = None
        r11.tab(None, "t", [["Sem peças pesquisadas para a verba do órgão"]])

    # ------------------------------------------------------------------ 12 Equipamentos
    r12 = nova("Equipamentos", "pre", [44, 13, 12, 13, 14, 15, 15, 16, 13, 36, 16, 14, 13, 11], "Quantos são, quanto tempo levam e quem faz",
               '=«eq.total»&" equipamentos e "&FIXED(«h.tot»,0)&" horas por mês"')
    r12.secao("Tempos")
    ia = r12.r + 1
    lin, tipos_linha = [], []
    def criticidade_da_carga(nome):
        n = str(nome).lower()
        for f in familias_carga:
            g = str(f.get("grupo", "")).lower()
            if g and f.get("criticidade") and (g in n or n in g):
                return f["criticidade"]
        return None

    for x in eqs:
        item, desc, qtd, perio, tempo, unidade, crit, tipo, quem, local, obs, visita, vezes, extra = x
        tipo = tipo or "Serviço"
        if tipo == "Equipamento":
            nome = f"{item}. {desc}" if desc and str(item) != str(desc) else str(desc or item)
            crit = crit or criticidade_da_carga(nome) or criticidade_da_carga(desc or item)
            lin.append([nome, "Equipamento", E(qtd), None, None, None, None, "Grupo", local or "", "", None, str(crit).capitalize() if crit else "", None, None])
            tipos_linha.append("Equipamento")
            continue
        h_vez = tempo / 60 if (tempo is not None and unidade == "Minutos") else tempo
        v_ano = vezes if vezes is not None else (round(365 / perio, 2) if perio else None)
        if visita in VISITAS:
            h_vez = f"=«jorn»/«dia.{VISITAS[visita]}»"
        elif visita == "falha":
            v_ano = "=«falha»*12"
            h_vez = "=«h.corr»"
        lin.append(["  " + str(desc or item), tipo, E(qtd), E(v_ano), "=M{r}+N{r}", "=C{r}*D{r}*E{r}", "=F{r}/12*«q.corr»" if tipo == "Corretiva" else "=F{r}/12",
                    quem or "Qualquer um", local or "", obs or "", ("=0" if visita == "mes2" else "=F{r}") if tipo == "Início" else None,
                    "", E(h_vez), E(extra or 0)])
        tipos_linha.append(tipo)
    if not lin:
        lin = [["Sem equipamentos informados", "Serviço", E(1), E(0), "=M{r}+N{r}", "=C{r}*D{r}*E{r}", "=F{r}/12", "Qualquer um", "", "", None, "", E(0), E(0)]]
        tipos_linha = ["Serviço"]
    a, z, t = r12.tab(["Equipamento ou serviço", "Tipo", "Quantidade", "Vezes por ano (falhas por ano, na corretiva)", "Horas por vez (tempo + extra)", "Horas por ano", "Horas por mês", "Quem faz (perfil)", "Local", "Observação", "Horas no primeiro mês", "Criticidade", "Tempo, horas por vez", "Extra, horas por vez"],
                      "tt02211ttt1t22", lin,
                      ["Total", None, '=SUMIF(B{a}:B{z},"Equipamento",C{a}:C{z})', None, None, '=SUMIF(B{a}:B{z},"<>Equipamento",F{a}:F{z})',
                       '=SUMIF(B{a}:B{z},"<>Equipamento",G{a}:G{z})', None, None, None, "=SUM(K{a}:K{z})", None, None, None])
    assert a == ia
    for k, tp in zip(range(a, z + 1), tipos_linha, strict=True):
        r12.c[f"D{k}"]["f"] = "2"
        r12.c[f"E{k}"]["f"] = "2"
        r12.c[f"M{k}"]["f"] = "2"
        r12.c[f"N{k}"]["f"] = "2"
        if tp == "Equipamento":
            for c in "ABCDEFGHIJLMN":
                if c != "C":
                    r12.c[f"{c}{k}"]["st"] = "grp"
            n = 0
            while k + 1 + n <= z and tipos_linha[k + 1 + n - a] == "Rotina":
                n += 1
            r12.c[f"G{k}"].update(v=f"=SUM(G{k + 1}:G{k + n})" if n else None, f="1")
    for k, c in (("eq.tipo", "B"), ("eq.hm", "G"), ("eq.ha", "F"), ("eq.quem", "H"), ("eq.h1", "K")):
        nm(r12, k, f"{c}{a}:{c}{z}")
    nm(r12, "eq.total", f"C{t}")
    cabecalhos = [a + i for i, tp in enumerate(tipos_linha) if tp == "Equipamento"]
    primeira_visita = next((i for i, x in enumerate(eqs) if x[11] in VISITAS), None)
    if primeira_visita is not None:
        hdr = max((k for k in cabecalhos if k <= a + primeira_visita), default=None)
    else:
        hdr = None
    if hdr:
        nm(r12, "cass.n", f"C{hdr}")
        nm(r12, "cass.hm", f"G{hdr}")
    r12.nota("Horas são de trabalho por pessoa. Uma dupla por 1 hora conta 2. Nos aparelhos de ar-condicionado, cada pessoa faz um aparelho; a visita maior entra no lugar da mensal.")
    r12.nota("Horas por ano = quantidade × vezes por ano × (tempo + extra). O extra é o que o ritmo por dia não cobre (acesso, deslocamento interno). Na corretiva, vezes por ano são as falhas por aparelho no ano e horas por vez são as horas de cada falha.")
    cap = D.get("capacidade_por_local") or []
    if cap:
        r12.secao("Conta básica de viabilidade: tipo, capacidade e local")
        a2, z2, _ = r12.tab(["Tipo e capacidade", "Local", "Quantidade", "TR cada", "TR total", "Família"], "tt011t",
                            [[c[0], c[1], E(c[2]), E(c[3]), "=C{r}*D{r}", c[4] if len(c) > 4 else ""] for c in cap])
        for k in range(a2, z2 + 1):
            r12.c[f"D{k}"]["f"] = "2"
        fams = list(dict.fromkeys((c[4] if len(c) > 4 else "") for c in cap))
        x, y, _ = r12.tab(["Por família", "Local", "Quantidade", "", "TR total", ""], "tt0t1t",
                          [[f or "Todos", "", f'=SUMIF(F{a2}:F{z2},"{f}",C{a2}:C{z2})', None, f'=SUMIF(F{a2}:F{z2},"{f}",E{a2}:E{z2})', None] for f in fams])
        for k in range(x - 1, y + 1):
            r12.c.pop(f"F{k}", None)
            r12.c.pop(f"D{k}", None)
        r12.nota("Uma linha por local de atendimento: aparelhos, capacidade em TR, horas, pessoas, quilômetros a 12 km por litro e gasolina. Com mais de um local, uma linha por local, com km de ida e volta e viagens por mês.")
    r12.secao("Deslocamento")
    r12.tab(["Item", "Valor", "Unidade"], "t2t", [["Quilômetros por mês", "=«km»", "km"], ["Litros por mês", "=IF(«kml»=0,0,«km»/«kml»)", "litros"],
                                                 ["Gasolina por mês", "=IF(«kml»=0,0,«km»/«kml»*«gasol»)", "R$"]])

    # ------------------------------------------------------------------ 13 Fontes
    r13 = nova("Fontes", "cfe", [34, 34, 30, 24, 16, 30], "De onde saiu cada dado e com que versão", "A análise aponta o número de cada versão. O conteúdo fica guardado na origem")
    r13.secao("Versões usadas")
    vers = versoes(D, rev)
    a, z, _ = r13.tab(["O que foi usado", "Nesta análise", "Versão apontada", "Hoje fica gravado?", "Situação", "O que falta"], "ttttst", vers)
    nm(r13, "fx.sit", f"E{a}:E{z}")
    nm(r13, "ver.tab", f"A{a}:F{z}")
    r13.secao("Parâmetros usados neste card")
    plist = parametros_usados(D, par)
    a, z, _ = r13.tab(["Parâmetro", "Valor usado", "De onde veio", "Unidade"], "tntt", [[n, v, o, u] for n, v, f_, o, u, _g in plist])
    for i, (_n, _v, f_, _o, _u, _g) in enumerate(plist):
        r13.c[f"B{a + i}"]["f"] = f_
    nm(r13, "par.tab", f"A{a}:D{z}")
    r13.secao("Fontes")
    fts = [list(x) + [None] * (6 - len(x)) for x in (D.get("fontes") or [])]
    r13.tab(["Fonte", "O que foi usado", "Onde", "Entrou em", "Data", "Limite"], "tttttt", fts or [["Nenhuma fonte informada", None, None, None, None, None]])
    r13.secao("Pendências antes do lance")
    pend = [list(x) + [None] * (6 - len(x)) for x in (D.get("pendencias") or [])]
    r13.tab(["O que fazer", "Responsável", "Prazo", "Como comprovar", "Impacto", "Efeito"], "tttttt",
            [[p[1], p[2] or "a definir", p[3], p[5], p[4], ""] for p in pend] or [["Nenhuma pendência informada", None, None, None, None, None]])

    # ------------------------------------------------------------------ 14 Checks
    r14 = nova("Checks", "cfe", [52, 18, 18, 24, 26], "A conta está certa? E o negócio dá lucro?",
               tot('=IF(«chk.erros»=0,"A conta está certa. ","Há erro na conta. ")&IF(«margem»<0,"O negócio dá prejuízo neste lance",IF(«margem»<«marg.min»,"O negócio ganha menos que o mínimo","O negócio dá lucro neste lance"))'))

    def ck(n, r, e, f, ab, tol="0.005"):
        return [n, r, e, f or f'=IF(ABS(B{{r}}-C{{r}})<={tol},"✓ certo","✕ corrigir")', L(ab)]

    hd = ["Teste", "Resultado", "Esperado", "Situação", "Onde corrigir"]
    r14.secao("A conta está certa?")
    testes = [
        ck("Equipamentos iguais aos do edital", "=«eq.total»", P("parque_total") if P("parque_total") is not None else "=«eq.total»", None, "Equipamentos"),
        ck("Custo, tributos e lucro somam o lance", "=«custo»+«trib»+«lucro»", "=«lance»", None, "BDI e Preço"),
        ck("Itens somam o total da proposta", "=«it.total»", "=«it.esperado»", None, "Itens do Edital", "«it.tol»"),
        ck("Itens acima do máximo", "=«it.ruim»", 0, None, "Itens do Edital"),
        ck("12 parcelas fecham com o total", "=ROUND(«lance»,2)*«meses»" + ("+«verba»" if verba_valor else ""), "=«prop.total»", None, "Proposta Comercial",
           "«it.tol»" if itens else "0.005"),
        ck("Folha da equipe por outro caminho", "=«mo.chk»", "=«mo»", None, "Custos MO"),
        ck("Saldo final do caixa igual ao lucro do contrato", "=«cx.fim»", "=«lucro»*«meses»", None, "Exequibilidade"),
        ck("Horas por função somam o total", "=«h.funcoes»", "=«h.tot»", None, "Tempo Parque e Carga"),
        ck("Tributos e margem abaixo de 100%", "=«trib.pct»+«marg.min»", 1, '=IF(AND(«trib.pct»>=0,«marg.min»>=0,B{r}<C{r}),"✓ certo","✕ corrigir")', "Premissas"),
        ck("Um centavo abaixo do piso já não atinge a margem", "=IF(«piso»<=0.01,0,((«piso»-0.01)*(1-«trib.pct»)-«custo»)/(«piso»-0.01))", "=«marg.min»", '=IF(B{r}<C{r},"✓ certo","✕ corrigir")', "BDI e Preço"),
        ck("Piso com a margem mínima atinge a margem", "=IF(«piso»=0,0,(«piso»*(1-«trib.pct»)-«custo»)/«piso»)", "=«marg.min»", '=IF(B{r}>=C{r}-0.0000001,"✓ certo","✕ corrigir")', "BDI e Preço"),
    ]
    if inclui:
        testes += [
            ck("Serviços e verba de peças somam o lance no sistema", "=«lance.srv»+«verba.m»", "=«lance.sis»", None, "BDI e Preço"),
            ck("Margem no sistema bate com custo e tributos do sistema", "=IF(«lance.sis»=0,0,(«lance.sis»-«trib.sis»-«custo.sis»)/«lance.sis»)", "=«margem.sis»",
               '=IF(ABS(B{r}-C{r})<=0.000001,"✓ certo","✕ corrigir")', "BDI e Preço"),
            ck("Piso no sistema atinge a margem mínima", "=IF(«piso.sis»=0,0,((«piso.sis»-«verba.m»)*(1-«trib.pct»)-«custo»+«verba.m»*(1-«trib.pec»)-«vbc.m»)/«piso.sis»)",
               "=«marg.min»", '=IF(B{r}>=C{r}-0.0000001,"✓ certo","✕ corrigir")', "BDI e Preço"),
        ]
    if visitas:
        testes.append(ck("Minutos por aparelho cabem no dia, em horas", "=MAX(«dia.m»*«min.m»,«dia.s»*«min.s»,«dia.a»*«min.a»)/60", "=«jorn»", '=IF(B{r}<=C{r},"✓ certo","✕ corrigir")', "Premissas"))
    a, z, _ = r14.tab(hd, "t22sl", testes)
    for k in range(a, z + 1):
        if r14.c[f"A{k}"]["v"] in ("Equipamentos iguais aos do edital", "Itens acima do máximo"):
            r14.c[f"B{k}"]["f"] = r14.c[f"C{k}"]["f"] = "0"
        if r14.c[f"A{k}"]["v"] == "Tributos e margem abaixo de 100%":
            r14.c[f"B{k}"]["f"] = r14.c[f"C{k}"]["f"] = "p2"
        if r14.c[f"A{k}"]["v"].startswith(("Um centavo", "Piso com", "Piso no sistema", "Margem no sistema")):
            r14.c[f"B{k}"]["f"] = r14.c[f"C{k}"]["f"] = "p2"
        if r14.c[f"A{k}"]["v"] == "Horas por função somam o total":
            r14.c[f"B{k}"]["f"] = r14.c[f"C{k}"]["f"] = "1"
        if r14.c[f"A{k}"]["v"].startswith("Minutos por aparelho"):
            r14.c[f"B{k}"]["f"] = r14.c[f"C{k}"]["f"] = "1"
    nm(r14, "ck.a", f"D{a}:D{z}")
    a, _, _ = r14.tab(None, "t0", [["Testes com problema", '=COUNTIF(«ck.a»,"✕*")']])
    nm(r14, "chk.erros", f"B{a}")
    r14.secao("O negócio dá lucro?")
    r14.tab(hd, "tppsl", [["Margem", "=«margem.sis»" if inclui else "=«margem»", "=«marg.min»", sit("B{r}>=C{r}", "B{r}>=0", tok="atinge", tal="abaixo do mínimo", tru="prejuízo"), L("BDI e Preço")],
                         ["Horas da equipe", "=«cob»", 1, sit("B{r}>=C{r}", tru="falta gente"), L("Tempo Parque e Carga")],
                         ["Horas no primeiro mês", "=«cob1»", 1, sit("B{r}>=C{r}", "B{r}>=0.9", tal="aperta", tru="falta gente"), L("Tempo Parque e Carga")]])
    r14.r -= 1
    r14.tab(None, "t22sl", [["Preço dentro do teto", f"=«{LAN}»", "=«teto.sis»" if inclui else "=«teto»", sit("OR(C{r}=0,B{r}<=C{r})", tok="dentro", tru="acima"), L("Itens do Edital")],
                           ["Maior falta de caixa", "=-«cx.min»", "=«caixa»", sit("AND(C{r}>0,B{r}<=C{r})", "C{r}=0", tok="cabe", tal="informar o caixa livre", tru="falta caixa"), L("Exequibilidade")]])
    r14.secao("O que falta completar")
    r14.tab(hd, "t00sl", [
        ["Funções com gente de menos", '=COUNTIF(«perf.sit»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhuma", tal="rever"), L("Tempo Parque e Carga")],
        ["Equipe menor que a mínima do edital", "=MAX(0,«eq.min»-«pessoas»)", 0, sit("B{r}=C{r}", tok="atende", tru="usar a do edital"), L("Custos MO")],
        ["Especialidades exigidas sem solução", '=COUNTIF(«esp.sit»,"! *")+COUNTIF(«esp.sit»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhuma", tal="completar"), L("Custos MO")],
        ["Custos exigidos sem valor", "=«sem.valor»", 0, sit("B{r}=C{r}", "TRUE", tok="nenhum", tal="completar"), L("Custos Operacionais")],
        ["Temas em que termo e contrato divergem", "=«tc.div»", 0, sit("B{r}=C{r}", "TRUE", tok="nenhum", tal="ver a leitura usada"), L("Obrigações e SLA")],
        ["Itens sem versão gravada", '=COUNTIF(«fx.sit»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhum", tal="gravar na análise"), L("Fontes")],
        *([["Funções que a carga pede mais pessoas do que tem", '=COUNTIF(«cap.sit»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhuma", tal="rever"), L("Tempo Parque e Carga")]] if "cap.sit" in NM else []),
        *([["Meses em que as horas passam da equipe", '=COUNTIF(«mes.sit»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhum", tal="espalhar as visitas maiores"), L("Tempo Parque e Carga")]] if "mes.sit" in NM else []),
        *([["Exigências de execução sem atividade", '=COUNTIF(«el.ativ»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhuma", tal="pôr atividade ou justificar"), L("Obrigações e SLA")],
           ["Exigências sem linha de custo", '=COUNTIF(«el.custo»,"✕*")', 0, sit("B{r}=C{r}", "TRUE", tok="nenhuma", tal="ligar ao custo"), L("Obrigações e SLA")]] if "el.ativ" in NM else [])])
    r14.nota("Erro de conta se corrige antes de usar a planilha. O que falta completar só avisa e não para a análise.")

    # ------------------------------------------------------------------ nomes auxiliares e substituição
    if funcoes:
        partes = [f'SUMIF(«eq.quem»,"{x[0]}",«eq.hm»)' for _, x in funcoes] + ['SUMIF(«eq.quem»,"Dupla",«eq.hm»)', 'SUMIF(«eq.quem»,"Qualquer um",«eq.hm»)']
        NM["h.funcoes"] = "(" + "+".join(partes) + ")"
    else:
        NM["h.funcoes"] = "«h.tot»"
    if inclui:
        NM["lance"] = "ROUND(«lance.sis»-«verba.m»,2)"  # o preço dos serviços é em centavos
        NM["teto"] = "«teto.srv»"
        NM["lucro.srv"] = NM["lucro"]
        NM["margem.srv"] = NM["margem"]
    for k, padrao in (("op.pec", "0"), ("ferr.lista", "0"), ("vb.uso", "0"), ("garantida.pct", "1"), ("cass.n", "0"), ("cass.hm", "0"), ("q.ferr", '"Não"')):
        NM.setdefault(k, padrao)
    if "prop.total" not in NM:
        NM["prop.total"] = "0"

    def troca(v):
        while isinstance(v, str) and "«" in v:
            v = re.sub("«([^»]+)»", lambda m: NM[m[1]], v)
        return v

    for x in ABAS:
        for d in x.c.values():
            d["v"] = troca(d["v"])
    assert [x.nome for x in ABAS] == NOMES_ABAS, [x.nome for x in ABAS]
    entradas = []
    for n, rotulo, tipo in entradas_base:
        ref = NM[n].split("!")
        entradas.append(dict(nome=n, rotulo=rotulo, tipo=tipo, aba=ref[0].strip("'"), celula=ref[1].replace("$", "")))
    return ABAS, NM, entradas


# ---------------------------------------------------------------------------------------------- auxiliares


def papel_mo(x):
    if len(x) > 7 and x[7]:
        return x[7]
    return "apoio" if re.search(r"engenheir|respons[aá]vel|prepost|supervis|plant[aã]o|administr", str(x[0]), re.I) else "campo"


def classe_fonte(f):
    f = str(f or "")
    if f.startswith("Estimado"):
        return ORIGENS["s"]
    if f.startswith("Não se aplica"):
        return "não se aplica"
    return ORIGENS["c"] if f else ""


def fonte_item(x):
    return None


def versoes(D, rev):
    r = D.get("rastreio") or {}

    def item(o_que, nesta, chave, falta):
        v = r.get(chave)
        if not v:
            return [o_que, nesta, "sem registro", "Não gravado nesta análise", "✕ falta", falta]
        txt = v if isinstance(v, str) else ", ".join(str(x) for x in v.values() if x)
        return [o_que, nesta, txt, "Sim", "✓ rastreável", ""]

    return [
        item("Skills de análise", "Plugin da Realmak", "skills", "Gravar a versão e o registro do git"),
        item("Custos dos cargos", "Salários, encargos e tributos", "custos", "Gravar o número da base"),
        item("Instruções para a IA", "Triagem, análise e precificação", "instrucoes", "Numerar cada gravação da tela"),
        item("Parâmetros do grupo", "Margem, produtividade, dias", "parametros", "Numerar cada gravação da tela"),
        item("Empresa usada", "Empresa que disputa", "empresa", "Gravar a empresa avaliada"),
        item("Documentos do edital", "Arquivos lidos", "documentos", "Gravar a identificação de cada arquivo"),
        item("Cotações", "Peças pesquisadas", "cotacoes", "Pôr loja, data e link na planilha"),
        item("Modelo de IA", "Um por etapa", "modelo", "Gravar o modelo de cada etapa"),
        ["Dados desta planilha", "Entrada que gerou o arquivo", f"revisão {rev}", "Sim, no arquivo e em planilha-modelo.json", "✓ rastreável", ""],
    ]


def parametros_usados(D, par):
    lista = [
        ("Preventiva mensal, por dia e pessoa", "«dia.m»", "0", "parâmetro do grupo", "aparelhos por dia"),
        ("Preventiva semestral, por dia e pessoa", "«dia.s»", "0", "parâmetro do grupo", "aparelhos por dia"),
        ("Preventiva anual, por dia e pessoa", "«dia.a»", "0", "parâmetro do grupo", "aparelhos por dia"),
        ("Aparelhos que falham por mês", "«falha»", "p", "parâmetro do grupo", "dos aparelhos"),
        ("Horas de uma corretiva", "«h.corr»", "1", "parâmetro do grupo", "horas"),
        ("Dias úteis por mês", "«dias»", "0", "parâmetro do grupo", "dias"),
        ("Consumo do carro", "«kml»", "0", "base de custos", "km por litro"),
        ("Margem mínima", "«marg.min»", "p", "parâmetro do grupo", "do preço"),
        ("Tributos", "«trib.pct»", "p2", "base de custos", "do preço"),
        ("Contingência", "«cont.pct»", "p", "estimativa", "do custo direto"),
    ]
    chaves = {"«dia.m»": "preventiva.mensal_dia_pessoa", "«dia.s»": "preventiva.semestral_dia_pessoa", "«dia.a»": "preventiva.anual_dia_pessoa",
              "«falha»": "corretiva.falha_mensal_pct", "«h.corr»": "corretiva.horas"}
    da_analise = ((D.get("carga") or {}).get("parametros")) or {}
    textos = {"edital": "edital", "card": "ajuste neste card", "tipo_servico": "tipo de serviço", "grupo": "padrão do grupo", "reserva": "reserva da skill, a confirmar"}
    saida = []
    for n, v, f_, o, u in lista:
        origem = da_analise.get(chaves.get(v), {}).get("origem")
        saida.append((n, "=" + v, f_, textos.get(origem, o) if origem else o, u, None))
    return saida
