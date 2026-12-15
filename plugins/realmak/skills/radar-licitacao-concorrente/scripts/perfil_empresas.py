#!/usr/bin/env python3
"""Cadastro e punições das empresas do radar, só com fontes abertas e sem chave.

Uso:
  python3 perfil_empresas.py --cnpjs 02604476000167,04768702000170 --saida PASTA

Para cada CNPJ grava em PASTA/perfis.json:
- cadastro: dados abertos da Receita (lidos no espelho público BrasilAPI) e o cadastro de
  fornecedores do Compras.gov.br (porte usado nas licitações);
- punições: procura o CNPJ, e também a raiz de 8 dígitos, nos arquivos do dia do Portal da
  Transparência: empresas inidôneas e suspensas, empresas punidas pela lei anticorrupção,
  entidades impedidas e acordos de leniência.
O que não responder vira lacuna com o motivo.

Sócios: nome completo, papel, data de entrada, faixa etária e o CPF como a Receita publica
(seis dígitos do meio; o resto vem oculto na origem). Sócio que é empresa traz o estado e os
sócios dessa empresa. O estado onde mora um sócio pessoa física não é dado aberto: fica em
lacuna. Não busque CPF completo nem endereço de pessoas em outras fontes.
"""
import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import time
import urllib.request
import zipfile

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'radar-competencias', 'scripts'))
import dados_pessoais  # noqa: E402  (regra de CPF, a mesma da radar-competencias)

UA = {'User-Agent': 'Mozilla/5.0 (radar-licitacoes)', 'Accept': '*/*'}
PT = 'https://portaldatransparencia.gov.br/download-de-dados'
CADASTROS = {
    'ceis': 'Empresas inidôneas e suspensas (CEIS)',
    'cnep': 'Empresas punidas pela lei anticorrupção (CNEP)',
    'cepim': 'Entidades sem fins lucrativos impedidas (CEPIM)',
    'acordos-leniencia': 'Acordos de leniência',
}
COLUNAS = ('CADASTRO', 'CATEGORIA DA SANÇÃO', 'DATA INÍCIO SANÇÃO', 'DATA FINAL SANÇÃO', 'ÓRGÃO SANCIONADOR', 'NÚMERO DO PROCESSO',
           'ABRAGÊNCIA DA SANÇÃO', 'VALOR DA MULTA', 'MOTIVO DO IMPEDIMENTO', 'ÓRGÃO CONCEDENTE', 'SITUAÇÃO DO ACORDO DE LENIÊNICA',
           'DATA DE INÍCIO DO ACORDO', 'DATA DE FIM DO ACORDO')


def baixar(url, tentativas=4, limite=120):
    erro = None
    for i in range(tentativas):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=limite) as r:
                return r.read()
        except Exception as e:
            erro = e
            time.sleep(2 + 3 * i)
    raise RuntimeError(f'{url}: {erro}')


def so_digitos(s):
    return re.sub(r'\D', '', s or '')


def fmt_cnpj(c):
    c = so_digitos(c).zfill(14)
    return f'{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}'


def cnpj_da_raiz(raiz):
    """CNPJ da matriz (0001) a partir da raiz de 8 dígitos, com os dígitos verificadores."""
    base = so_digitos(raiz).zfill(8) + '0001'
    for pesos in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
        r = sum(int(d) * w for d, w in zip(base, pesos)) % 11
        base += str(0 if r < 2 else 11 - r)
    return base


def nome_pessoa(n):
    return re.sub(r'\b(De|Da|Do|Dos|Das|E)\b', lambda m: m.group(1).lower(), (n or '').title()).strip()


