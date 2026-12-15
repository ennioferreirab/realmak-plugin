#!/usr/bin/env python3
"""Coleta do radar de competidores nos dados abertos do Compras.gov.br.

Só leitura, só biblioteca padrão. Guarda cada resposta em cache na pasta de saída,
então rodar de novo continua de onde parou.

Uso:
  python3 coletar.py ramo --catser 2771,22454,3492 --uf DF --inicio 2025-12-09 --fim 2026-12-09 --saida PASTA
  python3 coletar.py ramo --catser 2771,22454,3492 --uf BR --top-ufs 5 --inicio 2025-12-09 --fim 2026-12-09 --saida PASTA
  python3 coletar.py cnpj --cnpj 04768702000170 --inicio 2025-12-09 --fim 2026-12-09 --saida PASTA [--uf DF]

--uf aceita um estado (DF), vários (DF,GO,SP) ou BR. Com BR, a coleta lê o país inteiro, mede cada estado
e detalha só os --top-ufs estados com mais valor (padrão 5); os demais ficam no quadro por estado, sem detalhe.

Opções comuns: --top 5 (quantas fichas), --grupo ARQUIVO (empresas do grupo, JSON),
--valor-min e --valor-max (faixa de valor da compra), --modalidades 5,6 (códigos).

Saída: PASTA/coleta.json (linhas, compras, ranking, compradores, modalidades, descontos,
evolução mensal, fichas-base dos maiores, empresas do grupo, fontes e avisos).
"""
import argparse
import collections
import datetime as dt
import hashlib
import json
import os
import re
import statistics
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'radar-competencias', 'scripts'))
import dados_pessoais  # noqa: E402  (regra de CPF, a mesma da radar-competencias)

BASE = 'https://dadosabertos.compras.gov.br'
PAUSA = 0.6  # o site aceita cerca de 2 consultas por segundo
PODER = {'E': 'Executivo', 'L': 'Legislativo', 'J': 'Judiciário', 'N': 'outros órgãos'}
PORTE = {'ME': 'Microempresa', 'EPP': 'Pequeno porte', 'Demais': 'Médio ou grande'}


class Api:
    def __init__(self, pasta):
        self.cache = os.path.join(pasta, 'cache')
        os.makedirs(self.cache, exist_ok=True)
        self.chamadas = 0
        self.urls = collections.OrderedDict()  # caminho -> primeira URL usada (vira fonte)

    def get(self, caminho, **params):
        q = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
        url = f'{BASE}{caminho}?{q}'
        self.urls.setdefault(caminho, url)
        arq = os.path.join(self.cache, hashlib.md5(url.encode()).hexdigest() + '.json')
        if os.path.exists(arq):
            with open(arq, encoding='utf-8') as f:
                return json.load(f)
        erro = None
        for i in range(6):
            try:
                req = urllib.request.Request(url, headers={'User-Agent': 'radar-licitacoes/1.0', 'Accept': 'application/json'})
                with urllib.request.urlopen(req, timeout=120) as r:
                    d = json.load(r)
                with open(arq, 'w', encoding='utf-8') as f:
                    json.dump(d, f)
                self.chamadas += 1
                time.sleep(PAUSA)
                return d
            except urllib.error.HTTPError as e:
                erro = e
                if e.code in (400, 404, 422):
                    break
                time.sleep(3 + 4 * i)
            except Exception as e:  # rede instável: espera e tenta de novo
                erro = e
                time.sleep(3 + 4 * i)
        raise RuntimeError(f'{url}: {erro}')

    def todas(self, caminho, tam=500, **params):
        out, p = [], 1
        while True:
            d = self.get(caminho, pagina=p, tamanhoPagina=tam, **params)
            out += d.get('resultado') or []
            if not d.get('paginasRestantes'):
                return out
            p += 1


def id17(i):
    """idCompra às vezes vem sem o zero à esquerda: completa até 17 dígitos."""
    return str(i).strip().zfill(17)


def so_digitos(s):
    return re.sub(r'\D', '', s or '')


_PESSOAS: dict[str, str] = {}


def documento(ni):
    """CNPJ do fornecedor. Pessoa física vem com o CPF no lugar: vira um código da rodada (PF0001), que nunca sai como CPF."""
    d = so_digitos(ni)
    if not dados_pessoais.eh_cpf(d):
        return d
    return _PESSOAS.setdefault(d, f'PF{len(_PESSOAS) + 1:04d}')


def link_pncp(controle):
    m = re.match(r'(\d{14})-1-(\d+)/(\d{4})', controle or '')
    return f'https://pncp.gov.br/app/editais/{m.group(1)}/{m.group(3)}/{int(m.group(2))}' if m else None


