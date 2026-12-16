"""Recálculo independente em diretório temporário, sem editar a entrega."""
import subprocess, tempfile, json
from pathlib import Path
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from math import isclose

def conferir(out,r):
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        subprocess.run(['soffice','-env:UserInstallation='+ (p/'perfil').as_uri(),'--headless','--convert-to','xlsx','--outdir',tmp,str(out/'estudo.xlsx')],check=True,timeout=180)
        with ZipFile(p/'estudo.xlsx') as z:
            nomes=[s.attrib['name'] for s in ET.fromstring(z.read('xl/workbook.xml')).findall('.//{*}sheet')]
            cells={}
            erros=[]
            for i,nome in enumerate(nomes,1):
                for c in ET.fromstring(z.read(f'xl/worksheets/sheet{i}.xml')).iterfind('.//{*}c'):
                    if c.find('{*}f') is None:continue
                    k=nome+'!'+c.get('r')
                    cells[k]=c.findtext('{*}v')
                    if c.get('t')=='e' or cells[k] is None:erros.append([k,cells[k]])
    b=r['cen'][1]
    for k,v in {'Resumo!B5':r['dados']['lance'],'Resumo!B6':b['margem'],'Resumo!B7':b['lucro'],'Resumo!B8':b['piso'],'Resumo!B9':b['desconto'],'Resumo!B10':b['giro'],'Resumo!B12':b['lucro']*r['dados']['meses'],'Proposta!B7':b['global_bruto'],'Custos!B11':b['custo'],'Preco!B9':b['equilibrio']}.items():
        try:ok=isclose(float(cells[k]),v,abs_tol=.000001)
        except (ValueError,KeyError,TypeError):ok=False
        if not ok:erros.append([k,cells.get(k),v])
    (out/'validacao.json').write_text(json.dumps(dict(abas=len(nomes),formulas=len(cells),divergencias=erros),ensure_ascii=False,indent=2))
    if erros:raise ValueError(erros[:10])
    (out/'estudo.xlsx.inspect.ndjson').unlink(missing_ok=True)
