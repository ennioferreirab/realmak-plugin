import argparse, json, hashlib, shutil, tempfile, os, subprocess, math
from pathlib import Path
from datetime import date
from jsonschema import Draft202012Validator
from operacao import capacidade
from economia import calcular,sensibilidade
ROOT=Path(__file__).resolve().parents[1]

def verificar(d):
    json.dumps(d,allow_nan=False)
    Draft202012Validator(json.loads((ROOT/'schemas/processo.json').read_text())).validate(d)
    for f in d['feriados']:date.fromisoformat(f)
    if d['base'] not in d['fontes']:raise ValueError('Fonte geral ausente')
    for k,linhas in d.items():
        if not isinstance(linhas,list) or k in ('semana','feriados','pendencias'):continue
        if any(x[-1] not in d['fontes'] for x in linhas):raise ValueError('Fonte ausente em '+k)
        if k in ('ativos','equipe','requisitos','chamados','cenarios','itens','tributos','riscos') and len({x[0] for x in linhas})!=len(linhas):raise ValueError('ID repetido em '+k)
    cargos={x[0] for x in d['equipe']}
    if any(x[i] not in cargos for k,i in [('ativos',2),('chamados',1),('encargos',0)] for x in d[k]):raise ValueError('Equipe sem vínculo')
    if any(x[1] not in ('peça','indireto','logística','instrumento','mobilização','estoque','outro','direto','financeiro') or x[4] not in ('ano','mês','início','caução') for x in d['itens']):raise ValueError('Tipo ou período inválido')
    if any(x[2]>16 or not x[3] for x in d['equipe']):raise ValueError('Turno inválido')
    if [x[0] for x in d['cenarios']]!=['Conservador','Provável','Otimista'] or d['cenarios'][1][1:5]!=[1,1,1,0]:raise ValueError('Revise a ordem e a base dos cenários')
    if any(x[0] not in {y[0] for y in d['requisitos']} for x in d['auditoria']):raise ValueError('Achado sem requisito')
    pend=list(d['pendencias'])
    if not d['chamados']:pend.append('SLA sem amostra de chamados')
    if any(r[3]!='Confirmado' for r in d['requisitos']):pend.append('Requisito em aberto')
    for c in cargos:
        if not any(x[0]==c for x in d['encargos']):pend.append('Verificar encargos de '+c)
    for nome,tipo,q,u,per,f in d['itens']:
        if tipo=='peça' and not any(x[0]==nome and abs((x[4]+x[5])/x[3]-u)<.005 and x[8]=='exata' for x in d['cotacoes']):pend.append('Verificar cotação de '+nome)
        if not u or not q:pend.append('Justificar custo nulo de '+nome)
    return pend

def analisar(d):
    pend=verificar(d)
    cen=[]
    for nome,corr,pecas,prod,lag,f in d['cenarios']:
        q,ev,ok,dias=capacidade(d,prod,corr)
        e=calcular(d,pecas,lag)
        cen.append(dict(nome=nome,q=q,ok=ok,**e))
        if nome=='Provável':agenda=ev
    b=cen[1]
    if not b['ok'] or not b['financeiro']:parecer='Rever proposta'
    elif pend:parecer='Análise pendente'
    elif not cen[0]['ok'] or not cen[0]['financeiro']:parecer='Participar sob condições'
    else:parecer='Participar sob revisão técnica'
    return dict(versao='2.0.0',rev=hashlib.sha256(json.dumps(d,sort_keys=True).encode()).hexdigest()[:16],dados=d,cen=cen,agenda=agenda,dias=dias,sens=sensibilidade(d),pend=pend,parecer=parecer)

def excel(arq,out):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        (p/'node_modules').symlink_to(os.environ['CODEX_PRIMARY_RUNTIME_NODE_MODULES'],target_is_directory=True)
        shutil.copy(ROOT/'scripts/excel.mjs',p)
        subprocess.run([os.environ['CODEX_PRIMARY_RUNTIME_NODE'],p/'excel.mjs',arq,out],check=True)
    from conferir import conferir
    conferir(out,json.loads(arq.read_text()))

def executar(d,out,modos):
    r=analisar(d)
    out.mkdir(parents=True,exist_ok=False)
    arq=out/'memoria.json'
    arq.write_text(json.dumps(r,ensure_ascii=False,indent=2))
    if 'html' in modos:
        s=(ROOT/'assets/painel.html').read_text().replace('/*BASE*/',json.dumps(r,ensure_ascii=False).replace('<',r'\u003c'))
        (out/'painel.html').write_text(s)
    if 'pdf' in modos:
        from relatorio import gerar
        gerar(r,out)
    if 'excel' in modos:excel(arq,out)
    (out/'SHA256.txt').write_text(''.join(hashlib.sha256(x.read_bytes()).hexdigest()+'  '+x.name+'\n' for x in sorted(out.iterdir()) if x.is_file()))
    print(r['rev'],r['parecer'],out)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('arquivo',type=Path)
    p.add_argument('saida',type=Path)
    p.add_argument('--modos',nargs='+',choices=['excel','pdf','html','calculo'],default=['excel','pdf','html'])
    a=p.parse_args()
    executar(json.loads(a.arquivo.read_text()),a.saida.resolve(),a.modos)
