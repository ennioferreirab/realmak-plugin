"""Escreve a planilha de 14 abas: cada aba é um conjunto de células (texto, número ou fórmula) com estilo.

O valor de cada fórmula vem de `xl_calc.Calculo`, o mesmo cálculo do painel, e é gravado junto da fórmula:
quem abre o arquivo sem recalcular (prévia, Python, celular) já vê os números.
"""
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "_vendor"))
from xl_calc import Calculo  # noqa: E402
def col(i):
    s=''
    while i: i,m=divmod(i-1,26); s=chr(65+m)+s
    return s
class E:
    "célula amarela, para preencher"
    def __init__(s,v=None,f=None,lista=None): s.v,s.f,s.lista=v,f,lista
class L:
    "atalho para outra aba"
    def __init__(s,aba,t=None): s.aba,s.t=aba,t or aba
class Aba:
    def __init__(s,nome,papel,larg,tit,resp):
        s.nome,s.papel,s.larg=nome,papel,larg; s.n=len(larg); s.c={}; s.m=[]; s.dv=[]; s.graf=[]; s.alt={}
        s.junta(1,tit,'tit'); s.junta(2,resp,'resp'); s.r=4; s.congela=None; s.sel=None
    def q(s): return "'"+s.nome+"'!"
    def ref(s,c): return s.q()+re.sub(r'([A-Z]+)(\d+)',r'$\1$\2',c)
    def junta(s,r,v,st,c0=1,c1=None):
        s.c[col(c0)+str(r)]=dict(v=v,st=st,f='t'); s.m.append((r,c0,r,c1 or s.n))
    def volta(s): s.c['A3']=dict(v='← Voltar ao Resumo',st='nav',f='t',ir='Resumo Executivo')
    def cartoes(s,cs):
        "faixa de cartões: (coluna inicial, coluna final, rótulo, valor, formato, legenda)"
        for c0,c1,ro,v,f,le in cs:
            for j,(x,st) in enumerate(((ro,'cl'),(v,'cv'),(le,'cn'))):
                s.c[col(c0)+str(s.r+j)]=dict(v=x,st=st,f=f if st=='cv' else 't')
                if c1>c0: s.m.append((s.r+j,c0,s.r+j,c1))
        s.r+=4
    def secao(s,t): s.junta(s.r,t,'sec'); s.r+=1; return s.r-1
    def nota(s,t): s.junta(s.r,t,'nota'); s.r+=2
    def poe(s,r,c,v,f='t',st=''):
        k=col(c)+str(r); d=dict(st=st,f=f)
        if isinstance(v,E):
            d.update(v=v.v,st='in'); d['f']=v.f or f
            if v.lista: s.dv.append((k,v.lista))
        elif isinstance(v,L): d.update(v=v.t,st='lk',ir=v.aba)
        else: d['v']=v
        s.c[k]=d; return k
    def tab(s,head,fm,linhas,total=None,pula=1):
        """{r} linha atual, {a} primeira, {z} última linha de dados. Devolve (a,z,linha do total)."""
        if head:
            for j,h in enumerate(head,1): s.poe(s.r,j,h,'t' if fm[j-1] in 'tsl' else 'n','h')
            if s.congela is None: s.congela=s.r
            s.r+=1
        a=s.r; z=a+len(linhas)-1
        def sub(v,r): return v.replace('{r}',str(r)).replace('{a}',str(a)).replace('{z}',str(z)) if isinstance(v,str) and v[:1]=='=' else v
        for ln in linhas:
            if isinstance(ln,str): s.junta(s.r,ln,'grp'); s.r+=1; continue
            for j,v in enumerate(ln,1):
                if isinstance(v,E): v.v=sub(v.v,s.r)
                s.poe(s.r,j,sub(v,s.r),fm[j-1],'n1' if j==1 else '')
            s.r+=1
        t=None
        if total:
            t=s.r
            for j,v in enumerate(total,1): s.poe(t,j,sub(v,t),fm[j-1],'tot')
            s.r+=1
        s.r+=pula; return a,z,t
def valores(abas):
    "Valor de cada célula: fórmula calculada, ou o próprio conteúdo."
    dados={a.nome:{k:d['v'] for k,d in a.c.items() if d['v'] is not None} for a in abas}
    return Calculo(dados).todos()
