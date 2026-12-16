"""Ensaio de integração offline do caso sintético."""
from pathlib import Path
from playwright.sync_api import sync_playwright
import sys, json, fitz
p=Path(sys.argv[1]).resolve()
r=json.loads((p/'memoria.json').read_text())
assert not json.loads((p/'validacao.json').read_text())['divergencias']
doc=fitz.open(p/'parecer.pdf')
assert len(doc)>=3 and '55.799,80' in doc[0].get_text() and '25.256,29' in doc[0].get_text()
assert '25.256,29' not in fitz.open(p/'proposta-minuta.pdf')[0].get_text()
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox'])
    page=browser.new_page(viewport={'width':1120,'height':880})
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.set_content((p/'painel.html').read_text())
    assert not errors,errors
    assert '55.799,80' in page.inner_text('#cards')
    assert '799,80' in page.inner_text('#status')
    page.screenshot(path='/tmp/painel-v2.png')
    page.fill('#lance','19000')
    assert 'Abaixo do piso' in page.inner_text('#status')
    page.select_option('#cenario','0')
    assert '25.531,48' in page.inner_text('#cards'),page.inner_text('#cards')
    page.click('#reset')
    assert '28,44%' in page.inner_text('#cards')
    page.set_viewport_size({'width':375,'height':780})
    assert page.evaluate('document.body.scrollWidth<=375')
    assert not errors
    browser.close()
print('HTML, PDF e conferência Excel OK')
