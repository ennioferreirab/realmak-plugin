#!/usr/bin/env python3
"""Confere se a revisão de texto de um fragmento de ficha não mudou nenhum fato.

Uso: python3 conferir_revisao.py ORIGINAL.json REVISADO.json
Saída 0 quando está tudo certo; 1 quando há problema (lista o que encontrou).

Regras: mesmos itens na mesma ordem; status, fonte, página, trecho e números de composição e equipe iguais;
todo número que aparece num texto revisado já estava no texto original do mesmo item; toda lacuna citada existe;
os campos do modelo principal (leitura, margem) não foram tocados; o resumo, escrito pelo revisor, só usa
números que já estão na ficha conferida.
"""
import json
import re
import sys

NUM = re.compile(r'\d[\d.]*(?:,\d+)?')
FIXOS = ('status', 'fonte', 'pagina', 'trecho')
# palavras da área (qualquer caixa) e siglas (só em maiúsculas, para não pegar palavra comum)
JARGAO = re.compile(r'\b(?:(?i:exequibilidade|inexequ\w+|dilig[êe]ncia\w*|homologa\w+|adjudica\w+|apostilamento|glosa\w*|reonera\w+|fator k)'
                    r'|CPRB|RAT|FAP|ETP|ME/EPP|CCT|PMOC|DCTF|GFIP|SEI|CBO|CNAE)\b')
# bastidor da coleta: não interessa a quem lê o relatório
BASTIDOR = re.compile(r'(?i)\b(API|endpoint|JSON|captcha|decodifica\w*|subagente|garimpo|extrator|do pedido)\b|\b[a-z]+_[a-z_]+\b|\bdevolve \d{3}\b')
PRINCIPAL = ('ofertas_leitura', 'preco_leitura', 'outros_servicos', 'leitura', 'confronto', 'identidade_extra')


