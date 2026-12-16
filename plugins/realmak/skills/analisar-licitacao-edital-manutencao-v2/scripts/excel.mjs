import {Workbook, SpreadsheetFile} from '@oai/artifact-tool';
import fs from 'node:fs';
const [arquivo,pasta]=process.argv.slice(2), r=JSON.parse(fs.readFileSync(arquivo)),d=r.dados,b=r.cen[1],w=Workbook.create(),sheets={};
const col=i=>String.fromCharCode(65+i),money='#,##0.00;[Red](#,##0.00);0.00',pct='0.00%;[Red](0.00%);0.00%',last=a=>Math.max(a.length,1)+4;
const sheetsNames='Resumo Proposta Premissas Fontes Requisitos Inventario Equipe Encargos Capacidade Agenda SLA Cotacoes Recursos Tributos Riscos Custos Preco Caixa Cenarios Sensibilidade Lances Exequibilidade Auditoria Controle'.split(' ');
for(const name of sheetsNames)sheets[name]=w.worksheets.add(name);
function tab(name,sub,heads,rows,edit='',pc='',num='',widths=[],forms=''){
 const s=sheets[name], end=col(heads.length-1),n=last(rows);
 s.showGridLines=false;
 function band(i,t,bg,color,h,size){
  const x=s.getRange('A'+i+':'+end+i);x.merge();s.getRange('A'+i).values=[[t]];
  x.format={fill:bg,font:{bold:true,color,size},rowHeight:h,verticalAlignment:'center',wrapText:true};
 }
 band(1,'  '+String(sheetsNames.indexOf(name)+1).padStart(2,'0')+'    /    '+name.toUpperCase()+'     •     MANUTENÇÃO   2.0','#112D43','#FFFFFF',31,14);
 band(2,sub,'#DBEFEA','#124F4E',38,10);
 band(3,'Base '+r.rev+'    |    '+d.processo,'#F1F5F9','#395470',26,10);
 let header=s.getRange('A4:'+end+'4');header.values=[heads];header.format={fill:'#116B69',font:{bold:true,color:'#FFFFFF'},wrapText:true,rowHeight:34,verticalAlignment:'center'};
 if(!rows.length)rows=[['Sem registros',...heads.slice(1).map(()=>null)]];
 const area=s.getRange('A5:'+end+n);area.format={fill:'#F2F6FA',font:{color:'#193349'},rowHeight:33,verticalAlignment:'center',wrapText:true};
 for(let j=0;j<heads.length;j++){
  const c=col(j),x=s.getRange(c+'5:'+c+n);
  s.getRange(c+'4').format.columnWidth=widths[j]||(j===0?29:18);
  if(edit.includes(c)){x.format.fill='#FFF1BE';x.format.font.color='#144CA0'}
  if(pc.includes(c))x.setNumberFormat(pct);else if(num.includes(c))x.setNumberFormat(money);
  const data=rows.map(row=>[row[j]??null]);
  if(forms.includes(c)&&data.every(([v])=>typeof v==='string'&&v.startsWith('=')))x.formulas=data;
  else x.values=data.map(([v])=>[typeof v==='string'&&/^[=+@-]/.test(v)?"'"+v:v]);
 }
 s.freezePanes.freezeRows(4);
 return s;
}
function calc(name,sub,rows,pc=[]){
 const s=tab(name,sub,['Indicador','Resultado','Origem ou critério'],rows,'','','B',[38,24,60],'B');
 for(const i of pc)s.getRange('B'+i).setNumberFormat(pct);
 return s
}
const info='Amarelo = entrada. Para alterar estrutura, prazo ou agenda, atualize o JSON e gere outra revisão.';
const P=i=>'Premissas!$B$'+i, C=i=>'Custos!$B$'+i, V=i=>'Preco!$B$'+i;
const total=(sheet,c,a)=>'SUM('+sheet+'!'+c+'5:'+c+last(a)+')';
tab('Premissas',info,['Parâmetro','Valor','Unidade','Evidência'],[
 ['Vigência',d.meses,'meses'],['Teto',d.teto,'R$/mês'],['Lance',d.lance,'R$/mês'],['Meta',d.margem,'lucro / receita'],['Administração',d.adm,'MO + operação'],['Recebimento',d.recebimento,'meses'],['Disponível',d.caixa,'R$'],['Primeiro ciclo',d.dias,'dias corridos'],['Dias úteis',r.dias,'ano móvel'],['Início',d.inicio,'data'],['Proponente',d.proponente,'cadastro']].map(x=>[...x,d.base]),'','','',[30,37,24,20]);
