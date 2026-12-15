#!/usr/bin/env python3
"""Monta o relatório da radar-competencias a partir de um JSON e recusa texto longo, jargão ou célula sem fonte.

Uso: python3 montar_relatorio.py dados.json saida.html
"""
import html, json, pathlib, re, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dados_pessoais  # noqa: E402

NIVEIS = {'provado': 'Provado', 'contratado': 'Contratado', 'indicio': 'Indício', 'nao': 'Não achado'}
LEGENDA = {
    'provado': '<strong>Provado</strong>: o cliente declarou por escrito que a empresa fez o serviço.',
    'contratado': '<strong>Contratado</strong>: está no contrato assinado, mas não vimos a declaração do cliente.',
    'indicio': '<strong>Indício</strong>: há uma pista, que sozinha não vale como prova.',
    'nao': '<strong>Não achado</strong>: não encontramos prova pública. A empresa pode fazer mesmo assim.',
}
JARGAO = ['exequib', 'diligência', 'homologa', 'adjudica', 'habilitação', 'inabilita', 'atestado de capacidade',
          'acervo técnico', r'\bCAT\b', r'\bART\b', r'\bRT\b', 'PNCP', r'\bAPI\b', 'captcha', r'\bOCR\b', 'matriz',
          'gargalo', 'player', 'expertise', 'robust', 'ressalta-se', 'cumpre', r'no âmbito d', 'supracitad']


def frases(t):
    return [f for f in re.split(r'(?<=[.!?])\s+', t.strip()) if f]


def conferir(d):
    erros = []
    ids = {f['id'] for f in d['fontes']}
    usadas = set()

    def texto(onde, t, max_frases, max_letras):
        n = len(frases(t))
        if n > max_frases: erros.append(f'{onde}: {n} frases; o máximo é {max_frases}')
        if len(t) > max_letras: erros.append(f'{onde}: {len(t)} letras; o máximo é {max_letras}')
        for f in frases(t):
            if len(f.split()) > 25: erros.append(f'{onde}: frase com {len(f.split())} palavras (máximo 25): "{f[:60]}..."')
        for j in JARGAO:
            if re.search(j, t, 0 if j.isupper() or r'\b' in j else re.I): erros.append(f'{onde}: troque o termo "{j}"')

    erros += [f'{c}: parece conter CPF' for c in dados_pessoais.varrer_cpf(d)]  # todo texto visível, em qualquer escrita
    texto('título', d['titulo'], 1, 110)
    texto('resposta', d['resposta'], 3, 420)
    if not 1 <= len(d['empresas']) <= 10: erros.append('empresas: use de 1 a 10')
    for e in d['empresas']:
        if not re.fullmatch(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}', e['cnpj']): erros.append(f'{e["nome"]}: CNPJ fora do formato')
        if e.get('texto'): texto(e['nome'], e['texto'], 4, 420)
        for s in d['servicos']:
            c = e['servicos'].get(s)
            if not c: erros.append(f'{e["nome"]} / {s}: célula vazia'); continue
            if c['nivel'] not in NIVEIS: erros.append(f'{e["nome"]} / {s}: nível desconhecido')
            if c['nivel'] != 'nao' and not c.get('fontes'): erros.append(f'{e["nome"]} / {s}: sem fonte')
            if len(c.get('porte', '')) > 45: erros.append(f'{e["nome"]} / {s}: porte com mais de 45 letras')
            for f in c.get('fontes', []):
                usadas.add(f)
                if f not in ids: erros.append(f'{e["nome"]} / {s}: fonte {f} não existe')
    if sum(bool(e.get('texto')) for e in d['empresas']) > 5: erros.append('no máximo 5 empresas com texto')
    if d.get('completar'): texto('para completar', d['completar'], 4, 420)
    if len(d.get('faltou', [])) > 5: erros.append('faltou: no máximo 5 itens')
    for i, t in enumerate(d.get('faltou', []), 1): texto(f'faltou {i}', t, 2, 220)
    for titulo, t in d.get('tamanho', {}).get('linhas', []): texto(f'tamanho da pesquisa, {titulo}', t, 5, 420)
    for f in d['fontes']:
        if not f.get('url', '').startswith('https://'): erros.append(f'fonte {f["id"]}: sem link https')
        if f['id'] not in usadas and not f.get('geral'): erros.append(f'fonte {f["id"]}: não é usada em nenhuma célula')
    return erros


def montar(d, modelo):
    e = html.escape
    numero = {f['id']: i for i, f in enumerate(d['fontes'], 1)}

    def celula(s, c):
        links = ', '.join(f'<a href="#fonte-{numero[f]}">{numero[f]}</a>' for f in c.get('fontes', []))
        return (f'<td class="{c["nivel"]}" data-servico="{e(s)}"><span class="nivel">{NIVEIS[c["nivel"]]}</span>'
                + (f'<span class="porte">{e(c["porte"])}</span>' if c.get('porte') else '')
                + (f'<span class="fonte">fonte {links}</span>' if links else '') + '</td>')

    tabela = ('<table>\n<thead><tr><th scope="col">Empresa</th>' + ''.join(f'<th scope="col">{e(s)}</th>' for s in d['servicos'])
              + '</tr></thead>\n<tbody>\n'
              + '\n'.join(f'<tr><th scope="row">{e(x["nome"])}</th>' + ''.join(celula(s, x['servicos'][s]) for s in d['servicos']) + '</tr>'
                          for x in d['empresas']) + '\n</tbody>\n</table>')
    presentes = {c['nivel'] for x in d['empresas'] for c in x['servicos'].values()}
    partes = {
        'titulo': e(d['titulo']), 'linha_data': e(d['linha_data']), 'resposta': e(d['resposta']), 'tabela': tabela,
        'legenda': '<br>\n'.join(LEGENDA[n] for n in NIVEIS if n in presentes),
        'empresas': '<h2>As empresas</h2>\n' + '\n'.join(f'<p class="empresa"><strong>{e(x["nome"])}</strong> (CNPJ {x["cnpj"]}). {e(x["texto"])}</p>'
                                                         for x in d['empresas'] if x.get('texto')),
        'completar': f'<h2>Quem pode completar</h2>\n<p>{e(d["completar"])}</p>' if d.get('completar') else '',
        'faltou': ('<h2>O que falta confirmar</h2>\n<ul>\n' + '\n'.join(f'<li>{e(t)}</li>' for t in d['faltou']) + '\n</ul>') if d.get('faltou') else '',
        'fontes': '\n'.join(f'<li id="fonte-{numero[f["id"]]}">{e(f["texto"])} <a href="{e(f["url"])}">Abrir</a></li>' for f in d['fontes']),
    }
    tam = d.get('tamanho')
    partes['tamanho'] = ('<section class="recorte">\n<h2>Tamanho da pesquisa</h2>\n<div class="contador">'
                        + ''.join(f'<div><strong>{e(v)}</strong><span>{e(r)}</span></div>' for v, r in tam['numeros']) + '</div>\n'
                        + ''.join(f'<p><strong>{e(a)}:</strong> {e(b)}</p>\n' for a, b in tam['linhas']) + '</section>') if tam else ''
    return re.sub(r'\{\{(\w+)\}\}', lambda m: partes[m.group(1)], modelo)


if __name__ == '__main__':
    d = json.loads(pathlib.Path(sys.argv[1]).read_text())
    if erros := conferir(d): sys.exit('Corrija antes de montar:\n- ' + '\n- '.join(erros))
    pathlib.Path(sys.argv[2]).write_text(montar(d, (pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'modelo-relatorio.html').read_text()))
    print('Relatório montado:', sys.argv[2])
