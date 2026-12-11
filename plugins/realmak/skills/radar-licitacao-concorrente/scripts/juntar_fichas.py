#!/usr/bin/env python3
"""Encaixa no PASTA/dados.json o que veio depois da coleta de base.

Lê, se existirem:
  PASTA/fichas/<cnpj>.json     fragmento de cada empresa (references/fragmento-de-ficha.md)
  PASTA/carteira-<cnpj>.json   saída de scripts/carteira.py
  PASTA/oportunidades.json     saída de scripts/filtrar_oportunidades.py
  PASTA/geral.json             achados, disputas do grupo, espaços, lacunas, fontes gerais, nomes de órgãos e notas do ranking
  PASTA/execucao.json          saída de scripts/custo_execucao.py (tokens e tempo da rodada)

Pode rodar quantas vezes quiser: substitui, não duplica. As chaves de fonte dos fragmentos
viram números na lista de fontes do relatório.

Uso: python3 juntar_fichas.py PASTA [--grupo references/empresas-do-grupo.json]
(sem --grupo, usa a lista que vem com a skill)
"""
import datetime as dt
import glob
import json
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coletar import nome_limpo  # noqa: E402


def ler(caminho, padrao=None):
    if not os.path.exists(caminho):
        return padrao
    with open(caminho, encoding='utf-8') as f:
        return json.load(f)


def norm_txt(s):
    import unicodedata
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()).strip()


def digitos(s):
    return re.sub(r'\D', '', str(s or ''))


def fmt_cnpj(c):
    c = digitos(c).zfill(14)
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}'


SITUACAO = {'vencedora': 'Vencedora', 'classificada': 'Classificada', 'desclassificada': 'Desclassificada', 'inabilitada': 'Inabilitada',
            'desistiu': 'Desistiu', 'nao analisada': 'Não analisada'}
RESULTADO = {'Vencedora': 'Venceu', 'Classificada': 'Perdeu', 'Não analisada': 'Perdeu'}


def curto(v):
    if v is None:
        return None
    if v >= 1e6:
        return 'R$ ' + f'{v / 1e6:.1f}'.replace('.', ',') + ' mi'
    if v >= 1e3:
        return 'R$ ' + f'{v / 1e3:.0f}' + ' mil'
    return 'R$ ' + f'{v:.0f}'


ESSENCIAL = re.compile(r'lucro|despesas? indiret|custos? indiret|taxa de administra|\bBDI\b|tribut|encargos|multiplicador|fator k|desconto|pre[çc]o do posto', re.I)
ABREV = {'art', 'arts', 'ltda', 'n', 'nº', 'p', 'cl', 'inc', 'ex', 'sr', 'dr', 'cia', 'av'}


def encurtar(item, limite=90):
    """Valor comprido demais para ficar em destaque: fica a primeira frase e o resto desce para a nota.
    Nada é cortado. Sem uma pausa segura nos primeiros 100 caracteres, o valor fica como veio."""
    v = item.get('valor')
    if not isinstance(v, str) or len(v) <= limite:
        return
    corte = None
    for marcas in (('. ',),):   # só fim de frase: cortar lista no meio engana o leitor
        achados = []
        for m in marcas:
            i = v.find(m, 15)
            while i != -1 and i <= 100:
                antes, depois = v[:i], v[i + len(m):]
                palavra = re.split(r'[\s(]', antes)[-1].lower()
                if antes.count('(') == antes.count(')') and depois and not (m == '. ' and (palavra in ABREV or not (depois[0].isupper() or depois[0].isdigit()))):
                    achados.append((i, m))
                    break
                i = v.find(m, i + 1)
        if achados:
            corte = min(achados)
            break
    if not corte:
        return
    i, m = corte
    resto = v[i + len(m):].strip()
    resto = resto[0].upper() + resto[1:] + ('' if resto[-1] in '.!?' else '.')
    item['valor'] = v[:i].strip()
    item['nota'] = (resto + ' ' + (item.get('nota') or '')).strip()