def numeros(*textos):
    achados = set()
    for t in textos:
        for n in NUM.findall(str(t or '')):
            n = n.strip('.')
            achados.add(n)
            achados.add(n.rstrip('0').rstrip(',') if ',' in n else n)
    return achados


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    A, B = (json.load(open(p, encoding='utf-8')) for p in sys.argv[1:])
    erros, antes, depois = [], 0, 0

    def texto(o):
        return sum(len(str(o.get(k) or '')) for k in ('valor', 'nota', 'rotulo', 'rubrica'))

    def par(a, b, onde):
        nonlocal antes, depois
        antes += texto(a)
        depois += texto(b)
        for k in FIXOS:
            if a.get(k) != b.get(k):
                erros.append(f'{onde}: mudou "{k}"')
        base = numeros(a.get('valor'), a.get('nota'), a.get('trecho'), a.get('rotulo'), a.get('rubrica'))
        novos = numeros(b.get('valor'), b.get('nota'), b.get('rotulo'), b.get('rubrica')) - base
        if novos:
            erros.append(f'{onde}: número que não estava no original: {sorted(novos)}')
        if b.get('status') == 'ok' and b.get('valor') in (None, ''):
            erros.append(f'{onde}: ficou sem valor')
        if isinstance(b.get('valor'), str) and len(b['valor']) > 90:
            erros.append(f'{onde}: valor com {len(b["valor"])} caracteres (máximo 90)')

    if A.get('cnpj') != B.get('cnpj') or A.get('fontes') != B.get('fontes'):
        erros.append('cnpj ou fontes mudaram')
    for k in PRINCIPAL:
        if A.get(k) != B.get(k):
            erros.append(f'campo do modelo principal alterado: {k}')
    if not (B.get('resumo') or '').strip():
        erros.append('resumo da empresa vazio (o revisor escreve)')
    novos = numeros(B.get('resumo')) - numeros(json.dumps(A, ensure_ascii=False))
    if novos:
        erros.append(f'resumo: número que não está na ficha conferida: {sorted(novos)}')
    oa, ob = A.get('ofertas', []), B.get('ofertas', [])
    if [o.get('id_compra') for o in oa] != [o.get('id_compra') for o in ob]:
        erros.append('lista de compras mudou')
    ids = {l.get('id') for l in B.get('lacunas', [])}
    for l in B.get('lacunas', []):
        for k in ('id', 'tema', 'o_que_falta', 'como_obter'):
            if not l.get(k):
                erros.append(f'lacuna {l.get("id")}: falta "{k}"')
    for a, b in zip(oa, ob):
        c = a.get('id_compra')
        ka, kb = dict(a.get('contrato') or {}), dict(b.get('contrato') or {})
        ka.pop('nota', None), kb.pop('nota', None)
        if ka != kb:
            erros.append(f'{c}: dados do contrato mudaram')
        for nome, la, lb in (('disputa', a['exequibilidade']['itens'], b['exequibilidade']['itens']),
                             ('percentuais', a['custo'].get('parametros', []), b['custo'].get('parametros', [])),
                             ('composição', a['custo'].get('composicao', []), b['custo'].get('composicao', []))):
            if len(la) != len(lb):
                erros.append(f'{c} {nome}: eram {len(la)} itens, ficaram {len(lb)}')
                continue
            for n, (x, y) in enumerate(zip(la, lb), 1):
                par(x, y, f'{c} {nome} {n} ({(y.get("rotulo") or y.get("rubrica") or "")[:30]})')
                if nome == 'composição' and (x.get('valor'), x.get('pct')) != (y.get('valor'), y.get('pct')):
                    erros.append(f'{c} composição {n}: valor ou percentual mudou')
                if y.get('status') == 'lacuna' and y.get('lacuna') not in ids:
                    erros.append(f'{c} {nome} {n}: aponta para lacuna que não existe ({y.get("lacuna")})')
        # na equipe o revisor pode reescrever o nome da função e a nota; quantidades e valores ficam como estão
        pa, pb = a['custo'].get('postos') or [], b['custo'].get('postos') or []
        sem_texto = lambda ps: [{k: v for k, v in p.items() if k not in ('funcao', 'nota')} for p in ps]
        if sem_texto(pa) != sem_texto(pb) or a['custo'].get('disponibilidade') != b['custo'].get('disponibilidade'):
            erros.append(f'{c}: equipe ou disponibilidade do custo mudou')
        for n, (x, y) in enumerate(zip(pa, pb), 1):
            novos = numeros(y.get('funcao'), y.get('nota')) - numeros(json.dumps(x, ensure_ascii=False))
            if novos:
                erros.append(f'{c} equipe {n}: número que não estava no original: {sorted(novos)}')
        if [x for x in a['exequibilidade']['itens']] and [x.get('rotulo') for x in a['exequibilidade']['itens']] != [x.get('rotulo') for x in b['exequibilidade']['itens']]:
            erros.append(f'{c}: os 6 rótulos fixos da disputa mudaram')
        novos = numeros(b['custo'].get('nota'), kb and (b.get('contrato') or {}).get('nota')) - numeros(json.dumps(a, ensure_ascii=False))
        if novos:
            erros.append(f'{c}: número novo na nota do custo ou do contrato: {sorted(novos)}')
    jarg, bast = {}, {}
    def colhe(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, str) and k in ('valor', 'nota', 'rotulo', 'rubrica', 'tema', 'o_que_falta', 'como_obter', 'funcao', 'texto', 'base', 'faixa',
                                                'resumo', 'preco_leitura', 'exequibilidade_leitura', 'custo_nota'):
                    for m in JARGAO.findall(v):
                        jarg[m] = jarg.get(m, 0) + 1
                    for m in BASTIDOR.finditer(v):
                        bast[m.group(0)] = bast.get(m.group(0), 0) + 1
                elif isinstance(v, list) and v and all(isinstance(x, str) for x in v) and k in ('fortes', 'fracos', 'como_competir', 'outros_servicos'):
                    for x in v:
                        for m in JARGAO.findall(x):
                            jarg[m] = jarg.get(m, 0) + 1
                        for m in BASTIDOR.finditer(x):
                            bast[m.group(0)] = bast.get(m.group(0), 0) + 1
                elif k not in ('fontes', 'observacoes', 'trecho', 'fonte', 'lacuna', 'id', 'id_compra', 'link'):
                    colhe(v)
        elif isinstance(o, list):
            for x in o:
                colhe(x)
    # inclui os textos do modelo principal: ele também escreve para o leitor
    colhe({k: v for k, v in B.items() if k not in ('fontes', 'cnpj')})
    if bast:
        print('AVISO termo de bastidor da coleta no texto (reescreva): ' + ', '.join(f'{k} ({v})' for k, v in sorted(bast.items(), key=lambda x: -x[1])))
    if jarg:
        print('AVISO jargão que ainda aparece (veja references/linguagem.md): ' + ', '.join(f'{k} ({v})' for k, v in sorted(jarg.items(), key=lambda x: -x[1])))
    for e in erros:
        print('ERRO', e)
    print(f'{sys.argv[2]}: {len(erros)} problemas; texto dos itens: {antes} -> {depois} caracteres; lacunas: {len(A.get("lacunas", []))} -> {len(B.get("lacunas", []))}.')
    sys.exit(1 if erros else 0)


if __name__ == '__main__':
    main()