const pre=sheets.Premissas;for(const a of ['B6:B9','B11'])pre.getRange(a).format.fill='#FFF1BE';
pre.getRange('B8:B9').setNumberFormat(pct);pre.getRange('B6:B7').setNumberFormat(money);
pre.getRange('B6:B7').dataValidation={rule:{type:'decimal',operator:'greaterThan',formula1:0}};
tab('Fontes','Use o identificador para chegar à versão, página, URL ou intervalo.',['ID','Documento e localização'],Object.entries(d.fontes),'','','',[20,108]);
tab('Requisitos','Rastreio das obrigações do lote.',['ID','Obrigação','Destino','Estado','Fonte'],d.requisitos,'','','',[17,56,24,22,15]);
tab('Inventario','Tempo em horas por visita. Extra inclui apenas tempos não descontados da jornada.',['Ativo','Local','Perfil','Qtd.','Visitas / ano','Tempo','Extra','Falhas / ano','h / falha','1º ciclo • qtd.','Fonte','h prev. / ano','h corr. / ano','h ciclo prev.'],d.ativos.map((a,i)=>{let j=i+5;return [...a,'=D'+j+'*E'+j+'*(F'+j+'+G'+j+')','=D'+j+'*H'+j+'*I'+j,'=J'+j+'*(F'+j+'+G'+j+')']}),'DEFGHIJ','','FGHILMN',[],'LMN');
tab('Encargos','Taxas equivalentes sobre salário. Documente bases e incidências na fonte.',['Perfil','Parcela','Taxa','Fonte'],d.encargos,'C','C','',[28,50,18,18]);
const sumif=(sheet,key,a,c)=>'SUMIF('+sheet+'!$A$5:$A$'+last(a)+','+key+','+sheet+'!$'+c+'$5:$'+c+'$'+last(a)+')';
tab('Equipe','Benefícios mensais por pessoa. Capacidade anual líquida dividida por 12.',['Perfil','Pessoas','h / dia','Produtividade','Salário','Benefícios','Mínimo','Fonte','Encargos','R$ / mês','h / mês'],d.equipe.map((x,i)=>{let j=i+5;return [...x,'='+sumif('Encargos','A'+j,d.encargos,'C'),'=B'+j+'*(E'+j+'*(1+I'+j+')+F'+j+')','=B'+j+'*C'+j+'*D'+j+'*'+P(13)+'/12']}),'BCDEF','DI','EFJK',[],'IJK');
tab('Capacidade','Ciclo e agenda são resultados da simulação da revisão indicada. Reprocesse após editar premissas operacionais.',['Perfil','Demanda h/mês','Oferta h/mês','FTE mensal','Ciclo h','Oferta ciclo h','Folga h','FTE ciclo','Sem vaga','Mensal'],d.equipe.map(([cargo],i)=>{let j=i+5,g=b.q[cargo],s=c=>'SUMIF(Inventario!C5:C'+last(d.ativos)+',A'+j+',Inventario!'+c+'5:'+c+last(d.ativos)+')';return [cargo,'=('+s('L')+'+'+s('M')+')/12','=Equipe!K'+j,'=IF(C'+j+'>0,B'+j+'*Equipe!B'+j+'/C'+j+',0)',g.ciclo,g.capacidade,'=F'+j+'-E'+j,g.fte,g.pendentes,'=IF(AND(C'+j+'>=B'+j+',Equipe!B'+j+'>=Equipe!G'+j+'),"OK","REVER")']}),'','','BCDEFGH',[],'BCDGJ');
tab('Agenda','Chamados primeiro. Nas OS, início significa chegada. Nas visitas, início do bloco reservado.',['ID','Perfil','Pessoa','Início','Fim','Situação','Fonte'],r.agenda,'','','',[22,24,14,26,26,16,15]);
tab('SLA','Prazos corridos em horas a partir da abertura.',['OS','Perfil','Abertura','Execução h','Ida h','Resposta h','Solução h','Fonte'],d.chamados,'','','DEFG',[20,23,26]);
tab('Cotacoes','O total da embalagem inclui o frete informado. Compare com a unidade de Recursos.',['Item','Fornecedor','Unidade','Qtd.','Preço','Frete','Data','URL','Correspondência','Fonte','Unitário'],d.cotacoes.map((x,i)=>[...x,'=(E'+(5+i)+'+F'+(5+i)+')/D'+(5+i)]),'DEF','','EFK',[29,32,16,14,16,16,18,45,23,16,17],'K');
tab('Recursos','Ano = provisão mensal. Início = desembolso único. Caução = saída recuperada no encerramento.',['Item','Classe','Qtd.','Preço unit.','Período','Fonte','Mês','Início','Caução','Vigência'],d.itens.map((x,i)=>{const j=i+5,k=d.cotacoes.findIndex(z=>z[0]===x[0]&&z[8]==='exata'&&Math.abs((z[4]+z[5])/z[3]-x[3])<.005);return [...x.slice(0,3),k<0?'='+x[3]:'=Cotacoes!K'+(k+5),...x.slice(4),'=C'+j+'*D'+j+'*IF(E'+j+'="mês",1,IF(E'+j+'="ano",1/12,0))','=IF(E'+j+'="início",C'+j+'*D'+j+',0)','=IF(E'+j+'="caução",C'+j+'*D'+j+',0)','=G'+j+'*'+P(5)+'+H'+j]}),'C','','DGHIJ',[32,21],'DGHIJ');
tab('Tributos','Incidências efetivas sobre faturamento. Identifique período, regime e base.',['Incidência','Taxa','Fonte'],d.tributos,'B','B','',[52,24,24]);
tab('Riscos','Exposição mensal líquida de mitigação. Evite duplicidade com as despesas.',['Risco','Probabilidade','Impacto','Tratamento','Fonte','Reserva'],d.riscos.map((x,i)=>[...x,'=B'+(i+5)+'*C'+(i+5)]),'BC','B','CF',[32,20,17,45,15,18],'F');
calc('Custos','Custo mensal antes de tributos sobre receita e lucro.',[
 ['Pessoal','='+total('Equipe','J',d.equipe),'Quadro com encargos e benefícios'],['Operação','='+total('Recursos','G',d.itens),'Inclui itens cotados'],['Administração','=(B5+B6)*'+P(9),'Base de rateio definida em Premissas'],['Risco','='+total('Riscos','F',d.riscos),'Valor esperado mensal'],['Mobilização integral','='+total('Recursos','H',d.itens),'Saída em zero'],['Imobilização recuperável','='+total('Recursos','I',d.itens),'Devolução ao final'],['Custo mensal','=SUM(B5:B8)+B9/'+P(5),'Exclui garantia recuperável'],['Tributos','='+total('Tributos','B',d.tributos),'Incidência efetiva']],[12]);
