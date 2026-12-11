#!/usr/bin/env python3
"""Transforma PASTA/oportunidades-bruto.jsonl (linhas gravadas pelo subagente de oportunidades)
em PASTA/oportunidades.json: sem repetidos, só o que é do ramo, contratos que vencem em 12 meses
e atas de registro de preços em vigor. Cada linha sai com uma `classe`:

  ramo      o objeto é do ramo (ex.: só manutenção de ar-condicionado)
  misto     o objeto é mais amplo e o ramo é uma parte (ex.: manutenção predial com ar incluso)
  material  compra de material, peça ou aparelho: fica fora das listas (só é contada)
  fora      tirado à mão pelo modelo principal (ver "ajustes"), com o motivo

Uso:
  python3 filtrar_oportunidades.py PASTA --ramo "<palavras do ramo>" [--exigir "<palavras>"] [--excluir "<palavras>"]
      [--misto "<palavras>"] [--com-material] [--hoje AAAA-MM-DD] [--piso 50000]

Todas as palavras são expressões regulares sem acento, testadas no objeto em minúsculas.
  --ramo     identifica o ramo. Ex.: "ar[ -]?condicionad|climatiz|refrigera|vrf|chiller|pmoc|split"
  --exigir   o objeto também precisa ter isto. Ex. para manutenção: "manuten|operacao|pmoc"
  --excluir  tira o que tiver isto. Ex.: serviço em veículo, "viatura|veiculo|automotiv|frota|onibus"
  --misto    marca como "misto" o objeto que também fala disto. Ex.: "predial|facilities|hidrossanit|elevador"
  --com-material  mantém compras de material nas listas (use quando o ramo for fornecimento)
  --uf       estado da rodada, ou vários separados por vírgula (RJ,SP,MG). O local que a busca devolve é a sede do órgão,
             não o da execução: com --uf, o resumo lista os objetos que citam outro estado para você conferir e tirar
             pelos ajustes. Cada linha sai com `uf` (lido do local; sem local, o estado da busca, campo `uf_busca`)

Linha com `situacao` revogada, cancelada, anulada, rescindida ou suspensa sai das listas sozinha
(a busca por "vigente" também devolve esses registros) e aparece em `tirados_a_mao` com o motivo.

Ajustes à mão (opcional): PASTA/oportunidades-ajustes.json, escrito pelo modelo principal depois de ler
as maiores linhas, no formato {"<controle_pncp>": {"tipo": "ramo|misto|fora", "motivo": "frase curta"}}.
Use para contrato executado em outro estado, contrato exclusivo do fabricante, contrato emergencial
de poucos dias ou classificação automática errada. Duas chaves opcionais para a linha que fica:
"nota" (aviso curto mostrado na linha) e "valor" (número, ou null quando o valor do portal não é o do
contrato: teto de credenciamento repetido em cada contrato, valor fora de escala). Linha com nota
fica na lista mesmo sem valor.
"""
import argparse
import datetime as dt
import json
import os
import re
import unicodedata
from collections import Counter

# compra de material ou de aparelho anunciada logo no começo do objeto ("com fornecimento de peças" em contrato de serviço não conta)
MATERIAL = re.compile(r'(aquisicao|compra)\s+(de\s+|e\s+a?\s*instalacao\s+de\s+)?(\d+\s+\S+\s+)?(materia|pecas?\b|aparelho|equipamento|insumo|condicionador|centrais|splits?\b)')
UFS = ['AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO']


def norm(s):
    return unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()