CONECT = {'e', 'de', 'do', 'da', 'dos', 'das', 'em', 'no', 'na', 'ao', 'a', 'o', 'para', 'por'}


# os cadastros gravam os nomes sem acento; aqui voltam os acentos de palavras comuns (só ortografia, não muda o nome)
ACENTOS = {k: v for k, v in (x.split('=') for x in ['ministerio=ministério', 'publico=público', 'publica=pública', 'uniao=união', 'exercito=exército', 'aeronautica=aeronáutica', 'fundacao=fundação', 'saude=saúde', 'justica=justiça', 'agencia=agência', 'seguranca=segurança', 'educacao=educação', 'administracao=administração', 'regiao=região', 'policia=polícia', 'economica=econômica', 'aviacao=aviação', 'comunicacao=comunicação', 'ciencia=ciência', 'brasilia=brasília', 'coordenacao=coordenação', 'servicos=serviços', 'servico=serviço', 'manutencao=manutenção', 'manutencoes=manutenções', 'comercio=comércio', 'instalacoes=instalações', 'instalacao=instalação', 'climatizacao=climatização', 'refrigeracao=refrigeração', 'solucoes=soluções', 'construcoes=construções', 'construcao=construção', 'tecnica=técnica', 'tecnico=técnico', 'assistencia=assistência', 'logisticos=logísticos', 'logistica=logística', 'logistico=logístico', 'republica=república', 'conservacao=conservação', 'superintendencia=superintendência', 'higienizacao=higienização', 'incendio=incêndio', 'eletrica=elétrica', 'maquinas=máquinas', 'despoluicao=despoluição', 'previdencia=previdência', 'agropecuaria=agropecuária', 'aguas=águas', 'territorios=territórios', 'batalhao=batalhão', 'presidencia=presidência', 'financas=finanças', 'gestao=gestão', 'informacao=informação', 'inovacao=inovação', 'associacao=associação', 'patrimonio=patrimônio', 'historico=histórico', 'artistico=artístico', 'transito=trânsito', 'eletronica=eletrônica'])}


def nome_limpo(n):
    """Razão social em caixa normal, mantendo siglas curtas."""
    n = re.sub(r'\s+', ' ', dados_pessoais.limpar_nome(n) or '').strip()  # MEI vem com o CPF do titular no fim do nome
    n = re.sub(r',(?=\S)', ', ', n)

    def troca(m):
        p, ponto = m.group(1), m.group(2)
        if p.lower() in CONECT:
            return p.lower() + ponto
        if p.lower() in ACENTOS and not ponto:
            return ACENTOS[p.lower()].capitalize()
        if len(p) <= 3 and not ponto and p.lower() not in ('ar', 'mix', 'sul', 'rio', 'min', 'pol', 'mil'):
            return p.upper()
        return p.capitalize() + ponto
    n = re.sub(r"([A-Za-zÀ-ÿ]+)(\.?)", troca, n)
    n = re.sub(r'\bS\.\s?a\.?(?=\s|$)', 'S.A.', n)
    return n[:1].upper() + n[1:]


def janelas(inicio, fim, dias=365):
    a = dt.date.fromisoformat(inicio)
    z = dt.date.fromisoformat(fim)
    while a <= z:
        b = min(z, a + dt.timedelta(days=dias - 1))
        yield a.isoformat(), b.isoformat()
        a = b + dt.timedelta(days=1)


def cabecalho(api, idc, avisos):
    try:
        r = api.get('/modulo-contratacoes/1.1_consultarContratacoes_PNCP_14133_Id', tipo='idCompra', codigo=idc).get('resultado') or []
        return r[0] if r else {}
    except RuntimeError as e:
        avisos.append(f'Compra {idc}: cabeçalho não veio ({str(e)[-80:]}).')
        return {}


def itens_compra(api, idc, avisos):
    try:
        return api.get('/modulo-contratacoes/2.1_consultarItensContratacoes_PNCP_14133_Id', tipo='idCompra', codigo=idc).get('resultado') or []
    except RuntimeError as e:
        avisos.append(f'Compra {idc}: itens não vieram ({str(e)[-80:]}).')
        return []


def poder_do_orgao(h):
    """Poder do órgão. A base registra o Ministério Público e a Defensoria como Executivo; aqui eles ficam à parte."""
    nome = unicodedata.normalize('NFKD', h.get('orgaoEntidadeRazaoSocial') or '').encode('ascii', 'ignore').decode().lower()
    if re.search(r'ministerio publico|procuradoria.geral da republica|defensoria publica', nome):
        return 'Ministério Público e Defensoria'
    return PODER.get(h.get('orgaoEntidadePoderId'), h.get('orgaoEntidadePoderId'))


