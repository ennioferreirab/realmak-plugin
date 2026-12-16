"""Agenda discreta em minutos produtivos. Intervalos [início,fim)."""
from datetime import date, datetime, timedelta
from math import ceil

def agenda(d, prod=1, freq=1):
    inicio=date.fromisoformat(d['inicio'])
    dias=[inicio+timedelta(days=i) for i in range(d['dias'])]
    uteis=[i for i,x in enumerate(dias) if x.weekday() in d['semana'] and str(x) not in d['feriados']]
    quadro={}
    for cargo,n,j,p,_,__,minimo,fonte in d['equipe']:
        minutos=int(60*j*min(1,p*prod))
        quadro[cargo]=dict(turnos=[[[i*1440+480,i*1440+480+minutos] for i in uteis] for _ in range(n)],
                           capacidade=n*len(uteis)*minutos/60,justa=n>=minimo,
                           mensal=0,ciclo=0,reserva=0,os=0,pendentes=0,livre=0)
    def hora(m):
        return (datetime.combine(inicio,datetime.min.time())+timedelta(minutes=m)).isoformat(timespec='minutes')
    def alocar(cargo,tempo,apos=0):
        melhor=None
        for k,intervalos in enumerate(quadro[cargo]['turnos']):
            for i,(a,b) in enumerate(intervalos):
                t=max(a,apos)
                if b-t>=tempo:
                    melhor=min(melhor or (t,k,i),(t,k,i))
                    break
        if melhor is None:return None
        t,k,i=melhor
        v=quadro[cargo]['turnos'][k]
        a,b=v[i]
        v[i:i+1]=[(x,y) for x,y in [(a,t),(t+tempo,b)] if x<y]
        return t,k+1
    eventos=[]
    for id,cargo,abertura,h,ida,resp,sol,f in sorted(d['chamados'],key=lambda x:(x[2],x[5])):
        m=ceil((datetime.fromisoformat(abertura)-datetime.combine(inicio,datetime.min.time())).total_seconds()/60)
        if not 0<=m<1440*d['dias']:raise ValueError('OS fora do ciclo '+id)
        dur=ceil((h+ida)*60)
        quadro[cargo]['os']+=dur/60
        r=alocar(cargo,dur,m)
        ok=bool(r and r[0]+ida*60-m<=resp*60 and r[0]+dur-m<=sol*60)
        eventos.append([id,cargo,r[1] if r else 0,hora(r[0]+ida*60) if r else 'Sem vaga',hora(r[0]+dur) if r else '—','OK' if ok else 'FALHA',f])
    for id,local,cargo,q,freq_a,h,extra,taxa,tm,primeiro,fonte in sorted(d['ativos'],key=lambda x:-x[5]-x[6]):
        g=quadro[cargo]
        corr=q*taxa*freq*tm
        g['mensal']+=q*freq_a*(h+extra)/12+corr/12
        g['reserva']+=corr*d['dias']/365
        dur=ceil(60*(h+extra))
        g['ciclo']+=primeiro*dur/60
        for k in range(primeiro):
            r=alocar(cargo,dur)
            if not r:
                g['pendentes']+=primeiro-k
                eventos.append([id,cargo,0,'Sem vaga',str(primeiro-k)+' visitas','FALHA',fonte])
                break
            eventos.append([id,cargo,r[1],hora(r[0]),hora(r[0]+dur),'OK',fonte])
    for cargo,g in quadro.items():
        g.pop('turnos')
        g['ciclo']+=max(g['os'],g['reserva'])
        g['livre']=g['capacidade']-g['ciclo']
        g['fte']=g['ciclo']*next(e[1] for e in d['equipe'] if e[0]==cargo)/g['capacidade'] if g['capacidade'] else None
    return quadro,eventos

def capacidade(d,prod=1,freq=1):
    q,eventos=agenda(d,prod,freq)
    a=date.fromisoformat(d['inicio'])
    fim=a.replace(year=a.year+1,day=28 if a.month==2 and a.day==29 else a.day)
    dias=sum(x.weekday() in d['semana'] and str(x) not in d['feriados'] for x in (a+timedelta(days=i) for i in range((fim-a).days)))
    for cargo,n,j,p,*_ in d['equipe']:
        g=q[cargo]
        g['disp']=dias*n*j*min(1,p*prod)/12
        g['fte_mes']=n*g['mensal']/g['disp'] if g['disp'] else None
    ok=all(g['justa'] and g['livre']>=-1e-8 and g['disp']>=g['mensal'] for g in q.values()) and all(e[5]=='OK' for e in eventos)
    return q,eventos,ok,dias