def socio(s):
    doc = s.get('cnpj_cpf_do_socio') or ''
    tipo = {1: 'Empresa', 2: 'Pessoa física', 3: 'Estrangeiro'}.get(s.get('identificador_de_socio'), 'Não informado')
    out = dict(nome=nome_pessoa(s.get('nome_socio')), tipo=tipo, papel=s.get('qualificacao_socio'), desde=s.get('data_entrada_sociedade'),
               faixa_etaria=(s.get('faixa_etaria') or '').replace('Entre ', '') if tipo == 'Pessoa física' and s.get('faixa_etaria') else None,
               representante=nome_pessoa(s.get('nome_representante_legal')) or None, estado=None, estado_nota=None)
    m = re.fullmatch(r'\*{3}(\d{3})(\d{3})\*{2}', doc)
    if m:
        out['documento'] = f'***.{m.group(1)}.{m.group(2)}-**'
        out['estado_nota'] = 'O cadastro aberto da Receita não informa onde mora o sócio.'
    elif tipo == 'Empresa' and len(so_digitos(doc)) in (8, 14):
        c = so_digitos(doc) if len(so_digitos(doc)) == 14 else cnpj_da_raiz(doc)
        out['documento'] = fmt_cnpj(c)
        try:
            d = json.loads(baixar(f'https://brasilapi.com.br/api/cnpj/v1/{c}', tentativas=2, limite=40))
            out['estado'] = d.get('uf')
            out['estado_nota'] = f"Sede em {(d.get('municipio') or '').title()}/{d.get('uf')}."
            out['socios_da_empresa'] = [nome_pessoa(x.get('nome_socio')) for x in (d.get('qsa') or [])][:6]
            time.sleep(0.5)
        except Exception as e:
            out['estado_nota'] = f'Cadastro da empresa sócia não respondeu ({str(e)[-60:]}).'
    else:
        out['documento'] = None
    return out


def cadastro(cnpj):
    out = dict(cnpj=fmt_cnpj(cnpj), lacunas=[])
    url = f'https://brasilapi.com.br/api/cnpj/v1/{cnpj}'
    try:
        d = json.loads(baixar(url))
        ab = d.get('data_inicio_atividade') or ''
        out['receita'] = dict(
            razao_social=dados_pessoais.limpar_nome(d.get('razao_social')), nome_fantasia=dados_pessoais.limpar_nome(d.get('nome_fantasia')) or None,  # MEI traz o CPF no nome
            situacao=d.get('descricao_situacao_cadastral'), abertura=ab or None,
            idade_anos=(dt.date.today().year - int(ab[:4]) - ((dt.date.today().month, dt.date.today().day) < (int(ab[5:7]), int(ab[8:10])))) if ab else None,
            atividade_principal=d.get('cnae_fiscal_descricao'), cnae_principal=d.get('cnae_fiscal'),
            atividades_secundarias=[c.get('descricao') for c in (d.get('cnaes_secundarios') or [])][:12],
            natureza_juridica=d.get('natureza_juridica'), porte_receita=d.get('porte'),
            sede=f"{(d.get('municipio') or '').title()}/{d.get('uf')}", capital_social=d.get('capital_social'),
            socios=[socio(s) for s in (d.get('qsa') or [])],
            simples=d.get('opcao_pelo_simples'), mei=d.get('opcao_pelo_mei'),
            regime_tributario=[dict(ano=r.get('ano'), forma=r.get('forma_de_tributacao')) for r in (d.get('regime_tributario') or [])][-3:],
            fonte_url=url, fonte_nome='Dados abertos do CNPJ da Receita Federal (espelho público BrasilAPI; atualização mensal)',
            consultado_em=dt.date.today().isoformat())
    except Exception as e:
        out['lacunas'].append(dict(tema='Cadastro na Receita', motivo=str(e)[-120:], como_obter='Consultar o CNPJ no site da Receita Federal (exige confirmação humana).'))
    url = f'https://dadosabertos.compras.gov.br/modulo-fornecedor/1_consultarFornecedor?cnpj={cnpj}&ativo=true'
    try:
        r = (json.loads(baixar(url)).get('resultado') or [])
        if r:
            f = r[0]
            out['fornecedor_federal'] = dict(
                porte=f.get('porteEmpresaNome'), habilitado_a_licitar=f.get('habilitadoLicitar'), natureza_juridica=f.get('naturezaJuridicaNome'),
                fonte_url=url, fonte_nome='Compras.gov.br, dados abertos: cadastro de fornecedores do governo federal',
                consultado_em=dt.date.today().isoformat())
        else:
            out['lacunas'].append(dict(tema='Cadastro de fornecedor federal', motivo='CNPJ não apareceu como fornecedor ativo.', como_obter='Conferir no Compras.gov.br.'))
    except Exception as e:
        out['lacunas'].append(dict(tema='Cadastro de fornecedor federal', motivo=str(e)[-120:], como_obter='Repetir a consulta; o site limita a cerca de 2 por segundo.'))
    time.sleep(1.0)
    return out