def resumo_compra(h, idc):
    return dict(
        id=idc, controle_pncp=h.get('numeroControlePNCP'), link=link_pncp(h.get('numeroControlePNCP')),
        unidade=nome_limpo(h.get('unidadeOrgaoNomeUnidade')), orgao=nome_limpo(h.get('orgaoEntidadeRazaoSocial')),
        cnpj_orgao=h.get('orgaoEntidadeCnpj'), uf=h.get('unidadeOrgaoUfSigla'),
        poder=poder_do_orgao(h), esfera=h.get('orgaoEntidadeEsferaId'),
        modalidade=re.sub(r' - (Eletrônic[oa]|Presencial)', lambda m: ' ' + m.group(1).lower(), h.get('modalidadeNome') or '') or None,
        codigo_modalidade=h.get('codigoModalidade'), numero=h.get('numeroCompra'), ano=h.get('anoCompraPncp'),
        registro_de_precos=bool(h.get('srp')), objeto=dados_pessoais.limpar_texto(re.sub(r'\s+', ' ', h.get('objetoCompra') or '').strip()),
        estimado_total_compra=h.get('valorTotalEstimado'), homologado_total_compra=h.get('valorTotalHomologado'),
        orcamento_sigiloso=h.get('orcamentoSigilosoDescricao'), processo=h.get('processo'))


def rotulo_compra(c):
    if c.get('modalidade') and c.get('numero'):
        return f"{c['modalidade']} {c['numero']}/{c['ano']}"
    return f"Compra {c['id']}"


# ---------------------------------------------------------------- modo ramo
def coletar_ramo(api, a, avisos):
    precos = []
    for cod in a.catser:
        for ini, fim in janelas(a.inicio, a.fim):
            for uf in (a.ufs or [None]):  # sem estado: país inteiro
                precos += api.todas('/modulo-pesquisa-preco/3_consultarServico', codigoItemCatalogo=cod, estado=uf,
                                    dataCompraInicio=ini, dataCompraFim=fim)
    visto, linhas_brutas = set(), []
    for r in precos:
        ch = (id17(r['idCompra']), r.get('numeroItemCompra'), r.get('niFornecedor'))
        if ch in visto:
            continue
        visto.add(ch)
        linhas_brutas.append(r)
    if not a.ufs:
        # país inteiro: mede cada estado pelo valor bruto (preço x quantidade) e detalha só os maiores
        est = collections.defaultdict(lambda: dict(valor=0.0, itens=0, compras=set(), empresas=set()))
        for r in linhas_brutas:
            e = est[r.get('estado') or '?']
            e['valor'] += (r.get('precoUnitario') or 0) * (r.get('quantidade') or 0)
            e['itens'] += 1
            e['compras'].add(id17(r['idCompra']))
            e['empresas'].add(so_digitos(r.get('niFornecedor')))
        a.brasil = [dict(uf=k, valor=round(v['valor'], 2), itens=v['itens'], compras=len(v['compras']), empresas=len(v['empresas']))
                    for k, v in sorted(est.items(), key=lambda x: -x[1]['valor'])]
        a.ufs = [e['uf'] for e in a.brasil if e['uf'] != '?'][:a.top_ufs]
        print(f"País: {len(linhas_brutas)} itens em {len(a.brasil)} estados; detalhando {', '.join(a.ufs)}", file=sys.stderr)
        linhas_brutas = [r for r in linhas_brutas if r.get('estado') in a.ufs]
    ids = sorted({id17(r['idCompra']) for r in linhas_brutas})
    print(f'{len(linhas_brutas)} itens vencidos em {len(ids)} compras; lendo cada compra...', file=sys.stderr)
    cab = {i: cabecalho(api, i, avisos) for i in ids}
    its = {i: itens_compra(api, i, avisos) for i in ids}
    linhas = []
    for r in linhas_brutas:
        idc = id17(r['idCompra'])
        it = next((x for x in its[idc] if x.get('numeroItemCompra') == r.get('numeroItemCompra') or x.get('numeroItemPncp') == r.get('numeroItemCompra')), None)
        res = (r.get('precoUnitario') or 0) * (r.get('quantidade') or 0)
        est, sig = None, False
        if it:
            sig = bool(it.get('orcamentoSigiloso'))
            est = it.get('valorTotal')
            if so_digitos(it.get('codFornecedor')) == so_digitos(r.get('niFornecedor')) and it.get('valorTotalResultado'):
                res = it['valorTotalResultado']
        linhas.append(dict(
            id=idc, item=r.get('numeroItemCompra'), codigo_servico=r.get('codigoItemCatalogo'), descricao=dados_pessoais.limpar_texto(r.get('descricaoItem')),
            cnpj=documento(r.get('niFornecedor')), fornecedor=nome_limpo(r.get('nomeFornecedor')),
            uasg=r.get('codigoUasg'), unidade=nome_limpo(r.get('nomeUasg')), orgao=nome_limpo(r.get('nomeOrgao')),
            uf=r.get('estado'), municipio=(r.get('municipio') or '').title() or None, esfera=r.get('esfera'),
            # resultado lançado com data fora do período (acontece em compra republicada): vale a data da compra
            data=next((d for d in ((r.get('dataResultado') or '')[:10], (r.get('dataCompra') or '')[:10]) if d and a.inicio <= d <= a.fim),
                      (r.get('dataResultado') or r.get('dataCompra') or '')[:10]), valor=round(res, 2),
            estimado=est if est and not sig else None, sigiloso=sig, registro_de_precos=r.get('forma') == 'SISRP'))
    return linhas, cab