NF={'2':'#,##0.00_)_);-#,##0.00_)_);"–"_)_)','R':'"R$ "#,##0.00_)_);-"R$ "#,##0.00_)_);"–"_)_)','0':'#,##0_)_)','1':'#,##0.0_)_)','p':'0.0%_)_)','p2':'0.00%_)_)','d':'dd/mm/yyyy'}
COR={'res':'#514279','pre':'#C08008','con':'#12444D','cfe':'#2F9E6A'}
NUMS='2 R 0 1 p p2 d'.split()
PX=lambda w:int(w*7+5)
_HV=dict(zip(map(chr,range(32,127)),[278,278,355,556,556,889,667,191,333,333,389,584,278,333,278,278]+[556]*10+[278,278,584,584,584,556,1015,
 667,667,722,722,667,611,778,722,278,500,667,556,833,722,778,667,778,722,667,611,722,667,944,667,667,611,278,278,278,469,556,333,
 556,556,500,556,556,278,556,556,222,222,500,222,833,556,556,556,556,333,500,278,556,500,722,500,500,500,334,260,334,584]))
def _larg(t,pt,b):
    "largura do texto em pixels, na Arial (a mesma que a planilha usa), sem fonte instalada"
    t=unicodedata.normalize('NFKD',t)
    w=sum(_HV.get(c,556) for c in t if not unicodedata.combining(c))
    return w/1000*pt*4/3*(1.07 if b else 1)
def linhas(t,px,pt,b):
    "quantas linhas o texto ocupa na largura, quebrando por palavra"
    n=0
    for par in str(t).split('\n'):
        at='';n+=1
        for w in par.split(' '):
            c=(at+' '+w).strip()
            if at and _larg(c,pt,b)*1.015>px: n+=1; at=w
            else: at=c
    return n
