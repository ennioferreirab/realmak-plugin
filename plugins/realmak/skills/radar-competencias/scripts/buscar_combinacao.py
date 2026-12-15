#!/usr/bin/env python3
"""Busca quem faz uma COMBINAÇÃO de serviços, cruzando por CNPJ (só biblioteca padrão, só dados públicos).

Uso:
  python3 buscar_combinacao.py --servicos autoclave,gases-medicinais,ar-condicionado,nobreak,gerador \\
      --uf BR --saida PASTA [--anos 5] [--comparar 00000000000191] [--exigir ordem|todos|N] \\
      [--participantes participantes.json] [--catalogo-extra meus-servicos.json]

Como funciona (ver references/fontes.md e SKILL.md):
 1. Cada serviço é buscado SEPARADO no PNCP (busca de texto do portal, contratos), com sinônimos.
    Buscar a combinação inteira de uma vez não funciona: volta quase nada e só compra de equipamento.
 2. Cada contrato passa pelo filtro de falso positivo: trechos que são outra coisa saem do texto
    (gerador de vapor, bomba de vácuo de autoclave, ar-condicionado de veículo...) e o objeto precisa
    ser manutenção, instalação ou operação; compra de equipamento fica de fora.
 3. Cruza por CNPJ: quem aparece em quantos serviços.
 4. Região: `--uf BR` é o país todo; `--uf DF,GO` só entram concorrentes com contrato nessas UFs.
    A prova dessas empresas vale de qualquer estado (marcada como fora da região).
 4b. Pregão em lotes: puxa todos os contratos da mesma compra (`numero_contratacao`) das empresas
    escolhidas; o vencedor de outro lote aparece mesmo que o resumo dele não cite o serviço
    (`--compras-vizinhas N`, 0 desliga; contratos marcados `via_mesma_compra`).
 5. Acrescenta quem disputou e perdeu quando há lista de participantes (`--participantes`).
 6. Escolhe até 10 empresas para a matriz e até 5 para leitura de documentos.

Saídas em PASTA: combinacao.json (resultado), contratos.json (contratos aceitos), cache/ (respostas).
Pode rodar de novo: usa o cache e só repete o que falhou. Nenhuma página perdida fica sem aviso:
falhas persistentes vão para `busca.paginas_falhas` e para `avisos`.
Todo contrato aqui vale só como Indício: o resumo do contrato não prova o serviço. A prova vem da
leitura dos documentos (references/subagentes.md) e da regra em provas.py.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import hashlib
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import dados_pessoais  # noqa: E402
import provas  # noqa: E402
import tamanho  # noqa: E402

SEARCH_URL = "https://pncp.gov.br/api/search/"
PORTAL = "https://pncp.gov.br/app"
UA = {"User-Agent": "Mozilla/5.0 (radar-competencias; leitura de dados abertos)", "Accept": "application/json"}
TAM = 50
UFS = {"AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO"}
_trava = threading.Lock()
AMOSTRA_DESCARTES: dict[str, list[str]] = {}


# ---------------------------------------------------------------- texto e filtros
def sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


def carregar_catalogo(extra: str | None = None) -> tuple[dict, dict]:
    base = os.path.join(AQUI, "..", "references", "servicos.json")
    with open(base, encoding="utf-8") as f:
        cat = json.load(f)
    if extra:
        with open(extra, encoding="utf-8") as f:
            cat.update({k: v for k, v in json.load(f).items() if not k.startswith("_")})
    regras = cat.pop("_regras_comuns")
    return {k: v for k, v in cat.items() if not k.startswith("_")}, regras


def _apagar(padrao: str, t: str) -> str:
    """Troca o trecho casado por espaços do mesmo tamanho (as posições continuam valendo no texto original)."""
    return re.sub(padrao, lambda m: " " * len(m.group()), t)


def _texto_neutro(servico: dict, objeto: str) -> tuple[str, str]:
    obj = " ".join((objeto or "").split())
    t = sem_acento(obj)
    if len(t) != len(obj):  # só por segurança: sem acento deve ter o mesmo tamanho
        t = obj.lower()
    for padrao in servico.get("neutralizar", []):
        t = _apagar(padrao, t)
    return obj, t


def classificar_objeto(servico: dict, regras: dict, objeto: str) -> tuple[str | None, str | None]:
    """(natureza, motivo_do_descarte). natureza: servico | instalacao | None quando descartado."""
    _, t = _texto_neutro(servico, objeto)
    if not re.search(servico["casa"], t):
        return None, "nao_cita_o_servico"
    if regras.get("excluir_objeto") and re.search(regras["excluir_objeto"], sem_acento(objeto or "")):
        return None, "gestao_de_frota_ou_combustivel"  # o serviço citado é do veículo ou do abastecimento
    duvida = servico.get("duvida")
    if duvida and re.search(duvida["se"], t) and not re.search(duvida["exigir"], t):
        return None, "termo_ambiguo_sem_confirmacao"  # ex.: gerador de vácuo ou de ar comprimido, sem "grupo gerador" nem kVA
    tem_servico = re.search(regras["exigir_servico"], t)
    forte = re.search(regras["servico_forte"], t)
    compra = re.search(regras["compra"], t)
    # compra de equipamento ou peça: a compra vem antes do serviço ("aquisição de peças para manutenção");
    # "manutenção com fornecimento de peças" é serviço
    if compra and not forte and (not tem_servico or compra.start() < tem_servico.start()):
        return None, "compra_de_equipamento_ou_peca"
    if not tem_servico:
        return None, "sem_manutencao_instalacao_ou_operacao"
    return ("instalacao" if re.search(r"instala|montagem|implanta|reform|retrofit", t) and not re.search(r"manuten|repar|assistencia|conserv|operac|preventiv|corretiv", t) else "servico"), None


def cita_varios_servicos(catalogo: dict, regras: dict, objeto: str) -> bool:
    """O objeto fala de duas ou mais famílias (serviços do catálogo ou outras, como odontologia e lavanderia) e não é
    manutenção predial. Em compra com mais de um vencedor, o resumo de cada contrato copia o objeto inteiro e não diz o lote."""
    t = sem_acento(objeto or "")
    if regras.get("escopo_por_unidade") and re.search(regras["escopo_por_unidade"], t):
        return False  # manutenção predial: cada lote é um grupo de unidades com o escopo inteiro, não um tipo de serviço
    n = sum(1 for sv in catalogo.values() if re.search(sv["casa"], _texto_neutro(sv, objeto)[1]))
    return n + sum(1 for padrao in regras.get("outras_familias", []) if re.search(padrao, t)) >= 2


def trecho_que_casou(servico: dict, objeto: str, antes: int = 100, depois: int = 160) -> str:
    """Pedaço do objeto em volta do termo do serviço que fez o contrato entrar (o objeto inteiro pode passar de 400 letras)."""
    obj, t = _texto_neutro(servico, objeto)
    m = re.search(servico["casa"], t)
    if not m:
        return obj[:antes + depois]
    return ("..." if m.start() > antes else "") + obj[max(0, m.start() - antes): m.end() + depois] + ("..." if m.end() + depois < len(obj) else "")


def extrair_porte(servico: dict, objeto: str) -> dict | None:
    p = servico.get("porte")
    if not p:
        return None
    m = re.search(p["regex"], sem_acento(objeto))
    if not m:
        return None
    bruto = m.group(1).replace(".", "").replace(",", ".") if "," in m.group(1) else m.group(1).replace(".", "")
    try:
        valor = float(bruto)
    except ValueError:
        return None
    return {"valor": valor, "unidade": p["unidade"], "trecho": (objeto or "")[max(0, m.start() - 40): m.end() + 40].strip(), "origem": "resumo do contrato no PNCP"}


def so_digitos(s: str | None) -> str:
    return re.sub(r"\D", "", s or "")


# ---------------------------------------------------------------- HTTP com cache e nova tentativa
class Pncp:
    def __init__(self, pasta: str, cache_dias: float = 7.0, tentativas: int = 10, trabalhadores: int = 6):
        self.cache = os.path.join(pasta, "cache")
        os.makedirs(self.cache, exist_ok=True)
        self.cache_dias = cache_dias
        self.tentativas = tentativas
        self.trabalhadores = trabalhadores
        self.consultas = 0
        self.do_cache = 0
        self.falhas: list[dict] = []
        self.lidos: set[str] = set()  # contratos com resumo lido, aceitos ou não
        self.amostrado = False  # alguma consulta passou do teto e só os mais recentes foram lidos

    def _arq(self, url: str) -> str:
        return os.path.join(self.cache, hashlib.sha1(url.encode()).hexdigest() + ".json")

    def _url(self, params: dict) -> str:
        return SEARCH_URL + "?" + urllib.parse.urlencode(params)

    def _do_cache(self, url: str):
        arq = self._arq(url)
        if self.cache_dias > 0 and os.path.exists(arq) and time.time() - os.path.getmtime(arq) < self.cache_dias * 86400:
            try:
                with open(arq, encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        return None

    def buscar(self, params: dict, tentativas: int | None = None) -> dict:
        """Uma página da busca. Levanta RuntimeError só depois de todas as tentativas."""
        url = self._url(params)
        achado = self._do_cache(url)
        if achado is not None:
            with _trava:
                self.do_cache += 1
            return achado
        erro = None
        for i in range(tentativas or self.tentativas):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
                    dados = json.loads(r.read().decode("utf-8", "replace"))
                if not isinstance(dados, dict) or "items" not in dados:
                    raise ValueError("resposta sem lista de itens")
                with _trava:
                    self.consultas += 1
                with open(self._arq(url), "w", encoding="utf-8") as f:
                    json.dump(dados, f, ensure_ascii=False)
                return dados
            except Exception as e:  # o portal derruba parte das conexões: espera curta e tenta de novo
                erro = e
                time.sleep(min(0.3 * (i + 1), 2.0))
        raise RuntimeError(f"{erro}")

    def parametros(self, q: str, ini: str, fim: str, ufs: str | None, pagina: int) -> dict:
        p = {"q": q, "tipos_documento": "contrato", "status": "todos", "ordenacao": "-data",
             "pagina": str(pagina), "tam_pagina": str(TAM), "data_publicacao_inicio": ini, "data_publicacao_fim": fim}
        if ufs:
            p["ufs"] = ufs
        return p

    def varrer(self, q: str, ini: str, fim: str, ufs: str | None, teto: int, aviso) -> list[dict]:
        """Todas as páginas de uma consulta, das mais novas para as mais antigas, até `teto` contratos.

        Serviço comum (ex.: ar-condicionado) passa de 10 mil contratos: lê os `teto` mais recentes e avisa que é amostra.
        A busca por CNPJ completa o que a amostra não pegou para as empresas que importam.
        """
        try:
            pri = self.buscar(self.parametros(q, ini, fim, ufs, 1))
        except RuntimeError as e:
            self.falhas.append({"q": q, "ini": ini, "fim": fim, "ufs": ufs, "pagina": 1, "erro": str(e)[-100:]})
            return []
        total = int(pri.get("total") or 0)
        itens = list(pri.get("items") or [])
        paginas = min((total + TAM - 1) // TAM, max(teto // TAM, 1))
        for pg in range(2, paginas + 1):
            try:
                itens += self.buscar(self.parametros(q, ini, fim, ufs, pg)).get("items") or []
            except RuntimeError as e:
                self.falhas.append({"q": q, "ini": ini, "fim": fim, "ufs": ufs, "pagina": pg, "erro": str(e)[-100:]})
        self.lidos.update(i.get("numero_controle_pncp") for i in itens)
        if total > paginas * TAM:
            self.amostrado = True
            aviso(f"'{q}': {total} contratos no período; lidos só os {paginas * TAM} mais recentes (amostra). A busca por CNPJ completa as empresas escolhidas.")
        return itens

    def refazer_falhas(self, aviso) -> list[tuple[str, list[dict]]]:
        """Segunda passada nas páginas que falharam, com mais tentativas e espera maior. Devolve (consulta, itens)."""
        itens, restantes = [], []
        for f in self.falhas:
            time.sleep(2)
            try:
                dados = self.buscar(self.parametros(f["q"], f["ini"], f["fim"], f["ufs"], f["pagina"]), tentativas=self.tentativas * 2)
                itens.append((f["q"], dados.get("items") or []))
                self.lidos.update(i.get("numero_controle_pncp") for i in itens[-1][1])
                aviso(f"Página recuperada: '{f['q']}' p.{f['pagina']}.")
            except RuntimeError as e:
                restantes.append(dict(f, erro=str(e)[-100:]))
        self.falhas = restantes
        return itens


# ---------------------------------------------------------------- contratos -> evidências
def montar_contrato(item: dict, chave_servico: str, natureza: str, servico: dict) -> dict:
    url = item.get("item_url") or ""
    obj = dados_pessoais.limpar_texto(" ".join((item.get("description") or "").split()))  # antes de cortar: CPF pela metade escaparia
    sub = item.get("fornecedor_subcontratado_ni")
    return {
        "id": item.get("numero_controle_pncp"),
        "servico": chave_servico,
        "natureza": natureza,
        "cnpj": so_digitos(item.get("fornecedor_ni")),
        "nome": dados_pessoais.limpar_nome(item.get("fornecedor_nome")),  # MEI vem com o CPF do titular no fim do nome
        "subcontratada_cnpj": so_digitos(sub) if sub and not dados_pessoais.eh_cpf(sub) else None,
        "subcontratada_nome": dados_pessoais.limpar_nome(item.get("fornecedor_subcontratado_nome")) or None,
        "orgao": item.get("orgao_nome"),
        "orgao_cnpj": item.get("orgao_cnpj"),
        "uf": item.get("uf"),
        "municipio": item.get("municipio_nome"),
        "objeto": obj[:400],
        "trecho_que_casou": trecho_que_casou(servico, obj),
        "tipo_contrato": item.get("tipo_contrato_nome"),
        "numero": item.get("numero_contrato_empenho"),
        "compra_de_origem": item.get("numero_contratacao"),
        "assinatura": item.get("data_assinatura"),
        "publicacao": (item.get("data_publicacao_pncp") or "")[:10],
        "valor": item.get("valor_global"),
        "porte": extrair_porte(servico, obj),
        "link": (PORTAL + url) if url.startswith("/") else None,
    }


def processar_itens(itens: list[dict], catalogo: dict, regras: dict, chaves: list[str], restringir: set[str] | None, ini: str, fim: str,
                    aceitos: dict, descartes: dict, so_cnpj: str | None = None) -> None:
    for it in itens:
        if (it.get("document_type") or it.get("doc_type")) not in (None, "contrato"):
            continue
        data = (it.get("data_publicacao_pncp") or "")[:10]
        if data and not (ini <= data <= fim):
            descartes.setdefault("fora_do_periodo", set()).add(it.get("numero_controle_pncp"))
            continue
        if it.get("cancelado"):
            descartes.setdefault("cancelado", set()).add(it.get("numero_controle_pncp"))
            continue
        if dados_pessoais.eh_cpf(it.get("fornecedor_ni")):  # pessoa física: o identificador é o CPF; não é empresa concorrente
            descartes.setdefault("fornecedor_pessoa_fisica", set()).add(it.get("numero_controle_pncp"))
            continue
        if so_cnpj and so_digitos(it.get("fornecedor_ni")) != so_cnpj and so_digitos(it.get("fornecedor_subcontratado_ni")) != so_cnpj:
            continue
        # fora da região só entra na prova de empresa que já disputa na região (passo de enriquecimento)
        if restringir and it.get("uf") not in restringir and not so_cnpj:
            descartes.setdefault("fora_da_regiao", set()).add(it.get("numero_controle_pncp"))
            continue
        for ch in chaves:
            nat, motivo = classificar_objeto(catalogo[ch], regras, it.get("description") or "")
            if nat is None:
                if motivo != "nao_cita_o_servico":
                    chave = f"{ch}:{motivo}"
                    descartes.setdefault(chave, set()).add(it.get("numero_controle_pncp"))
                    amostra = AMOSTRA_DESCARTES.setdefault(chave, [])
                    trecho = (dados_pessoais.limpar_texto(it.get("description")) or "")[:200]
                    if len(amostra) < 6 and trecho not in amostra:
                        amostra.append(trecho)
                continue
            c = montar_contrato(it, ch, nat, catalogo[ch])
            c["varios_servicos"] = cita_varios_servicos(catalogo, regras, it.get("description") or "")
            if c["id"] and c["cnpj"]:
                aceitos[(c["id"], ch)] = c


def compras_vizinhas(api: Pncp, aceitos: dict, catalogo: dict, regras: dict, chaves: list[str], regiao: set[str] | None, ini: str, fim: str,
                     descartes: dict, aviso, cnpjs: set[str], limite: int, trabalhadores: int) -> tuple[int, list[dict]]:
    """Puxa todos os contratos da mesma compra (numero_contratacao) das empresas escolhidas.

    Pregão em lotes dá um contrato por vencedor; a busca por texto só acha o lote que cita o serviço.
    Devolve (quantos contratos novos entraram, marcados com via_mesma_compra; lista das compras com os
    outros vencedores cujo resumo não cita o serviço, para o subagente ler o contrato completo)."""
    ranking: dict[str, int] = {}
    for c in aceitos.values():
        if c["cnpj"] in cnpjs and c.get("compra_de_origem"):
            ranking[c["compra_de_origem"]] = ranking.get(c["compra_de_origem"], 0) + 1
    alvo = [k for k, _ in sorted(ranking.items(), key=lambda kv: -kv[1])[:limite]]
    antes = set(aceitos)

    def ler(compra):
        return compra, api.varrer(f'"{compra}"', ini, fim, None, 500, aviso)

    novos: dict = {}
    resumo: list[dict] = []
    with cf.ThreadPoolExecutor(max_workers=trabalhadores) as ex:
        for compra, itens in ex.map(ler, alvo):
            mesma = [i for i in itens if i.get("numero_contratacao") == compra]
            processar_itens(mesma, catalogo, regras, chaves, regiao, ini, fim, novos, descartes)
            conhecidos = {c["cnpj"] for k, c in list(aceitos.items()) + list(novos.items()) if c.get("compra_de_origem") == compra}
            outros = {}
            for i in mesma:
                cnpj = so_digitos(i.get("fornecedor_ni"))
                if cnpj and not dados_pessoais.eh_cpf(cnpj) and cnpj not in conhecidos and cnpj not in outros:
                    url = i.get("item_url") or ""
                    outros[cnpj] = {"cnpj": cnpj, "nome": dados_pessoais.limpar_nome(i.get("fornecedor_nome")), "objeto": dados_pessoais.limpar_texto(" ".join((i.get("description") or "").split()))[:200],
                                    "link": (PORTAL + url) if url.startswith("/") else None}
            resumo.append({"compra": compra, "contratos_na_compra": len(mesma),
                           "orgao": next((i.get("orgao_nome") for i in mesma), None),
                           "outros_vencedores": list(outros.values())})
    for chave, c in novos.items():
        if chave not in antes:
            c["via_mesma_compra"] = True
            aceitos[chave] = c
    return len(novos.keys() - antes), [r for r in resumo if r["outros_vencedores"]]


def marcar_lotes(api: Pncp, aceitos: dict, catalogo: dict, chaves: list[str], regiao: set[str] | None, ini: str, fim: str, exigir: str,
                 comparar: list[str], aviso, trabalhadores: int, confirmados: set[str] = frozenset(), rodadas: int = 12) -> dict:
    """Tira de `aceitos` os contratos cujo lote não se conhece e os devolve: {(id, serviço): contrato}.

    Pregão por lote: a mesma compra tem mais de um vencedor e o resumo de cada contrato copia o objeto da licitação
    inteira. Se o objeto cita vários serviços, o serviço não conta no cruzamento até alguém ler o contrato e a ata
    (`confirmados`: números de controle já lidos, com o serviço no lote da empresa). Consulta as compras das empresas
    que vão para a tabela; quando um serviço cai, a escolha muda e as novas são consultadas também."""
    vencedores: dict[str, set[str]] = {}
    for c in aceitos.values():
        if c.get("compra_de_origem"):
            vencedores.setdefault(c["compra_de_origem"], set()).add(c["cnpj"])
    lotes: dict = {}
    consultadas: set[str] = set()

    def duvidoso(c):
        return bool(c.get("varios_servicos")) and c["id"] not in confirmados

    def ler(compra):
        return compra, api.varrer(f'"{compra}"', ini, fim, None, 500, aviso)

    for _ in range(rodadas):
        for chave, c in list(aceitos.items()):
            if duvidoso(c) and len(vencedores.get(c.get("compra_de_origem"), ())) >= 2:
                lotes[chave] = dict(aceitos.pop(chave), lote_a_confirmar=True, vencedores_na_compra=len(vencedores[c["compra_de_origem"]]))
        escolha = escolher(cruzar(list(aceitos.values()), chaves, regiao, []), chaves, regiao, exigir, comparar)
        alvo = set(escolha["matriz"] + escolha["comparadas"] + escolha["leitura_de_documentos"])
        pendentes = sorted({c["compra_de_origem"] for c in aceitos.values()
                            if c["cnpj"] in alvo and duvidoso(c) and c.get("compra_de_origem") and c["compra_de_origem"] not in consultadas})
        if not pendentes:
            return lotes
        with cf.ThreadPoolExecutor(max_workers=trabalhadores) as ex:
            for compra, itens in ex.map(ler, pendentes):
                consultadas.add(compra)
                vencedores.setdefault(compra, set()).update(
                    so_digitos(i.get("fornecedor_ni")) for i in itens if i.get("numero_contratacao") == compra and so_digitos(i.get("fornecedor_ni")))
    aviso("A conferência de compras divididas em lotes parou antes do fim: confira o lote das empresas da tabela no contrato.")
    return lotes


# ---------------------------------------------------------------- cruzamento por CNPJ
def cruzar(contratos: list[dict], chaves: list[str], regiao: set[str] | None, participantes: list[dict]) -> dict:
    empresas: dict[str, dict] = {}

    def emp(cnpj: str, nome: str | None) -> dict:
        e = empresas.setdefault(cnpj, {"cnpj": cnpj, "nome": nome, "servicos": {}, "ufs": {}, "disputas": []})
        if nome and not e.get("nome"):
            e["nome"] = nome
        return e

    for c in contratos:
        e = emp(c["cnpj"], c["nome"])
        s = e["servicos"].setdefault(c["servico"], {"contratos": []})
        s["contratos"].append(c)
        if c.get("uf"):
            e["ufs"][c["uf"]] = e["ufs"].get(c["uf"], 0) + 1
        if c.get("subcontratada_cnpj"):  # quem executa a parte subcontratada também aparece, só como indício
            e2 = emp(c["subcontratada_cnpj"], c.get("subcontratada_nome"))
            s2 = e2["servicos"].setdefault(c["servico"], {"contratos": []})
            s2["contratos"].append(dict(c, cnpj=c["subcontratada_cnpj"], nome=c.get("subcontratada_nome"), como="subcontratada", subcontratada_cnpj=None))
            if c.get("uf"):
                e2["ufs"][c["uf"]] = e2["ufs"].get(c["uf"], 0) + 1
    for p in participantes:
        cnpj = so_digitos(p.get("cnpj"))
        if len(cnpj) == 14:
            e = emp(cnpj, dados_pessoais.limpar_nome(p.get("nome")))
            disputa = {k: p.get(k) for k in ("compra", "orgao", "uf", "situacao", "motivo", "servico", "fonte_url", "fonte_rotulo")}
            disputa["motivo"] = dados_pessoais.limpar_texto(disputa["motivo"])
            e["disputas"].append(disputa)
            if p.get("uf"):
                e["ufs"].setdefault(p["uf"], 0)

    for e in empresas.values():
        e["disputa_na_regiao"] = (not regiao) or any((u in regiao) for u in e["ufs"]) or any((d.get("uf") in regiao) for d in e["disputas"])
        for s in e["servicos"].values():
            s["n_contratos"] = len(s["contratos"])
            s["valor_total"] = round(sum(c.get("valor") or 0 for c in s["contratos"]), 2)
            s["na_regiao"] = (not regiao) or any(c.get("uf") in regiao for c in s["contratos"])
            s["contratos"].sort(key=lambda c: c.get("publicacao") or "", reverse=True)
            portes = [c["porte"] for c in s["contratos"] if c.get("porte")]
            s["maior_porte_no_resumo"] = max(portes, key=lambda p: p["valor"]) if portes else None
        e["n_servicos"] = len(e["servicos"])
        e["servicos_cobertos"] = [ch for ch in chaves if ch in e["servicos"]]
        e["servicos_faltando"] = [ch for ch in chaves if ch not in e["servicos"]]
        e["valor_total"] = round(sum(s["valor_total"] for s in e["servicos"].values()), 2)
        e["n_contratos"] = sum(s["n_contratos"] for s in e["servicos"].values())
    return empresas


def raridade(empresas: dict, chaves: list[str]) -> list[str]:
    """Serviços do mais raro ao mais comum (quantas empresas têm cada um)."""
    return sorted(chaves, key=lambda ch: (sum(1 for e in empresas.values() if ch in e["servicos"]), ch))


def ordem(e: dict, raros: list[str] = ()):
    """Mais serviços; no empate, quem cobre os serviços mais raros da combinação e, depois, o valor dos contratos."""
    return (-e["n_servicos"], tuple(0 if ch in e["servicos"] else 1 for ch in raros), -e["valor_total"], -len(e["disputas"]), -e["n_contratos"], e["cnpj"])


def filtrar_exigencia(empresas: list[dict], exigir: str, total_servicos: int) -> list[dict]:
    if exigir in ("ordem", "qualquer"):
        return empresas
    minimo = total_servicos if exigir == "todos" else int(exigir)
    return [e for e in empresas if e["n_servicos"] >= minimo]


def contratos_do_servico(e: dict, ch: str, regiao: set[str] | None) -> int:
    cs = (e["servicos"].get(ch) or {}).get("contratos", [])
    return sum(1 for c in cs if not regiao or c.get("uf") in regiao)


def escolher(empresas: dict, chaves: list[str], regiao: set[str] | None, exigir: str, comparar: list[str], max_matriz: int = 10, max_docs: int = 5,
             max_especialistas: int = 2) -> dict:
    """Matriz de até 10 linhas: as mais completas e, para cada serviço que nenhuma das mais completas cobre, até 2 especialistas
    (quem tem mais contratos desse serviço na região). Sem eles "quem pode completar" nunca aparece no serviço que falta."""
    candidatas = [e for e in empresas.values() if e["disputa_na_regiao"]]
    raros = raridade(empresas, chaves)
    candidatas.sort(key=lambda e: ordem(e, raros))
    qualificadas = filtrar_exigencia(candidatas, exigir, len(chaves))
    comp = [c for c in comparar if c in empresas]  # a empresa citada fica à parte, e o relatório cabe em 10 linhas
    sem_comp = [e for e in qualificadas if e["cnpj"] not in comp]
    vagas = max(max_matriz - len(comp), 1)
    frente, especialistas = sem_comp[:vagas], {}
    for _ in range(4):  # cada especialista tira uma vaga da frente, o que pode descobrir outro serviço
        # o que as MAIS COMPLETAS (e a comparada) cobrem: uma empresa pequena com o serviço raro, mais abaixo, não dispensa o especialista
        melhor = max((e["n_servicos"] for e in frente), default=0)
        topo = [e for e in frente if e["n_servicos"] == melhor] + [empresas[c] for c in comp]
        cobertos = set().union(*(set(e["servicos_cobertos"]) for e in topo)) if topo else set()
        faltam = [ch for ch in chaves if ch not in cobertos]
        por_servico = max_especialistas if len(faltam) <= 2 else 1
        novos: dict[str, list[str]] = {}
        usados = {e["cnpj"] for e in topo} | set(comp)  # quem está mais abaixo na tabela também pode ser o especialista
        for ch in faltam:
            quem = sorted((e for e in candidatas if ch in e["servicos"] and e["cnpj"] not in usados),
                          key=lambda e: (-contratos_do_servico(e, ch, regiao), -e["n_contratos"], e["cnpj"]))[:por_servico]
            if quem:
                novos[ch] = [e["cnpj"] for e in quem]
                usados |= {e["cnpj"] for e in quem}
        total = sum(len(v) for v in novos.values())
        escolhidos = {c for v in novos.values() for c in v}
        nova_frente = [e for e in sem_comp if e["cnpj"] not in escolhidos][:max(vagas - total, 1)]
        if novos == especialistas and nova_frente == frente:
            break
        especialistas, frente = novos, nova_frente
    espec_cnpjs = [c for v in especialistas.values() for c in v]
    matriz = [e["cnpj"] for e in frente if e["cnpj"] not in espec_cnpjs] + espec_cnpjs
    # leitura de documentos: as mais completas, depois quem completa quem; o primeiro especialista de cada serviço que falta sempre entra
    primeiros = [v[0] for v in especialistas.values()]
    capacidade = max(max_docs - len(primeiros), 1)
    docs: list[str] = []
    frente_cnpjs = [c for c in matriz if c not in espec_cnpjs]
    for c in frente_cnpjs:
        if len(docs) >= max(capacidade - 2, 1):
            break
        docs.append(c)
    cobertos = set().union(*(set(empresas[c]["servicos_cobertos"]) for c in docs)) if docs else set()
    faltam = [ch for ch in chaves if ch not in cobertos]
    for c in frente_cnpjs:
        if len(docs) >= capacidade or not faltam:
            break
        if c in docs:
            continue
        novos = [ch for ch in faltam if ch in empresas[c]["servicos_cobertos"]]
        if novos:
            docs.append(c)
            faltam = [ch for ch in faltam if ch not in novos]
    for c in frente_cnpjs:  # completa as vagas com as próximas da lista
        if len(docs) >= capacidade:
            break
        if c not in docs:
            docs.append(c)
    for c in primeiros + comp:  # especialista do serviço que falta e empresa citada pela pessoa sempre são lidos
        if c not in docs:
            docs.append(c)
    niveis = {c: {ch: ("Indício" if ch in empresas[c]["servicos"] else "Não achado") for ch in chaves} for c in matriz + comp}
    return {"matriz": matriz, "comparadas": comp, "especialistas": especialistas, "leitura_de_documentos": docs,
            "completam": provas.completam(niveis, chaves, minimo="Indício"), "total_candidatas_na_regiao": len(candidatas)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--servicos", required=True, help="chaves de references/servicos.json (ou do --catalogo-extra), separadas por vírgula")
    ap.add_argument("--uf", default="BR", help="BR (nacional) ou UFs separadas por vírgula")
    ap.add_argument("--anos", type=float, default=5, help="período em anos até hoje (padrão 5)")
    ap.add_argument("--inicio")
    ap.add_argument("--fim")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--catalogo-extra")
    ap.add_argument("--comparar", default="", help="CNPJs a comparar (sem empresa padrão)")
    ap.add_argument("--exigir", default="ordem", help="ordem (mostra todas, da mais completa), todos, ou N (pelo menos N serviços)")
    ap.add_argument("--participantes", help="JSON com quem disputou e perdeu (cnpj, nome, uf, compra, situacao, motivo, fonte_url)")
    ap.add_argument("--teto-por-consulta", type=int, default=3000, help="máximo de contratos lidos por consulta (os mais recentes)")
    ap.add_argument("--enriquecer", type=int, default=40, help="quantas empresas completar com a busca por CNPJ (provas de qualquer estado)")
    ap.add_argument("--compras-vizinhas", type=int, default=30, help="quantas compras das empresas escolhidas têm os outros vencedores puxados (0 desliga)")
    ap.add_argument("--lotes-confirmados", default="", help="números de controle de contratos já lidos em que o serviço está no lote da empresa (separados por vírgula)")
    ap.add_argument("--cache-dias", type=float, default=7)
    ap.add_argument("--trabalhadores", type=int, default=6)
    a = ap.parse_args(argv)

    catalogo, regras = carregar_catalogo(a.catalogo_extra)
    chaves = [c.strip() for c in a.servicos.split(",") if c.strip()]
    desconhecidos = [c for c in chaves if c not in catalogo]
    if desconhecidos:
        ap.error(f"serviço fora do catálogo: {', '.join(desconhecidos)}. Disponíveis: {', '.join(catalogo)}")
    uf = a.uf.strip().upper()
    if uf in ("BR", "NACIONAL", ""):
        regiao, ufs_param, regiao_txt = None, None, "nacional"
    else:
        lista = [u.strip() for u in re.split(r"[,|;]", uf) if u.strip()]
        ruins = [u for u in lista if u not in UFS]
        if ruins:
            ap.error(f"UF inválida: {', '.join(ruins)}")
        regiao, ufs_param, regiao_txt = set(lista), "|".join(lista), "UF: " + ", ".join(lista)
    hoje = dt.date.today()
    fim = a.fim or hoje.isoformat()
    ini = a.inicio or (hoje - dt.timedelta(days=int(365.25 * a.anos))).isoformat()
    comparar = [so_digitos(c) for c in a.comparar.split(",") if so_digitos(c)]
    os.makedirs(a.saida, exist_ok=True)
    avisos: list[str] = []
    log = lambda m: (print(m, file=sys.stderr), None)[1]  # noqa: E731

    def aviso(m):
        avisos.append(m)
        log("  aviso: " + m)

    tamanho.marcar_inicio(a.saida)
    api = Pncp(a.saida, a.cache_dias, trabalhadores=a.trabalhadores)
    inicio_tempo = time.time()
    aceitos: dict = {}
    descartes: dict = {}
    vistos = 0
    tarefas = [(ch, q) for ch in chaves for q in catalogo[ch]["consultas"]]
    log(f"Buscando {len(tarefas)} consultas ({len(chaves)} serviços), região {regiao_txt}, {ini} a {fim}...")
    with cf.ThreadPoolExecutor(max_workers=a.trabalhadores) as ex:
        futuros = {ex.submit(api.varrer, q, ini, fim, ufs_param, a.teto_por_consulta, aviso): (ch, q) for ch, q in tarefas}
        for fu in cf.as_completed(futuros):
            ch, q = futuros[fu]
            itens = fu.result()
            vistos += len(itens)
            processar_itens(itens, catalogo, regras, [ch], regiao, ini, fim, aceitos, descartes)
            log(f"  {ch} | {q}: {len(itens)} lidos, {sum(1 for k in aceitos if k[1] == ch)} contratos aceitos no serviço")
    for q, itens in api.refazer_falhas(aviso):  # segunda passada nas páginas que falharam
        ch = next((c for c in chaves if q in catalogo[c]["consultas"]), None)
        processar_itens(itens, catalogo, regras, [ch] if ch else chaves, regiao, ini, fim, aceitos, descartes)
        vistos += len(itens)

    empresas = cruzar(list(aceitos.values()), chaves, regiao, [])
    # enriquecimento: provas de qualquer estado para as empresas que já disputam na região (e para a citada)
    raros = raridade(empresas, chaves)
    topo = [e["cnpj"] for e in sorted((e for e in empresas.values() if e["disputa_na_regiao"]), key=lambda e: ordem(e, raros))[:a.enriquecer]]
    alvo = list(dict.fromkeys(topo + comparar))
    if alvo:
        log(f"Completando {len(alvo)} empresas pela busca por CNPJ (provas de qualquer estado)...")

        def por_cnpj(c):
            return c, api.varrer(c, ini, fim, None, a.teto_por_consulta, aviso)

        with cf.ThreadPoolExecutor(max_workers=a.trabalhadores) as ex:
            for c, itens in ex.map(por_cnpj, alvo):
                vistos += len(itens)
                processar_itens(itens, catalogo, regras, chaves, None, ini, fim, aceitos, descartes, so_cnpj=c)
        for q, itens in api.refazer_falhas(aviso):
            vistos += len(itens)
            if q.isdigit():
                processar_itens(itens, catalogo, regras, chaves, None, ini, fim, aceitos, descartes, so_cnpj=q)
            else:
                ch = next((c for c in chaves if q in catalogo[c]["consultas"]), None)
                processar_itens(itens, catalogo, regras, [ch] if ch else chaves, regiao, ini, fim, aceitos, descartes)

    if a.compras_vizinhas > 0:
        parcial = cruzar(list(aceitos.values()), chaves, regiao, [])
        escolhidas = set(escolher(parcial, chaves, regiao, a.exigir, comparar)["matriz"]) | set(comparar)
        novos, vizinhas = compras_vizinhas(api, aceitos, catalogo, regras, chaves, regiao, ini, fim, descartes, aviso, escolhidas, a.compras_vizinhas, a.trabalhadores)
        log(f"Outros vencedores das mesmas compras: {novos} contratos novos.")
        for _, itens in api.refazer_falhas(aviso):
            vistos += len(itens)
    else:
        vizinhas = []

    participantes = []
    if a.participantes:
        with open(a.participantes, encoding="utf-8") as f:
            participantes = json.load(f)
        participantes = participantes.get("participantes", participantes) if isinstance(participantes, dict) else participantes
    confirmados = {x.strip() for x in a.lotes_confirmados.split(",") if x.strip()}
    lotes = marcar_lotes(api, aceitos, catalogo, chaves, regiao, ini, fim, a.exigir, comparar, aviso, a.trabalhadores, confirmados)
    for _, itens in api.refazer_falhas(aviso):
        vistos += len(itens)
    empresas = cruzar(list(aceitos.values()), chaves, regiao, participantes)
    escolha = escolher(empresas, chaves, regiao, a.exigir, comparar)

    # marca o que é de fora da região (a prova vale, mas o relatório mostra de onde é)
    for e in empresas.values():
        for s in e["servicos"].values():
            for c in s["contratos"]:
                c["fora_da_regiao"] = bool(regiao) and c.get("uf") not in regiao

    todos = list(aceitos.values()) + list(lotes.values())
    na_regiao = [c for c in todos if not regiao or c.get("uf") in regiao]
    log("Contando os editais e avisos destes serviços no portal...")
    origens = {c["compra_de_origem"] for c in na_regiao if c.get("compra_de_origem")}
    medidas = {
        "contratos_lidos": len(api.lidos), "contratos_dos_servicos": len({c["id"] for c in todos}),
        "contratos_na_regiao": len({c["id"] for c in na_regiao}), "empresas": len(empresas), "amostra": api.amostrado,
        "licitacoes_de_origem": len(origens),
        "total_editais": tamanho.medir_total(
            api, list(dict.fromkeys(q for ch in chaves for q in catalogo[ch]["consultas"])),
            lambda obj: any(classificar_objeto(catalogo[ch], regras, obj)[0] for ch in chaves), origens, ufs_param, ini, fim, a.trabalhadores),
    }
    if medidas["total_editais"].get("falha"):
        aviso(f"Total de editais não medido ({medidas['total_editais']['falha']}): o relatório sai sem a porcentagem.")

    cobertura = {ch: sum(1 for e in empresas.values() if ch in e["servicos"]) for ch in chaves}
    em_k = {}
    for e in empresas.values():
        em_k[e["n_servicos"]] = em_k.get(e["n_servicos"], 0) + 1
    if api.falhas:
        aviso(f"{len(api.falhas)} página(s) não vieram depois de todas as tentativas; o resultado pode estar incompleto (veja busca.paginas_falhas).")
    if ini < "2023-01-01":
        aviso("A cobertura do PNCP é fraca antes de 2023: contratos mais antigos podem faltar.")
    # os principais de cada serviço também ficam no arquivo, para a tabela poder ser trocada à mão (conclusao.json: "matriz")
    principais = {e["cnpj"] for ch in chaves for e in sorted((e for e in empresas.values() if e["disputa_na_regiao"] and ch in e["servicos"]),
                                                             key=lambda e: (-contratos_do_servico(e, ch, regiao), -e["n_contratos"], e["cnpj"]))[:5]}
    contratos = sorted(list(aceitos.values()) + list(lotes.values()), key=lambda c: (c["servico"], c["cnpj"], c.get("publicacao") or ""))
    saida = {
        "gerado_em": dt.datetime.now().isoformat(timespec="seconds"),
        "parametros": {"servicos": chaves, "rotulos": {c: catalogo[c]["rotulo"] for c in chaves},
                       "regiao": {"tipo": "nacional" if regiao is None else "uf", "ufs": sorted(regiao) if regiao else []},
                       "periodo": {"inicio": ini, "fim": fim}, "exigir": a.exigir, "comparar": comparar},
        "busca": {"fonte": "PNCP, busca de texto do portal (contratos)", "consultas_novas": api.consultas, "respostas_do_cache": api.do_cache,
                  "itens_lidos": vistos, "contratos_aceitos": len(contratos), "descartados": {k: len(v) for k, v in sorted(descartes.items())},
                  "amostra_dos_descartados": AMOSTRA_DESCARTES, "paginas_falhas": api.falhas, "segundos": round(time.time() - inicio_tempo)},
        "cruzamento": {"empresas": len(empresas), "por_numero_de_servicos": dict(sorted(em_k.items())), "contratos_por_servico": cobertura},
        "escolha": escolha,
        "tamanho": medidas,
        "compras_vizinhas": vizinhas,
        "lotes_a_confirmar": [{k: c.get(k) for k in ("cnpj", "nome", "servico", "id", "compra_de_origem", "orgao", "uf", "link", "trecho_que_casou", "vencedores_na_compra")}
                              for c in sorted(lotes.values(), key=lambda c: (c["cnpj"], c["servico"]))
                              if c["cnpj"] in set(escolha["matriz"] + escolha["comparadas"] + escolha["leitura_de_documentos"]) or c["cnpj"] in empresas],
        "empresas": {c: {**{k: v for k, v in e.items() if k != "servicos"},
                         "servicos": {ch: {**{k: v for k, v in s.items() if k != "contratos"}, "contratos": s["contratos"][:5]} for ch, s in e["servicos"].items()}}
                     for c, e in empresas.items() if c in set(escolha["matriz"] + escolha["comparadas"] + escolha["leitura_de_documentos"]) or c in principais or c in {x["cnpj"] for x in lotes.values()} or e["n_servicos"] >= 2},
        "avisos": avisos,
        "lacunas": [
            {"tema": "Prova dos serviços", "motivo": "O resumo do contrato no PNCP não prova o serviço: tudo aqui vale como Indício.", "como_obter": "Ler atestado, certidão de acervo ou contrato (references/subagentes.md)."},
            {"tema": "Quem disputou e perdeu", "motivo": "O PNCP não lista participantes." if not participantes else "Só as compras com lista de participantes fornecida.", "como_obter": "Ata e termo de julgamento no portal do órgão; no Compras.gov.br, modo Mac."},
        ],
    }
    with open(os.path.join(a.saida, "contratos.json"), "w", encoding="utf-8") as f:
        json.dump(contratos, f, ensure_ascii=False, indent=1)
    arq = os.path.join(a.saida, "combinacao.json")
    with open(arq, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print(json.dumps({"regiao": regiao_txt, "empresas": len(empresas), "por_numero_de_servicos": dict(sorted(em_k.items())),
                      "matriz": escolha["matriz"], "leitura_de_documentos": escolha["leitura_de_documentos"],
                      "paginas_falhas": len(api.falhas), "avisos": len(avisos)}, ensure_ascii=False, indent=1))
    print(arq)
    return 0


if __name__ == "__main__":
    sys.exit(main())