# ---------------------------------------------------------------- modo cnpj
def vitorias_cnpj(api, cnpj, inicio, fim, avisos):
    out = []
    for ini, f in janelas(inicio, fim):
        try:
            out += api.todas('/modulo-contratacoes/3_consultarResultadoItensContratacoes_PNCP_14133', niFornecedor=cnpj,
                             dataResultadoPncpInicial=ini, dataResultadoPncpFinal=f)
        except RuntimeError as e:
            avisos.append(f'Vitórias do CNPJ {cnpj} de {ini} a {f} não vieram ({str(e)[-80:]}).')
    return [r for r in out if not r.get('dataCancelamentoPncp')]


def coletar_cnpj(api, a, avisos):
    vit = vitorias_cnpj(api, a.cnpj, a.inicio, a.fim, avisos)
    if a.ufs:
        vit = [r for r in vit if r.get('unidadeOrgaoUfSigla') in a.ufs]
    ids = sorted({id17(r['idCompra']) for r in vit})
    print(f'{len(vit)} itens vencidos em {len(ids)} compras; lendo cada compra...', file=sys.stderr)
    cab = {i: cabecalho(api, i, avisos) for i in ids}
    its = {i: itens_compra(api, i, avisos) for i in ids}
    linhas = []
    for r in vit:
        idc = id17(r['idCompra'])
        it = next((x for x in its[idc] if x.get('numeroItemPncp') == r.get('numeroItemPncp')), None) or {}
        sig = bool(it.get('orcamentoSigiloso'))
        h = cab.get(idc) or {}
        linhas.append(dict(
            id=idc, item=r.get('numeroItemPncp'), codigo_servico=it.get('codItemCatalogo'), descricao=dados_pessoais.limpar_texto(it.get('descricaoResumida')),
            cnpj=documento(r.get('niFornecedor')), fornecedor=nome_limpo(r.get('nomeRazaoSocialFornecedor')),
            uasg=r.get('unidadeOrgaoCodigoUnidade'), unidade=nome_limpo(h.get('unidadeOrgaoNomeUnidade')),
            uf=r.get('unidadeOrgaoUfSigla'), municipio=None, esfera=h.get('orgaoEntidadeEsferaId'),
            orgao=nome_limpo(h.get('orgaoEntidadeRazaoSocial')), data=(r.get('dataResultadoPncp') or '')[:10],
            valor=round(r.get('valorTotalHomologado') or 0, 2), estimado=it.get('valorTotal') if it.get('valorTotal') and not sig else None,
            sigiloso=sig, registro_de_precos=bool(h.get('srp'))))
    return linhas, cab