#       tamanho, negrito, altura mínima da linha, folga
TAM={'tit':(16,1,36,12),'resp':(12,1,28,10),'sec':(12,1,27,10),'h':(9.5,1,24,10),'nota':(9,0,20,6),'cl':(9,0,20,8),'cv':(18,1,30,4),'cn':(9,0,20,8),'nav':(9,0,24,4)}
def grava(abas,V,arq,titulo='Análise de preço e execução',autor='Realmak',estatico=False):
    import xlsxwriter
    wb=xlsxwriter.Workbook(arq,{'default_format_properties':{'font_name':'Arial','font_size':10}}); wb.set_properties(dict(title=titulo,company=autor)); wb.set_size(1600,1000); F={}
    base=dict(font_name='Arial',font_size=10,valign='vcenter',text_wrap=True,font_color='#212529')
    li=dict(bottom=1,bottom_color='#E3E6EA')
    ST={'tit':dict(bold=True,font_size=16,font_color='#FFFFFF',bg_color='#514279',indent=1),'resp':dict(bold=True,font_size=12,bg_color='#F1EFF5',font_color='#3B2F5C',indent=1),
     'sec':dict(bold=True,font_size=12,font_color='#514279',valign='bottom',align='left',indent=1),'h':dict(bold=True,font_size=9.5,font_color='#3B2F5C',bg_color='#E8E4F2',bottom=1,bottom_color='#71639E',indent=1),
     'grp':dict(bold=True,bg_color='#F7F6FA',font_color='#514279',indent=1,**li),'nota':dict(font_size=9,font_color='#5F6870',indent=1),
     'in':dict(bg_color='#FFF8E1',font_color='#1F4E9E',border=1,border_color='#E9D8A6',indent=1),'tot':dict(bold=True,bg_color='#F1EFF5',top=1,top_color='#71639E',bottom=1,bottom_color='#71639E',indent=1),
     'lk':dict(font_color='#514279',underline=1,indent=1,**li),'n1':dict(indent=1,**li),'':dict(font_color='#3A444B',indent=1,**li),'nav':dict(font_size=9,font_color='#514279',indent=1),
     'cl':dict(font_size=9,font_color='#5F6870',bg_color='#F7F6FA',align='left',indent=1,right=5,right_color='#FFFFFF',valign='bottom'),'cv':dict(font_size=18,bold=True,font_color='#3B2F5C',bg_color='#F7F6FA',align='left',indent=1,right=5,right_color='#FFFFFF'),'cn':dict(font_size=9,font_color='#5F6870',bg_color='#F7F6FA',align='left',indent=1,right=5,right_color='#FFFFFF',valign='top')}
    def fm(st,f,esq=False):
        if (st,f,esq) not in F:
            d={**base,**ST[st]}
            if st=='cv': d['num_format']={'R':'"R$ "#,##0;-"R$ "#,##0','p':'0.0%'}.get(f,f)
            elif f in NUMS: d.update(num_format=NF[f],align='right',indent=0)
            elif f=='n': d.update(align='right')
            elif f=='s': d.update(align='center',bold=True,indent=0)
            if esq and (f in NUMS or f=='n'): d.update(align='left',indent=1); d.update(num_format=NF[f].replace('_)','')) if f in NUMS else None
            F[st,f,esq]=wb.add_format(d)
        return F[st,f,esq]
    verde,amb,ver=[wb.add_format(dict(bg_color=b,font_color=c)) for b,c in (('#E6F4EC','#1E6B45'),('#FEF3DC','#7D5200'),('#FCE9EB','#A92638'))]
    neg=wb.add_format(dict(font_color='#A92638'))
    for a in abas:
        ws=wb.add_worksheet(a.nome); ws.hide_gridlines(2); ws.set_tab_color(COR[a.papel]); ws.set_paper(9); prop=a.nome=='Proposta Comercial'
        for i,w in enumerate(a.larg): ws.set_column_pixels(i,i,PX(w))
        mer={(r,c0):(r1,c1) for r,c0,r1,c1 in a.m}; alt={}; secs=[]; nums=[]
        for k,d in a.c.items():
            c,r=re.match(r'([A-Z]+)(\d+)',k).groups(); r=int(r); ci=sum((ord(x)-64)*26**i for i,x in enumerate(reversed(c)))
            st=d['st']; f=fm(st,d['f'],ci==1 and st!='cv'); v=d['v']; cv=V[a.nome].get(k)
            if st=='sec': secs.append(r)
            if (r,ci) in mer and mer[r,ci][1]>ci: ws.merge_range(r-1,ci-1,mer[r,ci][0]-1,mer[r,ci][1]-1,'',f)
            if estatico and isinstance(v,str) and v[:1]=='=': v=cv
            if d.get('ir') and not estatico: ws.write_url(r-1,ci-1,"internal:'"+d['ir']+"'!A1",f,v)
            elif v is None: ws.write_blank(r-1,ci-1,None,f)
            elif isinstance(v,str) and v[:1]=='=': ws.write_formula(r-1,ci-1,v,f,cv if cv is not None else 0)
            elif isinstance(v,str): ws.write_string(r-1,ci-1,v,f)
            else: ws.write_number(r-1,ci-1,v,f)
            if d['f'] in NUMS and st not in('h','in'): nums.append(k)
            larg=sum(PX(x) for x in (a.larg[ci-1:mer[r,ci][1]] if (r,ci) in mer else [a.larg[ci-1]]))
            pt,b,mi,fo=TAM.get(st,(10,st in('tot','grp') or d['f']=='s',21,8)); txt=str(cv) if isinstance(cv,str) else ''
            ln=linhas(txt,larg-(15 if d['f']!='s' else 8),pt,b) if txt else 1; alt[r]=max(alt.get(r,0),mi,ln*pt*1.32+fo)
        ult=max(alt)
        for r in range(1,ult+1):
            if r not in alt: alt[r]=12
        for r,h in alt.items(): ws.set_row(r-1,round(h*4/3)*.75)
        # situação por cor
        for k,d in a.c.items():
            if d['f']=='s' and d['st']!='h':
                for t,fx in (('✓',verde),('!',amb),('✕',ver)): ws.conditional_format(k,dict(type='text',criteria='begins with',value=t,format=fx))
        for q,fx in ((('Não ','passam do lance','passa do teto','Há ','dá prejuízo'),ver),(('Abaixo da','Conferir','ganha menos'),amb),(('Dá para','Preço pronto','Todos os itens','Cabem:','Depois do custo','Sim: ','dá lucro'),verde)):
            if isinstance(a.c['A2']['v'],str) and a.c['A2']['v'][:1]=='=':
                for t in q: ws.conditional_format('A2',dict(type='text',criteria='containing' if t in('passam do lance','passa do teto','dá prejuízo','ganha menos','dá lucro') else 'begins with',value=t,format=fx,stop_if_true=True))
        if nums:
            for j in range(0,len(nums),60): ws.conditional_format(nums[j],dict(type='cell',criteria='<',value=0,format=neg,multi_range=' '.join(nums[j:j+60])))
        for k,l in a.dv: ws.data_validation(k,dict(validate='list',source=l))
        ws.freeze_panes(2,0)
        if a.sel: ws.set_selection(a.sel)
        # impressão: largura de uma página e quebra entre seções
        ph,pw=(842,595) if prop else (595,842); mh,mw=94,64; ws.set_portrait() if prop else ws.set_landscape()
        ws.set_margins(left=.44,right=.44,top=.6,bottom=.7); tw=sum(PX(x) for x in a.larg)*.75; esc=min(100,int((pw-mw)/tw*91)); ws.set_print_scale(esc); cab=alt[1]+alt[2]
        util=(ph-mh)/(esc/100)*.97; q=[]; y=0 if prop else cab; ini=4 if prop else 3; sec=sorted(x for x in secs if x>=ini)
        for j,r0 in enumerate(sec):
            r1=(sec[j+1] if j+1<len(sec) else ult+1); h=sum(alt[r] for r in range(r0,r1))
            if y+h>util and y>cab*1.5: q.append(r0-1); y=0 if prop else cab
            y+=h
            while y>util: y-=util-(0 if prop else cab)
        if q: ws.set_h_pagebreaks(q)
        if prop: ws.set_header('&L&"Arial,Bold"&16&K514279Proposta comercial'); ws.print_area(3,0,max(int(re.sub(r'\D','',k)) for k,d in a.c.items() if d['st']!='nota')-1,a.n-1); ws.set_footer('&R&"Arial"&8Página &P de &N')
        else: ws.repeat_rows(0,1); ws.set_footer('&L&"Arial"&8&K5F6870&A&R&"Arial"&8&K5F6870Página &P de &N')
        for g in a.graf:
            ch=wb.add_chart({'type':g['tipo']}); n=a.nome
            def rg(x): m=re.findall(r'([A-Z]+)(\d+)',x); cc=lambda z:ord(z)-65; return [n,int(m[0][1])-1,cc(m[0][0]),int(m[1][1])-1,cc(m[1][0])]
            cor=g.get('cor'); bar=g['tipo']=='bar'; fo=lambda t=9,c='#495057',**k:dict(size=t,name='Arial',color=c,**k)
            se=dict(categories=rg(g['cat']),values=rg(g['val']),name=g['nome'],fill={'color':'#71639E'},gap=45 if bar else 35)
            if cor: se['points']=[dict(fill=dict(color=x)) for x in cor]
            else: se.update(invert_if_negative=True,invert_if_negative_color='#D0717D')
            if bar: se['data_labels']=dict(value=True,num_format=g.get('nf','#,##0'),font=fo(),position='outside_end')
            ch.add_series(se); ch.set_title(dict(name=g['nome'],name_font=fo(10.5,'#3B2F5C',bold=True),overlay=False,layout=dict(x=.02,y=.03))); ch.set_legend(dict(none=True))
            ch.set_chartarea(dict(border=dict(color='#E3E6EA'),fill=dict(color='#FFFFFF')))
            ei=dict(num_font=fo(),line=dict(color='#C9CED4'),major_tick_mark='none',minor_tick_mark='none',label_position='low')
            if bar: ch.set_x_axis(dict(visible=False,major_gridlines=dict(visible=False),**({'min':g['min']} if 'min' in g else {}))); ch.set_y_axis(dict(reverse=True,**ei))
            else: ch.set_x_axis(dict(name='Mês',name_font=fo(9,'#5F6870'),**ei)); ch.set_y_axis(dict(num_format='#,##0',num_font=fo(),line=dict(none=True),major_gridlines=dict(visible=True,line=dict(color='#ECEEF1'))))
            c0,r0=re.match(r'([A-Z]+)(\d+)',g['em']).groups(); c0=ord(c0)-65; r0=int(r0); r1=g['ate']
            ch.set_size(dict(width=sum(PX(x) for x in a.larg[c0:])-14,height=int(sum(alt.get(r,15) for r in range(r0,r1+1))*4/3)))
            ws.insert_chart(g['em'],ch,dict(x_offset=14,y_offset=0,object_position=1))
    wb.worksheets()[0].activate(); wb.close()
