from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from xml.sax.saxutils import escape

def fmt(x):return f'{x:,.2f}'.translate(str.maketrans(',.','.,'))
def real(x):return 'R$ '+fmt(x)
def pct(x):return fmt(x*100)+'%'
def gerar(r,out):
    d=r['dados'];b=r['cen'][1]
    navy='#102F46';teal='#096C66'
    def pagina(canvas,doc):
        canvas.saveState()
        canvas.setFillColor(HexColor(navy));canvas.rect(0,790,596,52,fill=1,stroke=0)
        canvas.setFillColorRGB(1,1,1);canvas.setFont('Helvetica-Bold',10)
        canvas.drawString(42,811,titulo);canvas.drawRightString(552,811,'v2.0   /   '+r['rev'])
        canvas.setFillColor(HexColor(teal));canvas.drawString(42,28,rodape);canvas.drawRightString(552,28,str(doc.page))
        canvas.restoreState()
    def p(t,size=10,color=navy,bold=False):
        return Paragraph(escape(str(t)),ParagraphStyle('texto',fontName='Helvetica-Bold' if bold else 'Helvetica',fontSize=size,textColor=HexColor(color),leading=size*1.32,spaceAfter=5))
    def h(t):story.extend([Spacer(1,10),p(t,14,teal,True)])
    def tab(head,rows,widths):
        data=[[p(x,9,'#FFFFFF',True) for x in head]]+[[p(x,9) for x in row] for row in rows]
        t=Table(data,colWidths=[510*i/sum(widths) for i in widths],repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),HexColor(teal)),('ROWBACKGROUNDS',(0,1),(-1,-1),[HexColor('#EFF4F7'),HexColor('#FAFBFC')]),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),6)]))
        story.append(t)
    def salvar(nome):
        SimpleDocTemplate(str(out/nome),pagesize=A4,leftMargin=42,rightMargin=42,topMargin=78,bottomMargin=56,title=titulo).build(story,onFirstPage=pagina,onLaterPages=pagina)
    titulo='MANUTENÇÃO    /    PARECER EXECUTIVO';rodape='USO INTERNO    •    Engenharia e viabilidade'
    story=[p(d['processo'],20,navy,True),p(r['parecer'],16,teal,True),p('Início '+d['inicio']+'   |   Vigência de '+str(d['meses'])+' meses   |   '+d['proponente'])]
    h('01   Decisão de preço e financiamento')
    tab(['Indicador','Valor','Critério'],[
    ['Lance mensal',real(d['lance']),'Teto de '+real(d['teto'])],
    ['Preço de equilíbrio',real(b['equilibrio']),'Resultado operacional igual a zero'],
    ['Piso econômico',real(b['piso']),'Meta de '+pct(d['margem'])+' e desconto máximo de '+pct(b['desconto'])],
    ['Lucro mensal',real(b['lucro']),'Margem de '+pct(b['margem'])],
    ['Capital de giro',real(b['giro']),'Disponível '+real(d['caixa'])+' / déficit '+real(max(0,b['giro']-d['caixa']))],
    ['Valor global',real(b['global_bruto']),'Resultado na vigência de '+real(b['lucro']*d['meses'])]],[30,23,47])
    h('02   Cenários com equipe fixa')
    tab(['Hipótese','Piso','Margem','Giro','Operação'],[[a['nome'],real(a['piso']),pct(a['margem']),real(a['giro']),'Coberta' if a['ok'] else 'Rever'] for a in r['cen']],[24,23,13,23,17])
    h('03   Condições para decidir')
    for x in r['pend'] or ['Conferir evidências, qualificação, disponibilidade financeira e limites de cada item.']:story.append(p(x))
    if not b['financeiro']:story.append(p('Rever preço, teto ou financiamento antes da disputa.',11,'#983D24',True))
    if not b['ok']:story.append(p('Reprogramar equipe, prazos e cobertura dos chamados.',11,'#983D24',True))
    story.append(PageBreak());h('04   Engenharia e primeiro ciclo')
    story.append(p('Janela de '+str(d['dias'])+' dias corridos. A capacidade mensal usa '+str(r['dias'])+' dias úteis em 12 meses. A agenda reserva chamados conhecidos antes das visitas.'))
    tab(['Especialidade','Demanda h/mês','Oferta h/mês','Ciclo h','Oferta h','Sem vaga'],[[k,fmt(g['mensal']),fmt(g['disp']),fmt(g['ciclo']),fmt(g['capacidade']),g['pendentes']] for k,g in b['q'].items()],[25,16,16,14,14,15])
    story.append(p('Chamados simulados: '+str(len(d['chamados']))+'. Registros com falha na agenda: '+str(sum(x[5]!='OK' for x in r['agenda']))+'. A agenda completa consta na memória de cálculo.'))
    h('05   Formação mensal e riscos')
    tab(['Grupo','Custo mensal'],[[x,real(v)] for x,v in [('Pessoal',b['mo']),('Recursos recorrentes',b['op']),('Administração',b['adm']),('Risco residual',b['risco']),('Mobilização mensalizada',b['mob']/d['meses']),('Custo antes de tributos',b['custo']),('Tributos sobre receita',b['taxa']*d['lance'])]],[65,35])
    if d['riscos']:tab(['Risco','Chance','Impacto','Controle','Fonte'],[[x,pct(y),real(z),t,f] for x,y,z,t,f in d['riscos']],[27,13,20,27,13])
    h('06   Caixa e premissas')
    story.append(p('Recebimento após '+str(d['recebimento'])+' meses. Maior déficit no mês '+str(min(b['fluxo'],key=lambda x:x[-1])[0])+'. Saída inicial de '+real(b['mob']+b['estoque'])+'. Provisões uniformes e devolução de '+real(b['estoque'])+' no último recebimento.'))
    story.append(PageBreak());h('07   Sensibilidade isolada')
    tab(['Cenário','Variação','Piso','Giro','Folga do ciclo'],[[x[0],x[1],real(x[2]),real(x[4]),fmt(x[5])+' h'] for x in r['sens']],[21,22,20,20,17])
    h('08   Requisitos e evidências')
    tab(['ID','Obrigação','Destino','Situação','Fonte'],d['requisitos'],[10,40,20,18,12])
    tab(['ID','Origem'],d['fontes'].items(),[15,85])
    h('09   Limites de interpretação')
    story.append(p('Piso = custo mensal / (1 - taxa efetiva - meta). O piso só é admissível com caixa e capacidade suficientes. A simulação de chamados usa prazos corridos e dados conhecidos. Validar o plano em campo antes de assumir compromissos.'))
    salvar('parecer.pdf')
    titulo='PROPOSTA COMERCIAL    /    MINUTA';rodape='Conferir com o modelo obrigatório antes de assinar'
    story=[p(d['processo'],19,navy,True),p(d['proponente'],13,teal,True)]
    h('Condições comerciais')
    tab(['Serviço','Meses','Preço mensal','Total'],[['Manutenção conforme objeto',d['meses'],real(d['lance']),real(b['global_bruto'])]],[34,12,26,28])
    for t in ['Identificação, CNPJ e endereço','Objeto, itens, quantidades e abrangência','Condições de fornecimento, atendimento e garantia','Validade, pagamento e reajuste','Local, data e assinatura do representante']:
        h(t);story.extend([p('[Preencher conforme o edital e o cadastro da empresa]'),Spacer(1,15)])
    salvar('proposta-minuta.pdf')
