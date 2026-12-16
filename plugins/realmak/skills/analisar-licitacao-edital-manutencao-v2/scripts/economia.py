"""Receita mensal uniforme. Valores em reais. Taxas em frações."""
from math import ceil

def preco(custo,taxa,meta=0):
    if taxa+meta>=1:raise ValueError('Tributos e margem esgotam a receita')
    return ceil((custo/(1-taxa-meta))*100-1e-7)/100

def calcular(d,pecas=1,atraso=0,lance=None):
    n=d['meses']
    p=d['lance'] if lance is None else lance
    taxa=sum(x[1] for x in d['tributos'])
    mo=sum(num*(sal*(1+sum(x[2] for x in d['encargos'] if x[0]==cargo))+ben) for cargo,num,j,prod,sal,ben,*_ in d['equipe'])
    valores={'ano':0,'mês':0,'início':0,'caução':0}
    for nome,tipo,q,u,periodo,f in d['itens']:
        valores[periodo]+=q*u*(pecas if tipo=='peça' else 1)
    op=valores['mês']+valores['ano']/12
    mob=valores['início']
    estoque=valores['caução']
    risco=sum(x[1]*x[2] for x in d['riscos'])
    adm=(mo+op)*d['adm']
    custo=mo+op+adm+risco+mob/n
    equilibrio=preco(custo,taxa)
    piso=preco(custo,taxa,d['margem'])
    lucro=p*(1-taxa)-custo
    lag=d['recebimento']+atraso
    if lag<0:raise ValueError('Prazo de pagamento negativo')
    saldo=0
    fluxo=[]
    for i in range(n+lag+1):
        entrada=(p if i>lag else 0)+(estoque if i==n+lag else 0)
        saida=mob+estoque if i==0 else (custo-mob/n+p*taxa if i<=n else 0)
        saldo+=entrada-saida
        fluxo.append([i,entrada,saida,entrada-saida,saldo])
    giro=max(0,-min(x[-1] for x in fluxo))
    if abs(saldo-n*lucro)>.005:raise ArithmeticError('Caixa não reconcilia')
    return dict(mo=mo,op=op,mob=mob,estoque=estoque,risco=risco,adm=adm,custo=custo,taxa=taxa,
                equilibrio=equilibrio,piso=piso,lucro=lucro,margem=lucro/p,desconto=1-piso/d['teto'],
                giro=giro,fluxo=fluxo,global_bruto=p*n,financeiro=piso<=p<=d['teto'] and giro<=d['caixa']+.00001)

def sensibilidade(d):
    from operacao import capacidade
    linhas=[]
    for nome,corr,pecas,prod,lag,f in d['cenarios']:
        for eixo,a,b,c,t in [('Peças',1,pecas,1,0),('Corretivas',corr,1,1,0),('Produtividade',1,1,prod,0),('Recebimento',1,1,1,lag)]:
            if (a,b,c,t)==(1,1,1,0):continue
            k=calcular(d,b,t)
            q,_,ok,_=capacidade(d,c,a)
            linhas.append([nome,eixo,k['piso'],k['margem'],k['giro'],min(x['livre'] for x in q.values()),'OK' if ok else 'REVER',f])
    return linhas