# ---------------------------------------------------------------- agregações
def agregar(linhas, cab, a, grupo):
    compras = {}
    for l in linhas:
        c = compras.get(l['id'])
        if not c:
            c = compras[l['id']] = resumo_compra(cab.get(l['id']) or {}, l['id'])
            c.update(valor=0.0, estimado=0.0, tem_estimado=True, itens=0, data='', vencedores={}, estimado_por_vencedor={}, sem_estimado=set())
            c['unidade'] = c['unidade'] or l['unidade']
            c['orgao'] = c['orgao'] or l['orgao']
            c['uf'] = c.get('uf') or l.get('uf')
            c['esfera'] = c.get('esfera') or l.get('esfera')
            c['municipio'] = l.get('municipio')
            if not c['registro_de_precos']:
                c['registro_de_precos'] = l['registro_de_precos']
        c['valor'] += l['valor']
        c['itens'] += 1
        c['data'] = max(c['data'], l['data'])
        c['vencedores'][l['cnpj']] = round(c['vencedores'].get(l['cnpj'], 0) + l['valor'], 2)
        if l['estimado']:
            c['estimado'] += l['estimado']
            c['estimado_por_vencedor'][l['cnpj']] = c['estimado_por_vencedor'].get(l['cnpj'], 0) + l['estimado']
        else:
            c['tem_estimado'] = False
            c['sem_estimado'].add(l['cnpj'])
    # filtros de faixa de valor e modalidade valem para a compra inteira
    fora = set()
    for i, c in compras.items():
        if a.valor_min is not None and c['valor'] < a.valor_min:
            fora.add(i)
        if a.valor_max is not None and c['valor'] > a.valor_max:
            fora.add(i)
        if a.modalidades and str(c.get('codigo_modalidade')) not in a.modalidades:
            fora.add(i)
    for i in fora:
        del compras[i]
    linhas = [l for l in linhas if l['id'] not in fora]
    for c in compras.values():
        c['valor'] = round(c['valor'], 2)
        ok = c.pop('tem_estimado') and c['estimado'] > 0
        c['estimado'] = round(c['estimado'], 2) if ok else None
        c['desconto_pct'] = (round((1 - c['valor'] / c['estimado']) * 100, 1) + 0.0) if ok else None
        c['preco_pct_do_estimado'] = round(c['valor'] / c['estimado'] * 100, 1) if ok else None
        c['vencedor_principal'] = max(c['vencedores'], key=c['vencedores'].get)
        # estimado só dos itens de cada vencedor: é contra ele que se mede o desconto da empresa
        sem = c.pop('sem_estimado')
        c['estimado_por_vencedor'] = {k: round(v, 2) for k, v in c['estimado_por_vencedor'].items() if k not in sem and v > 0}
        c['rotulo'] = rotulo_compra(c)

    nome = {l['cnpj']: l['fornecedor'] for l in linhas}
    total = sum(c['valor'] for c in compras.values())
    forn = {}
    for l in linhas:
        f = forn.setdefault(l['cnpj'], dict(cnpj=l['cnpj'], nome=l['fornecedor'], valor=0.0, est=0.0, val_com_est=0.0,
                                            compras=set(), unidades=set(), ultima_vitoria='', ufs=collections.defaultdict(float)))
        f['valor'] += l['valor']
        f['ufs'][l.get('uf') or '?'] += l['valor']
        f['compras'].add(l['id'])
        f['unidades'].add(l['unidade'])
        f['ultima_vitoria'] = max(f['ultima_vitoria'], l['data'])
        if l['estimado']:
            f['est'] += l['estimado']
            f['val_com_est'] += l['valor']
    ranking = []
    for f in sorted(forn.values(), key=lambda x: -x['valor']):
        est, vce = f.pop('est'), f.pop('val_com_est')
        ids = sorted(f.pop('compras'))
        ranking.append(dict(
            pos=len(ranking) + 1, nome=f['nome'], cnpj=f['cnpj'], valor=round(f['valor'], 2),
            participacao_pct=round(f['valor'] / total * 100, 1) if total else None, compras=len(ids), ids_compras=ids,
            desconto_pct=round((1 - vce / est) * 100, 1) if est > 0 else None, ultima_vitoria=f['ultima_vitoria'],
            unidades=sorted(f.pop('unidades')), grupo=grupo.get(f['cnpj'][:8]),
            ufs=[dict(uf=k, valor=round(v, 2)) for k, v in sorted(f.pop('ufs').items(), key=lambda x: -x[1])]))

    uni = {}
    for c in compras.values():
        u = uni.setdefault((c['unidade'], c.get('uf')), dict(nome=c['unidade'], orgao=c['orgao'], uf=c.get('uf'), poder=c.get('poder'), valor=0.0, compras=0, forn={}))
        u['valor'] += c['valor']
        u['compras'] += 1
        for k, v in c['vencedores'].items():
            u['forn'][k] = u['forn'].get(k, 0) + v
    compradores = []
    for u in sorted(uni.values(), key=lambda x: -x['valor']):
        fs = u.pop('forn')
        p = max(fs, key=fs.get)
        u.update(valor=round(u['valor'], 2), principal_fornecedor=nome[p], cnpj_principal=p,
                 participacao_principal_pct=round(fs[p] / u['valor'] * 100, 1) if u['valor'] else None, fornecedores=len(fs))
        compradores.append(u)

    mods = collections.defaultdict(lambda: dict(compras=0, valor=0.0))
    for c in compras.values():
        m = mods[c.get('modalidade') or 'Não informado']
        m['compras'] += 1
        m['valor'] += c['valor']
    modalidades = [dict(nome=k, compras=v['compras'], valor=round(v['valor'], 2)) for k, v in sorted(mods.items(), key=lambda x: -x[1]['valor'])]

    descs = [c['desconto_pct'] for c in compras.values() if c['desconto_pct'] is not None and (c.get('modalidade') or '').startswith('Preg')]
    faixas = [('0 a 10%', 0, 10), ('10 a 20%', 10, 20), ('20 a 30%', 20, 30), ('30 a 40%', 30, 40), ('40% ou mais', 40, 1000)]
    descontos = dict(
        base='pregões com valor estimado público', compras=len(descs),
        mediana_pct=round(statistics.median(descs), 1) if descs else None, maximo_pct=round(max(descs), 1) if descs else None,
        faixas=[dict(faixa=n, compras=sum(1 for d in descs if lo <= max(d, 0) < hi)) for n, lo, hi in faixas])

    mes = collections.defaultdict(lambda: dict(valor=0.0, compras=0))
    for c in compras.values():
        if c['data']:
            mes[c['data'][:7]]['valor'] += c['valor']
            mes[c['data'][:7]]['compras'] += 1
    mensal = [dict(mes=k, valor=round(v['valor'], 2), compras=v['compras']) for k, v in sorted(mes.items())]

    # quadro por estado: valor, compras, empresas e as 5 que mais venceram em cada um
    por_uf = []
    for uf in sorted({c.get('uf') or '?' for c in compras.values()}):
        cs = [c for c in compras.values() if (c.get('uf') or '?') == uf]
        fs = collections.defaultdict(lambda: dict(valor=0.0, compras=0))
        for c in cs:
            for k, v in c['vencedores'].items():
                fs[k]['valor'] += v
                fs[k]['compras'] += 1
        tot = sum(c['valor'] for c in cs)
        ordem = sorted(fs.items(), key=lambda x: -x[1]['valor'])
        ds = [c['desconto_pct'] for c in cs if c['desconto_pct'] is not None and (c.get('modalidade') or '').startswith('Preg')]
        por_uf.append(dict(
            uf=uf, valor=round(tot, 2), compras=len(cs), empresas=len(fs),
            participacao_pct=round(tot / total * 100, 1) if total else None,
            concentracao_top5_pct=round(sum(v['valor'] for _, v in ordem[:5]) / tot * 100, 1) if tot else None,
            desconto_mediano_pregoes_pct=round(statistics.median(ds), 1) if ds else None,
            registro_de_precos_valor=round(sum(c['valor'] for c in cs if c['registro_de_precos']), 2),
            maiores=[dict(cnpj=k, nome=nome[k], valor=round(v['valor'], 2), compras=v['compras'], grupo=grupo.get(k[:8]),
                          participacao_pct=round(v['valor'] / tot * 100, 1) if tot else None) for k, v in ordem[:5]]))
    por_uf.sort(key=lambda x: -x['valor'])

    top5 = sum(r['valor'] for r in ranking[:5])
    resumo = dict(valor_total=round(total, 2), compras=len(compras), empresas=len(ranking),
                  concentracao_top5_pct=round(top5 / total * 100, 1) if total else None,
                  desconto_mediano_pregoes_pct=descontos['mediana_pct'], desconto_maximo_pct=descontos['maximo_pct'],
                  # esfera do órgão comprador (F federal, E estadual, D distrital, M municipal, N outras entidades)
                  por_esfera={e or '?': dict(compras=sum(1 for c in compras.values() if c.get('esfera') == e),
                                             valor=round(sum(c['valor'] for c in compras.values() if c.get('esfera') == e), 2))
                              for e in sorted({c.get('esfera') for c in compras.values()}, key=str)},
                  registro_de_precos=dict(compras=sum(1 for c in compras.values() if c['registro_de_precos']),
                                          valor=round(sum(c['valor'] for c in compras.values() if c['registro_de_precos']), 2)))
    resumo['por_uf'] = por_uf
    return linhas, compras, ranking, compradores, modalidades, descontos, mensal, resumo