def main():
    args = sys.argv[1:]
    arq_grupo = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'references', 'empresas-do-grupo.json')
    if '--grupo' in args:
        i = args.index('--grupo')
        arq_grupo = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1:
        sys.exit(__doc__)
    pasta = args[0]
    arq = os.path.join(pasta, 'dados.json')
    D = ler(arq)
    if D is None:
        sys.exit(f'Falta {arq}. Rode preparar_dados.py antes.')
    hoje = dt.date.today().isoformat()
    raizes_grupo = {digitos(g['cnpj'])[:8] for g in D['grupo']['empresas']} | {digitos(g.get('cnpj'))[:8] for g in (ler(arq_grupo) or {}).get('empresas', []) if digitos(g.get('cnpj'))}
    varios_estados = bool((D.get('mercado') or {}).get('estados'))
    extras_disputa = {}
    fontes = D['fontes']
    por_chave = {f.get('chave'): f['id'] for f in fontes if f.get('chave')}
    avisos = []

    def fonte(chave, nome=None, url=None, consultado_em=None, nota=None):
        if chave in por_chave:
            f = next(x for x in fontes if x['id'] == por_chave[chave])
            if nome:
                f.update({k: v for k, v in dict(nome=nome, url=url, consultado_em=consultado_em or hoje, nota=nota).items() if v})
            return por_chave[chave]
        if not (nome and url):
            avisos.append(f'Fonte "{chave}" citada e não declarada.')
            return None
        por_chave[chave] = max([f['id'] for f in fontes] or [0]) + 1
        fontes.append({k: v for k, v in dict(id=por_chave[chave], chave=chave, nome=nome, url=url, consultado_em=consultado_em or hoje, nota=nota).items() if v})
        return por_chave[chave]

    def trocar(obj, prefixo):
        """Troca listas de chaves de fonte por números, em qualquer nível. Aceita a chave curta do próprio
        arquivo ou a chave completa de uma fonte que já está no relatório (ex.: "02604476000167:homologacao")."""
        if isinstance(obj, dict):
            for k, v in list(obj.items()):
                if k == 'fonte' and isinstance(v, list):
                    ids = [x if isinstance(x, int) else por_chave[x] if x in por_chave
                           else por_chave[f'{x}:{prefixo}'] if f'{x}:{prefixo}' in por_chave else fonte(f'{prefixo}:{x}') for x in v]
                    obj[k] = sorted({i for i in ids if i})
                else:
                    trocar(v, prefixo)
        elif isinstance(obj, list):
            for x in obj:
                trocar(x, prefixo)
        return obj

    def normalizar(F):
        """Acerta deslizes comuns do extrator para o relatório não quebrar: status fora da lista,
        lacuna sem motivo e lacuna sem ligação com a lista do que faltou."""
        ids = [l['id'] for l in F.get('lacunas', []) if l.get('id')]
        padrao = next((i for i in ids if 'propost' in i or 'planilha' in i), ids[0] if ids else 'custo')

        def anda(o):
            if isinstance(o, list):
                for x in o:
                    anda(x)
            elif isinstance(o, dict):
                if 'status' in o and ('rotulo' in o or 'rubrica' in o):
                    tem = o.get('valor') not in (None, '')
                    if o['status'] not in ('ok', 'estimativa', 'lacuna'):
                        o['status'] = 'ok' if tem else 'lacuna'
                    if not tem and o['status'] == 'ok':
                        o['status'] = 'lacuna'
                    if o['status'] == 'lacuna':
                        o['valor'] = None
                        o.setdefault('nota', 'Não consta nos documentos públicos.')
                        o['nota'] = o['nota'] or 'Não consta nos documentos públicos.'
                        if o.get('lacuna') not in ids:
                            o['lacuna'] = padrao
                        o['fonte'] = []
                    else:
                        encurtar(o)
                for v in o.values():
                    anda(v)
        anda(F.get('ofertas', []))
        # percentuais que o relatório mostra primeiro; os demais ficam atrás de "mais itens"
        for o in F.get('ofertas', []):
            ps = (o.get('custo') or {}).get('parametros') or []
            if any(p.get('destaque') for p in ps):
                continue
            n = 0
            for p in ps:
                if n < 8 and p.get('status') != 'lacuna' and ESSENCIAL.search(p.get('rotulo') or ''):
                    p['destaque'] = True
                    n += 1

    def lacuna(l):
        D['lacunas'] = [x for x in D['lacunas'] if x.get('id') != l.get('id')] + [l]

    def usada(i):
        return json.dumps({k: v for k, v in D.items() if k != 'lacunas'}, ensure_ascii=False).count(f'"lacuna": "{i}"') > 0

    # ---------------------------------------------------------------- fragmentos das fichas
    for caminho in sorted(glob.glob(os.path.join(pasta, 'fichas', '*.json'))):
        F = ler(caminho)
        cnpj = digitos(F.get('cnpj'))
        ficha = next((x for x in D['fichas'] if digitos(x['cnpj']) == cnpj), None)
        if not ficha:
            avisos.append(f'{os.path.basename(caminho)}: CNPJ fora das fichas do relatório.')
            continue
        for f in F.get('fontes', []):
            fonte(f"{cnpj}:{f['chave']}", f.get('nome'), f.get('url'), f.get('consultado_em'), f.get('nota'))
        trocar(F, cnpj)
        normalizar(F)
        leituras = F.get('ofertas_leitura') or {}
        for o in F.get('ofertas', []):
            alvo = next((x for x in ficha['ofertas'] if x.get('id_compra') == o.get('id_compra')), None)
            if not alvo:
                avisos.append(f"{ficha['nome']}: compra {o.get('id_compra')} não está entre as ofertas preparadas.")
                continue
            if o.get('contrato'):
                alvo['contrato'] = o['contrato']
                # link para a página do contrato no portal, não para o arquivo servido pela interface de dados
                m = re.match(r'https://pncp\.gov\.br/api/pncp/v1/orgaos/(\d{14})/contratos/(\d{4})/(\d+)', alvo['contrato'].get('link') or '')
                if m:
                    alvo['contrato']['link'] = 'https://pncp.gov.br/app/contratos/' + '/'.join(m.groups())
            if (o.get('exequibilidade') or {}).get('itens'):
                alvo['exequibilidade']['itens'] = o['exequibilidade']['itens']
            if o.get('custo'):
                alvo['custo'] = o['custo']
            if o.get('disputa'):
                d = o['disputa']
                ids_lac = [l['id'] for l in F.get('lacunas', []) if l.get('id')]
                for p in d.get('participantes') or []:
                    c = digitos(p.get('cnpj'))
                    if c:
                        p['cnpj'] = fmt_cnpj(c)
                    p['alvo'] = bool(c) and c == cnpj
                    p['grupo'] = bool(c) and c[:8] in raizes_grupo
                    p['situacao'] = SITUACAO.get(norm_txt(p.get('situacao')), 'Não analisada')
                    porte = norm_txt(p.get('porte'))
                    if re.search(r'\bsem\b|\bnao\b', porte) and re.search(r'\bme\b|epp|micro|pequen|beneficio', porte):
                        p['porte'] = 'Sem benefício de pequena empresa'   # "Sem benefício de ME/EPP", "Benefício ME/EPP: Não"
                    elif re.search(r'\bme\b|epp|micro|pequen', porte):
                        p['porte'] = 'Micro ou pequena empresa'
                    p['empresa'] = nome_limpo(p['empresa']) if (p.get('empresa') or '').isupper() else p.get('empresa')
                    preco = p.get('lance_final') if p.get('lance_final') is not None else p.get('proposta')
                    if p.get('pct_estimado') is None and d.get('estimado') and preco:
                        p['pct_estimado'] = round(preco / d['estimado'] * 100, 1)
                if d.get('status') not in ('ok', 'parcial', 'lacuna'):
                    d['status'] = 'ok' if d.get('participantes') else 'lacuna'
                if d['status'] == 'lacuna':  # lacuna não leva dado: o que se sabe da compra já está nos outros blocos
                    d['participantes'], d['planilhas'], d['eventos'] = [], [], []
                    d.pop('estimado', None)
                    if d.get('lacuna') not in ids_lac:
                        d['lacuna'] = next((i for i in ids_lac if 'disputa' in i), 'disputa')
                alvo['disputa'] = d
        if F.get('disputas_extra'):
            extras_disputa[cnpj] = F['disputas_extra']
        for idc, l in leituras.items():
            alvo = next((x for x in ficha['ofertas'] if x.get('id_compra') == idc), None)
            if not alvo:
                continue
            if l.get('exequibilidade_leitura'):
                alvo['exequibilidade']['leitura'] = l['exequibilidade_leitura']
            if l.get('margem'):
                alvo['margem'] = l['margem']
            if l.get('custo_nota'):
                alvo['custo']['nota'] = l['custo_nota']
            if l.get('prazo_meses'):
                alvo['prazo_meses'] = l['prazo_meses']
            if l.get('orgao'):
                alvo['orgao'] = l['orgao']
        if F.get('resumo'):
            ficha['resumo'] = F['resumo']
        if F.get('nome_curto'):
            ficha['nome_curto'] = F['nome_curto']
        if F.get('preco_leitura'):
            ficha['preco']['leitura'] = F['preco_leitura']
        if F.get('outros_servicos'):
            ficha['presenca']['outros_servicos'] = F['outros_servicos']
        if F.get('leitura'):
            ficha['leitura'] = F['leitura']
        if F.get('confronto'):
            ficha['confronto'] = F['confronto']
        if F.get('identidade_extra'):
            rot = {i['rotulo'] for i in F['identidade_extra']}
            ficha['identidade']['itens'] = [i for i in ficha['identidade']['itens'] if i['rotulo'] not in rot] + F['identidade_extra']
        for l in F.get('lacunas', []):
            lacuna(l)

    # ---------------------------------------------------------------- participações conhecidas de cada empresa
    for ficha in D['fichas']:
        at = ficha.get('atuacao')
        if not at:
            continue
        eu_cnpj = digitos(ficha['cnpj'])
        linhas = []
        for outra in D['fichas']:
            for o in outra['ofertas']:
                d = o.get('disputa') or {}
                ps = d.get('participantes') or []
                eu = next((p for p in ps if digitos(p.get('cnpj')) == eu_cnpj), None)
                if not eu:
                    continue
                venc = next((p for p in ps if p.get('situacao') == 'Vencedora'), None)
                linhas.append({k: v for k, v in dict(
                    compra=o.get('compra'), orgao=o.get('orgao'), uf=o.get('uf'), data=o.get('data'),
                    resultado=RESULTADO.get(eu['situacao'], eu['situacao']),
                    # lista incompleta (status parcial): a posição não vale como colocação final
                    posicao=(f"{eu['pos']}º de {len(ps)}" if d.get('status') != 'parcial' else f'{len(ps)} empresas citadas; lista incompleta') if eu.get('pos') else None,
                    preco=eu.get('lance_final') if eu.get('lance_final') is not None else eu.get('proposta'),
                    vencedor=venc.get('empresa') if venc and venc is not eu else None, nota=eu.get('motivo') or None,
                    link=o.get('link'), fonte=eu.get('fonte') or d.get('fonte') or []).items() if v is not None})
        for x in extras_disputa.get(eu_cnpj, []):
            if x.get('resultado') in ('Venceu', 'Perdeu', 'Desclassificada', 'Inabilitada', 'Desistiu') and (x.get('compra'), x.get('orgao')) not in {(l.get('compra'), l.get('orgao')) for l in linhas}:
                linhas.append({k: v for k, v in x.items() if v is not None})
        linhas.sort(key=lambda l: l.get('data') or '', reverse=True)
        at['disputas'] = linhas
        if linhas:
            ganhou = sum(1 for l in linhas if l['resultado'] == 'Venceu')
            fs = sorted({i for l in linhas for i in l.get('fonte', [])})
            vit = next((i for i in at['indicadores'] if i['rotulo'] == 'Vitórias no período'), {})
            for i in at['indicadores']:
                if i['rotulo'] == 'Participações conhecidas':
                    i.update(valor=f"{len(linhas)} disputa" + ('s' if len(linhas) != 1 else '') + ' com lista pública', status='ok', fonte=fs,
                             detalhe=f"{ganhou} vencida" + ('s' if ganhou != 1 else '') + f", {len(linhas) - ganhou} perdida" + ('s' if len(linhas) - ganhou != 1 else '') + ' ou com eliminação',
                             nota=f"Não é o total de participações. A empresa venceu {vit.get('valor') or 'outras compras'} no período; só {'esta disputa tem' if len(linhas) == 1 else 'estas disputas têm'} a lista de participantes lida nesta rodada.")
                    i.pop('lacuna', None)
                if i['rotulo'] == 'Taxa de vitória':
                    i.update(valor=f'{ganhou} de {len(linhas)} ' + ('disputa conhecida' if len(linhas) == 1 else 'disputas conhecidas'), status='estimativa', fonte=fs,
                             nota='Amostra pequena e puxada para cima: as disputas lidas são as que a própria empresa ou outra das maiores venceu.')
                    i.pop('lacuna', None)

    # ---------------------------------------------------------------- carteira de contratos
    def num_ano(t):
        m = re.search(r'(\d+)\s*/\s*(\d{4})', str(t or ''))
        return (int(m.group(1)), int(m.group(2))) if m else None

    def limpo(t, n=160):
        t = re.sub(r'\s+', ' ', re.sub(r'^\d+\s*-\s*', '', t or '')).strip()
        if t.isupper() or sum(c.isupper() for c in t) > len(t) * 0.6:
            t = t.capitalize()
        return t[:n].rstrip() + ('…' if len(t) > n else '')

    for ficha in D['fichas']:
        cnpj = digitos(ficha['cnpj'])
        C = ler(os.path.join(pasta, f'carteira-{cnpj}.json'))
        if not C:
            continue
        ids = sorted({i for i in (fonte(f"carteira:{f['nome']}", f['nome'], f['url'].split('?')[0], C.get('consultado_em'), 'Consulta por CNPJ.') for f in C.get('fontes', [])) if i})
        vig = [c for c in C.get('contratos', []) if c.get('vigente')]
        valor_vigente = C.get('valor_vigente') or 0
        for c in vig:  # contrato sem valor na fonte: usa o do contrato já lido na oferta do mesmo órgão
            if c.get('valor') is None:
                o = next((o for o in ficha['ofertas'] if o.get('contrato') and num_ano(o['contrato'].get('numero')) and num_ano(o['contrato'].get('numero')) == num_ano(c.get('numero'))), None)
                if o:
                    c['valor'] = o['contrato'].get('valor_atual') or o['contrato'].get('valor_inicial')
                    valor_vigente += c['valor'] or 0
        mostra = sorted(vig, key=lambda c: (not c.get('do_ramo'), -(c.get('valor') or 0)))[:8]
        linhas = []
        for c in mostra:
            v, fat = c.get('valor'), c.get('faturado')
            # contrato renovado várias vezes: o valor é o do período atual e o faturado soma tudo desde o início
            cabe = bool(v and fat is not None and fat <= v * 1.05)
            obj = limpo(c.get('objeto'))
            if fat and not cabe:
                obj += f" Faturou {curto(fat)} em {c.get('faturas')} notas desde {str(c.get('inicio'))[:4]} (o valor ao lado é o do período atual)."
            linha = dict(orgao=limpo(c.get('orgao'), 70), objeto=obj, valor=v, inicio=c.get('inicio'), fim=c.get('fim'), aditivos=c.get('aditivos'),
                         empenhado=c.get('empenhado') if cabe and (c.get('empenhado') or 0) <= v * 1.05 else None,
                         pago=c.get('pago') if cabe and (c.get('pago') or 0) <= v * 1.05 else None, fonte=ids)
            if cabe:
                linha.update(faturado=fat, ultima_fatura=c.get('ultima_fatura'))
            linhas.append({k: x for k, x in linha.items() if x is not None or k in ('empenhado', 'pago')})
        ficha['carteira'] = dict(
            vigentes=C.get('vigentes'), valor_vigente=round(valor_vigente, 2), vencem_12m=C.get('vencem_12m'), do_ramo=C.get('do_ramo'), contratos=linhas,
            nota=(f'Mostrando {len(mostra)} de {len(vig)} contratos em vigor: primeiro os do ramo, depois os maiores. ' if len(vig) > len(mostra) else '')
            + 'Entram contratos com órgãos do Executivo federal e com o Senado. Contratos com Câmara, Ministério Público, Judiciário, estados e municípios ficam de fora. '
            + '"Faturado" é a soma das notas lançadas pelo órgão; nem todo órgão lança.', fonte=ids)
        # equipe informada pelo órgão no contrato da oferta, quando o extrator não achou equipe
        for o in ficha['ofertas']:
            na = num_ano((o.get('contrato') or {}).get('numero'))
            if not na or o['custo'].get('postos'):
                continue
            ps = [p for p in C.get('postos', []) if num_ano(p.get('contrato')) == na]
            if ps:
                o['custo']['postos'] = [dict(funcao=p['funcao'], quantidade=p.get('quantidade'), preco_posto=p.get('custo_mensal_medio'),
                                             jornada=(str(p['jornada']) + ' h') if p.get('jornada') else None, fonte=ids) for p in ps]
                if o['custo'].get('disponibilidade') == 'so_preco':
                    o['custo']['disponibilidade'] = 'parcial'
                    o['custo'].pop('lacuna', None)
        lacuna(dict(id='carteira-cobertura', tema='Carteira de contratos fora do Executivo federal',
                    o_que_falta='Contratos das empresas com Câmara, Ministério Público, Judiciário, estados e municípios, e a execução dos contratos do Senado.',
                    como_obter='Buscar os contratos de cada CNPJ no portal nacional (PNCP) e no portal de transparência de cada órgão.'))
        if not usada('carteira'):
            D['lacunas'] = [x for x in D['lacunas'] if x.get('id') != 'carteira']

    # ---------------------------------------------------------------- oportunidades
    O = ler(os.path.join(pasta, 'oportunidades.json'))
    if O:
        fid = [fonte('pncp-busca', 'Portal nacional de compras públicas (PNCP): busca de contratos e atas vigentes', 'https://pncp.gov.br/app/contratos', hoje,
                     'Busca por palavras do ramo, na região e com situação vigente; cada linha tem o link do contrato.')]
        grupo = raizes_grupo
        ramo = D['meta']['ramo'][:1].lower() + D['meta']['ramo'][1:] if D['meta'].get('modo') != 'cnpj' else 'o ramo'
        TIPO = {'ramo': 'Só do ramo', 'misto': 'Mais amplo, com o ramo incluso'}

        def linha(c, **extra):
            base = dict(
                orgao=nome_limpo(c.get('orgao') or c.get('unidade') or ''), objeto=re.sub(r'\s+', ' ', c.get('objeto') or '')[:220],
                fornecedor=(nome_limpo(c.get('fornecedor') or '') + (' (empresa do grupo)' if digitos(c.get('cnpj_fornecedor'))[:8] in grupo else '')) or None,
                valor=c.get('valor'), fim=c.get('vigencia_fim'), link=c.get('link'), tipo=TIPO.get(c.get('classe')),
                uf=c.get('uf') if varios_estados else None, nota=c.get('nota'), fonte=fid)
            base.update(extra)
            return {k: v for k, v in base.items() if v is not None}

        def soma(lista, classe):
            sel = [c for c in lista if c.get('classe', 'ramo') == classe]
            return len(sel), sum(c.get('valor') or 0 for c in sel)

        # primeiro o que é só do ramo, do maior para o menor; todas as linhas vão para o relatório
        cv = sorted(O.get('contratos_vencendo', []), key=lambda c: (c.get('classe') != 'ramo', -(c.get('valor') or 0)))
        D['oportunidades']['contratos_vencendo'] = [linha(c) for c in cv]
        (n_ramo, v_ramo), (n_misto, v_misto) = soma(cv, 'ramo'), soma(cv, 'misto')
        tirados = ((O.get('resumo') or {}).get('tirados_a_mao')) or []
        piso = ((O.get('resumo') or {}).get('criterios') or {}).get('piso')
        piso = piso if isinstance(piso, (int, float)) else None
        D['oportunidades']['contratos_nota'] = ' '.join(x for x in [
            f'{n_ramo} contratos só de {ramo} somam {curto(v_ramo)}.' if n_ramo else f'Nenhum contrato só de {ramo} na janela.',
            f'Outros {n_misto} são contratos mais amplos (manutenção predial, por exemplo) em que o ramo é uma parte: somam {curto(v_misto)}, e esse é o valor do contrato inteiro.' if n_misto else '',
            'Fim de vigência não garante licitação nova: contrato de serviço contínuo pode ser prorrogado por até 10 anos.',
            f'{len(tirados)} contratos saíram da lista depois de conferidos (executados em outro estado ou exclusivos do fabricante).' if tirados else '',
            'O local que o portal informa é a sede do órgão; o local de execução só foi conferido no texto do objeto.'] if x)

        # atas: uma linha por registro de preços, mesmo quando o portal lista um registro por fornecedor
        grupos_ata = {}
        for c in sorted(O.get('atas', []), key=lambda c: c.get('vigencia_fim') or ''):
            grupos_ata.setdefault((c.get('orgao'), c.get('unidade'), norm_txt(c.get('objeto'))[:90], c.get('vigencia_fim')), []).append(c)
        atas = []
        for cs in grupos_ata.values():
            c = cs[0]
            forn = sorted({nome_limpo(x.get('fornecedor') or '') for x in cs if x.get('fornecedor')})
            valores = [x.get('valor') for x in cs if x.get('valor') is not None]
            atas.append(linha(dict(c, fornecedor=None, valor=sum(valores) if valores else None),
                              fornecedor=('; '.join(forn[:3]) + (f' e mais {len(forn) - 3}' if len(forn) > 3 else '')) or None,
                              nota=f'{len(cs)} registros desta ata no portal (um por fornecedor).' if len(cs) > 1 else None))
        D['oportunidades']['atas'] = atas
        n_mat = sum(n for k, n in (((O.get('resumo') or {}).get('por_classe')) or {}).items() if k == 'ata | material')
        sem_valor = sum(1 for x in atas if x.get('valor') is None)
        D['oportunidades']['atas_nota'] = ' '.join(x for x in [
            'A busca do portal não informa o valor nem o fornecedor das atas: abra cada uma para ver.' if sem_valor and sem_valor == len(atas)
            else f'A busca do portal não informa o valor de {sem_valor} das {len(atas)} atas: abra a ata para ver.' if sem_valor else '',
            f'{n_mat} registros de compra de material ou de aparelhos ficaram de fora.' if n_mat else ''] if x) or None
        if not D['oportunidades']['atas_nota']:
            del D['oportunidades']['atas_nota']
        rot = 'Contratos do ramo que vencem em 12 meses'
        D['resumo']['indicadores'] = [i for i in D['resumo']['indicadores'] if not i.get('rotulo', '').startswith('Contratos ')] + [dict(
            rotulo=rot, valor=str(n_ramo), detalhe='; '.join(x for x in [
                f'somam {curto(v_ramo)}' + (f', acima de {curto(piso)} cada' if piso else ''),
                f'mais {n_misto} contratos mais amplos com o ramo incluso' if n_misto else ''] if x), fonte=fid)]
        D['lacunas'] = [x for x in D['lacunas'] if x.get('id') != 'oportunidades']

    # ---------------------------------------------------------------- parte geral (modelo principal)
    G = ler(os.path.join(pasta, 'geral.json'))
    if G:
        for f in G.get('fontes', []):
            fonte(f"geral:{f['chave']}", f.get('nome'), f.get('url'), f.get('consultado_em'), f.get('nota'))
        trocar(G, 'geral')
        if G.get('achados'):
            D['resumo']['achados'] = G['achados']
        if G.get('disputas_do_grupo') is not None:
            D['grupo']['disputas'] = G['disputas_do_grupo']
        if G.get('grupo_nota'):
            D['grupo']['nota'] = G['grupo_nota']
        if G.get('espacos'):
            D['oportunidades']['espacos'] = G['espacos']
        if G.get('recorte_nota'):
            D['meta']['recorte_nota'] = G['recorte_nota']
        for l in G.get('lacunas', []):
            lacuna(l)
        # nota curta ao lado de uma empresa no ranking (ex.: parte do valor é de outro tipo de serviço)
        for cnpj, nota in (G.get('ranking_notas') or {}).items():
            for r in D['ranking']['linhas']:
                if digitos(r['cnpj']) == digitos(cnpj):
                    r['nota'] = nota
        # nome do órgão como o leitor conhece, conferido no edital (o cadastro traz nomes antigos e siglas)
        nomes = G.get('orgaos_nomes') or {}
        if nomes:
            def nomear(x, uf=None):   # a chave pode ser "UF|nome" quando o mesmo órgão superior aparece em vários estados
                return nomes.get(f'{uf}|{x}') or nomes.get(x, x)
            for u in D['mercado']['compradores']:
                u['nome'] = nomear(u['nome'], u.get('uf'))
            for ficha in D['fichas']:
                for o in ficha['ofertas']:
                    o['orgao'] = nomear(o.get('orgao'), o.get('uf'))
                pr = ficha['presenca']
                uf_unica = pr['ufs'][0].get('uf') if len(pr.get('ufs') or []) == 1 else None
                pr['orgaos_recorrentes'] = sorted({nomear(x, uf_unica) for x in pr.get('orgaos_recorrentes', [])})
                for m in pr.get('maiores_compras', []):
                    m['orgao'] = nomear(m.get('orgao'), m.get('uf'))
                for c in ficha['carteira'].get('contratos', []):
                    c['orgao'] = nomear(c.get('orgao'))
            for lista in (D['oportunidades']['contratos_vencendo'], D['oportunidades']['atas']):
                for c in lista:
                    c['orgao'] = nomear(c.get('orgao'), c.get('uf'))

    # ---------------------------------------------------------------- custo da execução (tokens e tempo)
    E = ler(os.path.join(pasta, 'execucao.json'))
    if E:
        D['execucao'] = E

    for i in ('custo', 'margem', 'disputa'):
        if not usada(i):
            D['lacunas'] = [x for x in D['lacunas'] if x.get('id') != i or i == 'disputa']
    # tira fontes que nenhum dado usa e renumera na ordem em que aparecem na lista
    usadas = set()

    def colhe(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'fonte' and isinstance(v, list):
                    usadas.update(x for x in v if isinstance(x, int))
                else:
                    colhe(v)
        elif isinstance(o, list):
            for x in o:
                colhe(x)
    colhe({k: v for k, v in D.items() if k != 'fontes'})
    D['fontes'] = fontes = [f for f in fontes if f['id'] in usadas]
    novo = {f['id']: n for n, f in enumerate(fontes, 1)}

    def renumera(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == 'fonte' and isinstance(v, list):
                    o[k] = sorted({novo[x] for x in v if x in novo})
                else:
                    renumera(v)
        elif isinstance(o, list):
            for x in o:
                renumera(x)
    renumera({k: v for k, v in D.items() if k != 'fontes'})
    for f in fontes:
        f['id'] = novo[f['id']]
    with open(arq, 'w', encoding='utf-8') as f:
        json.dump(D, f, ensure_ascii=False, indent=1)
    print(f"{arq}: {len(D['fichas'])} fichas, {len(fontes)} fontes, {len(D['lacunas'])} lacunas.")
    for a in avisos:
        print('AVISO', a)


if __name__ == '__main__':
    main()
