#!/usr/bin/env python3
"""Carteira de contratos e execucao de fornecedores (somente leitura, so biblioteca padrao).

Uso: python3 carteira.py --cnpjs 14355750000190,24907701000177 --saida PASTA
         [--palavras "ar.condicionado|climatiza|refrigera|VRF|chiller"] [--hoje AAAA-MM-DD]

Fontes: (1) portal publico de transparencia do Contratos.gov.br (Executivo federal);
        (2) API aberta do Senado Federal.
Nao grava nomes nem CPF de terceirizados.
"""
import argparse
import collections
import datetime
import html
import http.cookiejar
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PORTAL = "https://contratos.comprasnet.gov.br/transparencia"
SENADO = "https://adm.senado.gov.br/adm-dadosabertos/api/v1/contratacoes"
UA = {"User-Agent": "radar-carteira/1.0 (leitura de dados abertos)"}
PAUSA = 1.0
MONEY = r"-?[\d.]*\d,\d{2}"


def pausa():
    time.sleep(PAUSA)


def dinheiro(s):
    s = re.sub(r"[^\d,.\-()]", "", s or "").replace("(", "-").replace(")", "")
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def data_br(s):
    try:
        return datetime.datetime.strptime((s or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def limpa(c):
    c = re.sub(r'<a [^>]*href="([^"]+)"[^>]*>', r" [[\1]] ", c or "")
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()


def fmt_cnpj(d):
    return "%s.%s.%s/%s-%s" % (d[:2], d[2:5], d[5:8], d[8:12], d[12:])


# ---------------- portal Contratos.gov.br ----------------
class Portal:
    def __init__(self, pagina):
        self.pagina = pagina
        self.abre()

    def abre(self):
        cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        req = urllib.request.Request("%s/%s" % (PORTAL, self.pagina), headers=UA)
        h = self.op.open(req, timeout=60).read().decode("utf-8", "replace")
        self.tok = re.search(r'csrf-token" content="([^"]*)', h).group(1)
        hs = [limpa(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", h, re.S)]
        n = len(hs)
        for i in range(1, n):  # o cabecalho vem duplicado
            if hs[i] == hs[0] and hs[i:] == hs[:n - i]:
                n = i
                break
        self.cab = hs[:n]

    def busca(self, termo, maximo=8000):
        linhas, ini, total, falhas = [], 0, None, 0
        while True:
            dados = urllib.parse.urlencode({"draw": 1, "start": ini, "length": 100,
                                            "search[value]": termo}).encode()
            req = urllib.request.Request("%s/%s/search" % (PORTAL, self.pagina), data=dados,
                                         headers=dict(UA, **{"X-CSRF-TOKEN": self.tok,
                                                            "X-Requested-With": "XMLHttpRequest"}))
            try:
                d = json.loads(self.op.open(req, timeout=90).read().decode("utf-8", "replace"))
                total = d["recordsFiltered"]
                nc = len(self.cab)
                linhas += [[limpa(c) for c in x][:nc] for x in d["data"]]
                ini += 100
                falhas = 0
                if ini >= total or ini >= maximo:
                    break
            except Exception as e:  # nova sessao e tenta de novo
                falhas += 1
                if falhas > 4:
                    raise RuntimeError("portal %s: %s (apos %d linhas)" % (self.pagina, e, len(linhas)))
                time.sleep(3)
                self.abre()
            pausa()
        return linhas, total


def col(cab, nome, ocorrencia=0):
    idx = [i for i, h in enumerate(cab) if h == nome]
    return idx[ocorrencia] if len(idx) > ocorrencia else None


def chave(orgao, numero):
    return (orgao.split(" - ")[0].strip(), numero.strip())


def parse_emp(t):
    out = []
    for m in re.finditer(r"(\d{6}) (\d{4}NE\d{6}) (.*?) ((?:%s ?){8})(?= \d{6} \d{4}NE|\s*$)" % MONEY, t):
        v = [dinheiro(x) for x in m.group(4).split()]
        out.append((v[0], v[3]))
    return out


def parse_hist(t):
    tipos = r"Contrato|Termo Aditivo|Termo de Apostilamento|Apostilamento|Termo de Rescis[ãa]o|Termo Rescis[óo]rio|Termo de Encerramento|Termo de Ratifica[çc][ãa]o|Empenho"
    return [m.group(3) for m in re.finditer(r"(\d{2}/\d{2}/\d{4}) (\S+) (%s) " % tipos, t)]


def parse_arq(t):
    out = []
    for m in re.finditer(r"\[\[(\S+?)\]\] (.+?) ([\d.]+ [KM]B) \d{2}/\d{2}/\d{4}", t):
        out.append({"titulo": m.group(2).strip()[:90], "url": m.group(1)})
    return out


def coleta_portal(cnpj, hoje, rx, lacunas, avisos):
    termo = fmt_cnpj(cnpj)
    res = {}
    for pag in ("contratos", "faturas", "terceirizados"):
        try:
            p = Portal(pag)
            res[pag] = p.busca(termo) + (p.cab,)
        except Exception as e:
            lacunas.append("Portal Contratos.gov.br (%s) falhou: %s" % (pag, e))
            res[pag] = None
        pausa()
    if not res.get("contratos"):
        return [], []
    linhas, total, cab = res["contratos"]
    ix = {h: i for i, h in enumerate(cab)}
    fat = collections.defaultdict(list)
    if res.get("faturas"):
        fl, _, fc = res["faturas"]
        ci, ni, vi, ei = col(fc, "Órgão"), col(fc, "Número Contrato"), col(fc, "Valor"), col(fc, "Dt. Emissão")
        for r in fl:
            em = data_br(r[ei])
            fat[chave(r[ci], r[ni])].append((dinheiro(r[vi]), em))
    ter = collections.defaultdict(list)
    if res.get("terceirizados"):
        tl, _, tc = res["terceirizados"]
        ci, ni = col(tc, "Órgão"), col(tc, "Número Contrato")
        campos = {k: col(tc, k) for k in ("Descrição", "Jornada Semanal", "Custo Mensal do Terceirizado",
                                          "Escolaridade", "Situação")}
        for r in tl:
            ter[chave(r[ci], r[ni])].append({k: r[i] if i is not None else "" for k, i in campos.items()})
    limite_passado = hoje - datetime.timedelta(days=730)
    fim12 = hoje + datetime.timedelta(days=365)
    contratos, postos = [], []
    for r in linhas:
        g = lambda n: r[ix[n]] if n in ix else ""
        ini, fim = data_br(g("Vig. Início")), data_br(g("Vig. Fim"))
        if not fim:
            continue
        vig = fim >= hoje
        if not vig and fim < limite_passado:
            continue
        k = chave(g("Órgão"), g("Número Contrato"))
        emp = parse_emp(g("Empenhos"))
        fs = fat.get(k, [])
        datas = [d for _, d in fs if d]
        tes = ter.get(k, [])
        ativos = [t for t in tes if t["Situação"] == "Ativo"]
        faturado = round(sum(v or 0 for v, _ in fs), 2) if fs else None
        empenhado = round(sum(e[0] for e in emp), 2) if emp else None
        pago = round(sum(e[1] for e in emp), 2) if emp else None
        if faturado and empenhado is not None and empenhado < faturado * 0.9:
            avisos.append("%s %s: empenhado (%.2f) menor que faturado (%.2f); lista de empenhos do portal incompleta"
                          % (k[0], k[1], empenhado, faturado))
        c = {"orgao": g("Órgão"), "unidade": g("Unidade da Prestação do Serviço"), "numero": g("Número Contrato"),
             "objeto": g("Objeto")[:300], "valor": dinheiro(g("Valor Global")),
             "inicio": ini.isoformat() if ini else None, "fim": fim.isoformat(), "vigente": vig,
             "vence_em_12m": vig and fim <= fim12, "aditivos": sum(1 for t in parse_hist(g("Histórico")) if t != "Contrato"),
             "empenhado": empenhado, "pago": pago, "faturas": len(fs), "faturado": faturado,
             "ultima_fatura": max(datas).isoformat() if datas else None, "terceirizados": len(ativos),
             "do_ramo": bool(rx.search(g("Objeto"))), "arquivos": parse_arq(g("Arquivos")),
             "origem": "contratos.gov.br"}
        contratos.append(c)
        grupos = collections.defaultdict(list)
        for t in (ativos or []):
            grupos[t["Descrição"]].append(t)
        for f, ts in sorted(grupos.items(), key=lambda x: -len(x[1])):
            cs = [dinheiro(t["Custo Mensal do Terceirizado"]) for t in ts]
            cs = [x for x in cs if x]
            postos.append({"contrato": "%s %s" % (c["orgao"].split(" - ")[-1][:40] if False else k[0], c["numero"]),
                           "funcao": f, "quantidade": len(ts),
                           "custo_mensal_medio": round(sum(cs) / len(cs), 2) if cs else None,
                           "custo_mensal_min": min(cs) if cs else None, "custo_mensal_max": max(cs) if cs else None,
                           "jornada": "/".join(sorted(set(t["Jornada Semanal"] for t in ts if t["Jornada Semanal"]))),
                           "escolaridade": "/".join(sorted(set(t["Escolaridade"] for t in ts if t["Escolaridade"])))})
    return contratos, postos


# ---------------- Senado ----------------
def jget(url):
    req = urllib.request.Request(url, headers=dict(UA, Accept="application/json"))
    for i in range(3):
        try:
            return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return []  # a API usa 404 para "sem resultado"
            time.sleep(2)
        except Exception:
            time.sleep(2)
    raise RuntimeError("falha em " + url)


def num(x):
    if x is None or x == "":
        return None
    if isinstance(x, (int, float)):
        return float(x)
    return dinheiro(str(x))


def coleta_senado(cnpj, hoje, rx, lacunas, avisos):
    try:
        lista = jget("%s/contratos?cnpjCpfEquals=%s" % (SENADO, cnpj))
    except Exception as e:
        lacunas.append("API do Senado falhou: %s" % e)
        return [], []
    contratos, postos = [], []
    limite_passado = hoje - datetime.timedelta(days=730)
    fim12 = hoje + datetime.timedelta(days=365)
    sem_valor = False
    for r in lista:
        try:
            ini = r.get("data_inicio_vigencia")
            fim = r.get("data_fim_vigencia")
            if not fim:
                continue
            fimd = datetime.date.fromisoformat(fim[:10])
            vig = fimd >= hoje
            if not vig and fimd < limite_passado:
                continue
            cid = r["id"]
            pausa()
            adit = jget("%s/contratos/%s/aditivos" % (SENADO, cid))
            pausa()
            pgs = jget("%s/contratos/%s/pagamentos" % (SENADO, cid))
            pausa()
            itens = jget("%s/contratos/%s/itens" % (SENADO, cid))
            pausa()
            tes = jget("%s/contratos/terceirizados/%s" % (SENADO, cid))
            desc = {i["id"]: i.get("descricao", "") for i in itens}
            ativos = [t for t in tes if t.get("situacao") == "Ativo"]
            cont = collections.Counter(re.sub(r"^SF-\d+ - ", "", desc.get(t.get("codItem"), "?")) for t in ativos)
            valor = num(r.get("valor_global") or r.get("valor"))
            if valor is None:
                sem_valor = True
            vals_pg = [num(p.get("valor")) for p in pgs if isinstance(p, dict) and p.get("valor") is not None]
            nome = "Senado Federal %s" % r.get("numero_formatado", r.get("numero"))
            contratos.append({"orgao": "Senado Federal", "unidade": (r.get("unidade_gestora") or {}).get("nome", "Senado Federal"),
                              "numero": r.get("numero_formatado") or r.get("numero"), "objeto": (r.get("objeto") or "")[:300],
                              "valor": valor, "inicio": ini[:10] if ini else None, "fim": fimd.isoformat(), "vigente": vig,
                              "vence_em_12m": vig and fimd <= fim12, "aditivos": len(adit), "empenhado": None,
                              "pago": round(sum(v for v in vals_pg if v), 2) if vals_pg else None,
                              "faturas": 0, "faturado": None, "ultima_fatura": None, "terceirizados": len(ativos),
                              "do_ramo": bool(rx.search(r.get("objeto") or "")), "arquivos": [], "origem": "senado"})
            if not pgs:
                avisos.append("%s: API do Senado sem pagamentos publicados" % nome)
            for f, q in cont.most_common():
                postos.append({"contrato": "Senado Federal %s" % r.get("numero"), "funcao": f, "quantidade": q,
                               "custo_mensal_medio": None, "custo_mensal_min": None, "custo_mensal_max": None,
                               "jornada": "", "escolaridade": ""})
        except Exception as e:
            lacunas.append("Senado contrato %s: %s" % (r.get("id"), e))
    if sem_valor:
        lacunas.append("API do Senado nao publica valor do contrato: valor=null (confirmar no PNCP) e fora do valor_vigente")
    if lista:
        lacunas.append("Senado: sem salario, jornada ou escolaridade dos terceirizados; sem valor por item")
    return contratos, postos


def processa(cnpj, hoje, rx):
    lacunas, avisos = [], []
    t0 = time.time()
    c1, p1 = coleta_portal(cnpj, hoje, rx, lacunas, avisos)
    c2, p2 = coleta_senado(cnpj, hoje, rx, lacunas, avisos)
    cs = c1 + c2
    cs.sort(key=lambda c: (not c["vigente"], c["fim"]))
    vig = [c for c in cs if c["vigente"]]
    lacunas += ["Nao cobre contratos fora do Executivo federal (exceto Senado): Camara, MPU/MPF, TJDFT, CLDF, TCU, BCB. Caminho: PNCP e portal de transparencia de cada orgao.",
                "Empenhado/pago do portal pode estar incompleto; use faturado como proxy da execucao.",
                "do_ramo usa so o objeto: contratos de manutencao predial que incluem climatizacao podem ficar false.",
                "Campo Situacao do portal ignorado (vigente vem das datas)."]
    out = {"cnpj": cnpj, "consultado_em": hoje.isoformat(),
           "fontes": [{"nome": "Contratos.gov.br - portal de transparencia (contratos, faturas, terceirizados)", "url": PORTAL + "/contratos"},
                      {"nome": "Senado Federal - dados abertos de contratacoes", "url": SENADO + "/contratos?cnpjCpfEquals=" + cnpj}],
           "vigentes": len(vig), "valor_vigente": round(sum(c["valor"] or 0 for c in vig), 2),
           "vencem_12m": sum(1 for c in vig if c["vence_em_12m"]), "do_ramo": sum(1 for c in vig if c["do_ramo"]),
           "contratos": cs, "postos": p1 + p2, "lacunas": lacunas, "avisos": avisos}
    return out, time.time() - t0


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cnpjs", required=True)
    ap.add_argument("--saida", required=True)
    ap.add_argument("--palavras", default=r"ar.condicionado|climatiza|refrigera|VRF|chiller")
    ap.add_argument("--hoje", default=None)
    a = ap.parse_args()
    hoje = datetime.date.fromisoformat(a.hoje) if a.hoje else datetime.date.today()
    rx = re.compile(a.palavras, re.I)
    os.makedirs(a.saida, exist_ok=True)
    for raw in a.cnpjs.split(","):
        cnpj = re.sub(r"\D", "", raw)
        if len(cnpj) != 14:
            print("CNPJ invalido: %s" % raw, file=sys.stderr)
            continue
        try:
            out, seg = processa(cnpj, hoje, rx)
        except Exception as e:
            out, seg = {"cnpj": cnpj, "consultado_em": hoje.isoformat(), "fontes": [], "vigentes": 0, "valor_vigente": 0,
                        "vencem_12m": 0, "do_ramo": 0, "contratos": [], "postos": [], "lacunas": ["falha geral: %s" % e], "avisos": []}, 0
        with open(os.path.join(a.saida, "carteira-%s.json" % cnpj), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
        print("%s: %d vigentes, R$ %.2f, %d vencem em 12m, %d do ramo, %d postos, %d lacunas, %.0fs" % (
            cnpj, out["vigentes"], out["valor_vigente"], out["vencem_12m"], out["do_ramo"], len(out["postos"]), len(out["lacunas"]), seg))


if __name__ == "__main__":
    main()
