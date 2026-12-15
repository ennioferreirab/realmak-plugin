#!/usr/bin/env node
// Modo Mac da skill radar-competencias: abre um Chrome SEPARADO (perfil novo e vazio), navega pela página
// pública do pregão como uma pessoa, lista as propostas, baixa só os anexos técnicos e FECHA o Chrome.
//
// Uso:
//   node modo_mac.mjs --pagina "<URL da página do pregão>" --saida PASTA [--cnpjs 000...,111...] [--so-listar]
//        [--situacoes "inabilitada,desclassificada,habilitada"] [--espera-desafio-min 15] [--chrome "/caminho/Chrome"]
//        [--depurar] [--max-empresas 12]
//
// Regras (não mudam):
//  - O perfil é uma pasta temporária nova. Nunca usa o perfil, as abas, os cookies ou as senhas de ninguém.
//    Recusa --user-data-dir e qualquer pasta de perfil conhecida.
//  - Se aparecer desafio visível (captcha), PARA e espera a pessoa resolver na janela. Não resolve, não contorna,
//    não reaproveita token. Passado o tempo, encerra e deixa o item como lacuna.
//  - Só baixa pelo clique na própria página (como uma pessoa). Nenhuma chamada direta ao site.
//  - Só guarda anexo técnico (atestado, acervo, registro no conselho, proposta, planilha, contrato). Documento
//    pessoal (identidade, CPF, carteira de motorista) nunca é baixado; se vier, é apagado e só o nome é registrado.
//  - Fecha o Chrome e apaga o perfil ao terminar, mesmo com erro ou Ctrl+C.
//  - Não roda em rotina automática: a pessoa precisa estar com o Mac ligado e ter autorizado esta execução.
//
// Primeira execução em uma página nova: use --depurar --so-listar para conferir a lista, e ajuste CONFIG abaixo.
// Escrito sem acesso ao script de teste de 15/12/2026; os textos de CONFIG vêm da descrição da página e precisam
// de conferência na primeira execução real.
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

// ---------------------------------------------------------------- configuração da página (ajuste aqui)
export const CONFIG = {
  // texto dos botões/abas que levam às propostas e aos anexos
  abaPropostas: /^\s*propostas?\s*$|participantes|licitantes/i,
  botaoAnexos: /anexos?|documentos?( da proposta)?/i,
  // anexo técnico que vale guardar (pelo nome do arquivo ou do botão)
  permitido: /habilita[cç]|qualifica[cç]|atestado|\bcat\b|acervo|crea|\bcft\b|\bcau\b|registro|capacidade|t[eé]cnic|proposta|planilha|contrato|\bart\b|\brrt\b|\btrt\b|certid[aã]o de (acervo|registro)/i,
  // documento pessoal ou sem relação: nunca baixa (vence a lista de permitidos)
  proibido: /\brg\b|cpf|\bcnh\b|identidade|carteira (de )?(motorista|nacional)|habilita[cç][aã]o (pessoal|do motorista)|comprovante de resid|t[ií]tulo de eleitor|passaporte|selfie|foto\b|certid[aã]o (de )?(nascimento|casamento)/i,
  situacoes: /inabilitad[ao]|desclassificad[ao]|habilitad[ao]|classificad[ao]|aceit[ao]|recusad[ao]|cancelad[ao]|arrematante|vencedor/i,
  desafio: { quadros: /recaptcha|hcaptcha|captcha|turnstile/i, texto: /n[aã]o sou (um )?rob[oô]|captcha|verifica[cç][aã]o de seguran[cç]a|confirme que voc[eê] [eé] humano/i },
};

const CNPJ = /\d{2}\.?\d{3}\.?\d{3}\/?\d{4}-?\d{2}/;
const PERFIS_CONHECIDOS = [/Google\/Chrome/i, /google-chrome/i, /Chromium\/?$/i, /\\Google\\Chrome\\User Data/i];

// ---------------------------------------------------------------- argumentos
function args(argv) {
  const a = { _: [] };
  for (let i = 0; i < argv.length; i++) {
    const t = argv[i];
    if (!t.startsWith('--')) { a._.push(t); continue; }
    const k = t.slice(2);
    const prox = argv[i + 1];
    if (prox === undefined || prox.startsWith('--')) a[k] = true; else { a[k] = prox; i++; }
  }
  return a;
}

