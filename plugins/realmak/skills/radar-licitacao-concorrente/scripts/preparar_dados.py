#!/usr/bin/env python3
"""Cria PASTA/dados.json a partir de PASTA/coleta.json e PASTA/perfis.json.

Preenche o que é mecânico (cabeçalho, resumo, ranking, mercado, base das fichas, grupo, fontes)
e deixa como lacuna, com o motivo, o que depende da leitura de documentos (disputa, custo,
margem, carteira, oportunidades). Quem roda a skill completa o resto.

Uso:
  python3 preparar_dados.py PASTA --ramo "Manutenção de ar-condicionado" [--fica-de-fora "texto"] [--uso interno|externo]

Não sobrescreve um dados.json existente (use --forcar).
"""
import argparse
import datetime as dt
import json
import os
import re
import sys

UFS = {'AC': 'Acre', 'AL': 'Alagoas', 'AP': 'Amapá', 'AM': 'Amazonas', 'BA': 'Bahia', 'CE': 'Ceará', 'DF': 'Distrito Federal',
       'ES': 'Espírito Santo', 'GO': 'Goiás', 'MA': 'Maranhão', 'MT': 'Mato Grosso', 'MS': 'Mato Grosso do Sul', 'MG': 'Minas Gerais',
       'PA': 'Pará', 'PB': 'Paraíba', 'PR': 'Paraná', 'PE': 'Pernambuco', 'PI': 'Piauí', 'RJ': 'Rio de Janeiro', 'RN': 'Rio Grande do Norte',
       'RS': 'Rio Grande do Sul', 'RO': 'Rondônia', 'RR': 'Roraima', 'SC': 'Santa Catarina', 'SP': 'São Paulo', 'SE': 'Sergipe', 'TO': 'Tocantins'}
EM = dict({u: 'no' for u in ['AC', 'AP', 'AM', 'CE', 'DF', 'ES', 'MA', 'MT', 'MS', 'PA', 'PR', 'PI', 'RJ', 'RN', 'RS', 'TO']}, BA='na', PB='na')
NAO_LEVANTADO = 'Ainda não levantado nesta rodada.'
PORTE = {'ME': 'Microempresa', 'EPP': 'Pequeno porte', 'Demais': 'Médio ou grande',
         'Micro Empresa': 'Microempresa', 'Empresa de Pequeno Porte': 'Pequeno porte'}


def fmt_cnpj(c):
    c = re.sub(r'\D', '', c or '').zfill(14)
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}'


def curto(v):
    if v is None:
        return None
    if v >= 1e6:
        return 'R$ ' + f'{v / 1e6:.1f}'.replace('.', ',') + ' mi'
    if v >= 1e3:
        return 'R$ ' + f'{v / 1e3:.0f}' + ' mil'
    return 'R$ ' + f'{v:.0f}'


def pct(v, casas=0):
    return None if v is None else f'{v:.{casas}f}%'.replace('.', ',')


def plural(n, um, varios=None):
    return f"{n} {um if n == 1 else (varios or um + 's')}"


def data_br(d):
    return f'{d[8:10]}/{d[5:7]}/{d[:4]}' if d else None