def da_empresa(c, cnpj):
    """Valor, estimado e desconto só dos itens que a empresa venceu na compra."""
    v, e = c['vencedores'].get(cnpj, 0), c['estimado_por_vencedor'].get(cnpj)
    return dict(valor=v, estimado=e, desconto_pct=(round((1 - v / e) * 100, 1) + 0.0) if e else None,
                preco_pct_do_estimado=round(v / e * 100, 1) if e else None)


def preco_por_recorte(ids, compras, cnpj):
    """Desconto típico da empresa por tipo de órgão e por forma de contratação."""
    grupos = collections.defaultdict(list)
    for i in ids:
        c = compras[i]
        for chave in (f"Órgãos do {c['poder']}" if c.get('poder') else None, c.get('modalidade'),
                      'Registro de preços' if c.get('registro_de_precos') else None):
            if chave:
                grupos[chave].append(c)
    out = []
    for k, cs in grupos.items():
        ds = [d for d in (da_empresa(c, cnpj)['desconto_pct'] for c in cs) if d is not None]
        out.append(dict(recorte=k, compras=len(cs), valor=round(sum(c['vencedores'].get(cnpj, 0) for c in cs), 2),
                        desconto_mediano_pct=round(statistics.median(ds), 1) if ds else None, com_estimado=len(ds)))
    return sorted(out, key=lambda x: -x['valor'])