const dormir = (ms) => new Promise((r) => setTimeout(r, ms));
const so = (s) => (s || '').replace(/\D/g, '');

function acharChrome(informado) {
  const candidatos = [informado, process.env.CHROME_PATH,
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/Applications/Chromium.app/Contents/MacOS/Chromium',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser'].filter(Boolean);
  return candidatos.find((c) => fs.existsSync(c));
}

// ---------------------------------------------------------------- CDP mínimo (WebSocket nativo do Node 22)
class Cdp {
  constructor(url) {
    this.prox = 1; this.pend = new Map(); this.ouvintes = [];
    this.ws = new WebSocket(url);
    this.pronto = new Promise((res, rej) => { this.ws.onopen = res; this.ws.onerror = () => rej(new Error('Não conectou ao Chrome separado.')); });
    this.ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && this.pend.has(m.id)) {
        const { res, rej } = this.pend.get(m.id); this.pend.delete(m.id);
        m.error ? rej(new Error(`${m.error.message}`)) : res(m.result);
      } else if (m.method) this.ouvintes.forEach((f) => f(m));
    };
  }
  send(method, params = {}, sessionId) {
    const id = this.prox++;
    this.ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
    return new Promise((res, rej) => { this.pend.set(id, { res, rej }); setTimeout(() => { if (this.pend.delete(id)) rej(new Error(`tempo esgotado: ${method}`)); }, 45000); });
  }
  on(f) { this.ouvintes.push(f); }
  fechar() { try { this.ws.close(); } catch { /* já fechado */ } }
}

// ---------------------------------------------------------------- Chrome separado
async function abrirChrome(chrome, headless) {
  const base = os.tmpdir();
  const perfil = fs.mkdtempSync(path.join(base, 'radar-chrome-'));
  if (!perfil.startsWith(base) || PERFIS_CONHECIDOS.some((r) => r.test(perfil))) throw new Error('Perfil recusado: precisa ser uma pasta temporária nova.');
  fs.mkdirSync(path.join(perfil, 'Default'), { recursive: true });
  fs.writeFileSync(path.join(perfil, 'Default', 'Preferences'), JSON.stringify({
    plugins: { always_open_pdf_externally: true }, download: { prompt_for_download: false }, profile: { password_manager_enabled: false },
    credentials_enable_service: false,
  }));
  const flags = [`--user-data-dir=${perfil}`, '--remote-debugging-port=0', '--no-first-run', '--no-default-browser-check', '--disable-extensions',
    '--disable-sync', '--disable-default-apps', '--password-store=basic', '--use-mock-keychain', '--window-size=1280,900',
    ...(headless ? ['--headless=new', '--no-sandbox'] : []), 'about:blank'];
  const filho = spawn(chrome, flags, { stdio: 'ignore' });
  let porta = null, caminho = null;
  for (let i = 0; i < 60 && !porta; i++) {
    await dormir(500);
    try {
      const [p, c] = fs.readFileSync(path.join(perfil, 'DevToolsActivePort'), 'utf8').trim().split('\n');
      porta = p; caminho = c;
    } catch { /* ainda subindo */ }
  }
  if (!porta) { filho.kill('SIGKILL'); throw new Error('O Chrome separado não abriu.'); }
  return { filho, perfil, url: `ws://127.0.0.1:${porta}${caminho}` };
}

async function fecharChrome(ch, cdp) {
  try { if (cdp) await Promise.race([cdp.send('Browser.close'), dormir(3000)]); } catch { /* fechando */ }
  cdp?.fechar();
  if (ch.filho.exitCode === null) {
    ch.filho.kill('SIGTERM');
    for (let i = 0; i < 10 && ch.filho.exitCode === null; i++) await dormir(300);
    if (ch.filho.exitCode === null) ch.filho.kill('SIGKILL');
  }
  await dormir(500);
  try { fs.rmSync(ch.perfil, { recursive: true, force: true }); } catch { /* sobra de arquivo em uso */ }
  return ch.filho.exitCode !== null || ch.filho.signalCode !== null;
}