def numero(v):
    """Valor como número: o subagente às vezes grava o texto do portal ("R$ 8.550.000,00")."""
    if v is None or isinstance(v, (int, float)):
        return v
    t = re.sub(r'[^0-9,.\-]', '', str(v))
    if not t:
        return None
    if ',' in t:
        t = t.replace('.', '').replace(',', '.')
    try:
        return float(t)
    except ValueError:
        return None


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('pasta')
    p.add_argument('--ramo', required=True)
    p.add_argument('--exigir')
    p.add_argument('--excluir')
    p.add_argument('--misto')
    p.add_argument('--com-material', action='store_true')
    p.add_argument('--uf', help='Estado da rodada: marca o objeto que cita outro estado, para o modelo principal conferir o local de execução.')
    p.add_argument('--hoje', default=dt.date.today().isoformat())
    p.add_argument('--piso', type=float, default=50000)
    a = p.parse_args()
    topico = re.compile(a.ramo)
    exigir, excluir, misto = (re.compile(x) if x else None for x in (a.exigir, a.excluir, a.misto))
    ufs_rodada = [u.strip().upper() for u in (a.uf or '').split(',') if u.strip()]
    hoje = dt.date.fromisoformat(a.hoje)
    limite = hoje.replace(year=hoje.year + 1).isoformat() if (hoje.month, hoje.day) != (2, 29) else hoje.replace(year=hoje.year + 1, day=28).isoformat()
    hoje = hoje.isoformat()

    ajustes = {}
    arq_aj = os.path.join(a.pasta, 'oportunidades-ajustes.json')
    if os.path.exists(arq_aj):
        with open(arq_aj, encoding='utf-8') as f:
            ajustes = json.load(f)

    brutos = []
    with open(os.path.join(a.pasta, 'oportunidades-bruto.jsonl'), encoding='utf-8') as f:
        for linha in f:
            if linha.strip():
                r = json.loads(linha)
                r['valor'] = numero(r.get('valor'))
                m = re.match(r'^(.*?)\s*\((\d{14})\)\s*$', r.get('orgao') or '')   # "ÓRGÃO (CNPJ)" como vem na busca
                if m:
                    r['orgao'] = m.group(1)
                    r.setdefault('cnpj_orgao', m.group(2))
                brutos.append(r)
    unicos = {}
    for r in brutos:
        chave = r.get('controle_pncp') or r.get('link')
        if chave in unicos:
            continue
        n = norm(r.get('objeto'))
        do_ramo = bool(topico.search(n) and (not exigir or exigir.search(n)) and not (excluir and excluir.search(n)))
        classe = None
        if do_ramo:
            classe = 'material' if (MATERIAL.search(n[:160]) and not a.com_material) else 'misto' if (misto and misto.search(n)) else 'ramo'
        motivo = None
        aj = ajustes.get(r.get('controle_pncp') or '')
        if aj and aj.get('tipo') in ('ramo', 'misto', 'fora'):
            classe, motivo = aj['tipo'], aj.get('motivo')
        sit = norm(r.get('situacao'))
        if re.search(r'revog|cancel|anul|rescind|suspens', sit or ''):   # a busca "vigente" também devolve registro revogado ou cancelado
            classe, motivo = 'fora', f"Consta como {(r.get('situacao') or '').strip().lower()} no portal."
        if aj and 'valor' in aj:      # valor do portal que não é o do contrato (ex.: teto de um credenciamento repetido em cada contrato)
            r = dict(r, valor=numero(aj['valor']))
        if aj and aj.get('nota'):     # aviso curto que aparece na linha do relatório
            r = dict(r, nota=aj['nota'])
        m_uf = re.search(r'[/\-]\s?([A-Z]{2})\s*$', r.get('local') or '')
        uf = m_uf.group(1) if m_uf and m_uf.group(1) in UFS else (r.get('uf_busca') or (ufs_rodada[0] if len(ufs_rodada) == 1 else None))
        if ufs_rodada and uf and uf not in ufs_rodada:
            continue  # órgão de estado fora da rodada
        outra = sorted({m for m in re.findall(r'[/(]\s?([A-Z]{2})\b|[A-ZÀ-Ý]{3,}\s?-\s?([A-Z]{2})\b', r.get('objeto') or '') for m in m if m in UFS and m != uf}) if ufs_rodada else []
        unicos[chave] = dict(r, uf=uf, ramo=classe in ('ramo', 'misto'), classe=classe, **({'motivo': motivo} if motivo else {}), **({'outra_uf': outra} if outra else {}))
    registros = list(unicos.values())
    vencendo = sorted((r for r in registros if r['tipo'] == 'contrato' and r['ramo'] and ((r.get('valor') or 0) >= a.piso or r.get('nota'))
                       and r.get('vigencia_fim') and hoje <= r['vigencia_fim'] <= limite), key=lambda r: r['vigencia_fim'])
    atas = sorted((r for r in registros if r['tipo'] == 'ata' and r['ramo'] and (r.get('vigencia_fim') or '') >= hoje),
                  key=lambda r: (r.get('valor') is None, -(r.get('valor') or 0), r['vigencia_fim']))

    def soma(lista, classe):
        sel = [r for r in lista if r['classe'] == classe]
        return dict(linhas=len(sel), valor=round(sum(r.get('valor') or 0 for r in sel), 2))
    resumo = {
        'brutos_por_busca_e_tipo': {f'{t} | {b}': n for (t, b), n in sorted(Counter((r['tipo'], r.get('busca')) for r in brutos).items())},
        'brutos_total': len(brutos), 'unicos_total': len(registros),
        'por_classe': {f'{t} | {c}': n for (t, c), n in sorted(Counter((r['tipo'], r['classe'] or 'fora do ramo') for r in registros).items())},
        'contratos_vencendo': {'linhas': len(vencendo), 'ramo': soma(vencendo, 'ramo'), 'misto': soma(vencendo, 'misto')},
        'contratos_vencendo_por_uf': {u: n for u, n in sorted(Counter(r.get('uf') or '?' for r in vencendo).items())},
        'contratos_vencendo_do_ramo_por_uf': {u: dict(linhas=len(sel), valor=round(sum(r.get('valor') or 0 for r in sel), 2))
                                              for u in sorted({r.get('uf') or '?' for r in vencendo})
                                              for sel in [[r for r in vencendo if (r.get('uf') or '?') == u and r['classe'] == 'ramo']]},
        'atas': {'linhas': len(atas), 'ramo': soma(atas, 'ramo'), 'misto': soma(atas, 'misto')},
        'citam_outro_estado_e_seguem_na_lista': [dict(controle_pncp=r.get('controle_pncp'), estados=r['outra_uf'], valor=r.get('valor'), objeto=(r.get('objeto') or '')[-160:])
                                                 for r in vencendo + atas if r.get('outra_uf')],
        'tirados_a_mao': [dict(controle_pncp=r.get('controle_pncp'), motivo=r.get('motivo')) for r in registros if r['classe'] == 'fora'],
        'criterios': {'ramo': a.ramo, 'exigir': a.exigir, 'excluir': a.excluir, 'misto': a.misto, 'com_material': a.com_material,
                      'uf': a.uf, 'piso': a.piso, 'janela': f'{hoje} a {limite}'},
    }
    with open(os.path.join(a.pasta, 'oportunidades.json'), 'w', encoding='utf-8') as f:
        json.dump({'data_referencia': hoje, 'resumo': resumo, 'contratos_vencendo': vencendo, 'atas': atas, 'registros_unicos': registros}, f, ensure_ascii=False, indent=1)
    print(json.dumps(resumo, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
