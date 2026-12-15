#!/usr/bin/env python3
"""Monta o relatório da radar-competencias a partir de um JSON e recusa texto longo, jargão ou célula sem fonte.

Uso: python3 montar_relatorio.py dados.json saida.html
"""
import html, json, pathlib, re, sys, unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import dados_pessoais  # noqa: E402

NIVEIS = {'provado': 'Provado', 'contratado': 'Contratado', 'indicio': 'Indício', 'nao': 'Não achado'}
LEGENDA = {
    'provado': 'o cliente declarou por escrito que a empresa fez o serviço.',
    'contratado': 'está no contrato assinado, mas não vimos a declaração do cliente.',
    'indicio': 'há uma pista, que sozinha não vale como prova.',
    'nao': 'não encontramos prova pública. A empresa pode fazer mesmo assim.',
}
_SVG = '<svg class="ic" aria-hidden="true" focusable="false" viewBox="0 0 20 20" width="20" height="20">{}</svg>'
_TRACO = 'fill="none" stroke="currentColor" stroke-width="1.8"'
ICONES = {  # o nível nunca é só cor: ícone, palavra e fundo
    'provado': _SVG.format('<circle cx="10" cy="10" r="9" fill="currentColor"/><path d="M5.6 10.3l3 3 5.8-6.2" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'),
    'contratado': _SVG.format(f'<rect x="4" y="1.8" width="12" height="16.4" rx="1.6" {_TRACO}/><path d="M7 6.5h6M7 10h6M7 13.5h4" {_TRACO}/>'),
    'indicio': _SVG.format(f'<circle cx="8.3" cy="8.3" r="5.6" {_TRACO}/><path d="M12.4 12.4l5.2 5.2" {_TRACO} stroke-linecap="round"/>'),
    'nao': _SVG.format(f'<path d="M5 10h10" {_TRACO} stroke-linecap="round"/>'),
}
NUMEROS = ['', 'um', 'dois', 'três', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez']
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
    for termo, t in d.get('glossario', []): texto(f'palavras técnicas, {termo}', t, 2, 200)
    for f in d['fontes']:
        if not f.get('url', '').startswith('https://'): erros.append(f'fonte {f["id"]}: sem link https')
        if f['id'] not in usadas and not f.get('geral'): erros.append(f'fonte {f["id"]}: não é usada em nenhuma célula')
    return erros


def selo(nivel):
    return f'<span class="nivel">{ICONES[nivel]}{NIVEIS[nivel]}</span>'


def resumo(celulas):
    """"3 provados, 1 contratado", contado da própria linha da tabela."""
    n = [c['nivel'] for c in celulas]
    partes = [f'{n.count(k)} {um if n.count(k) == 1 else varios}'
              for k, um, varios in (('provado', 'provado', 'provados'), ('contratado', 'contratado', 'contratados')) if n.count(k)]
    if not partes and n.count('indicio'):
        partes = [f"{n.count('indicio')} {'indício' if n.count('indicio') == 1 else 'indícios'}"]
    return ',<br>'.join(partes) or 'nada achado'


def lista_ou(nomes):
    return nomes[0] if len(nomes) == 1 else ', '.join(nomes[:-1]) + ' ou ' + nomes[-1]


def desenho(c):
    """Quem pode completar: uma caixa por parte da combinação (quem tem o quê) e o que dá somado. Tudo vem dos dados."""
    e = html.escape
    def minusculo(x):
        return x if x[1:2].isupper() else x[:1].lower() + x[1:]

    def por_extenso(n):
        return NUMEROS[n] if n < len(NUMEROS) else str(n)

    caixas = []
    for i, p in enumerate(c['parcelas']):
        servicos = [minusculo(x) for x in p['servicos']]
        texto = servicos[0] if len(servicos) == 1 else ', '.join(servicos[:-1]) + ' e ' + servicos[-1]
        tem = por_extenso(len(servicos)) if len(servicos) > 1 else texto
        titulo = f"Quem já tem {tem}" if i == 0 else f"Quem tem {texto}"
        caixas.append(f'<div class="parcela"><span class="titulo-parcela">{e(titulo)}</span>'
                      f'<span class="quem"><strong>{e(lista_ou(p["empresas"]))}</strong><span class="vh">:</span> '
                      f'<span class="oque">{e(texto)}</span></span></div>')
    total = por_extenso(c['total'])
    if c.get('so_pistas'):
        soma, ressalva = f'Juntas, cobririam os {total}', 'só com pistas, que não valem como prova'
    else:
        soma, ressalva = f'Juntas, cobrem os {total}', 'no papel'
    return (f'<div class="soma" role="group" aria-label="Como juntar empresas para cobrir os {total} serviços">'
            + '<span class="sinal" aria-hidden="true">+</span>'.join(caixas)
            + f'<span class="sinal" aria-hidden="true">=</span><div class="total"><strong>{soma}</strong><span>{ressalva}</span></div></div>')


def tamanho_da_pesquisa(tam):
    e = html.escape
    linhas = []
    for titulo, t in tam['linhas']:
        linhas.append(f'<p><strong>{e(titulo)}:</strong> {e(t)}</p>')
        parte = tam.get('parte')
        if parte and titulo == 'Parte do total':  # sem porcentagem medida, sem barra
            pct = parte['pct']
            rotulo = f"Parte vista: {'perto de ' + str(pct) + '%' if pct else 'quase nada'}" + (', uma estimativa' if parte['estimada'] else '')
            linhas.append(f'<div class="barra-bloco"><div class="barra-rotulo">{rotulo}</div>'
                          f'<div class="barra{" estimada" if parte["estimada"] else ""}" role="img" aria-label="{rotulo}">'
                          f'<span style="width:{min(max(pct, 0), 100)}%"></span></div>'
                          '<div class="barra-escala" aria-hidden="true"><span>0%</span><span>100%</span></div></div>')
    return ('<section class="recorte">\n<h2>Tamanho da pesquisa</h2>\n<div class="contador">'
            + ''.join(f'<div><strong>{e(v)}</strong><span>{e(r)}</span></div>' for v, r in tam['numeros']) + '</div>\n'
            + '\n'.join(linhas) + '\n</section>')


def sem_quebra(pagina):
    """Não parte palavra com hífen (ar-condicionado) no fim da linha. Só mexe no texto visível do corpo."""
    cabeca, corpo = pagina.split('<body>', 1)
    partes = re.split(r'(<[^>]+>)', corpo)
    partes[::2] = [re.sub(r'(?<![\w-])(\w+(?:-\w+)+)(?![\w-])', r'<span class="nq">\1</span>', t) for t in partes[::2]]
    return cabeca + '<body>' + ''.join(partes)


def montar(d, modelo):
    e = html.escape
    numero = {f['id']: i for i, f in enumerate(d['fontes'], 1)}

    ancoras = {}  # empresa com texto ganha ficha, e o nome na tabela leva até ela
    for i, x in enumerate(d['empresas']):
        if x.get('texto'):
            nome = unicodedata.normalize('NFKD', x['nome']).encode('ascii', 'ignore').decode().lower()
            ancora = 'empresa-' + re.sub(r'[^a-z0-9]+', '-', nome).strip('-')
            ancoras[i] = f'{ancora}-{i + 1}' if ancora in ancoras.values() else ancora

    def celula(s, c):
        links = ', '.join(f'<a href="#fonte-{numero[f]}">{numero[f]}</a>' for f in c.get('fontes', []))
        return (f'<td class="{c["nivel"]}" data-servico="{e(s)}">{selo(c["nivel"])}'
                + (f'<span class="porte">{e(c["porte"])}</span>' if c.get('porte') else '')
                + (f'<span class="fonte">fonte {links}</span>' if links else '') + '</td>')

    def linha(i, x):
        nome = f'<a href="#{ancoras[i]}">{e(x["nome"])}</a>' if i in ancoras else e(x['nome'])
        return (f'<tr><th scope="row"><span class="nome">{nome}</span>'
                f'<span class="resumo">{resumo([x["servicos"][s] for s in d["servicos"]])}</span></th>'
                + ''.join(celula(s, x['servicos'][s]) for s in d['servicos']) + '</tr>')

    def ficha(i, x):
        selos = ''.join(f'<li class="{x["servicos"][s]["nivel"]}"><span class="serv">{e(s)}</span> {selo(x["servicos"][s]["nivel"])}</li>'
                        for s in d['servicos'])
        return (f'<article class="ficha" id="{ancoras[i]}"><p class="empresa"><strong class="nome-ficha">{e(x["nome"])}</strong> '
                f'<span class="cnpj">(CNPJ {x["cnpj"]}).</span> <span class="texto">{e(x["texto"])}</span></p>'
                f'<ul class="servicos" aria-label="Serviços de {e(x["nome"])}">{selos}</ul></article>')

    tabela = ('<table class="matriz">\n<thead><tr><th scope="col">Empresa</th>' + ''.join(f'<th scope="col">{e(s)}</th>' for s in d['servicos'])
              + '</tr></thead>\n<tbody>\n' + '\n'.join(linha(i, x) for i, x in enumerate(d['empresas'])) + '\n</tbody>\n</table>')
    presentes = {c['nivel'] for x in d['empresas'] for c in x['servicos'].values()}
    fichas = ''.join(ficha(i, x) for i, x in enumerate(d['empresas']) if x.get('texto'))
    completar = ((f'<p>{e(d["completar"])}</p>\n' if d.get('completar') else '')
                 + (desenho(d['combinacao']) if d.get('combinacao') else ''))

    def secao(classe, titulo, miolo):
        return f'<section class="{classe}">\n<h2>{titulo}</h2>\n{miolo}\n</section>' if miolo else ''

    partes = {
        'titulo': e(d['titulo']), 'linha_data': e(d['linha_data']), 'resposta': e(d['resposta']), 'tabela': tabela,
        'legenda': '\n'.join(f'<li class="{n}">{selo(n)}<span class="vh">:</span> <span class="def">{LEGENDA[n]}</span></li>'
                             for n in NIVEIS if n in presentes),
        'completar': secao('completar', 'Quem pode completar', completar),
        'empresas': secao('empresas', 'As empresas', fichas),
        'faltou': secao('falta', 'O que falta confirmar',
                        '<ul class="pendencias">\n' + '\n'.join(f'<li>{e(t)}</li>' for t in d['faltou']) + '\n</ul>' if d.get('faltou') else ''),
        'glossario': secao('glossario', 'Palavras técnicas',
                           '<ul>\n' + '\n'.join(f'<li><strong>{e(t)}</strong>: {e(x)}</li>' for t, x in d['glossario']) + '\n</ul>'
                           if d.get('glossario') else ''),
        'fontes': '\n'.join(f'<li id="fonte-{numero[f["id"]]}">{e(f["texto"])} <a class="abrir" href="{e(f["url"])}">Abrir</a></li>'
                            for f in d['fontes']),
        'tamanho': tamanho_da_pesquisa(d['tamanho']) if d.get('tamanho') else '',
    }
    return sem_quebra(re.sub(r'\{\{(\w+)\}\}', lambda m: partes[m.group(1)], modelo))


if __name__ == '__main__':
    d = json.loads(pathlib.Path(sys.argv[1]).read_text())
    if erros := conferir(d): sys.exit('Corrija antes de montar:\n- ' + '\n- '.join(erros))
    pathlib.Path(sys.argv[2]).write_text(montar(d, (pathlib.Path(__file__).resolve().parent.parent / 'assets' / 'modelo-relatorio.html').read_text()))
    print('Relatório montado:', sys.argv[2])