// ---------------------------------------------------------------- página
function pagina(cdp, sessionId) {
  const ev = (expressao) => cdp.send('Runtime.evaluate', { expression: expressao, returnByValue: true, awaitPromise: true }, sessionId)
    .then((r) => (r.exceptionDetails ? Promise.reject(new Error(r.exceptionDetails.text)) : r.result.value));
  const clique = async (x, y) => {
    for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
      await cdp.send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1, buttons: type === 'mousePressed' ? 1 : 0 }, sessionId);
    }
  };
  // acha o menor elemento visível e clicável cujo texto casa com `regex` (dentro de `escopo`, seletor CSS opcional)
  const clicarTexto = async (regex, escopo = null, indice = 0) => {
    const alvo = await ev(`(() => {
      const re = new RegExp(${JSON.stringify(regex.source)}, ${JSON.stringify(regex.flags)});
      const raiz = ${escopo ? `document.querySelector(${JSON.stringify(escopo)})` : 'document'} || document;
      const cand = [...raiz.querySelectorAll('button, a, [role=tab], [role=button], [role=menuitem], mat-tab-header *, li, td, tr, mat-cell, mat-row, p, label, span, div')]
        .filter((e) => { const t = (e.innerText || e.getAttribute('aria-label') || e.title || '').trim(); const r = e.getBoundingClientRect();
          return t && t.length < 90 && re.test(t) && r.width > 2 && r.height > 2 && getComputedStyle(e).visibility !== 'hidden'; })
        .filter((e) => ![...e.children].some((f) => { const t = (f.innerText || '').trim(); return t && re.test(t) && f.getBoundingClientRect().width > 2; }));
      const e = cand[${indice}]; if (!e) return null;
      e.scrollIntoView({ block: 'center' }); const r = e.getBoundingClientRect();
      return { x: r.x + r.width / 2, y: r.y + r.height / 2, texto: (e.innerText || e.title || '').trim().slice(0, 80) };
    })()`);
    if (!alvo) return null;
    await clique(alvo.x, alvo.y);
    return alvo;
  };
  return { ev, clique, clicarTexto };
}

async function desafioVisivel(p) {
  return p.ev(`(() => {
    const q = ${JSON.stringify(CONFIG.desafio.quadros.source)}; const t = ${JSON.stringify(CONFIG.desafio.texto.source)};
    const quadros = [...document.querySelectorAll('iframe')].some((f) => new RegExp(q, 'i').test((f.src || '') + ' ' + (f.title || '')) && f.getBoundingClientRect().height > 30);
    return quadros || new RegExp(t, 'i').test(document.body ? document.body.innerText : '');
  })()`);
}

// Dados do quadro do desafio (domínio, tamanho e posição), para quem lê o resultado saber se era real.
async function infoDesafio(p) {
  return p.ev(`(() => {
    const q = ${JSON.stringify(CONFIG.desafio.quadros.source)};
    const quadros = [...document.querySelectorAll('iframe')].filter((f) => new RegExp(q, 'i').test((f.src || '') + ' ' + (f.title || ''))).map((f) => {
      const r = f.getBoundingClientRect(); let dominio = '';
      try { dominio = new URL(f.src).hostname; } catch { /* sem endereço */ }
      return { dominio, largura: Math.round(r.width), altura: Math.round(r.height), x: Math.round(r.x), y: Math.round(r.y), visivel: r.width > 2 && r.height > 30 };
    });
    return { pagina_dominio: location.hostname, quadros, texto_de_desafio_na_pagina: new RegExp(${JSON.stringify(CONFIG.desafio.texto.source)}, 'i').test(document.body ? document.body.innerText : '') };
  })()`);
}

async function esperarPessoa(p, minutos, log, aoDetectar) {
  if (!(await desafioVisivel(p))) return true;
  if (aoDetectar) { try { await aoDetectar(); } catch { /* o registro é só conferência */ } }
  log(`Desafio visível na janela do Chrome separado. Peça à pessoa para resolver; aguardo até ${minutos} min. Não resolvo nem contorno.`);
  const fim = Date.now() + minutos * 60000;
  while (Date.now() < fim) {
    await dormir(3000);
    if (!(await desafioVisivel(p))) { log('Desafio resolvido pela pessoa; sigo.'); await dormir(1500); return true; }
  }
  return false;
}