def regua(c):
    """Régua de exequibilidade de uma compra (ver references/exequibilidade.md)."""
    limites = [
        {'rotulo': '50% do estimado', 'pct': 50, 'explicacao': 'Serviços em geral, compras federais: abaixo disso há indício de preço que não se sustenta; o órgão precisa pedir comprovação antes de eliminar.'},
        {'rotulo': '75% do estimado', 'pct': 75, 'explicacao': 'Serviços de engenharia: abaixo disso a lei presume que o preço não se sustenta, mas a empresa pode provar o contrário.'},
        {'rotulo': '85% do estimado', 'pct': 85, 'explicacao': 'Serviços de engenharia: abaixo disso o vencedor paga garantia adicional. Não elimina ninguém.'},
    ]
    p = c.get('preco_pct_do_estimado')
    exato = c.get('preco_sobre_estimado') if c.get('preco_sobre_estimado') is not None else p  # a faixa é decidida sem arredondar
    if p is None:
        return dict(limites=limites, preco_pct_do_estimado=None, situacao='sem_estimado',
                    leitura='Sem valor estimado público para os itens desta compra: não dá para posicionar o preço.')
    if exato >= 85:
        sit, txt = 'acima', 'Preço acima de todas as linhas da lei: sem sinal de preço insustentável.'
    elif exato >= 75:
        sit, txt = 'zona_de_atencao', 'Entre 75% e 85% do estimado: se o edital tratar o objeto como serviço de engenharia, o vencedor paga garantia adicional.'
    elif exato >= 50:
        sit, txt = 'abaixo', 'Abaixo de 75% do estimado: se o edital tratar o objeto como serviço de engenharia, a lei presume preço insustentável e a empresa precisa comprovar que consegue cumprir.'
    else:
        sit, txt = 'abaixo', 'Abaixo de 50% do estimado: há indício de preço insustentável em qualquer enquadramento; o órgão precisa pedir comprovação.'
    return dict(limites=limites, preco_pct_do_estimado=p, situacao=sit, leitura=txt + ' Enquadramento do objeto no edital ainda não conferido.')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('pasta')
    p.add_argument('--ramo', help='Nome do ramo em palavras simples. No modo CNPJ, o padrão é o nome da empresa.')
    p.add_argument('--fica-de-fora', default='')
    p.add_argument('--uso', choices=['interno', 'externo'], default='interno')
    p.add_argument('--forcar', action='store_true')
    a = p.parse_args()
    saida = os.path.join(a.pasta, 'dados.json')
    if os.path.exists(saida) and not a.forcar:
        sys.exit(f'{saida} já existe. Use --forcar para recriar (apaga o que foi completado à mão).')
    with open(os.path.join(a.pasta, 'coleta.json'), encoding='utf-8') as f:
        C = json.load(f)
    perfis = {}
    arq_perfis = os.path.join(a.pasta, 'perfis.json')
    if os.path.exists(arq_perfis):
        with open(arq_perfis, encoding='utf-8') as f:
            perfis = json.load(f).get('perfis', {})
    P, R = C['parametros'], C['resumo']
    hoje = dt.date.today().isoformat()

    fontes, por_chave = [], {}

    def fonte(chave, nome, url, consultado_em=None, nota=None):
        if chave not in por_chave:
            por_chave[chave] = len(fontes) + 1
            fontes.append({k: v for k, v in dict(id=len(fontes) + 1, chave=chave, nome=nome, url=url, consultado_em=consultado_em or hoje, nota=nota).items() if v})
        return por_chave[chave]

    for f in C['fontes']:
        fonte(f['chave'], f['nome'], f['url'], f['consultado_em'], 'Exemplo de consulta; a coleta repete esta consulta para cada código, compra ou CNPJ.')
    chaves = [f['chave'] for f in C['fontes']]
    F_BASE = [por_chave[k] for k in chaves if 'consultarServico' in k or 'consultarResultadoItens' in k][:1] or [1]
    F_COMPRA = [por_chave[k] for k in chaves if '1.1_' in k or '2.1_' in k] or F_BASE
    F_VIT_GERAL = [por_chave[k] for k in chaves if 'consultarResultadoItens' in k] or F_BASE
    F_LEI = fonte('lei14133', 'Lei 14.133/2021, art. 59 (preços que não se sustentam)', 'https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/lei/l14133.htm')
    F_IN73 = fonte('in73', 'Instrução Normativa SEGES/ME 73/2022, arts. 33 e 34', 'https://www.gov.br/compras/pt-br/acesso-a-informacao/legislacao/instrucoes-normativas/instrucao-normativa-seges-me-no-73-de-30-de-setembro-de-2022')

    modo = P['modo']
    ramo = a.ramo or (C['ranking'][0]['nome'] if modo == 'cnpj' and C['ranking'] else 'Ramo não informado')
    ufs = P.get('ufs') or ([P['uf']] if P.get('uf') else [])
    varios = len(ufs) > 1
    lista_ufs = ', '.join(UFS.get(u, u) for u in ufs[:-1]) + (' e ' if varios else '') + UFS.get(ufs[-1], ufs[-1]) if ufs else ''
    if P.get('nacional'):
        regiao = f'Brasil, nos {len(ufs)} estados com mais valor'
    elif varios:
        regiao = lista_ufs
    else:
        regiao = UFS.get(P.get('uf'), P.get('uf')) or 'Brasil'
    filtros = []
    if P.get('catser'):
        filtros.append(f"Serviços do catálogo federal: códigos {', '.join(str(x) for x in P['catser'])}")
    if modo == 'cnpj':
        filtros.append(f"Tudo o que o CNPJ {fmt_cnpj(P['cnpj'])} venceu")
    esf = R.get('por_esfera') or {}
    nomes_esfera = {'F': 'federais', 'E': 'estaduais', 'D': 'do governo distrital', 'M': 'municipais', 'N': 'de estatais e outras entidades'}
    partes = [f"{v['compras']} {nomes_esfera.get(k, 'de esfera não informada')}" for k, v in sorted(esf.items(), key=lambda x: -x[1]['compras'])]
    if P.get('nacional'):
        filtros.append(f'Estados detalhados, os {len(ufs)} com mais valor no país no período: {lista_ufs}')
    filtros.append('Compras registradas no Compras.gov.br'
                   + (' por unidades compradoras nesses estados' if varios else f" por unidades compradoras {EM.get(P['uf'], 'em')} {regiao}" if P.get('uf') else '')
                   + (f" ({', '.join(partes)})" if len(partes) > 1 else ''))
    if P.get('valor_min') is not None or P.get('valor_max') is not None:
        filtros.append(f"Faixa de valor da compra: de {curto(P.get('valor_min') or 0)} a {curto(P['valor_max']) if P.get('valor_max') else 'sem teto'}")
    meta = dict(titulo='Radar de competidores', ramo=ramo, modo=modo, regiao=regiao, periodo_inicio=P['inicio'], periodo_fim=P['fim'],
                gerado_em=hoje, uso=a.uso, filtros=filtros,
                recorte_nota=('Entram os itens que os órgãos classificaram nesses códigos de serviço. ' + a.fica_de_fora).strip())

    indicadores = [
        dict(rotulo='Valor ganho', valor=curto(R['valor_total']), detalhe=f"em {R['compras']} compras com vencedor"
             + (f"; {curto(R['registro_de_precos']['valor'])} são teto de registro de preços, não gasto certo" if (R.get('registro_de_precos') or {}).get('valor') else ''),
             fonte=F_BASE),
        dict(rotulo='Empresas vencedoras', valor=str(R['empresas']), detalhe='venceram ao menos um item', fonte=F_BASE),
    ]
    if modo == 'ramo':
        indicadores.append(dict(rotulo='Fatia das 5 maiores', valor=pct(R['concentracao_top5_pct']), detalhe='do valor ganho no período', fonte=F_BASE))
    if R.get('desconto_mediano_pregoes_pct') is not None:
        indicadores.append(dict(rotulo='Desconto típico nos pregões', valor=pct(R['desconto_mediano_pregoes_pct']),
                                detalhe=f"metade fechou acima disso; maior queda de {pct(R['desconto_maximo_pct'])}", fonte=F_COMPRA))

    porte = {f['cnpj']: f['presenca'].get('porte') for f in C['fichas']}
    ranking = dict(total=R['valor_total'], nota='Valor ganho é o preço com que a empresa venceu os itens do recorte. Em registro de preços é o teto da ata, não o gasto.', linhas=[
        dict(pos=r['pos'], nome=r['nome'], cnpj=fmt_cnpj(r['cnpj']), valor=r['valor'], participacao_pct=r['participacao_pct'], compras=r['compras'],
             desconto_pct=r['desconto_pct'], ultima_vitoria=r['ultima_vitoria'] or None, porte=porte.get(r['cnpj']), grupo=bool(r['grupo']), fonte=F_BASE,
             **(dict(ufs=[u['uf'] for u in r.get('ufs') or []]) if varios else {}))
        for r in C['ranking']])

    # compradores por órgão (o cadastro separa cada órgão em unidades compradoras; quem lê conhece o órgão)
    nome_emp = {r['cnpj']: r['nome'] for r in C['ranking']}
    por_orgao = {}
    for c in C['compras']:
        o = por_orgao.setdefault((c.get('orgao') or c['unidade'], c.get('uf') if varios else None), dict(valor=0.0, compras=0, unidades=set(), forn={}))
        o['valor'] += c['valor']
        o['compras'] += 1
        o['unidades'].add(c['unidade'])
        for k, v in c['vencedores'].items():
            o['forn'][k] = o['forn'].get(k, 0) + v
    compradores = []
    for (nome, uf_orgao), o in sorted(por_orgao.items(), key=lambda x: -x[1]['valor']):
        principal = max(o['forn'], key=o['forn'].get)
        uns = sorted(o['unidades'])
        compradores.append({k: v for k, v in dict(
            nome=nome, uf=uf_orgao, unidade=(uns[0] if uns[0] != nome else None) if len(uns) == 1 else f'{len(uns)} unidades compradoras',
            valor=round(o['valor'], 2), compras=o['compras'], principal_fornecedor=nome_emp.get(principal, principal),
            participacao_principal_pct=round(o['forn'][principal] / o['valor'] * 100, 1) if o['valor'] else None).items() if v is not None})
    mercado = dict(
        compradores=compradores,
        modalidades=C['modalidades'],
        descontos=dict(mediana_pct=C['descontos']['mediana_pct'], maximo_pct=C['descontos']['maximo_pct'], faixas=C['descontos']['faixas'],
                       nota=f"Desconto sobre o valor estimado pelo órgão, em {C['descontos']['compras']} pregões com estimado público. Não é margem de lucro."),
        mensal=C['mensal'], fonte=sorted(set(F_BASE + F_COMPRA)))
    if varios and R.get('por_uf'):
        detalhados = {e['uf'] for e in R['por_uf']}
        mercado['estados'] = dict(
            nota='Valor ganho por unidades compradoras de cada estado, em compras registradas no Compras.gov.br. Registro de preços entra pelo teto da ata, não pelo gasto.',
            linhas=[dict(uf=e['uf'], nome=UFS.get(e['uf'], e['uf']), valor=e['valor'], compras=e['compras'], empresas=e['empresas'],
                         participacao_pct=e['participacao_pct'], concentracao_top5_pct=e['concentracao_top5_pct'],
                         desconto_mediano_pct=e['desconto_mediano_pregoes_pct'],
                         maiores=[dict(nome=m['nome'], cnpj=fmt_cnpj(m['cnpj']), valor=m['valor'], compras=m['compras'],
                                       participacao_pct=m['participacao_pct'], grupo=bool(m['grupo'])) for m in e['maiores']])
                    for e in R['por_uf']],
            outros=[dict(uf=e['uf'], nome=UFS.get(e['uf'], e['uf']), valor=e['valor'], compras=e['compras'])
                    for e in (C.get('brasil') or []) if e['uf'] not in detalhados and e['uf'] != '?'],
            outros_nota='Nos demais estados o valor é a soma de preço vezes quantidade de cada item, sem a conferência compra a compra feita nos estados detalhados.',
            fonte=sorted(set(F_BASE + F_COMPRA)))

    lacunas = [
        dict(id='disputa', tema='Quem disputou e perdeu', o_que_falta='Lista de participantes, classificação e lances de cada pregão. Sem ela não há taxa de vitória nem lista de derrotas.',
             como_obter='Abrir a compra em "acompanhamento da compra" no Compras.gov.br (pede confirmação humana) ou ler a ata ou termo de julgamento quando o órgão publica.'),
        dict(id='custo', tema='Proposta e planilha de custos dos vencedores', o_que_falta=NAO_LEVANTADO,
             como_obter='Rodar o garimpo de documentos e o extrator da oferta (references/subagentes.md). Quando o órgão não publica a proposta, pedir pelo canal de acesso à informação.'),
        dict(id='margem', tema='Margem dos vencedores', o_que_falta='Sem custo publicado não há como estimar a margem.',
             como_obter='Depende da planilha de custos do vencedor ou da equipe declarada no contrato.'),
        dict(id='carteira', tema='Carteira de contratos', o_que_falta=NAO_LEVANTADO, como_obter='Rodar scripts/carteira.py com os CNPJ das fichas.'),
    ]
    fichas = []
    tem_lacuna_socios = []
    grupo_cnpjs = {g['cnpj']: g for g in C['grupo']}
    f_vit_modelo = next((x for x in C['fontes'] if 'consultarResultadoItens' in x['chave']), None)
    for f in C['fichas']:
        pf = perfis.get(f['cnpj'], {})
        # a consulta de vitórias é uma por CNPJ: cada ficha cita a sua
        F_VIT = [fonte('vitorias:' + f['cnpj'], f"{f_vit_modelo['nome']}: {f['nome']}", re.sub(r'\d{14}', f['cnpj'], f_vit_modelo['url']),
                       f_vit_modelo['consultado_em'])] if f_vit_modelo and modo == 'ramo' else F_VIT_GERAL
        rec, forn = pf.get('receita') or {}, pf.get('fornecedor_federal') or {}
        itens_id = []
        if rec:
            fr = [fonte('receita:' + f['cnpj'], f"{rec['fonte_nome']}: {f['nome']}", 'https://brasilapi.com.br/api/cnpj/v1/' + f['cnpj'], rec['consultado_em'],
                        'Cópia pública do cadastro da Receita; a consulta oficial é o comprovante de CNPJ no site da Receita.')]
            itens_id += [
                dict(rotulo='Abertura', valor=(f"{rec['abertura'][:4]} (" + ('menos de 1 ano' if not rec.get('idade_anos') else '1 ano' if rec['idade_anos'] == 1 else f"{rec['idade_anos']} anos") + ')') if rec.get('abertura') else None, status='ok', fonte=fr),
                dict(rotulo='Atividade principal', valor=rec.get('atividade_principal'), status='ok', fonte=fr),
                dict(rotulo='Sede', valor=re.sub(r'\b(De|Da|Do|Dos|Das|E)\b', lambda m: m.group(1).lower(), rec.get('sede') or '') or None, status='ok', fonte=fr),
                dict(rotulo='Capital social', valor=curto(rec['capital_social']) if rec.get('capital_social') else 'Zerado na cópia pública do cadastro; confirmar na Junta Comercial', status='ok', fonte=fr),
                dict(rotulo='Sócios e administradores', valor='; '.join(s['nome'] for s in rec.get('socios', [])[:6]) or None, status='ok', fonte=fr),
                dict(rotulo='Regime tributário', valor=('Optante do Simples Nacional' if rec.get('simples') else 'Fora do Simples Nacional')
                     + (f" (último registro: {rec['regime_tributario'][-1]['forma'].title()}, {rec['regime_tributario'][-1]['ano']})" if rec.get('regime_tributario') else ''),
                     status='ok', fonte=fr),
            ]
        if forn or f['presenca'].get('porte'):
            ff = [fonte('fornecedor:' + f['cnpj'], f"{forn.get('fonte_nome') or 'Compras.gov.br, dados abertos'}: {f['nome']}",
                        forn.get('fonte_url') or C['fontes'][0]['url'], forn.get('consultado_em'))]
            bn = f['presenca'].get('itens_com_beneficio_pequena_empresa', 0)
            porte_txt = forn.get('porte') or f['presenca'].get('porte')
            itens_id.insert(0, dict(rotulo='Porte', valor=f"{PORTE.get(porte_txt, porte_txt)}"
                                    + (f'; usou benefício de pequena empresa em {bn} itens' if bn else '; sem benefício de pequena empresa nas vitórias do período'),
                                    status='ok', fonte=ff + F_VIT))
        socios = []
        if rec and any('tipo' in s for s in rec.get('socios', [])):
            itens_id = [i for i in itens_id if i['rotulo'] != 'Sócios e administradores']
            for s in rec['socios']:
                if s.get('estado'):
                    est = dict(valor=s['estado'], status='ok', nota=(s.get('estado_nota') or '')
                               + (f" Sócios dessa empresa: {'; '.join(s['socios_da_empresa'])}." if s.get('socios_da_empresa') else ''))
                else:
                    est = dict(valor=None, status='lacuna', nota=s.get('estado_nota') or 'Não consta no cadastro aberto.', lacuna='socios')
                    tem_lacuna_socios.append(f['cnpj'])
                socios.append({k: v for k, v in dict(nome=s['nome'], tipo=s.get('tipo'), papel=s.get('papel'), desde=s.get('desde'),
                                                     documento=s.get('documento'), faixa_etaria=s.get('faixa_etaria'), estado=est, fonte=fr).items() if v is not None})
        for it in itens_id:
            if not it['valor']:
                it.update(valor=None, status='lacuna', nota='Não consta no cadastro consultado.', fonte=[])
        if not itens_id:
            itens_id = [dict(rotulo='Cadastro', valor=None, status='lacuna', nota='Rode scripts/perfil_empresas.py.', fonte=[])]
        pu = pf.get('punicoes')
        if pu:
            fs = [fonte('pt-' + c['cadastro'], 'Portal da Transparência: ' + c['cadastro'], c['fonte_url'], hoje, f"Arquivo de {data_br(c['data_da_base'])}.") for c in pu['cadastros_conferidos']]
            if pu['situacao'] == 'nenhuma':
                txt = 'Nenhum registro nos quatro cadastros federais de punidos (inidôneas e suspensas, lei anticorrupção, entidades impedidas e acordos de leniência).'
            elif pu['situacao'] == 'ha':
                txt = f"{len(pu['registros'])} registro(s): " + '; '.join(f"{r.get('cadastro')}: {r.get('CATEGORIA DA SANÇÃO') or r.get('MOTIVO DO IMPEDIMENTO') or 'registro'}" for r in pu['registros'][:4])
            else:
                txt = 'Conferência incompleta: nem todos os cadastros responderam.'
            sancoes = dict(situacao=pu['situacao'], texto=txt + ' Punições estaduais e municipais não enviadas ao cadastro federal ficam fora.', fonte=fs)
        else:
            sancoes = dict(situacao='nao_verificado', texto='Cadastros de punidos ainda não conferidos.', fonte=[])

        pr = f['presenca']
        presenca = dict(brasil_valor=pr['brasil_valor'], brasil_compras=pr['brasil_compras'], ufs=pr['ufs'],
                        orgaos_recorrentes=sorted({m.get('orgao') or m['unidade'] for m in pr['maiores_compras'] if m.get('orgao') or m.get('unidade')})[:6],
                        outros_servicos=[], maiores_compras=[dict(compra=m['rotulo'], orgao=m.get('orgao') or m['unidade'], objeto=m['objeto'], valor=m['valor'], link=m['link']) for m in pr['maiores_compras'][:5]],
                        nota='Tudo o que a empresa venceu no período em compras registradas no Compras.gov.br, em qualquer serviço.', fonte=F_VIT)

        atuacao = None
        if pr.get('por_mes') is not None:
            siglas = [u['uf'] for u in pr['ufs'] if u['uf'] != '?']
            atuacao = dict(
                periodo=f"{data_br(P['inicio'])} a {data_br(P['fim'])}",
                indicadores=[
                    dict(rotulo='Vitórias no período', valor=plural(pr['brasil_compras'], 'compra'), status='ok', fonte=F_VIT,
                         detalhe=f"{curto(pr['brasil_valor'])} em {plural(pr['itens'], 'item', 'itens')}, em qualquer serviço; {plural(f['compras'], 'compra')} e {curto(f['valor'])} neste recorte"),
                    dict(rotulo='Participações conhecidas', valor=None, status='lacuna', lacuna='disputa', fonte=[],
                         nota='A lista de quem participou de cada disputa não é dado aberto: só aparece quando o órgão publica a ata.'),
                    dict(rotulo='Taxa de vitória', valor=None, status='lacuna', lacuna='disputa', fonte=[],
                         nota='Depende de saber em quantas disputas a empresa entrou e perdeu.'),
                    dict(rotulo='Estados onde venceu', valor=f"{len(siglas)} estado" + ('s' if len(siglas) != 1 else ''), status='ok', fonte=F_VIT,
                         detalhe=', '.join(siglas[:12]) + (f' e mais {len(siglas) - 12}' if len(siglas) > 12 else '')),
                ],
                estados=[dict(uf=u['uf'], nome=UFS.get(u['uf'], u['uf']), vitorias=u.get('compras'), valor=u['valor'], contratos_vigentes=None) for u in pr['ufs'] if u['uf'] != '?'],
                por_mes=[dict(mes=m['mes'], vitorias=m['compras'], valor=m['valor']) for m in pr['por_mes']],
                disputas=[], disputas_nota='Só entram disputas em que a lista de participantes foi publicada e lida nesta rodada. As vitórias estão todas na contagem acima.',
                fonte=F_VIT)

        cs = f['compras_no_recorte']
        escolha = [cs[0]] if cs else []
        com_desc = [c for c in cs if c['desconto_pct'] is not None]
        for cand in (max(com_desc, key=lambda c: c['desconto_pct']) if com_desc else None, max(cs, key=lambda c: c['data']) if cs else None):
            if cand and cand['id'] not in [e['id'] for e in escolha] and len(escolha) < 3:
                escolha.append(cand)
        for cand in cs:  # sobra vaga: completa pelas maiores
            if cand['id'] not in [e['id'] for e in escolha] and len(escolha) < 3:
                escolha.append(cand)
        ofertas = []
        for c in escolha:
            rg = regua(c)
            rg['itens'] = [dict(rotulo=r, valor=None, status='lacuna', nota=NAO_LEVANTADO, lacuna='disputa', fonte=[])
                           for r in ('Participantes', 'Segundo colocado', 'Como venceu', 'Comprovação de que o preço se sustenta', 'Enquadramento no edital', 'Recursos')]
            ofertas.append(dict(
                compra=c['rotulo'], id_compra=c['id'], orgao=c.get('orgao') or c['unidade'], unidade=c['unidade'], objeto=c['objeto'], link=c['link'], data=c['data'], estimado=c['estimado'],
                **(dict(uf=c['uf']) if varios and c.get('uf') else {}),
                vencedor=c['valor'], desconto_pct=c['desconto_pct'], registro_de_precos=c['registro_de_precos'], fonte=F_COMPRA + [F_LEI, F_IN73],
                exequibilidade=rg,
                custo=dict(disponibilidade='so_preco', nota=NAO_LEVANTADO, lacuna='custo', composicao=[], postos=[], parametros=[]),
                margem=dict(status='lacuna', faixa=None, base=NAO_LEVANTADO, lacuna='margem', fonte=[])))

        juntas = [c for c in cs if any(k in grupo_cnpjs for k in next(x for x in C['compras'] if x['id'] == c['id'])['vencedores'])]
        confronto = dict(
            texto=(f"Dividiu {len(juntas)} compra(s) do recorte com empresa do grupo (cada uma venceu itens diferentes): " + '; '.join(c['rotulo'] for c in juntas) + '.'
                   if juntas else 'Nenhuma compra do recorte teve esta empresa e uma empresa do grupo entre os vencedores.')
            + ' Disputas em que uma das duas perdeu não aparecem aqui: dependem da lista de participantes, que não foi levantada.', status='ok', fonte=F_BASE)

        fichas.append(dict(
            pos=f['pos'], nome=f['nome'], cnpj=fmt_cnpj(f['cnpj']), grupo=False, valor=f['valor'], compras=f['compras'], participacao_pct=f['participacao_pct'],
            resumo='', identidade=dict(itens=itens_id, sancoes=sancoes, **(dict(
                socios=socios, socios_nota='Nome, papel e data de entrada como constam no cadastro da Receita. O CPF aparece como a Receita publica, com parte dos números oculta.') if socios else {})),
            presenca=presenca, **(dict(atuacao=atuacao) if atuacao else {}), ofertas=ofertas,
            carteira=dict(vigentes=None, valor_vigente=None, vencem_12m=None, contratos=[], nota=NAO_LEVANTADO, lacuna='carteira', fonte=[]),
            preco=dict(linhas=[dict(recorte=l['recorte'], compras=l['compras'], desconto_mediano_pct=l['desconto_mediano_pct']) for l in f['preco']],
                       leitura='', fonte=sorted(set(F_BASE + F_COMPRA))),
            confronto=confronto, leitura=dict(fortes=[], fracos=[], como_competir=[])))

    if tem_lacuna_socios:
        lacunas.append(dict(id='socios', tema='Estado e CPF completo dos sócios', o_que_falta='Onde mora cada sócio pessoa física e o CPF completo. O cadastro aberto da Receita traz o nome e só parte do CPF.',
                            como_obter='Pedir a certidão ou a ficha cadastral da empresa na Junta Comercial do estado da sede (serviço pago, sai na hora), ou ler o contrato social quando o órgão publica os documentos de habilitação.'))
    sem_vitoria = [n for n in P.get('grupo_conferido') or [] if n not in {g['nome'] for g in C['grupo']}]
    grupo = dict(
        empresas=[dict(nome=g['nome'], cnpj=fmt_cnpj(g['cnpj']), pos=g['pos'], valor=g['valor'], compras=g['compras']) for g in C['grupo']],
        disputas=[], fonte=F_BASE,
        nota=('Empresas do grupo identificadas pelo CNPJ.' if C['grupo'] else 'Nenhuma empresa do grupo venceu item neste recorte.')
        + (f" Conferidas: {', '.join(P['grupo_conferido'])}." if P.get('grupo_conferido') else '')
        + (f" Sem vitória no recorte: {', '.join(sem_vitoria)}." if sem_vitoria and C['grupo'] else '')
        + ' Só aparecem vitórias: a lista de quem participou e perdeu só existe quando o órgão publica a ata da disputa.')

    presos = [u for u in C['compradores'] if u['participacao_principal_pct'] == 100 and u['compras'] >= 2 and u['cnpj_principal'] not in grupo_cnpjs][:4]
    baixo = [c for c in C['compras'] if c['desconto_pct'] is not None and c['desconto_pct'] < 10 and c['valor'] >= 200000 and c['vencedor_principal'] not in grupo_cnpjs][:5]
    espacos = []
    for u in presos:
        espacos.append(dict(titulo=f"{u.get('orgao') or u['nome']}: um só fornecedor", texto=f"{u['compras']} compras no período, {curto(u['valor'])}, todas com {u['principal_fornecedor']}.", fonte=F_BASE))
    for c in baixo:
        nome_v = next(r['nome'] for r in C['ranking'] if r['cnpj'] == c['vencedor_principal'])
        espacos.append(dict(titulo=f"{c.get('orgao') or c['unidade']}: vencido com desconto baixo", texto=f"{c['rotulo']}: {nome_v} levou por {curto(c['valor'])}, só {pct(c['desconto_pct'], 1)} abaixo do estimado. Indica pouca disputa ou estimado apertado.", fonte=F_COMPRA))
    oportunidades = dict(contratos_vencendo=[], atas=[], espacos=espacos)
    lacunas.append(dict(id='oportunidades', tema='Contratos que vencem e atas', o_que_falta=NAO_LEVANTADO, como_obter='Rodar o subagente de oportunidades (references/subagentes.md).'))

    dados = dict(meta=meta, resumo=dict(indicadores=indicadores, achados=[]), ranking=ranking, mercado=mercado, fichas=fichas, grupo=grupo,
                 oportunidades=oportunidades, lacunas=lacunas, fontes=fontes)
    with open(saida, 'w', encoding='utf-8') as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
    print(f'{saida}: {len(fichas)} fichas, {len(ranking["linhas"])} empresas no ranking, {len(fontes)} fontes. '
          'Falta completar: achados, disputa, custo, margem, carteira, leitura de cada ficha, oportunidades e lacunas.')
    if C.get('avisos'):
        print('Avisos da coleta:', *C['avisos'][:8], sep='\n  ')


if __name__ == '__main__':
    main()
