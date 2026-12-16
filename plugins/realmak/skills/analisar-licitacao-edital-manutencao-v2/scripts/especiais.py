"""Rotinas opcionais. Todas as hipóteses e eventos são fornecidos pelo analista."""
from datetime import date
from decimal import Decimal as D
from collections import defaultdict
from math import ceil, floor
import random

def caixa_datado(eventos,taxa_anual=0):
    """Eventos [AAAA-MM-DD, descrição, valor assinado, fonte]. Consolida no fim de cada dia."""
    if not eventos or taxa_anual<=-1:raise ValueError('Eventos ou taxa inválidos')
    grupos=defaultdict(lambda:D('0'))
    for quando,nome,valor,fonte in eventos:
        x=D(str(valor))
        if not x.is_finite() or not fonte or not nome:raise ValueError('Evento incompleto')
        grupos[date.fromisoformat(quando)]+=x
    saldo=D('0');minimo=D('0');pico=None;vpl=0;linhas=[]
    for t in sorted(grupos):
        saldo+=grupos[t]
        vpl+=float(grupos[t])/(1+taxa_anual)**((t-min(grupos)).days/365)
        if saldo<minimo:minimo=saldo;pico=str(t)
        linhas.append([str(t),float(grupos[t]),float(saldo)])
    return dict(giro=float(-minimo),pico=pico,vpl=vpl,fluxo=linhas)

def piso_faixas(custo,meta,faixas):
    """[limite inferior inclusivo, superior exclusivo, incidência, dedução em R$, fonte].
    Intervalos mensais consecutivos. Recalcula centavos em cada faixa, inclusive saltos."""
    if custo<0 or not 0<=meta<1:raise ValueError('Custo ou margem inválidos')
    anterior=0;opcoes=[]
    for a,b,t,d,f in faixas:
        if not f or a!=anterior or b<=a or t<0 or d<0:raise ValueError('Faixas inconsistentes')
        anterior=b
        if t+meta>=1:raise ValueError('Requer análise de incidência específica')
        p=ceil(max(a,(custo-d)/(1-t-meta),custo/(1-meta))*100-1e-7)/100
        if p<b and p-custo-max(0,p*t-d)>=p*meta-1e-8:opcoes.append(p)
    return min(opcoes,default=None)

def exposicao_sla(base,amostras,n,semente):
    """Reamostra blocos completos de chamados históricos já alinhados ao calendário-alvo."""
    from operacao import capacidade
    if n<1 or not amostras:raise ValueError('Faltam janelas históricas')
    rng=random.Random(semente);falhas=0;perdas=[]
    for _ in range(n):
        eventos=rng.choice(amostras)
        q,agenda,ok,_=capacidade(dict(base,chamados=eventos))
        ids={x[0] for x in eventos}
        atrasos=sum(x[0] in ids and x[5]!='OK' for x in agenda)
        falhas+=atrasos>0;perdas.append(atrasos)
    return {'janelas_com_atraso':falhas/n,'atrasos_medios':sum(perdas)/n,'n':n,'semente':semente}

def carteira(lotes,equipe_comum,recursos_comuns):
    """Reúne obrigações de lotes simultâneos na mesma agenda. Equipe comum informada uma vez."""
    from operacao import capacidade
    if not lotes:raise ValueError('Carteira vazia')
    base=dict(lotes[0],equipe=equipe_comum,ativos=[],chamados=[])
    for i,d in enumerate(lotes):
        if any(d[k]!=base[k] for k in ['inicio','dias','semana','feriados']):raise ValueError('Harmonize janelas de execução')
        for k in ['ativos','chamados']:
            base[k].extend([[str(i+1)+'/'+x[0],*x[1:]] for x in d[k]])
    q,agenda,ok,_=capacidade(base)
    for recurso,simultaneos,disponiveis,fonte in recursos_comuns:
        if not fonte or min(simultaneos,disponiveis)<0:raise ValueError(recurso)
        ok=ok and simultaneos<=disponiveis
    return q,agenda,ok