async function listarPropostas(p) {
  return p.ev(`(() => {
    const cn = new RegExp(${JSON.stringify(CNPJ.source)});
    const sit = new RegExp(${JSON.stringify(CONFIG.situacoes.source)}, 'i');
    const linhas = new Map();
    for (const e of document.querySelectorAll('tr, li, mat-row, [role=row], mat-expansion-panel, mat-card, .row, div')) {
      const t = (e.innerText || '').trim();
      const m = t.match(new RegExp(cn.source, 'g'));
      if (!m || new Set(m.map((x) => x.replace(/\\D/g, ''))).size !== 1 || t.length > 900) continue;
      const cnpj = m[0].replace(/\\D/g, '');
      const atual = linhas.get(cnpj);
      if (!atual || t.length < atual.texto.length) linhas.set(cnpj, { cnpj, texto: t.replace(/\\s+/g, ' ').slice(0, 400), situacao: (t.match(sit) || [null])[0] });
    }
    return [...linhas.values()];
  })()`);
}

async function esperarArquivo(pasta, antes, ms = 90000) {
  const fim = Date.now() + ms;
  while (Date.now() < fim) {
    await dormir(700);
    const agora = fs.readdirSync(pasta).filter((f) => !antes.has(f));
    if (agora.length && agora.every((f) => !f.endsWith('.crdownload'))) return agora;
  }
  return [];
}

