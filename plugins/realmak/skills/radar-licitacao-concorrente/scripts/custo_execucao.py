#!/usr/bin/env python3
"""Custo da execução do radar em tokens: agente principal e subagentes, por modelo.

Lê o registro da sessão do Claude Code (arquivo .jsonl da conversa) e os registros dos
subagentes (pasta <sessão>/subagents/), soma o uso de cada resposta dentro da janela de
tempo da rodada e grava PASTA/execucao.json, que o juntar_fichas.py encaixa no relatório.

Uso:
  python3 custo_execucao.py PASTA --transcript /caminho/da/sessao.jsonl --inicio 2026-12-10T04:30 [--fim 2026-12-10T08:00]

--inicio e --fim são em UTC, como no registro. Sem --fim, vale até a última linha. No relatório,
início e fim saem no horário de Brasília (troque com --fuso).
Etapas feitas por script (sem modelo) entram se existir PASTA/etapas.json:
  [{"nome": "Coleta de base (scripts)", "duracao_min": 34}]

O que conta: tokens de entrada (texto novo enviado ao modelo), de saída (o que o modelo
escreveu, raciocínio incluído), de leitura de cache (contexto reaproveitado, mais barato)
e de gravação de cache (contexto guardado para reaproveitar). Não calcula preço em dinheiro:
a tabela de preços muda e não está no registro por resposta.
Sem registro de sessão no ambiente, não rode: o relatório sai sem a seção.
"""
import argparse
import datetime as dt
import glob
import json
import os
import sys

ESFORCO = {'low': 'baixo', 'medium': 'médio', 'high': 'alto', 'xhigh': 'extra alto', 'max': 'máximo'}
CAMPOS = ('entrada', 'saida', 'cache_leitura', 'cache_escrita')


def ler(arq, ini, fim):
    """Uma entrada por resposta do modelo (o registro repete a mesma resposta em várias linhas)."""
    msgs = {}
    with open(arq, encoding='utf-8', errors='replace') as f:
        for linha in f:
            if '"usage"' not in linha:
                continue
            try:
                d = json.loads(linha)
            except ValueError:
                continue
            m = d.get('message') or {}
            u = m.get('usage')
            ts = d.get('timestamp') or ''
            if d.get('type') != 'assistant' or not u or not m.get('id') or not ts:
                continue
            if ts < ini or (fim and ts > fim):
                continue
            if (m.get('model') or '').startswith('<'):  # respostas sintéticas do próprio programa
                continue
            ant = msgs.get(m['id'])
            reg = dict(modelo=m.get('model'), ts=ts, esforco=d.get('effort') or d.get('perTurnEffort'),
                       entrada=u.get('input_tokens') or 0, saida=u.get('output_tokens') or 0,
                       cache_leitura=u.get('cache_read_input_tokens') or 0, cache_escrita=u.get('cache_creation_input_tokens') or 0)
            if not ant or reg['saida'] >= ant['saida']:
                reg['ts0'] = ant['ts0'] if ant else ts
                msgs[m['id']] = reg
    return list(msgs.values())


def somar(msgs):
    s = dict(chamadas=len(msgs), **{c: sum(m[c] for m in msgs) for c in CAMPOS})
    return s


