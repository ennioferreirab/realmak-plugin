from pathlib import Path
import unittest, sys, json
from jsonschema import ValidationError
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'scripts'))
from executar import analisar,verificar
from economia import calcular
from operacao import capacidade
from especiais import carteira,piso_faixas,caixa_datado,exposicao_sla
class Casos(unittest.TestCase):
    def setUp(self):self.d=json.loads((root/'tests/caso.json').read_text())
    def test_base(self):
        k=calcular(self.d)
        self.assertAlmostEqual(k['custo'],19699.90)
        self.assertEqual(k['piso'],25256.29)
        self.assertAlmostEqual(k['giro'],55799.8)
        self.assertFalse(k['financeiro'])
    def test_outras_areas(self):
        for cargo in ['Elétrica','Climatização','Odontologia','Hospitalar']:
            self.assertTrue(capacidade(json.loads(json.dumps(self.d,ensure_ascii=False).replace('Clínica',cargo)))[2])
    def test_ano(self):
        for n in [1,7,12,36,60]:
            k=calcular(dict(self.d,meses=n))
            self.assertAlmostEqual(k['fluxo'][-1][-1],n*(32000*.9-12499.9-6600)-7200)
    def test_primeiro_ciclo(self):
        d=self.d;d['ativos']=[['A','S','Clínica',1000,1,1,0,0,0,1000,'F2']]
        q,ev,ok,_=capacidade(d)
        self.assertFalse(ok)
        self.assertGreater(q['Clínica']['pendentes'],700)
        self.assertLess(q['Clínica']['mensal'],q['Clínica']['disp'])
    def test_semana(self):
        self.d['chamados'][0][2]='2026-03-07T11:30'
        self.assertFalse(capacidade(self.d)[2])
    def test_grande(self):
        self.d['ativos']=[[str(i),*x[1:]] for i,x in enumerate(self.d['ativos']*80)]
        self.assertFalse(capacidade(self.d)[2])
    def test_prazo(self):
        self.assertGreater(calcular(self.d,atraso=2)['giro'],calcular(self.d)['giro'])
    def test_lance(self):
        self.assertFalse(calcular(self.d,lance=21000)['lucro']>=0)
        self.assertTrue(calcular(dict(self.d,caixa=1e6),lance=25256.29)['financeiro'])
        self.assertFalse(calcular(dict(self.d,caixa=1e6),lance=25256.28)['financeiro'])
    def test_taxa(self):
        with self.assertRaises(ValueError):analisar(dict(self.d,margem=.93))
    def test_fonte(self):
        del self.d['fontes']['F2']
        with self.assertRaises(ValueError):verificar(self.d)
    def test_duplicado(self):
        self.d['ativos']*=2
        with self.assertRaises(ValueError):verificar(self.d)
    def test_negativo(self):
        with self.assertRaises(ValidationError):verificar(dict(self.d,caixa=-1))
    def test_sem_cotacao(self):
        self.assertIn('Verificar cotação',str(verificar(dict(self.d,cotacoes=[]))))
    def test_lotes(self):
        self.assertFalse(carteira([self.d]*2,self.d['equipe'],[])[2])
        self.assertFalse(carteira([self.d],self.d['equipe'],[['Veículo',2,1,'F2']])[2])
    def test_faixas(self):self.assertEqual(piso_faixas(80,.1,[[0,100,.1,0,'a'],[100,200,.2,0,'b']]),114.29)
    def test_datado(self):self.assertEqual(caixa_datado([['2026-04-01','A',110,'F1'],['2026-03-01','B',-100,'F1']])['giro'],100)
    def test_amostras(self):self.assertEqual(exposicao_sla(self.d,[self.d['chamados']],3,3)['janelas_com_atraso'],0)
    def test_proposta(self):
        self.assertIn('pendente',analisar(dict(self.d,caixa=1e6))['parecer'])
if __name__=='__main__':unittest.main()