// ---------------------------------------------------------------- principal
export async function principal(argv) {
  const a = args(argv);
  const log = (m) => { console.error(m); try { fs.appendFileSync(path.join(a.saida || '.', 'modo-mac', 'log.txt'), `${new Date().toISOString()} ${m}\n`); } catch { /* sem pasta ainda */ } };
  if (!a.pagina || !a.saida) { console.error('Uso: node modo_mac.mjs --pagina <URL> --saida <PASTA> [--cnpjs ...] [--so-listar] [--situacoes ...] [--depurar]'); return 2; }
  if (a['user-data-dir'] || a.perfil) { console.error('Recusado: este modo usa só um perfil novo e temporário.'); return 2; }
  if (!/^https:\/\//.test(a.pagina) && !(process.env.MODO_MAC_TESTE && /^http:\/\/127\.0\.0\.1[:/]/.test(a.pagina))) { console.error('A página precisa ser https.'); return 2; }
  const chrome = acharChrome(a.chrome);
  if (!chrome) { console.error('Chrome não encontrado. Informe --chrome.'); return 2; }
  const saida = path.resolve(a.saida, 'modo-mac');
  fs.mkdirSync(saida, { recursive: true });
  const desejados = String(a.cnpjs || '').split(',').map(so).filter(Boolean);
  const situacoes = String(a.situacoes || '').split(',').map((s) => s.trim().toLowerCase()).filter(Boolean);
  const maxEmpresas = Number(a['max-empresas'] || 12);
  const resultado = { pagina: a.pagina, abriu_em: new Date().toISOString(), desafio: 'nao_apareceu', propostas: [], baixados: [], ignorados: [], falhas: [], chrome_fechado: false };

  let ch = null, cdp = null;
  const encerrar = async () => { if (ch) { resultado.chrome_fechado = await fecharChrome(ch, cdp); ch = null; } };
  const sinal = async () => { await encerrar(); process.exit(130); };
  process.on('SIGINT', sinal); process.on('SIGTERM', sinal);
  try {
    ch = await abrirChrome(chrome, Boolean(process.env.MODO_MAC_SEM_JANELA));
    cdp = new Cdp(ch.url); await cdp.pronto;
    const alvo = await cdp.send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await cdp.send('Target.attachToTarget', { targetId: alvo.targetId, flatten: true });
    for (const d of ['Page', 'Runtime', 'Network']) await cdp.send(`${d}.enable`, {}, sessionId);
    const rede = fs.createWriteStream(path.join(saida, 'rede.jsonl'));
    const tipos = new Map();
    cdp.on((m) => {
      if (m.sessionId !== sessionId) return;
      if (m.method === 'Network.responseReceived' && /XHR|Fetch|Document/.test(m.params.type)) { tipos.set(m.params.requestId, 1); rede.write(JSON.stringify({ url: m.params.response.url.slice(0, 300), status: m.params.response.status, tipo: m.params.type }) + '\n'); }
    });
    const p = pagina(cdp, sessionId);
    let desafioRegistrado = false;
    const registrarDesafio = async () => {
      if (desafioRegistrado) return;
      desafioRegistrado = true;
      const info = { detectado_em: new Date().toISOString(), pagina: a.pagina, ...(await infoDesafio(p)) };
      fs.writeFileSync(path.join(saida, 'desafio.json'), JSON.stringify(info, null, 1));
      const shot = await cdp.send('Page.captureScreenshot', { format: 'png' }, sessionId);
      fs.writeFileSync(path.join(saida, 'desafio.png'), Buffer.from(shot.data, 'base64'));
      resultado.desafio_registro = { json: 'desafio.json', imagem: 'desafio.png' };
    };
    log(`Chrome separado aberto (perfil novo). Abrindo a página do pregão.`);
    await cdp.send('Page.navigate', { url: a.pagina }, sessionId);
    await dormir(5000);
    if (!(await esperarPessoa(p, Number(a['espera-desafio-min'] || 15), log, registrarDesafio))) {
      resultado.desafio = 'nao_resolvido'; resultado.falhas.push('Desafio visível não foi resolvido no prazo: item vira lacuna (link e pedido pela Lei de Acesso à Informação).');
      throw new Error('desafio_nao_resolvido');
    }
    resultado.desafio = (await desafioVisivel(p)) ? 'nao_resolvido' : (resultado.desafio === 'nao_resolvido' ? 'nao_resolvido' : 'sem_desafio_ou_resolvido_pela_pessoa');
    await p.clicarTexto(CONFIG.abaPropostas);
    await dormir(3500);
    await esperarPessoa(p, Number(a['espera-desafio-min'] || 15), log, registrarDesafio);
    let lista = await listarPropostas(p);
    resultado.propostas = lista;
    try {
      const shot = await cdp.send('Page.captureScreenshot', { format: 'png' }, sessionId);
      fs.writeFileSync(path.join(saida, 'lista.png'), Buffer.from(shot.data, 'base64'));
    } catch { /* captura é só conferência */ }
    if (a.depurar) fs.writeFileSync(path.join(saida, 'pagina.txt'), await p.ev('document.body.innerText.slice(0, 60000)'));
    fs.writeFileSync(path.join(saida, 'propostas.json'), JSON.stringify(lista, null, 1));
    log(`${lista.length} proposta(s) listada(s).`);
    if (!lista.length) resultado.falhas.push('Nenhuma proposta encontrada na página: confira CONFIG.abaPropostas com --depurar.');

    if (!a['so-listar']) {
      let alvos = lista.filter((x) => (!desejados.length || desejados.includes(x.cnpj)) && (!situacoes.length || situacoes.some((s) => (x.situacao || '').toLowerCase().startsWith(s.slice(0, 6)))));
      alvos = alvos.slice(0, maxEmpresas);
      for (const prop of alvos) {
        const pasta = path.join(saida, 'anexos', prop.cnpj);
        fs.mkdirSync(pasta, { recursive: true });
        await cdp.send('Browser.setDownloadBehavior', { behavior: 'allow', downloadPath: pasta, eventsEnabled: false });
        log(`Empresa ${prop.cnpj} (${prop.situacao || 'situação não lida'}): abrindo os anexos.`);
        const linha = await p.clicarTexto(new RegExp(prop.cnpj.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, '$1\\.?$2\\.?$3\\/?$4-?$5')));
        await dormir(1500);
        if (!linha) { resultado.falhas.push(`${prop.cnpj}: linha da proposta não encontrada para abrir.`); continue; }
        await p.clicarTexto(CONFIG.botaoAnexos);
        await dormir(2000);
        const itens = await p.ev(`(() => [...document.querySelectorAll('a, button, [role=button], mat-list-item, li')].map((e, i) => {
          const t = ((e.innerText || '') + ' ' + (e.getAttribute('download') || '') + ' ' + (e.title || '') + ' ' + ((e.getAttribute('href') || '').split('/').pop())).replace(/\\s+/g, ' ').trim();
          const r = e.getBoundingClientRect();
          return { i, nome: t.slice(0, 160), x: r.x + r.width / 2, y: r.y + r.height / 2, v: r.width > 2 && r.height > 2 };
        }).filter((o) => o.v && /\\.(pdf|jpe?g|png|docx?|xlsx?|zip|rar|7z)\\b|baixar|download|visualizar|anexo/i.test(o.nome)))()`);
        const vistos = new Set();
        for (const it of itens) {
          const rotulo = it.nome;
          if (vistos.has(rotulo)) continue;
          vistos.add(rotulo);
          if (CONFIG.proibido.test(rotulo)) { resultado.ignorados.push({ cnpj: prop.cnpj, nome: rotulo, motivo: 'documento pessoal' }); continue; }
          if (!CONFIG.permitido.test(rotulo)) { resultado.ignorados.push({ cnpj: prop.cnpj, nome: rotulo, motivo: 'não é anexo técnico' }); continue; }
          const antes = new Set(fs.readdirSync(pasta));
          await p.clique(it.x, it.y);
          const novos = await esperarArquivo(pasta, antes);
          if (!novos.length) { resultado.falhas.push(`${prop.cnpj}: "${rotulo}" não baixou.`); continue; }
          for (const f of novos) {
            if (CONFIG.proibido.test(f)) { fs.rmSync(path.join(pasta, f), { force: true }); resultado.ignorados.push({ cnpj: prop.cnpj, nome: f, motivo: 'documento pessoal apagado' }); continue; }
            resultado.baixados.push({ cnpj: prop.cnpj, arquivo: path.join('anexos', prop.cnpj, f), rotulo, situacao: prop.situacao || null, pagina: a.pagina });
          }
        }
        await p.ev('document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }))');
        await dormir(800);
      }
    }
    // pacotes em partes (Nome.part1.rar, Nome.part2.rar...): todas as partes precisam ter vindo
    const partes = new Map();
    for (const b of resultado.baixados) {
      const m = path.basename(b.arquivo).match(/^(.*)\.part0*(\d+)\.(rar|zip|7z)$/i);
      if (!m) continue;
      const chave = `${b.cnpj}|${m[1]}`;
      if (!partes.has(chave)) partes.set(chave, { cnpj: b.cnpj, pacote: m[1], numeros: new Set() });
      partes.get(chave).numeros.add(Number(m[2]));
    }
    resultado.pacotes_incompletos = [];
    for (const g of partes.values()) {
      const maior = Math.max(...g.numeros);
      const faltam = Array.from({ length: maior }, (_, i) => i + 1).filter((n) => !g.numeros.has(n));
      if (faltam.length) {
        resultado.pacotes_incompletos.push({ cnpj: g.cnpj, pacote: g.pacote, partes_baixadas: [...g.numeros].sort((x, y) => x - y), partes_faltando: faltam });
        resultado.falhas.push(`${g.cnpj}: pacote "${g.pacote}" sem a(s) parte(s) ${faltam.join(', ')}: lacuna, não abra o pacote incompleto.`);
      }
    }
    rede.end();
  } catch (e) {
    if (e.message !== 'desafio_nao_resolvido') resultado.falhas.push(`Erro: ${e.message}`);
  } finally {
    await encerrar();
    resultado.terminou_em = new Date().toISOString();
    fs.writeFileSync(path.join(saida, 'resultado.json'), JSON.stringify(resultado, null, 1));
    console.log(JSON.stringify({ propostas: resultado.propostas.length, baixados: resultado.baixados.length, ignorados: resultado.ignorados.length,
      falhas: resultado.falhas, desafio: resultado.desafio, chrome_fechado: resultado.chrome_fechado, resultado: path.join(saida, 'resultado.json') }, null, 1));
  }
  return resultado.chrome_fechado ? 0 : 1;
}

if (import.meta.url === `file://${process.argv[1]}`) principal(process.argv.slice(2)).then((c) => process.exit(c));