def minutos(msgs):
    """Tempo em atividade: soma dos intervalos entre respostas, sem contar pausas acima de 15 minutos."""
    ts = sorted(dt.datetime.fromisoformat(m['ts'].replace('Z', '+00:00')) for m in msgs)
    tot = sum(min((b - a).total_seconds(), 900) for a, b in zip(ts, ts[1:]) if (b - a).total_seconds() < 900)
    return round(tot / 60, 1)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('pasta')
    p.add_argument('--transcript', required=True, help='arquivo .jsonl da sessão principal')
    p.add_argument('--inicio', required=True, help='AAAA-MM-DDTHH:MM em UTC')
    p.add_argument('--fim')
    p.add_argument('--fuso', default='America/Sao_Paulo', help='fuso em que o relatório mostra início e fim (padrão: horário de Brasília)')
    p.add_argument('--so-subagentes-com', help='texto: só entram subagentes cuja descrição contém este texto (opcional)')
    a = p.parse_args()
    if not os.path.exists(a.transcript):
        sys.exit(f'Registro da sessão não encontrado: {a.transcript}')

    agentes = []
    principal = ler(a.transcript, a.inicio, a.fim)
    if principal:
        agentes.append(dict(nome='Agente principal', papel='Agente principal', msgs=principal))
    pasta_sub = os.path.join(os.path.splitext(a.transcript)[0], 'subagents')
    for arq in sorted(glob.glob(os.path.join(pasta_sub, 'agent-*.jsonl'))):
        msgs = ler(arq, a.inicio, a.fim)
        if not msgs:
            continue
        meta = {}
        try:
            with open(arq[:-6] + '.meta.json', encoding='utf-8') as f:
                meta = json.load(f)
        except (OSError, ValueError):
            pass
        nome = meta.get('description') or os.path.basename(arq)[6:-6]
        if a.so_subagentes_com and a.so_subagentes_com.lower() not in nome.lower():
            continue
        agentes.append(dict(nome=nome, papel='Subagentes', msgs=msgs, esforco_meta=meta.get('effort')))

    if not agentes:
        sys.exit('Nenhuma resposta de modelo na janela informada.')

    linhas, por_modelo = [], {}
    for ag in agentes:
        modelos = sorted({m['modelo'] for m in ag['msgs']})
        esf = ag.get('esforco_meta') or next((m['esforco'] for m in reversed(ag['msgs']) if m.get('esforco')), None)
        linhas.append(dict(nome=ag['nome'], modelo=', '.join(modelos), esforco=ESFORCO.get(esf, esf),
                           **somar(ag['msgs']), duracao_min=minutos(ag['msgs'])))
        for m in ag['msgs']:
            pm = por_modelo.setdefault(m['modelo'], dict(papeis=set(), msgs=[]))
            pm['papeis'].add(ag['papel'])
            pm['msgs'].append(m)
    modelos = []
    for nome, pm in sorted(por_modelo.items(), key=lambda x: -somar(x[1]['msgs'])['saida']):
        papel = 'Agente principal e subagentes' if len(pm['papeis']) > 1 else sorted(pm['papeis'])[0]
        modelos.append(dict(modelo=nome, papel=papel, **somar(pm['msgs'])))
    todas = [m for ag in agentes for m in ag['msgs']]
    ini = min(m['ts0'] for m in todas)
    fim = max(m['ts'] for m in todas)
    dur = (dt.datetime.fromisoformat(fim.replace('Z', '+00:00')) - dt.datetime.fromisoformat(ini.replace('Z', '+00:00'))).total_seconds() / 60
    def local(ts):   # o registro está em UTC; o relatório mostra a hora de quem lê
        from zoneinfo import ZoneInfo
        return dt.datetime.fromisoformat(ts.replace('Z', '+00:00')).astimezone(ZoneInfo(a.fuso)).strftime('%Y-%m-%dT%H:%M')
    # agente principal primeiro; subagentes do que mais escreveu para o que menos escreveu
    linhas.sort(key=lambda l: (l['nome'] != 'Agente principal', -l['saida']))
    etapas = []
    arq_etapas = os.path.join(a.pasta, 'etapas.json')
    if os.path.exists(arq_etapas):
        with open(arq_etapas, encoding='utf-8') as f:
            etapas = json.load(f)
    saida = dict(
        nota='Contagem lida no registro da sessão: cada resposta de modelo dentro da janela da rodada, do agente principal e dos subagentes. '
             'Inclui os ajustes feitos na skill durante a rodada, quando houve. Horários de Brasília.' if a.fuso == 'America/Sao_Paulo' else
             'Contagem lida no registro da sessão: cada resposta de modelo dentro da janela da rodada, do agente principal e dos subagentes.',
        inicio=local(ini), fim=local(fim), duracao_min=round(dur),
        totais=somar(todas), modelos=modelos, agentes=linhas, etapas=etapas,
        custo_nota='Em tokens. Leitura de cache é contexto reaproveitado e custa uma fração da entrada normal; por isso o número é alto. '
                   'Preço em dinheiro não entra: depende da tabela do fornecedor na data.')
    arq = os.path.join(a.pasta, 'execucao.json')
    with open(arq, 'w', encoding='utf-8') as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    print(json.dumps(dict(arquivo=arq, inicio=saida['inicio'], fim=saida['fim'], duracao_min=saida['duracao_min'], totais=saida['totais'],
                          modelos=[(m['modelo'], m['papel'], m['chamadas']) for m in modelos], agentes=len(linhas)), ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