def presenca_brasil(api, cnpj, a, avisos, n_maiores=8):
    vit = vitorias_cnpj(api, cnpj, a.inicio, a.fim, avisos)
    por_compra, ufs, orgs = collections.defaultdict(float), collections.defaultdict(float), collections.defaultdict(float)
    compras_uf, mes = collections.defaultdict(set), collections.defaultdict(lambda: dict(valor=0.0, compras=set()))
    porte, beneficio, desempate = None, 0, 0
    for r in vit:
        v = r.get('valorTotalHomologado') or 0
        por_compra[id17(r['idCompra'])] += v
        ufs[r.get('unidadeOrgaoUfSigla') or '?'] += v
        compras_uf[r.get('unidadeOrgaoUfSigla') or '?'].add(id17(r['idCompra']))
        m = (r.get('dataResultadoPncp') or '')[:7]
        if m:
            mes[m]['valor'] += v
            mes[m]['compras'].add(id17(r['idCompra']))
        orgs[r.get('orgaoEntidadeCnpj')] += v
        porte = r.get('porteFornecedorNome') or porte
        beneficio += bool(r.get('aplicacaoBeneficioMeepp'))
        desempate += bool(r.get('aplicacaoCriterioDesempate'))
    maiores = []
    for idc, v in sorted(por_compra.items(), key=lambda x: -x[1])[:n_maiores]:
        c = resumo_compra(cabecalho(api, idc, avisos), idc)
        maiores.append(dict(id=idc, rotulo=rotulo_compra(c), unidade=c['unidade'], orgao=c['orgao'], uf=c['uf'], objeto=c['objeto'][:300],
                            valor=round(v, 2), estimado_total_compra=c['estimado_total_compra'], link=c['link']))
    return dict(brasil_valor=round(sum(por_compra.values()), 2), brasil_compras=len(por_compra), itens=len(vit),
                ufs=[dict(uf=k, valor=round(v, 2), compras=len(compras_uf[k])) for k, v in sorted(ufs.items(), key=lambda x: -x[1])],
                por_mes=[dict(mes=k, valor=round(v['valor'], 2), compras=len(v['compras'])) for k, v in sorted(mes.items())],
                orgaos=len(orgs), orgaos_cnpj=[k for k, _ in sorted(orgs.items(), key=lambda x: -x[1])[:5]],
                porte=PORTE.get(porte, porte), itens_com_beneficio_pequena_empresa=beneficio, itens_com_desempate=desempate,
                maiores_compras=maiores)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('modo', choices=['ramo', 'cnpj'])
    p.add_argument('--catser', type=lambda s: [int(x) for x in s.split(',') if x.strip()], default=[])
    p.add_argument('--cnpj', type=so_digitos)
    p.add_argument('--uf', help='um estado (DF), vários (DF,GO) ou BR para o país inteiro')
    p.add_argument('--top-ufs', type=int, default=5, help='com --uf BR: quantos estados detalhar')
    p.add_argument('--inicio', required=True)
    p.add_argument('--fim', required=True)
    p.add_argument('--saida', required=True)
    p.add_argument('--top', type=int, default=5)
    p.add_argument('--grupo', help='JSON com as empresas do grupo: [{"nome": ..., "cnpj": ...}]')
    p.add_argument('--valor-min', type=float)
    p.add_argument('--valor-max', type=float)
    p.add_argument('--modalidades', type=lambda s: {x.strip() for x in s.split(',') if x.strip()})
    a = p.parse_args()
    if a.modo == 'ramo' and not (a.catser and a.uf):
        p.error('modo ramo exige --catser e --uf (um estado, vários ou BR)')
    a.brasil = None
    a.nacional = (a.uf or '').upper() == 'BR'
    a.ufs = [] if a.nacional or not a.uf else [u.strip().upper() for u in a.uf.split(',') if u.strip()]
    if a.modo == 'cnpj' and not a.cnpj:
        p.error('modo cnpj exige --cnpj')
    os.makedirs(a.saida, exist_ok=True)
    api, avisos = Api(a.saida), []
    grupo = {}
    if a.grupo:
        with open(a.grupo, encoding='utf-8') as f:
            for e in json.load(f).get('empresas', []):
                if so_digitos(e.get('cnpj')):
                    grupo[so_digitos(e['cnpj'])[:8]] = e['nome']

    linhas, cab = coletar_ramo(api, a, avisos) if a.modo == 'ramo' else coletar_cnpj(api, a, avisos)
    linhas, compras, ranking, compradores, modalidades, descontos, mensal, resumo = agregar(linhas, cab, a, grupo)

    fichas = []
    alvo = [r for r in ranking if not r['grupo'] and not r['cnpj'].startswith('PF')][:a.top] if a.modo == 'ramo' else ranking[:1]  # ficha é de empresa
    for r in alvo:
        print(f"Presença no país: {r['nome']}...", file=sys.stderr)
        cs = sorted((compras[i] for i in r['ids_compras']), key=lambda c: -c['vencedores'].get(r['cnpj'], 0))
        fichas.append(dict(
            pos=r['pos'], nome=r['nome'], cnpj=r['cnpj'], valor=r['valor'], compras=r['compras'], participacao_pct=r['participacao_pct'],
            presenca=presenca_brasil(api, r['cnpj'], a, avisos),
            preco=preco_por_recorte(r['ids_compras'], compras, r['cnpj']),
            compras_no_recorte=[dict(id=c['id'], rotulo=c['rotulo'], unidade=c['unidade'], orgao=c['orgao'], objeto=c['objeto'][:400], link=c['link'], uf=c.get('uf'), modalidade=c.get('modalidade'), processo=c.get('processo'), cnpj_orgao=c.get('cnpj_orgao'),
                                     controle_pncp=c['controle_pncp'], data=c['data'], valor=c['vencedores'][r['cnpj']], valor_da_compra_no_recorte=c['valor'],
                                     estimado=da_empresa(c, r['cnpj'])['estimado'], desconto_pct=da_empresa(c, r['cnpj'])['desconto_pct'],
                                     preco_pct_do_estimado=da_empresa(c, r['cnpj'])['preco_pct_do_estimado'],
                                     preco_sobre_estimado=(c['vencedores'][r['cnpj']] / c['estimado_por_vencedor'][r['cnpj']] * 100) if c['estimado_por_vencedor'].get(r['cnpj']) else None,
                                     registro_de_precos=c['registro_de_precos'], orcamento_sigiloso=c['orcamento_sigiloso'],
                                     outros_vencedores=len(c['vencedores']) - 1) for c in cs]))

    do_grupo = [dict(nome=r['grupo'], razao_social=r['nome'], cnpj=r['cnpj'], pos=r['pos'], valor=r['valor'], compras=r['compras'],
                     ids_compras=r['ids_compras']) for r in ranking if r['grupo']]
    nomes_fonte = {
        '/modulo-pesquisa-preco/3_consultarServico': 'Compras.gov.br, dados abertos: itens vencidos por código de serviço e estado',
        '/modulo-contratacoes/1.1_consultarContratacoes_PNCP_14133_Id': 'Compras.gov.br, dados abertos: dados de cada compra (órgão, objeto, modalidade, valores)',
        '/modulo-contratacoes/2.1_consultarItensContratacoes_PNCP_14133_Id': 'Compras.gov.br, dados abertos: itens de cada compra (valor estimado e resultado)',
        '/modulo-contratacoes/3_consultarResultadoItensContratacoes_PNCP_14133': 'Compras.gov.br, dados abertos: todas as vitórias de um CNPJ no período'}
    # rodar de novo só com o cache não muda a data em que as fontes foram consultadas
    arq_antes = os.path.join(a.saida, 'coleta.json')
    quando = dt.date.today().isoformat()
    if api.chamadas == 0 and os.path.exists(arq_antes):
        with open(arq_antes, encoding='utf-8') as f:
            quando = (json.load(f).get('parametros') or {}).get('coletado_em') or quando
    fontes = [dict(chave=k.split('/')[-1], nome=nomes_fonte.get(k, k), url=u, consultado_em=quando)
              for k, u in api.urls.items()]
    saida = dict(
        parametros=dict(modo=a.modo, catser=a.catser, cnpj=a.cnpj, uf=a.uf, ufs=a.ufs, nacional=a.nacional, inicio=a.inicio, fim=a.fim, top=a.top,
                        valor_min=a.valor_min, valor_max=a.valor_max, modalidades=sorted(a.modalidades or []),
                        coletado_em=quando, grupo_conferido=sorted(set(grupo.values()))),
        resumo=resumo, brasil=a.brasil, ranking=ranking, compradores=compradores, modalidades=modalidades, descontos=descontos, mensal=mensal,
        fichas=fichas, grupo=do_grupo, compras=sorted(compras.values(), key=lambda c: -c['valor']), linhas=linhas,
        fontes=fontes, avisos=avisos)
    arq = os.path.join(a.saida, 'coleta.json')
    with open(arq, 'w', encoding='utf-8') as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print(json.dumps(dict(arquivo=arq, **resumo, maiores=[f"{r['pos']}. {r['nome']} ({r['cnpj']}) R$ {r['valor']:,.2f}" for r in ranking[:8]],
                          grupo=[f"{g['nome']}: {g['pos']}º" for g in do_grupo], avisos=avisos[:10], chamadas_novas=api.chamadas), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