def arquivo_do_dia(nome):
    """Devolve (data AAAA-MM-DD, linhas) do arquivo mais recente do cadastro."""
    html = baixar(f'{PT}/{nome}').decode('utf-8', 'replace')
    datas = sorted({a + m + d for a, m, d in re.findall(r'"ano"\s*:\s*"(\d{4})"\s*,\s*"mes"\s*:\s*"(\d{2})"\s*,\s*"dia"\s*:\s*"(\d{2})"', html)})
    if not datas:
        raise RuntimeError('página de download sem lista de arquivos')
    for data in reversed(datas[-3:]):
        try:
            z = zipfile.ZipFile(io.BytesIO(baixar(f'{PT}/{nome}/{data}', tentativas=2)))
        except Exception:
            continue
        linhas = []
        for n in z.namelist():
            if n.lower().endswith('.csv') and 'efeito' not in n.lower():
                linhas += list(csv.DictReader(io.StringIO(z.read(n).decode('latin-1')), delimiter=';'))
        return f'{data[:4]}-{data[4:6]}-{data[6:]}', linhas
    raise RuntimeError('nenhum arquivo recente abriu')


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--cnpjs', required=True)
    p.add_argument('--saida', required=True)
    a = p.parse_args()
    cnpjs = [so_digitos(c).zfill(14) for c in a.cnpjs.split(',') if so_digitos(c)]
    os.makedirs(a.saida, exist_ok=True)
    perfis = {}
    for c in cnpjs:
        print(f'Cadastro {c}...', file=sys.stderr)
        perfis[c] = cadastro(c)
        perfis[c]['punicoes'] = dict(registros=[], cadastros_conferidos=[], lacunas=[])
    for nome, rotulo in CADASTROS.items():
        print(f'Punições: {rotulo}...', file=sys.stderr)
        try:
            data, linhas = arquivo_do_dia(nome)
        except Exception as e:
            for c in cnpjs:
                perfis[c]['punicoes']['lacunas'].append(dict(cadastro=rotulo, motivo=str(e)[-120:], como_obter=f'Baixar o arquivo em {PT}/{nome}'))
            continue
        for c in cnpjs:
            achados = []
            for l in linhas:
                campos = ' '.join(so_digitos(v) for k, v in l.items() if k and ('CNPJ' in k.upper()) and v)
                if c in campos or re.search(r'(^| )' + c[:8], campos):
                    achados.append({k: v for k, v in l.items() if k in COLUNAS and v} | dict(cadastro=rotulo, mesma_raiz_outro_cnpj=c not in campos))
            perfis[c]['punicoes']['registros'] += achados
            perfis[c]['punicoes']['cadastros_conferidos'].append(dict(cadastro=rotulo, data_da_base=data, fonte_url=f'{PT}/{nome}', registros=len(achados)))
    for c in cnpjs:
        pu = perfis[c]['punicoes']
        pu['situacao'] = 'ha' if pu['registros'] else ('nenhuma' if len(pu['cadastros_conferidos']) == len(CADASTROS) else 'nao_verificado')
        pu['fora_da_conferencia'] = 'Punições aplicadas por estados e municípios que não foram enviadas ao cadastro federal, lista de inidôneos do TCU e condenações por improbidade (CNJ) não entram: exigem consulta manual.'
    arq = os.path.join(a.saida, 'perfis.json')
    with open(arq, 'w', encoding='utf-8') as f:
        json.dump(dict(gerado_em=dt.date.today().isoformat(), perfis=perfis), f, ensure_ascii=False, indent=1)
    print(json.dumps({c: dict(nome=(v.get('receita') or {}).get('razao_social'), abertura=(v.get('receita') or {}).get('abertura'),
                              porte=(v.get('fornecedor_federal') or {}).get('porte'), punicoes=v['punicoes']['situacao'],
                              lacunas=len(v['lacunas']) + len(v['punicoes']['lacunas'])) for c, v in perfis.items()}, ensure_ascii=False, indent=1))
    print(arq)


if __name__ == '__main__':
    main()