calc('Preco','Piso econômico arredondado para cima. Confirme caixa, riscos e capacidade antes de ofertar.',[
 ['Lance','='+P(7),'Valor mensal'],['Tributos','=B5*'+C(12),'Receita × taxa'],['Lucro','=B5-B6-'+C(11),'Resultado mensal'],['Margem','=B7/B5','Resultado / receita'],['Equilíbrio','=ROUNDUP('+C(11)+'/(1-'+C(12)+'),2)','Resultado zero'],['Piso','=ROUNDUP('+C(11)+'/(1-'+C(12)+'-'+P(8)+'),2)','Margem alvo'],['Desconto máximo','=1-B10/'+P(6),'Negativo indica piso acima do teto'],['BDI equivalente','=B5/('+C(5)+'+'+C(6)+'+'+C(9)+'/'+P(5)+')-1','Base operacional, pessoal e mobilização mensalizada'],['Desconto efetivo','=1-B5/'+P(6),'Sobre teto']],[8,11,12,13]);
const cash=b.fluxo.map(([m],i)=>{let j=i+5;return [m,'=IF(A'+j+'>'+P(10)+','+V(5)+',0)+IF(A'+j+'='+P(5)+'+'+P(10)+','+C(10)+',0)','=IF(A'+j+'=0,'+C(9)+'+'+C(10)+',IF(A'+j+'<='+P(5)+','+C(11)+'-'+C(9)+'/'+P(5)+'+'+V(6)+',0))','=B'+j+'-C'+j,'=SUM(D$5:D'+j+')']});
tab('Caixa','Mês zero = implantação. Saídas recorrentes pelo regime de competência com provisões mensais.',['Mês','Entradas','Saídas','Líquido','Acumulado'],cash,'','','BCDE',[16,22,22,22,22],'BCDE');
tab('Cenarios','Resultados da revisão original. Para atualizar cenários e sensibilidade, reprocesse o caso.',['Cenário','Corretivas ×','Peças ×','Produção ×','Atraso','Fonte','Piso','Giro','Margem','Operação'],d.cenarios.map((x,i)=>{let a=r.cen[i];return [...x,a.piso,a.giro,a.margem,a.ok?'OK':'REVER']}),'','I','BCDGH');
tab('Sensibilidade','Variação isolada, com equipe fixa. Folga mínima em horas no ciclo.',['Cenário','Fator','Piso','Margem','Giro','Folga h','Operação','Fonte'],r.sens,'','D','CEF');
tab('Lances','Altere o lance em Premissas ou os descontos abaixo. A classificação financeira exige revisão operacional.',['Desconto','Oferta mensal','Receita global','Lucro mensal','Margem','Situação'],Array.from({length:21},(_,i)=>{let j=i+5;return [i/40,'='+P(6)+'*(1-A'+j+')','=B'+j+'*'+P(5),'=B'+j+'*(1-'+C(12)+')-'+C(11),'=D'+j+'/B'+j,'=IF(D'+j+'<0,"PREJUÍZO",IF(B'+j+'<'+V(10)+',"ABAIXO DA META",IF(B'+j+'>'+P(6)+',"ACIMA DO TETO","NA META")))']}),'A','AE','BCD',[18,22,22,22,18,27],'BCDEF');
const ex=['='+V(5),'='+C(5),'='+C(6),'='+C(7),'='+C(8),'='+C(9)+'/'+P(5),'='+V(6),'='+V(7)];
tab('Exequibilidade','Ano equivalente de 12 meses. Vigência considera a duração efetiva.',['Parcela','Mensal','12 meses','Vigência'],['Receita','Pessoal','Operação','Administração','Risco','Mobilização','Tributos','Resultado'].map((x,i)=>[x,ex[i],'=B'+(5+i)+'*12','=B'+(5+i)+'*'+P(5)]),'','','BCD',[34,22,22,22],'BCD');
tab('Auditoria','Uso interno. Verifique explicações alternativas antes de concluir.',['Requisito','Prova','Achado','Impacto','Alternativa','Diligência','Fonte'],d.auditoria,'','','',[17,32,36,35,38,40,14]);
const giro='MAX(0,-MIN(Caixa!E5:E'+last(cash)+'))';
const checks=[['Preço e teto',V(5)+'<='+P(6)],['Meta de margem',V(5)+'>='+V(10)],['Caixa',giro+'<='+P(11)],['Capacidade mensal','COUNTIF(Capacidade!J5:J'+last(d.equipe)+',"REVER")=0'],['Ciclo e SLA na base',b.ok?'1=1':'1=0'],['Conciliação mensal','ABS(Exequibilidade!B5-SUM(Exequibilidade!B6:B12))<0.005'],['Caixa e resultado','ABS(Caixa!E'+last(cash)+'-Exequibilidade!D12)<0.005'],['Pendências da base',r.pend.length+'=0'],['Taxas','AND('+C(12)+'>=0,'+P(8)+'>=0,'+C(12)+'+'+P(8)+'<1)']];
tab('Controle','Os controles da base referem-se à última execução do simulador.',['Teste','Estado','Notas'],checks.map(([label,x],i)=>[label,'=IF('+x+',"OK","REVER")',i===7?r.pend.join(' • '):'Ver memória e fontes']),'','','',[33,20,70],'B');
calc('Proposta',d.proponente+' • Minuta interna. Emitir cópia isolada conforme o edital.',[['Preço mensal','='+V(5),'Serviço mensal'],['Vigência','='+P(5),'Meses'],['Valor global','=B5*B6','R$ • preço mensal × vigência']]);
const dash=calc('Resumo','Uso interno   /   Edite Premissas B7 para simular um lance. Consulte Controle antes da decisão.',[
 ['Lance mensal','='+V(5),'R$ por mês'],['Margem','='+V(8),'Sobre faturamento'],['Lucro mensal','='+V(7),'Após tributos e provisões'],['Piso econômico','='+V(10),'Verifique liquidez separadamente'],['Desconto máximo','='+V(11),'Limite econômico sobre teto'],['Giro necessário','='+giro,'Maior déficit acumulado'],['Folga financeira','='+P(11)+'-B10','Disponível menos giro'],['Resultado global','=Exequibilidade!D12','Vigência total'],['Controle','=IF(COUNTIF(Controle!B5:B'+last(checks)+',"REVER")>0,"REVER","CONFERIDO")','Ver Controle, Agenda e Fontes']],[6,9]);
for(const [s,a] of [[dash,'B13'],[sheets.Controle,'B5:B'+last(checks)]]){
 const x=s.getRange(a);x.format.fill='#D6F2E7';x.conditionalFormats.add('containsText',{text:'REVER',format:{fill:'#FBDAD6',font:{color:'#922D20',bold:true}}})
}
const chart=dash.charts.add('bar',sheets.Exequibilidade.getRange('A6:B11'));chart.title='Composição mensal  •  R$';chart.setPosition('A15','C29');
const file=await SpreadsheetFile.exportXlsx(w);await file.save(pasta+'/estudo.xlsx');
