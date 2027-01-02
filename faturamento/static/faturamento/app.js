// Faturale — interface (sem framework: cada aba monta o próprio HTML).

// ---------- Utilidades ----------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const moeda = (v) => Number(v || 0).toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
const moedaCurta = (v) => (v >= 1e6 ? `R$ ${(v / 1e6).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mi` : v >= 1e3 ? `R$ ${(v / 1e3).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} mil` : moeda(v));
const num = (v) => Number(v || 0).toLocaleString('pt-BR');
const dataBR = (iso) => (iso ? iso.split('-').reverse().join('/') : '—');
const compBR = (c) => (c ? `${c.slice(5, 7)}/${c.slice(0, 4)}` : '—');
const MESES = ['jan', 'fev', 'mar', 'abr', 'mai', 'jun', 'jul', 'ago', 'set', 'out', 'nov', 'dez'];
const mesCurto = (c) => `${MESES[Number(c.slice(5, 7)) - 1]}/${c.slice(2, 4)}`;
const isoLocal = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const hoje = () => isoLocal(new Date());
const inicioMes = () => hoje().slice(0, 8) + '01';
const inicioAno = () => hoje().slice(0, 5) + '01-01';
// Aceita "2.327,79", "2327,79" ou "2327.79"
const lerValor = (t) => { t = String(t).trim(); return t.includes(',') ? Number(t.replace(/\./g, '').replace(',', '.')) : Number(t); };
const valorBR = (v) => Number(v || 0).toLocaleString('pt-BR', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const PERFIS = { publico: 'Consulta sem login', faturista: 'Faturista / XML', supervisora: 'Supervisora', coordenadora: 'Coordenadora', diretor: 'Diretor', ti: 'TI' };
// A conta de TI aparece como "Faturista / Dev" para todos (as permissões continuam as de TI)
const rotuloPerfil = (p) => (p === 'ti' ? 'Faturista / Dev' : PERFIS[p]);
const STATUS = { lancado: 'Lançado', conferido: 'Conferido', devolvido: 'Devolvido' };
const XML = { enviado: 'XML enviado', pendente: 'XML pendente', na: 'Sem XML' };
const FUNCOES = { faturamento: 'Fatura', xml: 'XML', ambos: 'Fatura e XML' };
const cookie = (nome) => document.cookie.split('; ').find((c) => c.startsWith(`${nome}=`))?.split('=')[1];

const ROTAS_PUBLICAS = ['/api/convenios', '/api/pessoas', '/api/calendario/proximos', '/api/calendario', '/api/duvidas'];
async function api(url, opcoes = {}) {
  if (estado?.usuario?.publico) {
    const base = ROTAS_PUBLICAS.find((r) => url === r || url.startsWith(`${r}?`));
    if (!base) throw new Error('Na consulta sem login só dá para ver Convênios e Calendário.');
    url = url.replace('/api/', '/api/publico/');
  }
  const o = { ...opcoes, headers: { ...(opcoes.headers || {}) } };
  if (o.corpo !== undefined) { o.body = JSON.stringify(o.corpo); o.headers['Content-Type'] = 'application/json'; }
  if (o.method && o.method !== 'GET') o.headers['X-CSRFToken'] = cookie('csrftoken') || ''; // proteção do Django
  const r = await fetch(url, o);
  if (r.status === 401 && !url.includes('/api/entrar')) { mostrarLogin(); throw new Error('Sessão expirada.'); }
  if (r.status === 428) { trocarSenha(true); throw new Error('Troque sua senha para continuar.'); }
  const dados = r.headers.get('content-type')?.includes('json') ? await r.json() : null;
  if (!r.ok) throw new Error(dados?.erro || 'Erro inesperado.');
  return dados;
}
const qs = (obj) => new URLSearchParams(Object.entries(obj).filter(([, v]) => v !== '' && v != null)).toString();

function avisar(msg, erro = false) {
  const el = document.createElement('div');
  el.className = `aviso-flutuante${erro ? ' erro' : ''}`;
  el.textContent = msg;
  document.body.append(el);
  setTimeout(() => el.remove(), 3500);
}
// Botões "Imprimir" (sem onclick no HTML: a política de segurança CSP bloqueia script inline)
document.addEventListener('click', (e) => { if (e.target.closest('[data-imprimir]')) window.print(); });
const tentar = (fn) => async (...a) => { try { await fn(...a); } catch (e) { avisar(e.message, true); } };

function modal(html, aoMontar) {
  const fundo = document.createElement('div');
  fundo.className = 'fundo-modal';
  fundo.innerHTML = `<div class="modal">${html}</div>`;
  const fechar = () => fundo.remove();
  fundo.addEventListener('mousedown', (e) => { if (e.target === fundo) fechar(); });
  $$('[data-fechar]', fundo).forEach((b) => b.addEventListener('click', fechar));
  document.body.append(fundo);
  aoMontar?.(fundo, fechar);
  return fechar;
}

const ICONES = {
  inicio: '<path d="M3 10.5 12 3l9 7.5V21h-6v-7H9v7H3z"/>',
  dinheiro: '<rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/>',
  guias: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  alerta: '<path d="M12 3 2 21h20z"/><path d="M12 10v4M12 17.5v.01"/>',
  relogio: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  baixar: '<path d="M12 4v11M7 10l5 5 5-5"/><path d="M4 17v3h16v-3"/>',
  mais: '<path d="M12 5v14M5 12h14"/>',
  busca: '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
  faturamento: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h4"/>',
  gestao: '<path d="M9 11l3 3 8-8"/><path d="M20 12v7a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h9"/>',
  coordenacao: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
  producao: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
  diretoria: '<rect x="3" y="12" width="4" height="9"/><rect x="10" y="7" width="4" height="14"/><rect x="17" y="3" width="4" height="18"/>',
  xml: '<path d="M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',
  minha: '<path d="M12 20V10M18 20V4M6 20v-4"/>',
  calendario: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 10h18"/>',
  convenios: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
  pm: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9z"/><path d="M14 3v6h6M9 15l2 2 4-4"/>',
  usuarios: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.2A6.5 6.5 0 0 1 21.5 20"/>',
  regras: '<path d="M9 3h6a1 1 0 0 1 1 1v1h2a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h2V4a1 1 0 0 1 1-1z"/><path d="M9 11h6M9 15h4"/>',
  validador: '<path d="M12 3l8 3v6c0 4.5-3.4 8.3-8 9-4.6-.7-8-4.5-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
  bh: '<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2M9 2h6"/><path d="M19 4v4M17 6h4"/>',
  remessa: '<path d="M3 7l9-4 9 4v10l-9 4-9-4z"/><path d="M3 7l9 4 9-4M12 11v10"/>',
  upload: '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
};
const icone = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICONES[n]}</svg>`;
const NOMES_ABAS = { inicio: 'Visão geral', faturamento: 'Fatura', minha: 'Minha produção', xml: 'XML', calendario: 'Calendário', convenios: 'Convênios', regras: 'Regras', pm: 'PM (XML)', validador: 'Validador TISS', gestao: 'Gestão', producao: 'Relatórios', coordenacao: 'Coordenação', diretoria: 'Diretoria' , usuarios: 'Usuários', bh: 'BH+', remessa: 'Remessa' };

// ---------- Estado ----------
const estado = { usuario: null, convenios: [], faturistas: [], aba: null };
const veTodos = () => !['faturista', 'ti'].includes(estado.usuario?.perfil); // TI vê só a própria produção

async function carregarListas() {
  [estado.convenios, estado.faturistas] = await Promise.all([api('/api/convenios'), api('/api/pessoas')]);
}
const meusConvenios = (campo) => estado.convenios.filter((c) => c.ativo && c[campo] === estado.usuario.id);
// Prazo do portal: "1 à 7" + selo "aberto hoje"
const prazo = (c) => (c.prazo_texto ? `${esc(c.prazo_texto)}${c.aberto_hoje ? ' <span class="selo conferido">aberto hoje</span>' : ''}` : '<span class="apagado">—</span>');
// "papel": 'fatura' ou 'xml' filtra pela função da pessoa (sem perder quem já está escolhido)
const opcoesPessoa = (sel, vazio = 'Ninguém', papel = '') => `<option value="">${vazio}</option>` +
  estado.faturistas.filter((f) => !papel || f[papel] !== false || String(sel) === String(f.id))
    .map((f) => `<option value="${f.id}" ${String(sel) === String(f.id) ? 'selected' : ''}>${esc(f.nome)}</option>`).join('');
const opcoesConvenio = (sel, todos = true) => (todos ? '<option value="">Todos</option>' : '') +
  estado.convenios.map((c) => `<option value="${c.id}" ${String(sel) === String(c.id) ? 'selected' : ''}>${esc(c.nome)}${c.ativo ? '' : ' (inativo)'}</option>`).join('');
const opcoesFaturista = (sel, todos = true) => (todos ? '<option value="">Todos</option>' : '') +
  estado.faturistas.map((f) => `<option value="${f.id}" ${String(sel) === String(f.id) ? 'selected' : ''}>${esc(f.nome)}</option>`).join('');

// ---------- Login ----------
// Entrada: usuário e senha, ou cadastro (que a coordenação/supervisão libera).
async function mostrarLogin() {
  $('#tela-app').classList.add('oculto');
  $('#tela-login').classList.remove('oculto');
  trocarEntrada('entrar');
}
// Abas da entrada: Entrar / Cadastrar-se
function trocarEntrada(qual) {
  $('.avatar-login').classList.toggle('oculto', qual === 'cadastro');
  $('.entrada-titulo-texto').classList.toggle('oculto', qual !== 'cadastro');
  $('#form-login').classList.toggle('oculto', qual !== 'entrar');
  $('#form-cadastro').classList.toggle('oculto', qual !== 'cadastro');
  $('#erro-login').textContent = '';
  if (qual === 'entrar') setTimeout(() => $('#login').focus(), 0);
}
$$('[data-entrada]').forEach((b) => b.addEventListener('click', () => { $('#ok-cadastro').classList.add('oculto'); trocarEntrada(b.dataset.entrada); }));
const sugerirUsuario = (nome) => {
  const partes = nome.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9\s]/g, '').split(/\s+/).filter(Boolean);
  return partes.length >= 2 ? `${partes[0]}.${partes[partes.length - 1]}` : partes[0] || '';
};
// Confere se o usuário está livre; se não, mostra o aviso e já coloca a sugestão (ex.: fabricio.silva)
let conferirUsuarioTimer = null;
const conferirUsuario = () => {
  clearTimeout(conferirUsuarioTimer);
  conferirUsuarioTimer = setTimeout(async () => {
    const login = $('#form-cadastro [name=login]');
    const aviso = $('#usuario-aviso');
    const valor = login.value.trim().toLowerCase();
    if (!/^[a-z0-9]+(\.[a-z0-9]+)+$/.test(valor)) {
      aviso.classList.add('oculto');
      // Ainda sem sobrenome: só confere se o nome é de quem já tem perfil (coordenação, supervisão, diretoria)
      const nomeDigitado = $('#form-cadastro [name=nome]').value;
      if (nomeDigitado.trim().length >= 3) {
        try { mostrarReservado((await (await fetch(`/api/cadastro/usuario?${qs({ nome: nomeDigitado })}`)).json()).reservado); } catch { /* sem rede: segue */ }
      } else mostrarReservado(null);
      return;
    }
    let r;
    try { r = await (await fetch(`/api/cadastro/usuario?${qs({ login: valor, nome: $('#form-cadastro [name=nome]').value })}`)).json(); } catch { return; }
    if (login.value.trim().toLowerCase() !== valor) return; // a pessoa já mudou
    mostrarReservado(r.reservado);
    if (r.livre) { aviso.className = 'usuario-aviso ok'; aviso.textContent = `✓ ${valor} está livre`; return; }
    aviso.className = 'usuario-aviso ocupado';
    if (r.sugestao && !login.dataset.mexeu) {
      login.value = r.sugestao;
      aviso.textContent = `${valor} já existe. Sugerimos ${r.sugestao} (pode trocar).`;
    } else {
      aviso.textContent = `${valor} já existe.${r.sugestao ? ` Sugestão: ${r.sugestao}` : ' Digite o usuário com outro sobrenome seu (ex.: fabricio.silva). O nome continua o mesmo.'}`;
    }
  }, 350);
};
$('#form-cadastro [name=login]').addEventListener('input', (e) => { e.target.dataset.mexeu = '1'; conferirUsuario(); });
// Coordenação, supervisão e diretoria já têm perfil: ao digitar o nome, pergunta se é a pessoa
let reservadoRecusado = '';
function mostrarReservado(r) {
  const caixa = $('#reservado');
  const campo = $('#form-cadastro [name=reivindica]');
  if (!r || reservadoRecusado === r.nome) { caixa.classList.add('oculto'); campo.value = ''; return; }
  if (campo.value === 'sim') return; // já respondeu "Sim, sou eu"
  caixa.innerHTML = `<p>Olá, <b>${esc(r.nome)}</b>! Você é ${esc(r.pergunta)}?</p>
    <div class="reservado-acoes"><button type="button" class="btn btn-primario btn-mini" data-reservado="sim">Sim, sou eu</button>
    <button type="button" class="btn btn-claro btn-mini" data-reservado="nao">Não</button></div>`;
  caixa.classList.remove('oculto');
  caixa.onclick = (e) => {
    const b = e.target.closest('[data-reservado]');
    if (!b) return;
    if (b.dataset.reservado === 'nao') { reservadoRecusado = r.nome; campo.value = ''; caixa.classList.add('oculto'); return; }
    campo.value = 'sim';
    caixa.innerHTML = `<p>Ótimo, ${esc(r.nome)}! Continue o cadastro com o seu usuário e a sua senha. O TI confirma que é você e libera o seu perfil ${esc(r.funcao)}.</p>`;
  };
}
$('#form-cadastro [name=nome]').addEventListener('input', (e) => {
  const login = $('#form-cadastro [name=login]');
  if (!login.dataset.mexeu) login.value = sugerirUsuario(e.target.value);
  conferirUsuario();
});
$('#form-cadastro').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('#erro-login').textContent = '';
  try {
    const r = await api('/api/cadastro', { method: 'POST', corpo: Object.fromEntries(new FormData(e.target)) });
    const usuario = e.target.login.value;
    e.target.reset();
    delete e.target.login.dataset.mexeu;
    $('#usuario-aviso').className = 'usuario-aviso oculto';
    trocarEntrada('entrar');
    $('#login').value = usuario;
    const ok = $('#ok-cadastro');
    ok.textContent = r.aguardando && $('#form-cadastro [name=reivindica]').value === 'sim'
      ? 'Cadastro enviado! O TI vai confirmar que é você e liberar o seu perfil. Depois, entre com o seu usuário e senha.'
      : 'Cadastro enviado! Assim que a TI, a coordenação ou a supervisão liberar, entre com o seu usuário e senha.';
    ok.classList.remove('oculto');
  } catch (err) { $('#erro-login').textContent = err.message; }
});
$('#form-login').addEventListener('submit', async (e) => {
  e.preventDefault();
  $('#erro-login').textContent = '';
  try {
    estado.usuario = await api('/api/entrar', { method: 'POST', corpo: { login: $('#login').value.trim().toLowerCase(), senha: $('#senha').value } });
    $('#senha').value = '';
    $('#ok-cadastro').classList.add('oculto');
    entrar();
  } catch (err) { $('#erro-login').textContent = err.message; }
});
// Consulta sem login: só Convênios e Calendário, só leitura
$('#tela-login').addEventListener('click', (e) => {
  if (!e.target.closest('[data-publico]')) return;
  estado.usuario = { id: 0, nome: 'Consulta', perfil: 'publico', abas: ['convenios', 'calendario'], publico: true, modoDemo: true };
  entrar();
});
$('#sair').addEventListener('click', async () => {
  if (!estado.usuario?.publico) await api('/api/sair', { method: 'POST' }).catch(() => {});
  estado.usuario = null;
  $('#alertas').innerHTML = '';
  $('#ao-vivo')?.classList.add('oculto');
  mostrarBotaoChat(false);
  chat.com = null;
  chat.avisadaAte = null;
  document.title = tituloBase;
  vivo.versao = null;
  history.replaceState(null, '', location.pathname);
  mostrarLogin();
});
// Menu da conta (rostinho no topo)
const menuConta = (abrir) => {
  const aberto = abrir ?? $('#menu-conta').classList.contains('oculto');
  $('#menu-conta').classList.toggle('oculto', !aberto);
  $('#avatar').setAttribute('aria-expanded', String(aberto));
};
$('#avatar').addEventListener('click', (e) => { e.stopPropagation(); menuConta(); });
$('#menu-conta').addEventListener('click', (e) => { if (e.target.closest('button, a')) menuConta(false); });
document.addEventListener('click', (e) => { if (!e.target.closest('.usuario')) menuConta(false); });
document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && !$('#menu-conta').classList.contains('oculto')) { menuConta(false); $('#avatar').focus(); } });
$('#minha-senha').addEventListener('click', () => trocarSenha(false));
$('#meus-dados').addEventListener('click', tentar(() => meusDados()));

// ---------- LGPD: Meus dados (acesso, correção, baixar os dados, pedidos) ----------
const dataHora = (x) => (x ? new Date(x).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' }) : '—');
const prazoResposta = (x) => { const d = new Date(x); d.setDate(d.getDate() + 15); return d.toLocaleDateString('pt-BR'); };
const listaPedidos = (lista) => (!lista.length ? '' : `<h3>Meus pedidos</h3><ul class="md-pedidos">${lista.map((p) => `<li>
  <b>${esc(p.tipo_nome)}</b> <span class="selo ${p.situacao === 'atendida' ? 'conferido' : p.situacao === 'recusada' ? 'devolvido' : 'lancado'}">${esc(p.situacao_nome)}</span>
  <small class="apagado">${dataHora(p.criada_em)}</small>${p.resposta ? `<p>${esc(p.resposta).replace(/\n/g, '<br>')}</p>` : ''}</li>`).join('')}</ul>`);

async function meusDados() {
  const d = await api('/api/meus-dados');
  const c = d.conta, n = d.contagem;
  modal(`<h2>Meus dados</h2>
    <p class="apagado" style="margin-top:-6px">O que o Faturale guarda sobre você. Veja a <a href="/politica-de-privacidade/" target="_blank" rel="noopener">Política de Privacidade</a>.</p>
    <form class="form-meus">
      <div class="campo"><label>Nome e sobrenome</label><input name="nome" value="${esc(c.nome)}" required maxlength="80" placeholder="ex.: Fabrício Alves"></div>
      <div class="campo"><label>E-mail (opcional)</label><input name="email" type="email" value="${esc(c.email)}" maxlength="120" placeholder="ex.: nome@empresa.com.br"></div>
      <dl class="md-lista"><dt>Usuário</dt><dd>${esc(c.usuario)} <small class="apagado">(não muda)</small></dd><dt>Perfil</dt><dd>${esc(c.perfil)} · ${esc(c.funcao)}</dd>
        <dt>Cadastro</dt><dd>${dataHora(c.cadastro_em)}</dd><dt>Último acesso</dt><dd>${dataHora(c.ultimo_acesso)}</dd>
        <dt>Ligado a você</dt><dd>${num(n.lotes)} lote(s) · ${num(n.envios_xml)} envio(s) de XML · ${num(n.mensagens_enviadas)} mensagem(ns) · ${num(n.duvidas)} dúvida(s)</dd></dl>
      <div class="rodape"><button class="btn btn-claro">Salvar correção</button></div>
    </form>
    <h3>Baixar meus dados ou fazer um pedido</h3>
    <form class="form-pedido">
      <div class="campo"><label>O que você quer?</label><select name="acao"><option value="exportar">Baixar meus dados (arquivo)</option>
        ${d.tipos.map((t) => `<option value="${t.valor}">Pedir: ${esc(t.nome)}</option>`).join('')}</select></div>
      <div class="campo campo-desc oculto"><label>Explique o pedido (opcional)</label><textarea name="descricao" rows="2" maxlength="2000" placeholder="ex.: corrigir meu e-mail antigo"></textarea></div>
      <div class="campo"><label>Sua senha (para confirmar que é você)</label><input name="senha" type="password" autocomplete="current-password" required></div>
      <p class="erro-modal"></p>
      <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Fechar</button><button class="btn btn-primario">Confirmar</button></div>
    </form>
    <div class="md-meus-pedidos">${listaPedidos(d.solicitacoes)}</div>
    <p class="apagado md-nota">Pedidos são respondidos em até 15 dias. Alguns dados (como a produção lançada) podem precisar ser guardados mesmo após um pedido de exclusão; nesse caso, a resposta explica o motivo.</p>`,
  (el) => {
    const fm = $('.form-meus', el), fp = $('.form-pedido', el), msg = $('.erro-modal', el);
    fm.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const r = await api('/api/meus-dados', { method: 'POST', corpo: { nome: fm.nome.value, email: fm.email.value } });
      estado.usuario.nome = r.conta.nome; $('#nome-usuario').textContent = r.conta.nome;
      avisar('Dados corrigidos.');
    }));
    fp.acao.addEventListener('change', () => $('.campo-desc', el).classList.toggle('oculto', fp.acao.value === 'exportar'));
    fp.addEventListener('submit', async (e) => {
      e.preventDefault();
      msg.textContent = '';
      try {
        if (fp.acao.value === 'exportar') {
          const dados = await api('/api/meus-dados/exportar', { method: 'POST', corpo: { senha: fp.senha.value } });
          const a = document.createElement('a');
          a.href = URL.createObjectURL(new Blob([JSON.stringify(dados, null, 2)], { type: 'application/json' }));
          a.download = `meus-dados-faturale-${c.usuario}.json`;
          a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
          avisar('Arquivo baixado.');
        } else {
          await api('/api/solicitacoes', { method: 'POST', corpo: { tipo: fp.acao.value, descricao: fp.descricao.value, senha: fp.senha.value } });
          const r = await api('/api/meus-dados');
          $('.md-meus-pedidos', el).innerHTML = listaPedidos(r.solicitacoes);
          fp.descricao.value = '';
          avisar('Pedido registrado. O TI responde em até 15 dias.');
        }
        fp.senha.value = '';
      } catch (err) { msg.textContent = err.message; }
    });
  });
}

// TI: pedidos de privacidade da equipe
async function pedidosLgpd() {
  const caixa = $('#pedidos-lgpd');
  if (!caixa) return;
  const lista = await api('/api/solicitacoes');
  const abertos = lista.filter((p) => p.situacao === 'aberta' || p.situacao === 'andamento').length;
  caixa.innerHTML = `<div class="cartao"><h2>Pedidos de privacidade (LGPD) <small class="apagado">${abertos} em aberto</small></h2>
    ${!lista.length ? '<div class="vazio">Nenhum pedido.</div>' : lista.map((p) => `<article class="pedido-lgpd" data-id="${p.id}">
      <header><b>${esc(p.titular)}</b> <small class="apagado">${esc(p.titular_login)}</small> · ${esc(p.tipo_nome)}
        <span class="selo ${p.situacao === 'atendida' ? 'conferido' : p.situacao === 'recusada' ? 'devolvido' : 'lancado'}">${esc(p.situacao_nome)}</span></header>
      <small class="apagado">Pedido em ${dataHora(p.criada_em)}${p.respondida_em ? ` · respondido em ${dataHora(p.respondida_em)}` : ` · responder até ${prazoResposta(p.criada_em)}`}</small>
      ${p.descricao ? `<p>${esc(p.descricao).replace(/\n/g, '<br>')}</p>` : ''}
      <form class="pedido-resposta"><select name="situacao">${[['aberta', 'Aberta'], ['andamento', 'Em andamento'], ['atendida', 'Atendida'], ['recusada', 'Não atendida (com motivo)']].map(([k, v]) => `<option value="${k}" ${p.situacao === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
        <textarea name="resposta" rows="2" maxlength="4000" placeholder="Resposta para a pessoa (ex.: dados corrigidos em 25/11)">${esc(p.resposta)}</textarea>
        <div class="acoes">${['eliminacao', 'anonimizacao'].includes(p.tipo) && p.titular_id && !p.titular_anonimizado ? '<button type="button" class="btn btn-perigo btn-mini" data-anonimizar>Anonimizar a conta</button>' : ''}<button class="btn btn-primario btn-mini">Salvar</button></div></form>
    </article>`).join('')}</div>`;
  $$('.pedido-lgpd', caixa).forEach((art) => {
    const p = lista.find((x) => String(x.id) === art.dataset.id);
    const f = $('form', art);
    f.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      await api(`/api/solicitacoes/${p.id}`, { method: 'POST', corpo: { situacao: f.situacao.value, resposta: f.resposta.value } });
      avisar('Pedido atualizado.'); pedidosLgpd();
    }));
    $('[data-anonimizar]', art)?.addEventListener('click', () => modal(`<h2>Anonimizar a conta de ${esc(p.titular)}</h2>
      <p><b>Não dá para desfazer.</b> Nome, usuário e e-mail são apagados e a conta fica desativada, sem senha.
      A produção lançada (lotes e envios de XML) e as mensagens continuam guardadas, sem o nome da pessoa.</p>
      <p>Antes, confira se não há motivo legal para guardar os dados com o nome (por exemplo, um processo).</p>
      <form class="form-anon"><div class="campo"><label>Digite ANONIMIZAR para confirmar</label><input name="confirmacao" autocomplete="off" required></div>
        <p class="erro-modal"></p>
        <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-perigo">Anonimizar</button></div></form>`,
    (el, fechar) => $('.form-anon', el).addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api(`/api/usuarios/${p.titular_id}/anonimizar`, { method: 'POST', corpo: { confirmacao: e.target.confirmacao.value } });
        fechar(); avisar('Conta anonimizada.'); pedidosLgpd();
      } catch (err) { $('.erro-modal', el).textContent = err.message; }
    })));
  });
}

// Troca de senha. "obrigatoria": senha inicial — não dá para fechar nem usar o sistema antes.
function trocarSenha(obrigatoria) {
  if (document.querySelector('.form-senha')) return;
  const fecharModal = modal(`<h2>${obrigatoria ? 'Crie sua senha' : 'Trocar senha'}</h2>
    ${obrigatoria ? '<p class="apagado" style="margin-top:-6px">Você está com uma senha temporária. Crie uma senha sua para continuar.</p>' : ''}
    <form class="form-senha">
      <div class="campo"><label>Senha atual${obrigatoria ? ' (a inicial)' : ''}</label><input name="atual" type="password" autocomplete="current-password" required></div>
      <div class="campo"><label>Senha nova (mínimo 8 caracteres)</label><input name="nova" type="password" minlength="8" autocomplete="new-password" required></div>
      <div class="campo"><label>Repita a senha nova</label><input name="confirmacao" type="password" minlength="8" autocomplete="new-password" required></div>
      <p class="erro-modal"></p>
      <div class="rodape">${obrigatoria ? '<button type="button" class="btn btn-claro" data-sair-troca>Sair</button>' : '<button type="button" class="btn btn-claro" data-fechar>Cancelar</button>'}
        <button class="btn btn-primario">Salvar senha</button></div></form>`,
  (el, fechar) => {
    if (obrigatoria) {
      el.onmousedown = null; // não fecha clicando fora
      el.addEventListener('mousedown', (ev) => ev.stopImmediatePropagation(), true);
      $('[data-sair-troca]', el).addEventListener('click', () => { fechar(); $('#sair').click(); });
    }
    $('input', el).focus();
    $('form', el).addEventListener('submit', async (ev) => {
      ev.preventDefault();
      try {
        estado.usuario = await api('/api/senha', { method: 'POST', corpo: Object.fromEntries(new FormData(ev.target)) });
        fechar(); avisar('Senha salva.');
        if (obrigatoria) entrar();
      } catch (err) { $('.erro-modal', el).textContent = err.message; }
    });
  });
  return fecharModal;
}

async function entrar() {
  $('#tela-login').classList.add('oculto');
  $('#tela-app').classList.remove('oculto');
  const u = estado.usuario;
  $('#minha-senha').classList.toggle('oculto', !!u.modoDemo);
  $('#meus-dados').classList.toggle('oculto', !!u.modoDemo || !!u.publico);
  mostrarBotaoChat(!u.trocarSenha && !u.publico);
  $('#sair').textContent = u.publico ? 'Entrar' : 'Sair';
  contarNaoLidas();
  if (u.trocarSenha) {
    $('#nome-usuario').textContent = u.nome;
    $('#perfil-usuario').textContent = rotuloPerfil(u.perfil);
    $('#abas').innerHTML = '';
    $('#conteudo').innerHTML = '';
    return trocarSenha(true);
  }
  $('#nome-usuario').textContent = u.nome;
  $('#perfil-usuario').textContent = rotuloPerfil(u.perfil);
  $('#abas').innerHTML = u.abas.map((a) => `<button class="aba" data-aba="${a}">${icone(a)}${NOMES_ABAS[a]}</button>`).join('');
  await carregarListas();
  const salva = location.hash.slice(1);
  // Abre na aba "mais alta" do perfil (diretor → Diretoria…). Faturista/XML: Faturamento se fatura
  // algum convênio, senão Envio de XML.
  let aba = u.abas.filter((a) => !['calendario', 'convenios', 'minha', 'inicio'].includes(a)).pop();
  if (['faturista', 'ti'].includes(u.perfil)) aba = 'inicio';
  if (!u.abas.includes(aba)) aba = u.abas[0];
  abrirAba(u.abas.includes(salva) ? salva : aba);
}
$('#abas').addEventListener('click', (e) => { const b = e.target.closest('[data-aba]'); if (b) abrirAba(b.dataset.aba); });
document.addEventListener('click', (e) => { const l = e.target.closest('[data-ir-aba]'); if (l) { e.preventDefault(); abrirAba(l.dataset.irAba); } });

function abrirAba(aba) {
  estado.aba = aba;
  $('#conteudo').onclick = null;
  $('#conteudo').onchange = null;
  history.replaceState(null, '', `#${aba}`);
  $$('.aba').forEach((b) => b.classList.toggle('ativa', b.dataset.aba === aba));
  carregarAlertas();
  vivo.pendente = false;
  verificarMudancas();
  const telas = { inicio: telaInicio, faturamento: telaFaturamento, xml: telaXml, calendario: telaCalendario, convenios: telaConvenios, pm: telaPm, validador: telaValidador, minha: telaMinha, gestao: telaGestao, producao: telaCoordenacao, coordenacao: telaCoordenacao, diretoria: telaDiretoria , usuarios: telaUsuarios , regras: telaRegras, bh: telaBh, remessa: telaRemessa };
  tentar(telas[aba])();
}

// ---------- Tabelas responsivas ----------
// Cada célula ganha o nome da coluna (data-rotulo). Quando a tabela não cabe, o CSS
// transforma cada linha num cartão com "Coluna: valor" (ver .tabela-caixa no styles.css).
function rotularTabelas(raiz = document) {
  for (const t of raiz.querySelectorAll('.tabela-caixa table')) {
    const nomes = [...t.querySelectorAll('thead th')].map((th) => th.textContent.trim());
    for (const tr of t.querySelectorAll('tbody tr, tfoot tr')) {
      let i = 0;
      for (const td of tr.children) {
        const nome = nomes[i] || '';
        if (td.dataset.rotulo !== nome) td.dataset.rotulo = nome;
        i += Number(td.getAttribute('colspan') || 1);
      }
    }
  }
}
new MutationObserver(() => rotularTabelas()).observe(document.body, { childList: true, subtree: true });

// ---------- Mensagens entre a equipe ----------
// Botão no canto com o número de não lidas. Conversa "Equipe toda" e conversas individuais.
// Com a conversa aberta, as mensagens novas chegam a cada 4 s.
const chat = { aberto: false, com: null, nome: '', ultimo: 0, timer: null };

function montarChat() {
  if ($('#chat-botao')) return;
  document.body.insertAdjacentHTML('beforeend', `
    <button id="chat-botao" class="oculto" title="Mensagens"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg><span class="chat-conta oculto"></span></button>
    <section id="chat" class="oculto" aria-label="Mensagens">
      <header><button class="chat-voltar oculto" title="Voltar">‹</button><b id="chat-titulo">Mensagens</b><button class="chat-fechar" title="Fechar">×</button></header>
      <div id="chat-corpo"></div>
      <form id="chat-form" class="oculto"><div class="chat-anexo oculto" id="chat-anexo"></div>
        <div class="chat-linha"><label class="chat-clipe" title="Anexar arquivo (até 20 MB): PDF, XML, imagem, planilha, Word, CSV, TXT ou ZIP">📎 <span>Anexar</span><input type="file" name="arquivo" hidden accept=".pdf,.xml,.png,.jpg,.jpeg,.xlsx,.xls,.csv,.docx,.doc,.txt,.zip"></label>
        <textarea name="texto" rows="1" placeholder="Escreva uma mensagem…" maxlength="2000"></textarea><button class="btn btn-primario">Enviar</button></div></form>
    </section>`);
  $('#chat-botao').addEventListener('click', () => { if (podePedirAvisos()) pedirAvisos(); chat.aberto ? fecharChat() : abrirChat(); });
  $('#chat .chat-fechar').addEventListener('click', fecharChat);
  $('#chat .chat-voltar').addEventListener('click', () => listarConversas());
  $('#chat-corpo').addEventListener('click', (e) => {
    if (e.target.closest('[data-ativar-avisos]')) return pedirAvisos();
    const c = e.target.closest('[data-com]'); if (c) abrirConversa(c.dataset.com, c.dataset.nome);
  });
  const form = $('#chat-form');
  form.texto.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
  const mostrarAnexo = () => {
    const f = form.arquivo.files[0];
    const caixa = $('#chat-anexo');
    caixa.classList.toggle('oculto', !f);
    caixa.innerHTML = f ? `📎 <b>${esc(f.name)}</b> <small>${tamanhoArquivo(f.size)}</small> <button type="button" class="chat-tirar" title="Tirar o anexo">×</button>` : '';
  };
  form.arquivo.addEventListener('change', () => {
    const f = form.arquivo.files[0];
    if (f && f.size > 20 * 1024 * 1024) { avisar('Arquivo grande demais (máximo 20 MB).', true); form.arquivo.value = ''; }
    mostrarAnexo();
  });
  $('#chat-anexo').addEventListener('click', (e) => { if (e.target.closest('.chat-tirar')) { form.arquivo.value = ''; mostrarAnexo(); } });
  form.addEventListener('submit', tentar(async (e) => {
    e.preventDefault();
    const texto = form.texto.value.trim();
    const anexo = form.arquivo.files[0];
    if (!texto && !anexo) return;
    if (anexo) {
      const fd = new FormData();
      fd.append('com', chat.com); fd.append('texto', texto); fd.append('arquivo', anexo);
      const botao = form.querySelector('.btn-primario');
      botao.disabled = true; botao.textContent = 'Enviando…';
      try { await api('/api/mensagens', { method: 'POST', body: fd }); } finally { botao.disabled = false; botao.textContent = 'Enviar'; }
      form.arquivo.value = ''; mostrarAnexo();
    } else {
      await api('/api/mensagens', { method: 'POST', corpo: { com: chat.com, texto } });
    }
    form.texto.value = '';
    await buscarNovas();
  }));
}
const tamanhoArquivo = (n) => (n >= 1048576 ? `${(n / 1048576).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
function mostrarBotaoChat(sim) { montarChat(); $('#chat-botao').classList.toggle('oculto', !sim); if (!sim) fecharChat(); }
async function contarNaoLidas() {
  if (!estado.usuario || estado.usuario.trocarSenha || estado.usuario.publico) return;
  let r;
  try { r = await api('/api/mensagens/resumo'); } catch { return; }
  const el = $('#chat-botao .chat-conta');
  el.textContent = r.naoLidas > 99 ? '99+' : r.naoLidas;
  el.classList.toggle('oculto', !r.naoLidas);
  document.title = r.naoLidas ? `(${r.naoLidas}) ${tituloBase}` : tituloBase;
  // Mensagem nova desde a última olhada: aviso do Windows + som
  const m = r.ultima;
  if (chat.avisadaAte === null) { chat.avisadaAte = m ? m.id : 0; return; } // ao entrar, não avisa das antigas
  if (!m || m.id <= chat.avisadaAte) return;
  chat.avisadaAte = m.id;
  const vendoEssa = chat.aberto && chat.com === m.conversa && !document.hidden;
  if (!vendoEssa) avisarMensagem(m);
}

// ---------- Notificações ----------
const tituloBase = document.title;
chat.avisadaAte = null;
function tocarSom() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [880, 1175].forEach((f, i) => {
      const o = ctx.createOscillator(); const g = ctx.createGain();
      o.frequency.value = f; o.type = 'sine';
      g.gain.setValueAtTime(0.0001, ctx.currentTime + i * 0.16);
      g.gain.exponentialRampToValueAtTime(0.18, ctx.currentTime + i * 0.16 + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + i * 0.16 + 0.15);
      o.connect(g).connect(ctx.destination); o.start(ctx.currentTime + i * 0.16); o.stop(ctx.currentTime + i * 0.16 + 0.16);
    });
  } catch {}
}
function avisarMensagem(m) {
  const titulo = m.equipe ? `${m.autor} (Equipe toda)` : m.autor;
  tocarSom();
  if ('Notification' in window && Notification.permission === 'granted') {
    try {
      const n = new Notification(titulo, { body: m.texto.slice(0, 140), icon: $('link[rel=icon]')?.href, tag: `faturale-${m.conversa}` });
      n.onclick = () => { window.focus(); abrirChat(); abrirConversa(m.conversa, m.equipe ? 'Equipe toda' : m.autor); n.close(); };
    } catch {}
  }
  if (document.hidden || !('Notification' in window) || Notification.permission !== 'granted') {
    avisar(`💬 ${titulo}: ${m.texto.slice(0, 80)}`);
  }
}
function podePedirAvisos() { return 'Notification' in window && Notification.permission === 'default'; }
async function pedirAvisos() {
  if (!podePedirAvisos()) return;
  try { await Notification.requestPermission(); } catch {}
  listarConversas();
}
// Confere mensagens novas a cada 15 s, mesmo com a aba em segundo plano (para o aviso chegar)
setInterval(contarNaoLidas, 15000);
function abrirChat() { chat.aberto = true; $('#chat').classList.remove('oculto'); chat.com ? abrirConversa(chat.com, chat.nome) : listarConversas(); }
function fecharChat() { chat.aberto = false; clearInterval(chat.timer); $('#chat')?.classList.add('oculto'); }
const horaMsg = (iso) => {
  const d = new Date(iso);
  return isoLocal(d) === hoje() ? d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' }) : `${dataBR(isoLocal(d)).slice(0, 5)} ${d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}`;
};
const tentarChat = (fn) => tentar(fn);
const listarConversas = tentarChat(async () => {
  clearInterval(chat.timer);
  chat.com = null;
  $('#chat-titulo').textContent = 'Mensagens';
  $('#chat .chat-voltar').classList.add('oculto');
  $('#chat-form').classList.add('oculto');
  const lista = await api('/api/mensagens/conversas');
  const faixaAvisos = podePedirAvisos() ? '<button class="chat-avisos" data-ativar-avisos>🔔 Ativar avisos de mensagem no computador</button>'
    : ('Notification' in window && Notification.permission === 'denied' ? '<p class="chat-avisos negado">Avisos bloqueados no navegador. Para ligar: clique no cadeado ao lado do endereço → Notificações → Permitir.</p>' : '');
  $('#chat-corpo').innerHTML = faixaAvisos + `<ul class="chat-lista">${lista.map((c) => `<li data-com="${c.chave}" data-nome="${esc(c.nome)}">
      <span class="avatar ${c.chave === 'equipe' ? 'equipe' : ''}">${c.chave === 'equipe' ? '👥' : esc(c.nome[0])}</span>
      <div><b>${esc(c.nome)}</b><small>${c.ultima ? `${c.ultima.minha ? 'Você' : esc(c.ultima.autor.split(' ')[0])}: ${esc(c.ultima.texto.slice(0, 60))}` : (c.perfil ? rotuloPerfil(c.perfil) : 'Recados para todo mundo')}</small></div>
      ${c.naoLidas ? `<span class="chat-conta">${c.naoLidas}</span>` : ''}</li>`).join('')}</ul>`;
  contarNaoLidas();
});
const abrirConversa = tentarChat(async (com, nome) => {
  chat.com = com; chat.nome = nome; chat.ultimo = 0;
  $('#chat-titulo').textContent = nome;
  $('#chat .chat-voltar').classList.remove('oculto');
  $('#chat-form').classList.remove('oculto');
  $('#chat-corpo').innerHTML = '<div class="chat-msgs"></div>';
  await buscarNovas();
  $('#chat-form').texto.focus();
  clearInterval(chat.timer);
  chat.timer = setInterval(() => { if (!document.hidden) buscarNovas(); }, 4000);
});
async function buscarNovas() {
  if (!chat.com) return;
  let novas;
  try { novas = await api(`/api/mensagens?com=${chat.com}${chat.ultimo ? `&depois=${chat.ultimo}` : ''}`); } catch { return; }
  const caixa = $('#chat-corpo .chat-msgs');
  if (!caixa) return;
  if (!novas.length && !chat.ultimo) caixa.innerHTML = `<div class="vazio">Nenhuma mensagem ainda. ${chat.com === 'equipe' ? 'O que você escrever aqui todo mundo vê.' : 'Só vocês dois veem esta conversa.'}</div>`;
  if (novas.length) {
    if (!chat.ultimo) caixa.innerHTML = '';
    const embaixo = caixa.scrollHeight - caixa.scrollTop - caixa.clientHeight < 60;
    caixa.insertAdjacentHTML('beforeend', novas.map((m) => `<div class="msg ${m.minha ? 'minha' : ''}">
      ${!m.minha && chat.com === 'equipe' ? `<small class="msg-autor">${esc(m.autor)}</small>` : ''}
      ${m.texto ? `<div class="msg-texto">${esc(m.texto).replace(/\n/g, '<br>')}</div>` : ''}
      ${m.arquivo ? `<a class="msg-arquivo" href="/api/mensagens/${m.id}/arquivo" target="_blank" rel="noopener" download="${esc(m.arquivo.nome)}">📎 <span>${esc(m.arquivo.nome)}</span><small>${tamanhoArquivo(m.arquivo.tamanho)} · baixar</small></a>` : ''}
      <small class="msg-hora">${horaMsg(m.criado_em)}</small></div>`).join(''));
    chat.ultimo = novas.at(-1).id;
    if (embaixo || novas.some((m) => m.minha) || novas.length === caixa.children.length) caixa.scrollTop = caixa.scrollHeight;
    contarNaoLidas();
  }
}

// ---------- Tempo real ----------
// A cada 10 s pergunta ao servidor se algo mudou (lote lançado, conferido, XML enviado, entrega marcada).
// Telas de acompanhamento se redesenham sozinhas; nas de trabalho (Faturamento, Gestão) aparece "Atualizar".
const AUTO = ['minha', 'producao', 'coordenacao', 'diretoria', 'xml', 'calendario', 'remessa'];
const vivo = { versao: null, pendente: false };
const horaAgora = () => new Date().toLocaleTimeString('pt-BR');
function mostrarVivo(texto, comBotao = false) {
  let el = $('#ao-vivo');
  if (!el) { el = document.createElement('div'); el.id = 'ao-vivo'; document.body.append(el); }
  el.innerHTML = `<span class="pulso"></span>${texto}${comBotao ? ' <button type="button" data-atualizar>Atualizar</button>' : ''}`;
  el.classList.toggle('novo', comBotao);
  el.classList.toggle('oculto', !estado.usuario || estado.usuario.trocarSenha);
}
document.addEventListener('click', (e) => {
  if (e.target.closest('#ao-vivo [data-atualizar]')) { vivo.pendente = false; redesenharAoVivo(); }
});
async function redesenharAoVivo() {
  const y = window.scrollY;
  await abrirAba(estado.aba);
  window.scrollTo(0, y);
  mostrarVivo(`Ao vivo · atualizado às ${horaAgora()}`);
}
const ocupado = () => document.querySelector('.fundo-modal')
  || (document.activeElement && document.activeElement.closest('#conteudo') && /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName))
  || ($('#revisao') && $('#revisao').innerHTML.trim()) || ($('#x-revisao') && $('#x-revisao').innerHTML.trim());
async function verificarMudancas() {
  if (!estado.usuario || estado.usuario.trocarSenha || estado.usuario.publico || document.hidden) return;
  contarNaoLidas();
  let r;
  try { r = await api('/api/versao'); } catch { return; }
  if (vivo.versao === null) { vivo.versao = r.versao; mostrarVivo(`Ao vivo · atualizado às ${horaAgora()}`); return; }
  if (r.versao === vivo.versao && !vivo.pendente) { mostrarVivo(`Ao vivo · conferido às ${horaAgora()}`); return; }
  vivo.versao = r.versao;
  carregarAlertas();
  if (AUTO.includes(estado.aba) && !ocupado()) { vivo.pendente = false; return redesenharAoVivo(); }
  vivo.pendente = true;
  mostrarVivo('Há lançamentos novos', true);
}
setInterval(verificarMudancas, 10000);
document.addEventListener('visibilitychange', () => { if (!document.hidden) verificarMudancas(); });

// ---------- Alertas: último dia do portal e próximo envio ----------
// Aparecem no topo de todas as telas. O × esconde até o dia seguinte (só neste navegador).
const chaveAlerta = (a, dia) => `alerta:${dia}:${a.titulo}`;
async function carregarAlertas() {
  if (estado.usuario?.publico) { $('#alertas').innerHTML = ''; return; }
  let r;
  try { r = await api('/api/alertas'); } catch { return; }
  const escondido = (a) => { try { return sessionStorage.getItem(chaveAlerta(a, r.hoje)) === '1'; } catch { return false; } };
  const visiveis = r.alertas.filter((a) => !escondido(a));
  $('#alertas').innerHTML = visiveis.map((a) => `<div class="alerta ${a.nivel}" data-chave="${esc(chaveAlerta(a, r.hoje))}">
      <span class="alerta-icone">${a.nivel === 'urgente' ? '!' : a.nivel === 'atencao' ? '⏰' : 'ℹ'}</span>
      <div><b>${esc(a.titulo)}</b><span>${a.itens.slice(0, 10).map(esc).join(', ')}${a.itens.length > 10 ? ` e mais ${a.itens.length - 10}` : ''}</span></div>
      ${a.aba ? `<button class="btn btn-claro btn-mini" data-ir="${a.aba}">${{ calendario: 'Ver calendário', convenios: 'Ver convênios', remessa: 'Ver caixas' }[a.aba] || (/cadastr/.test(a.titulo) ? (/aguardando/.test(a.titulo) ? 'Liberar' : 'Ver usuários') : 'Ver lotes')}</button>` : ''}
      <button class="fechar-alerta" title="Esconder até amanhã" data-fechar-alerta>×</button></div>`).join('');
  // Bolinha vermelha na aba Calendário quando há algo para hoje
  $('[data-aba=calendario]')?.classList.toggle('com-alerta', r.alertas.some((a) => a.nivel === 'urgente'));
}
$('#alertas').addEventListener('click', (e) => {
  const ir = e.target.closest('[data-ir]');
  if (ir) { if (ir.dataset.ir === 'gestao' && /cadastr/.test(ir.closest('.alerta')?.textContent || '')) subGestao = 'usuarios'; return abrirAba(ir.dataset.ir); }
  const fechar = e.target.closest('[data-fechar-alerta]');
  if (fechar) {
    const caixa = fechar.closest('.alerta');
    try { sessionStorage.setItem(caixa.dataset.chave, '1'); } catch {}
    caixa.remove();
  }
});

// ---------- Formulário de lote (novo a partir do PDF, ou edição) ----------
function formLote(d) {
  const convExiste = d.convenioId && estado.convenios.some((c) => c.id === Number(d.convenioId));
  const opcaoNova = !convExiste && d.convenioNome
    ? `<option value="novo" selected>+ ${esc(d.convenioNome)}${d.convenioCodigo ? ` (${esc(d.convenioCodigo)})` : ''} — cadastrar</option>` : '';
  return `
    <div class="grade">
      <div class="campo"><label>Nº do lote / protocolo</label><input name="numeroLote" value="${esc(d.numeroLote)}" required></div>
      <div class="campo"><label>Convênio</label><select name="convenio">${opcaoNova}${!convExiste && !opcaoNova ? '<option value="">Selecione…</option>' : ''}${opcoesConvenio(d.convenioId, false)}</select></div>
      <div class="campo"><label>Quantidade de guias</label><input name="qtdGuias" type="number" min="1" value="${esc(d.qtdGuias || '')}" required>
        ${d.guiasTexto ? `<div class="guias-regra">No PDF: ${esc(d.guiasTexto)} → conta ${esc(d.qtdGuias)}</div>` : ''}</div>
      <div class="campo"><label>Valor total (R$)</label><input name="valorTotal" inputmode="decimal" value="${d.valorTotal != null ? valorBR(d.valorTotal) : ''}" required></div>
      <div class="campo"><label>Competência</label><input name="competencia" type="month" value="${esc(d.competencia)}" required></div>
      <div class="campo"><label>Data do lançamento</label><input name="dataLancamento" type="date" value="${esc(d.dataLancamento || hoje())}" required></div>
      <div class="campo"><label>Período (início)</label><input name="periodoInicio" type="date" value="${esc(d.periodoInicio)}"></div>
      <div class="campo"><label>Período (fim)</label><input name="periodoFim" type="date" value="${esc(d.periodoFim)}"></div>
      <div class="campo"><label>Tipo</label><input name="tipo" value="${esc(d.tipo)}" placeholder="Exames, Consultas…"></div>
      <div class="campo"><label>Produção de (quem gerou)</label><select name="faturistaId">${opcoesFaturista(d.faturistaId || estado.usuario.id, false)}</select>
        ${d.geradoPor ? `<div class="guias-regra">No PDF (${esc(d.geradoPorOrigem)}): ${esc(d.geradoPor)}${d.faturistaNome ? ` → ${esc(d.faturistaNome)}` : ' · não cadastrado'}</div>`
          : d.gerado_por ? `<div class="guias-regra">No PDF: ${esc(d.gerado_por)}</div>` : ''}</div>
    </div>
    <div class="campo"><label>Observação</label><textarea name="observacao" rows="2">${esc(d.observacao)}</textarea></div>`;
}
function lerFormLote(form, extra = {}) {
  const f = Object.fromEntries(new FormData(form));
  const corpo = { ...extra, ...f, valorTotal: lerValor(f.valorTotal), qtdGuias: Number(f.qtdGuias) };
  if (f.convenio === 'novo') { corpo.convenioId = null; }
  else { corpo.convenioId = f.convenio || null; delete corpo.convenioNome; delete corpo.convenioCodigo; }
  if (!corpo.convenioId && !corpo.convenioNome) throw new Error('Selecione o convênio.');
  if (Number.isNaN(corpo.valorTotal)) throw new Error('Valor inválido.');
  return corpo;
}

function editarLote(l, depois) {
  const dados = {
    numeroLote: l.numero_lote, convenioId: l.convenio_id, qtdGuias: l.qtd_guias, guiasTexto: l.guias_texto, valorTotal: l.valor_total,
    competencia: l.competencia, dataLancamento: l.data_lancamento, periodoInicio: l.periodo_inicio, periodoFim: l.periodo_fim,
    tipo: l.tipo, faturistaId: l.faturista_id, observacao: l.observacao, gerado_por: l.gerado_por,
  };
  modal(`<h2>Editar lote ${esc(l.numero_lote)}</h2><form>${formLote(dados)}
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`,
  (el, fechar) => {
    $('form', el).addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const r = await api(`/api/lotes/${l.id}`, { method: 'PUT', corpo: lerFormLote(e.target) });
      fechar(); avisar(r.xmlAmarrados ? 'Lote atualizado e amarrado ao XML já enviado.' : 'Lote atualizado.'); depois();
    }));
  });
}
async function excluirLote(l, depois) {
  if (!confirm(`Excluir o lote ${l.numero_lote} (${l.convenio})? Isso não pode ser desfeito.`)) return;
  await api(`/api/lotes/${l.id}`, { method: 'DELETE' });
  avisar('Lote excluído.'); depois();
}

function tabelaLotes(lotes, { gestao = false } = {}) {
  if (!lotes.length) return '<div class="vazio">Nenhum lote encontrado.</div>';
  const tG = lotes.reduce((s, l) => s + l.qtd_guias, 0);
  const tV = lotes.reduce((s, l) => s + l.valor_total, 0);
  return `<div class="tabela-caixa"><table>
    <thead><tr><th>Lote</th><th>Convênio</th>${gestao ? '<th>Faturista</th>' : ''}<th>Competência</th><th>Lançado em</th>
      <th class="num">Guias</th><th class="num">Valor</th><th>Status</th><th>XML</th><th></th></tr></thead>
    <tbody>${lotes.map((l) => `<tr data-id="${l.id}">
      <td><b>${esc(l.numero_lote)}</b>${l.demo ? '<span class="selo demo">demo</span>' : ''}
        ${!gestao && l.faturista_id !== estado.usuario.id ? `<br><small class="apagado">produção de ${esc(l.faturista)}</small>` : ''}</td>
      <td>${esc(l.convenio)}</td>${gestao ? `<td>${esc(l.faturista)}</td>` : ''}
      <td>${compBR(l.competencia)}</td><td>${dataBR(l.data_lancamento)}</td>
      <td class="num">${num(l.qtd_guias)}</td><td class="num">${moeda(l.valor_total)}</td>
      <td><span class="selo ${l.status}" title="${esc(l.observacao)}">${STATUS[l.status]}</span>
        ${l.status === 'devolvido' && l.observacao ? `<br><small style="color:var(--vermelho)">${esc(l.observacao)}</small>` : ''}</td>
      <td><span class="selo xml-${l.xml}">${XML[l.xml]}</span>${l.valor_convenio != null
        ? `<br><span class="selo devolvido" title="O protocolo do convênio veio com outro valor. Confira e corrija o lote.">Convênio: ${moeda(l.valor_convenio)}</span>` : ''}</td>
      <td><div class="acoes">
        ${!gestao && l.xml === 'pendente' ? '<button class="btn btn-primario btn-mini" data-acao="protocolo">Anexar protocolo</button>' : ''}
        ${l.arquivo ? `<a class="btn btn-claro btn-mini" href="/api/lotes/${l.id}/pdf" target="_blank">PDF</a>` : ''}
        ${gestao && l.status !== 'conferido' ? '<button class="btn btn-claro btn-mini" data-acao="conferir">Conferir</button>' : ''}
        ${gestao && l.status !== 'devolvido' ? '<button class="btn btn-claro btn-mini" data-acao="devolver">Devolver</button>' : ''}
        ${gestao || l.status !== 'conferido' ? `<button class="btn btn-claro btn-mini" data-acao="editar">Editar</button>
          <button class="btn btn-perigo btn-mini" data-acao="excluir">Excluir</button>` : ''}
      </div></td></tr>`).join('')}</tbody>
    <tfoot><tr><td colspan="${gestao ? 5 : 4}">${num(lotes.length)} lote(s)</td><td class="num">${num(tG)}</td><td class="num">${moeda(tV)}</td><td colspan="3"></td></tr></tfoot>
  </table></div>`;
}
function ligarAcoesLotes(caixa, lotes, recarregar) {
  caixa.addEventListener('click', tentar(async (e) => {
    const b = e.target.closest('[data-acao]');
    if (!b) return;
    const l = lotes().find((x) => x.id === Number(b.closest('tr').dataset.id));
    const acao = b.dataset.acao;
    if (acao === 'editar') editarLote(l, recarregar);
    if (acao === 'excluir') await excluirLote(l, recarregar);
    if (acao === 'protocolo') estado.anexarProtocolo?.(l);
    if (acao === 'conferir') { await api(`/api/lotes/${l.id}/status`, { method: 'PATCH', corpo: { status: 'conferido' } }); avisar('Lote conferido.'); recarregar(); }
    if (acao === 'devolver') {
      const motivo = prompt('Motivo da devolução (aparece para o faturista):', l.observacao || '');
      if (motivo === null) return;
      await api(`/api/lotes/${l.id}/status`, { method: 'PATCH', corpo: { status: 'devolvido', observacao: motivo } });
      avisar('Lote devolvido.'); recarregar();
    }
  }));
}

// Lista de convênios da pessoa com o prazo do portal (do calendário)
function cartaoConvenios(titulo, lista) {
  if (!lista.length) {
    return `<div class="cartao"><h2>${titulo}</h2><div class="apagado">A coordenação ainda não distribuiu convênios para você.</div></div>`;
  }
  const ordenada = [...lista].sort((a, b) => b.aberto_hoje - a.aberto_hoje || a.nome.localeCompare(b.nome));
  return `<div class="cartao"><h2>${titulo} <small class="apagado">${lista.length} convênio(s) · prazo do portal</small></h2>
    <div class="chips">${ordenada.map((c) => `<span class="chip ${c.aberto_hoje ? 'aberto' : ''}"><b>${esc(c.nome)}</b>
      <small>${c.prazo_texto ? esc(c.prazo_texto) : 'sem prazo'}${c.aberto_hoje ? ' · aberto hoje' : ''}${c.tem_xml ? '' : ' · sem XML'}</small></span>`).join('')}</div></div>`;
}

// ---------- Dados lidos do protocolo ----------
// Mostra tudo o que o sistema extraiu do arquivo. Se o lote ainda não foi lançado, não é erro:
// quem fatura pode lançar ali mesmo; quem só passa XML salva e o protocolo se liga ao lote depois.
function quadroExtraidos(d) {
  const x = d.extraidos;
  if (!x) return '';
  const item = (rotulo, valor) => (valor ? `<div><span>${rotulo}</span><b>${valor}</b></div>` : '');
  const lancar = d.loteNaoLancado
    ? (d.podeLancar
      ? `<div class="extraidos-acao"><span>O lote <b>${esc(x.numeroLote)}</b> ainda não está lançado na Fatura.</span>
          <button type="button" class="btn btn-primario btn-mini" data-lancar-lote>Lançar o lote com estes dados</button></div>`
      : `<div class="extraidos-acao"><span>O lote <b>${esc(x.numeroLote)}</b> ainda não está lançado na Fatura. Pode registrar normalmente: conta na sua produção de XML, e quando a Fatura lançar esse lote os dois se ligam sozinhos.</span></div>`)
    : '';
  return `<div class="extraidos"><h3>Dados lidos do arquivo${d.tipo === 'ocr' ? ' <small>(por OCR, confira)</small>' : ''}</h3>
    <div class="extraidos-grade">
      ${item('Lote', esc(x.numeroLote))}
      ${item('Convênio', esc(x.convenioNome))}
      ${item('Guias', x.qtdGuias ? `${x.qtdGuias}${x.guiasTexto ? ` <small>(${esc(x.guiasTexto)})</small>` : ''}` : '')}
      ${item('Valor', x.valorTotal != null ? moeda(x.valorTotal) : '')}
      ${item('Competência', x.competencia ? compBR(x.competencia) : '')}
      ${item('Período', x.periodoInicio ? `${dataBR(x.periodoInicio)}${x.periodoFim && x.periodoFim !== x.periodoInicio ? ` a ${dataBR(x.periodoFim)}` : ''}` : '')}
      ${item('Tipo', esc(x.tipo))}
      ${item('Quem gerou', x.geradoPor ? `${esc(x.faturistaNome || x.geradoPor)} <small>(${esc(x.geradoPorOrigem)})</small>` : '')}
    </div>${lancar}</div>`;
}
// paraQuemAnexou: no Envio de XML a produção vai para quem anexou o arquivo (no Faturamento, para quem gerou o PDF)
function ligarLancarDoProtocolo(d, caixa, redesenhar, paraQuemAnexou = false) {
  const b = caixa.querySelector('[data-lancar-lote]');
  if (!b) return;
  b.addEventListener('click', tentar(async () => {
    const x = d.extraidos;
    if (!x.convenioId && !x.convenioNome) throw new Error('Não deu para ler o convênio. Lance o lote pela aba Fatura.');
    if (!x.qtdGuias || x.valorTotal == null || !x.competencia) throw new Error('Faltam guias, valor ou competência no arquivo. Lance o lote pela aba Fatura.');
    b.disabled = true;
    const r = await api('/api/lotes', { method: 'POST', corpo: {
      numeroLote: x.numeroLote, convenioId: x.convenioId, convenioNome: x.convenioNome, convenioCodigo: x.convenioCodigo,
      qtdGuias: x.qtdGuias, guiasTexto: x.guiasTexto, valorTotal: x.valorTotal, competencia: x.competencia,
      periodoInicio: x.periodoInicio, periodoFim: x.periodoFim, tipo: x.tipo, prestador: x.prestador,
      dataLancamento: hoje(), faturistaId: paraQuemAnexou ? estado.usuario.id : x.faturistaId, geradoPor: x.geradoPor } });
    const dono = paraQuemAnexou ? 'sua produção' : (x.faturistaNome ? `produção de ${x.faturistaNome}` : 'sua produção');
    avisar(`Lote ${x.numeroLote} lançado na ${dono}. Agora registre o protocolo.`);
    await carregarListas();
    const conv = estado.convenios.find((c) => c.id === x.convenioId) || estado.convenios.find((c) => c.nome === x.convenioNome);
    Object.assign(d, { loteId: r.id, loteNaoLancado: false, convenioId: conv?.id ?? d.convenioId, numeroLote: x.numeroLote,
      candidatos: [{ id: r.id, numero_lote: x.numeroLote, convenio_id: conv?.id, convenio: conv?.nome || x.convenioNome,
        faturista: paraQuemAnexou ? estado.usuario.nome : (x.faturistaNome || estado.usuario.nome), qtd_guias: x.qtdGuias, valor_total: x.valorTotal, data_lancamento: hoje() }] });
    redesenhar(d);
  }));
}

// ---------- Quadro "Lançar produção" (sem arquivo) ----------
// A pessoa digita nº do lote, convênio, guias e valor. Na Fatura vira um lote da produção dela;
// no XML, um envio de XML na produção dela.
function cartaoLancar(tipo) {
  const campo = tipo === 'xml' ? 'xml_id' : 'faturista_id';
  const meus = estado.convenios.filter((c) => c.ativo && c[campo] === estado.usuario.id && (tipo !== 'xml' || c.tem_xml));
  const outros = estado.convenios.filter((c) => c.ativo && !meus.includes(c) && (tipo !== 'xml' || c.tem_xml));
  const opc = (l) => l.map((c) => `<option value="${c.id}">${esc(c.nome)}</option>`).join('');
  const mes = hoje().slice(0, 7);
  if (tipo !== 'xml') {
    return `<div class="cartao lancar-cartao">
    <h2>Lançar produção <small class="apagado">O sistema lê seu arquivo, mas se preferir digite</small></h2>
    <form class="lancar" data-tipo="${tipo}">
      <div class="campo"><label>Colaborador</label><input value="${esc(estado.usuario.nome)}" readonly tabindex="-1" class="campo-fixo"></div>
      <div class="campo"><label>Lote</label><input name="numeroLote" required inputmode="numeric" placeholder="ex.: 365118"></div>
      <div class="campo"><label>Convênio</label><input name="convenioNome" required list="lista-convenios" autocomplete="off" placeholder="ex.: Bradesco">
        <datalist id="lista-convenios">${[...meus, ...outros].map((c) => `<option value="${esc(c.nome)}">`).join('')}</datalist></div>
      <div class="campo"><label>Unidade</label><input name="unidade" required maxlength="80" placeholder="ex.: HOB"></div>
      <div class="campo"><label>Quantidade de guias</label><input name="qtdGuias" type="number" min="1" required inputmode="numeric" placeholder="ex.: 10"></div>
      <div class="campo"><label>Valor do protocolo <small class="apagado">(opcional)</small></label><input name="valor" inputmode="decimal" placeholder="ex.: 1.073,60"></div>
      <div class="campo"><label>Data</label><input name="data" type="date" value="${hoje()}" required></div>
      <div class="campo"><label>&nbsp;</label><button class="btn btn-primario" style="justify-content:center">Lançar</button></div>
    </form><div id="regras-lancar"></div></div>`;
  }
  return `<div class="cartao lancar-cartao">
    <h2>Lançar produção <small class="apagado">digite os dados do lote · conta na sua produção de ${tipo === 'xml' ? 'XML' : 'fatura'}</small></h2>
    <form class="lancar" data-tipo="${tipo}">
      <div class="campo"><label>Nº do lote</label><input name="numeroLote" required inputmode="numeric" placeholder="ex.: 365118"></div>
      <div class="campo"><label>Convênio</label><select name="convenioId" required><option value="">Escolha…</option>
        ${meus.length ? `<optgroup label="Meus convênios">${opc(meus)}</optgroup><optgroup label="Todos">${opc(outros)}</optgroup>` : opc(outros)}</select></div>
      <div class="campo"><label>Quantidade de guias</label><input name="qtdGuias" type="number" min="1" required></div>
      <div class="campo"><label>Valor (R$)</label><input name="valor" inputmode="decimal" required placeholder="0,00"></div>
      ${tipo === 'xml' ? '' : `<div class="campo"><label>Competência</label><input name="competencia" type="month" value="${mes}" required></div>`}
      <div class="campo"><label>Data</label><input name="data" type="date" value="${hoje()}" required></div>
      <div class="campo"><label>&nbsp;</label><button class="btn btn-primario" style="justify-content:center">Lançar</button></div>
    </form></div>`;
}
function ligarLancar(depois) {
  const form = $('form.lancar');
  if (!form) return;
  ligarRegrasNoLancar(form);
  form.addEventListener('submit', tentar(async (e) => {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(form));
    const valor = form.dataset.tipo !== 'xml' && !String(v.valor || '').trim() ? 0 : lerValor(v.valor);
    if (Number.isNaN(valor) || valor < 0) throw new Error('Valor inválido.');
    if (form.dataset.tipo === 'xml') {
      const r = await api('/api/xml', { method: 'POST', corpo: { numeroLote: v.numeroLote.trim(), convenioId: v.convenioId, qtdGuias: v.qtdGuias, valorProtocolo: valor, dataEnvio: v.data } });
      avisar(`Lote ${r.numeroLote} lançado na sua produção de XML.${r.amarrado ? ' Já está ligado ao lote da Fatura.' : ''}`);
    } else {
      // Convênio digitado: tem que ser um dos cadastrados (o sistema sugere enquanto a pessoa digita)
      const chave = (t) => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
      const conv = estado.convenios.find((c) => c.ativo && chave(c.nome) === chave(v.convenioNome));
      if (!conv) throw new Error('Convênio não encontrado. Comece a digitar e escolha um da lista.');
      const r = await api('/api/lotes', { method: 'POST', corpo: { numeroLote: v.numeroLote.trim(), convenioId: conv.id, qtdGuias: Number(v.qtdGuias || 0),
        valorTotal: valor, unidade: v.unidade.trim(), competencia: v.data.slice(0, 7), dataLancamento: v.data, faturistaId: estado.usuario.id } });
      avisar(`Lote ${v.numeroLote} (${v.unidade.trim()}) lançado na sua produção.${r.xmlAmarrados ? ' Ligado ao XML já registrado.' : ''}`);
    }
    depois();
  }));
}

// ---------- Aba: Faturamento ----------
async function telaFaturamento() {
  const eu = estado.usuario;
  const meu = veTodos() ? { faturista: eu.id } : {};
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Fatura</h1><p>Olá, ${esc(eu.nome)}. Jogue o arquivo do lote (o PDF do protocolo do lote) e confira os dados antes de salvar. Sua produção fica em <a href="#minha" data-ir-aba="minha">Minha produção</a>.</p></div></div>
    ${cartaoLancar('fatura')}
    <div class="cartao">
      <h2>Arquivo do lote · Fatura</h2>
      <label class="solta" id="solta">
        ${icone('upload')}
        <b>Arraste aqui o arquivo do lote (PDF do protocolo)</b>
        <span>ou clique para escolher · lê lote, convênio, guias, valor e quem gerou · escaneado ou foto passa por OCR</span>
        <input type="file" accept="application/pdf,.pdf,image/png,image/jpeg" hidden id="arquivo">
      </label>
      <div id="revisao"></div>
    </div>
    <div class="cartao">
      <h2>Protocolo do convênio <small class="apagado">comprovante do portal · confere o valor com o lote</small></h2>
      <label class="solta" id="p-solta">
        ${icone('upload')}
        <b>Arraste aqui o protocolo do convênio</b>
        <span>PDF, foto ou o arquivo XML · o sistema acha o seu lote pelo número e compara o valor</span>
        <input type="file" accept=".pdf,.xml,.png,.jpg,.jpeg,application/pdf,text/xml,image/*" hidden id="p-arquivo">
      </label>
      <div id="p-revisao"></div>
    </div>
    <div class="cartao">
      <h2>Meus lotes</h2>
      <div class="filtros">
        <div class="campo"><label>Competência</label><input type="month" id="f-comp"></div>
        <div class="campo"><label>Convênio</label><select id="f-conv">${opcoesConvenio('')}</select></div>
        <div class="campo"><label>Status</label><select id="f-status"><option value="">Todos</option>${Object.entries(STATUS).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></div>
        <div class="campo"><label>Buscar lote</label><input id="f-busca" placeholder="Nº do lote"></div>
      </div>
      <div id="lista"></div>
    </div>
    ${cartaoConvenios('Convênios que eu faturo', meusConvenios('faturista_id'))}`;

  ligarLancar(telaFaturamento);
  let lotes = [];
  const carregar = tentar(async () => {
    lotes = await api(`/api/lotes?${qs({ ...meu, meus: 1, competencia: $('#f-comp').value, convenio: $('#f-conv').value, status: $('#f-status').value, busca: $('#f-busca').value })}`);
    $('#lista').innerHTML = tabelaLotes(lotes);
  });
  ['#f-comp', '#f-conv', '#f-status'].forEach((s) => $(s).addEventListener('change', carregar));
  $('#f-busca').addEventListener('input', carregar);
  ligarAcoesLotes($('#lista'), () => lotes, () => telaFaturamento());
  carregar();

  const solta = $('#solta');
  const enviar = tentar(async (arquivo) => {
    if (!arquivo) return;
    $('#revisao').innerHTML = '<div class="vazio">Lendo o protocolo… (escaneado ou foto leva alguns segundos)</div>';
    const fd = new FormData();
    fd.append('pdf', arquivo);
    let d;
    try { d = await api('/api/lotes/extrair', { method: 'POST', body: fd }); }
    catch (e) { $('#revisao').innerHTML = ''; throw e; }
    mostrarRevisao(d);
  });
  solta.addEventListener('dragover', (e) => { e.preventDefault(); solta.classList.add('arrastando'); });
  solta.addEventListener('dragleave', () => solta.classList.remove('arrastando'));
  solta.addEventListener('drop', (e) => { e.preventDefault(); solta.classList.remove('arrastando'); enviar(e.dataTransfer.files[0]); });
  $('#arquivo').addEventListener('change', (e) => { enviar(e.target.files[0]); e.target.value = ''; });

  // Protocolo do convênio: o faturista anexa; se o valor for diferente do lote, avisa na hora
  let loteEscolhido = null;
  estado.anexarProtocolo = (l) => { loteEscolhido = l; $('#p-arquivo').click(); };
  const psolta = $('#p-solta');
  const lerProtocolo = tentar(async (arquivo) => {
    if (!arquivo) return;
    $('#p-revisao').innerHTML = '<div class="vazio">Lendo o protocolo…</div>';
    const fd = new FormData();
    fd.append('arquivo', arquivo);
    let d;
    try { d = await api('/api/xml/ler?contexto=faturamento', { method: 'POST', body: fd }); }
    catch (e) { $('#p-revisao').innerHTML = ''; throw e; }
    if (loteEscolhido && (!d.loteId || d.loteId !== loteEscolhido.id)) {
      if (d.loteId) d.avisos.unshift(`O arquivo indica o lote ${d.numeroLote}, não o ${loteEscolhido.numero_lote} que você escolheu. Confira.`);
      else Object.assign(d, { loteId: loteEscolhido.id, numeroLote: loteEscolhido.numero_lote, convenioId: loteEscolhido.convenio_id, avisos: [],
        candidatos: [{ ...loteEscolhido, valor_total: loteEscolhido.valor_total }] });
    }
    loteEscolhido = null;
    revisaoProtocolo(d);
  });
  psolta.addEventListener('dragover', (e) => { e.preventDefault(); psolta.classList.add('arrastando'); });
  psolta.addEventListener('dragleave', () => psolta.classList.remove('arrastando'));
  psolta.addEventListener('drop', (e) => { e.preventDefault(); psolta.classList.remove('arrastando'); lerProtocolo(e.dataTransfer.files[0]); });
  $('#p-arquivo').addEventListener('change', (e) => { lerProtocolo(e.target.files[0]); e.target.value = ''; });

  function revisaoProtocolo(d) {
    const escolher = d.candidatos.length > 1;
    const lote = d.candidatos.find((c) => c.id === d.loteId) || (!escolher && d.candidatos[0]);
    const cand = (l) => `${esc(l.numero_lote)} · ${esc(l.convenio)} · ${l.valor_total != null ? moeda(l.valor_total) : ''} · lançado em ${dataBR(l.data_lancamento)}`;
    $('#p-revisao').innerHTML = `<form style="margin-top:18px">
      ${quadroExtraidos(d)}
      ${d.avisos.length ? `<div class="avisos">${d.avisos.map(esc).join('<br>')}</div>` : ''}
      ${lote && !escolher ? `<div class="avisos ok">Lote encontrado: <b>${cand(lote)}</b></div>` : ''}
      ${escolher ? `<div class="campo"><label>Mais de um lote combina. Qual é?</label>${d.candidatos.map((l, i) =>
        `<label class="opcao"><input type="radio" name="loteId" value="${l.id}" ${i === 0 ? 'checked' : ''}> ${cand(l)}</label>`).join('')}</div>` : ''}
      <div class="grade">
        <div class="campo"><label>Nº do lote</label><input name="numeroLote" value="${esc(d.numeroLote)}" ${escolher ? 'disabled' : 'required'}></div>
        <div class="campo"><label>Convênio</label><select name="convenioId" ${escolher ? 'disabled' : 'required'}><option value="">Selecione…</option>
          ${estado.convenios.filter((c) => c.tem_xml || c.id === d.convenioId).map((c) => `<option value="${c.id}" ${c.id === d.convenioId ? 'selected' : ''}>${esc(c.nome)}</option>`).join('')}</select></div>
        <div class="campo"><label>Valor no protocolo do convênio (R$)</label><input name="valorProtocolo" inputmode="decimal" required value="${d.valorProtocolo != null ? valorBR(d.valorProtocolo) : ''}" placeholder="0,00"></div>
        <div class="campo"><label>Nº do protocolo (opcional)</label><input name="protocolo" value="${esc(d.protocolo)}"></div>
        <div class="campo"><label>Data</label><input name="dataEnvio" type="date" value="${hoje()}" required></div>
      </div>
      <p class="apagado" id="p-compara" style="margin:0 0 12px"></p>
      <div class="acoes"><button type="button" class="btn btn-claro" data-cancelar>Cancelar</button><button class="btn btn-primario">Salvar protocolo</button></div></form>`;
    ligarLancarDoProtocolo(d, $('#p-revisao'), revisaoProtocolo);
    const form = $('#p-revisao form');
    // Compara na hora com o valor do lote
    const comparar = () => {
      const escolhido = escolher ? d.candidatos.find((c) => String(c.id) === form.loteId.value) : lote;
      const v = lerValor(form.valorProtocolo.value || 'x');
      const el = $('#p-compara');
      if (!escolhido || escolhido.valor_total == null || Number.isNaN(v)) { el.textContent = ''; return; }
      const igual = Math.abs(v - escolhido.valor_total) < 0.01;
      el.innerHTML = igual ? `<span class="selo conferido">Valor confere com o lote (${moeda(escolhido.valor_total)})</span>`
        : `<span class="selo devolvido">Diferente do lote: sistema ${moeda(escolhido.valor_total)} · convênio ${moeda(v)} — corrija o lote</span>`;
    };
    form.addEventListener('input', comparar);
    comparar();
    $('[data-cancelar]', form).addEventListener('click', () => { $('#p-revisao').innerHTML = ''; });
    form.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(form));
      const mesmo = !escolher && v.numeroLote === d.numeroLote && Number(v.convenioId) === d.convenioId;
      const r = await api('/api/xml', { method: 'POST', corpo: { ...v, arquivoId: d.arquivoId, nomeArquivo: d.nomeArquivo, loteId: escolher ? v.loteId : mesmo ? d.loteId : null } });
      if (r.divergente) avisar(`Protocolo salvo. O valor é diferente do lote ${r.numeroLote}: corrija o lote.`, true);
      else avisar(r.amarrado ? `Protocolo do lote ${r.numeroLote} salvo. Valor confere.` : `Protocolo salvo. Vai amarrar quando o lote ${r.numeroLote} for lançado.`);
      telaFaturamento(); carregarAlertas();
    }));
    $('#p-revisao').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  function mostrarRevisao(d) {
    const avisos = d.avisos.length
      ? `<div class="avisos">${d.avisos.map(esc).join('<br>')}</div>`
      : `<div class="avisos ok">Leitura completa de <b>${esc(d.nomeArquivo)}</b>${d.prestador ? ` · ${esc(d.prestador)}` : ''}. Confira e salve.</div>`;
    $('#revisao').innerHTML = `<form style="margin-top:18px">${avisos}${formLote(d)}
      <div class="acoes"><button type="button" class="btn btn-claro" id="cancelar">Cancelar</button><button class="btn btn-primario">Salvar lote</button></div></form>`;
    $('#cancelar').addEventListener('click', () => { $('#revisao').innerHTML = ''; });
    $('#revisao form').addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const corpo = lerFormLote(e.target, { arquivoId: d.arquivoId, guiasTexto: d.guiasTexto, prestador: d.prestador,
        convenioNome: d.convenioNome, convenioCodigo: d.convenioCodigo, geradoPor: d.geradoPor });
      const r = await api('/api/lotes', { method: 'POST', corpo });
      const dono = estado.faturistas.find((p) => String(p.id) === String(corpo.faturistaId));
      const deOutro = dono && dono.id !== estado.usuario.id ? ` na produção de ${dono.nome}` : '';
      avisar(r.xmlAmarrados ? `Lote ${corpo.numeroLote} salvo${deOutro} e amarrado ao XML já enviado.` : `Lote ${corpo.numeroLote} salvo${deOutro}.`);
      await carregarListas();
      telaFaturamento();
    }));
  }
}

// ---------- Aba: Envio de XML ----------
// Quem passa o XML anexa o protocolo; o sistema acha o lote pelo número e amarra.
// Se o lote ainda não foi lançado, o envio fica "aguardando" e amarra sozinho quando o faturista lançar.
const filtroXml = { responsavel: '', situacao: '', busca: '' };

async function telaXml() {
  const todos = veTodos();
  const f = filtroXml;
  const res = await api(`/api/xml/resumo?${qs({ responsavel: todos ? f.responsavel : '' })}`);
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>XML</h1><p>Depois de passar o XML no portal do convênio, jogue aqui o mesmo arquivo do lote (o PDF do protocolo do lote). Conta na sua produção de XML.</p></div>
      ${todos ? `<div class="campo" style="margin:0;min-width:220px"><label>Responsável pelo XML</label><select id="x-resp">${opcoesPessoa(f.responsavel, 'Toda a equipe')}</select></div>` : ''}</div>
    ${cartaoLancar('xml')}
    <div class="cartao">
      <h2>Arquivo do lote · XML</h2>
      <label class="solta" id="x-solta">
        ${icone('upload')}
        <b>Arraste aqui o arquivo do lote (PDF do protocolo)</b>
        <span>PDF ou foto do lote (ou o arquivo XML) · o sistema lê os dados e procura o número do lote</span>
        <input type="file" accept=".pdf,.xml,.png,.jpg,.jpeg,application/pdf,text/xml,image/*" hidden id="x-arquivo">
      </label>
      <div id="x-revisao"></div>
    </div>
    <div class="kpis">
      <div class="kpi destaque"><span>Lotes aguardando XML</span><b>${num(res.pendentes)}</b><small>${res.pendentesValor == null ? 'lançados pelo faturamento' : `${moeda(res.pendentesValor)} em lotes lançados`}</small></div>
      <div class="kpi"><span>XML enviados no mês</span><b>${num(res.enviadosMes)}</b></div>
      <div class="kpi"><span>Ainda não lançados na Fatura</span><b>${num(res.aguardandoLote)}</b><small>já contam na sua produção de XML</small></div>
    </div>
    <div class="cartao"><h2>Lotes lançados aguardando XML</h2><div id="x-pend"></div></div>
    <div class="cartao">
      <h2>Envios registrados</h2>
      <div class="filtros">
        <div class="campo"><label>Situação</label><select id="x-sit">
          <option value="">Todos</option><option value="amarrado" ${f.situacao === 'amarrado' ? 'selected' : ''}>Já lançado na Fatura</option>
          <option value="aguardando" ${f.situacao === 'aguardando' ? 'selected' : ''}>Ainda não lançado na Fatura</option></select></div>
        <div class="campo"><label>Buscar</label><input id="x-busca" placeholder="Nº do lote ou protocolo" value="${esc(f.busca)}"></div>
      </div>
      <div id="x-envios"></div>
    </div>
    ${todos ? '' : cartaoConvenios('Convênios em que passo o XML', meusConvenios('xml_id'))}`;

  ligarLancar(telaXml);
  let pendentes = [];
  let envios = [];
  const carregarPendentes = tentar(async () => {
    pendentes = await api(`/api/xml/pendentes?${qs({ responsavel: todos ? f.responsavel : '' })}`);
    $('#x-pend').innerHTML = !pendentes.length ? '<div class="vazio">Nenhum lote esperando XML. 🎉</div>' : `<div class="tabela-caixa" style="max-height:420px;overflow:auto"><table>
      <thead><tr><th>Lote</th><th>Convênio</th><th>Faturista</th>${todos ? '<th>XML com</th>' : ''}<th>Lançado em</th><th class="num">Guias</th><th class="num">Valor</th><th>Prazo do portal</th><th></th></tr></thead>
      <tbody>${pendentes.map((l) => `<tr data-id="${l.id}"><td><b>${esc(l.numero_lote)}</b></td><td>${esc(l.convenio)}</td><td>${esc(l.faturista)}</td>
        ${todos ? `<td>${esc(l.responsavel_xml || '—')}</td>` : ''}<td>${dataBR(l.data_lancamento)}</td>
        <td class="num">${l.qtd_guias == null ? '—' : num(l.qtd_guias)}</td><td class="num">${l.valor_total == null ? '—' : moeda(l.valor_total)}</td>
        <td>${l.prazo_texto ? esc(l.prazo_texto) : '—'}${l.aberto_hoje ? ' <span class="selo conferido">aberto hoje</span>' : ''}</td>
        <td><div class="acoes"><button class="btn btn-primario btn-mini" data-anexar>Anexar lote</button>
          <button class="btn btn-claro btn-mini" data-marcar>Marcar enviado</button></div></td></tr>`).join('')}</tbody></table></div>`;
  });
  const carregarEnvios = tentar(async () => {
    envios = await api(`/api/xml?${qs({ responsavel: todos ? f.responsavel : '', situacao: f.situacao, busca: f.busca })}`);
    $('#x-envios').innerHTML = !envios.length ? '<div class="vazio">Nenhum envio registrado.</div>' : `<div class="tabela-caixa" style="max-height:480px;overflow:auto"><table>
      <thead><tr><th>Enviado em</th><th>Lote</th><th>Convênio</th>${todos ? '<th>Quem enviou</th>' : ''}<th>Situação</th><th>Protocolo</th><th></th></tr></thead>
      <tbody>${envios.map((e) => `<tr data-id="${e.id}"><td>${dataBR(e.data_envio)}</td>
        <td><b>${esc(e.numero_lote)}</b>${e.demo ? '<span class="selo demo">demo</span>' : ''}</td><td>${esc(e.convenio)}</td>
        ${todos ? `<td>${esc(e.responsavel)}</td>` : ''}
        <td>${e.lote_id ? `<span class="selo conferido">Lançado na Fatura</span> <small class="apagado">${e.lote_valor == null ? '' : `${num(e.lote_guias)} guias · ${moeda(e.lote_valor)} · `}${esc(e.faturista)}</small>`
          : '<span class="selo lancado" title="Já conta na produção de XML. Quando a Fatura lançar este lote, os dois se ligam sozinhos.">Ainda não lançado na Fatura</span>'}</td>
        <td>${esc(e.protocolo || '—')}${e.valor_protocolo != null ? `<br><small class="apagado">${moeda(e.valor_protocolo)}</small>` : ''}
          ${e.divergente ? '<br><span class="selo devolvido">valor diferente do lote</span>' : ''}</td>
        <td><div class="acoes">${e.arquivo ? `<a class="btn btn-claro btn-mini" href="/api/xml/${e.id}/arquivo" target="_blank">Arquivo</a>` : ''}
          <button class="btn btn-claro btn-mini" data-editar>Editar</button><button class="btn btn-perigo btn-mini" data-excluir>Excluir</button></div></td></tr>`).join('')}</tbody></table></div>`;
  });
  const recarregar = () => telaXml();

  $('#x-resp')?.addEventListener('change', (e) => { f.responsavel = e.target.value; telaXml(); });
  $('#x-sit').addEventListener('change', (e) => { f.situacao = e.target.value; carregarEnvios(); });
  $('#x-busca').addEventListener('input', (e) => { f.busca = e.target.value; carregarEnvios(); });

  // Anexar: lê o arquivo e mostra o que achou. "loteEscolhido" vem do botão da fila de pendentes.
  let loteEscolhido = null;
  const solta = $('#x-solta');
  const ler = tentar(async (arquivo) => {
    if (!arquivo) return;
    $('#x-revisao').innerHTML = '<div class="vazio">Lendo o protocolo…</div>';
    const fd = new FormData();
    fd.append('arquivo', arquivo);
    let d;
    try { d = await api('/api/xml/ler', { method: 'POST', body: fd }); }
    catch (e) { $('#x-revisao').innerHTML = ''; throw e; }
    if (loteEscolhido) {
      if (d.loteId && d.loteId !== loteEscolhido.id) {
        d.avisos.unshift(`O arquivo indica o lote ${d.numeroLote}, não o ${loteEscolhido.numero_lote} que você escolheu. Confira.`);
      } else if (!d.loteId) {
        Object.assign(d, { loteId: loteEscolhido.id, numeroLote: loteEscolhido.numero_lote, convenioId: loteEscolhido.convenio_id,
          candidatos: [loteEscolhido], avisos: [] });
      }
      loteEscolhido = null;
    }
    revisao(d);
  });
  solta.addEventListener('dragover', (e) => { e.preventDefault(); solta.classList.add('arrastando'); });
  solta.addEventListener('dragleave', () => solta.classList.remove('arrastando'));
  solta.addEventListener('drop', (e) => { e.preventDefault(); solta.classList.remove('arrastando'); ler(e.dataTransfer.files[0]); });
  $('#x-arquivo').addEventListener('change', (e) => { ler(e.target.files[0]); e.target.value = ''; });

  function revisao(d) {
    const conveniosXml = estado.convenios.filter((c) => c.tem_xml || c.id === d.convenioId);
    const escolher = d.candidatos.length > 1;
    const cand = (l) => `${esc(l.numero_lote)} · ${esc(l.convenio)}${l.valor_total == null ? '' : ` · ${num(l.qtd_guias)} guias · ${moeda(l.valor_total)}`} · ${esc(l.faturista)} · ${dataBR(l.data_lancamento)}`;
    $('#x-revisao').innerHTML = `<form style="margin-top:18px">
      ${quadroExtraidos(d)}
      ${d.avisos.length ? `<div class="avisos">${d.avisos.map(esc).join('<br>')}</div>` : ''}
      ${d.loteId && !escolher ? `<div class="avisos ok">Amarrado ao lote <b>${cand(d.candidatos.find((c) => c.id === d.loteId) || d.candidatos[0])}</b></div>` : ''}
      ${escolher ? `<div class="campo"><label>Mais de um lote combina. Qual é?</label>${d.candidatos.map((l, i) =>
        `<label class="opcao"><input type="radio" name="loteId" value="${l.id}" ${i === 0 ? 'checked' : ''}> ${cand(l)}</label>`).join('')}</div>` : ''}
      <div class="grade">
        <div class="campo"><label>Nº do lote</label><input name="numeroLote" value="${esc(d.numeroLote)}" ${escolher ? 'disabled' : 'required'}></div>
        <div class="campo"><label>Convênio</label><select name="convenioId" ${escolher ? 'disabled' : 'required'}><option value="">Selecione…</option>
          ${conveniosXml.map((c) => `<option value="${c.id}" ${c.id === d.convenioId ? 'selected' : ''}>${esc(c.nome)}</option>`).join('')}</select></div>
        <div class="campo"><label>Data do envio</label><input name="dataEnvio" type="date" value="${hoje()}" required></div>
        <div class="campo"><label>Protocolo do portal (opcional)</label><input name="protocolo" value="${esc(d.protocolo)}"></div>
        <div class="campo"><label>Valor no protocolo do convênio (R$)</label><input name="valorProtocolo" inputmode="decimal" value="${d.valorProtocolo != null ? valorBR(d.valorProtocolo) : ''}" placeholder="0,00">
          <div class="guias-regra">Se for diferente do valor lançado, o faturista é avisado para corrigir.</div></div>
        <div class="campo"><label>Quantidade de guias</label><input name="qtdGuias" type="number" min="1" value="${esc(d.extraidos?.qtdGuias || '')}">
          ${d.extraidos?.guiasTexto ? `<div class="guias-regra">No PDF: ${esc(d.extraidos.guiasTexto)} → conta ${esc(d.extraidos.qtdGuias)}</div>` : ''}</div>
        ${todos ? `<div class="campo"><label>Quem enviou</label><select name="responsavelId">${opcoesFaturista(estado.usuario.id, false)}</select></div>` : ''}
      </div>
      <div class="campo"><label>Observação</label><textarea name="observacao" rows="2"></textarea></div>
      ${d.nomeArquivo ? `<p class="apagado" style="margin:0 0 12px">Arquivo: ${esc(d.nomeArquivo)}${d.tipo === 'ocr' ? ' · lido por OCR' : ''}</p>` : ''}
      <div class="acoes"><button type="button" class="btn btn-claro" data-cancelar>Cancelar</button><button class="btn btn-primario">Registrar (conta na minha produção)</button></div></form>`;
    ligarLancarDoProtocolo(d, $('#x-revisao'), revisao, true);
    $('#x-revisao [data-cancelar]').addEventListener('click', () => { $('#x-revisao').innerHTML = ''; });
    $('#x-revisao form').addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(e.target));
      // Se a pessoa mudou o número ou o convênio, o servidor procura o lote de novo
      const mesmoLote = !escolher && v.numeroLote === d.numeroLote && Number(v.convenioId) === d.convenioId;
      const corpo = { ...v, arquivoId: d.arquivoId, nomeArquivo: d.nomeArquivo, loteId: escolher ? v.loteId : mesmoLote ? d.loteId : null };
      const r = await api('/api/xml', { method: 'POST', corpo });
      if (r.divergente) avisar(`Valor diferente do lançado no lote ${r.numeroLote}. ${r.faturista} foi avisado(a) para corrigir.`, true);
      else avisar(r.amarrado ? `XML do lote ${r.numeroLote} registrado e amarrado.` : `XML registrado. Vai amarrar quando o lote ${r.numeroLote} for lançado.`);
      recarregar();
    }));
    $('#x-revisao').scrollIntoView({ behavior: 'smooth', block: 'start' });
  }

  $('#x-pend').addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-id]');
    if (!tr) return;
    const l = pendentes.find((x) => x.id === Number(tr.dataset.id));
    if (e.target.closest('[data-anexar]')) { loteEscolhido = l; $('#x-arquivo').click(); }
    if (e.target.closest('[data-marcar]')) {
      revisao({ loteId: l.id, numeroLote: l.numero_lote, convenioId: l.convenio_id, candidatos: [l], avisos: [], protocolo: '', arquivoId: null, nomeArquivo: '' });
    }
  });
  $('#x-envios').addEventListener('click', tentar(async (e) => {
    const tr = e.target.closest('tr[data-id]');
    if (!tr) return;
    const env = envios.find((x) => x.id === Number(tr.dataset.id));
    if (e.target.closest('[data-excluir]')) {
      if (!confirm(`Excluir o registro de XML do lote ${env.numero_lote}?`)) return;
      await api(`/api/xml/${env.id}`, { method: 'DELETE' });
      avisar('Envio excluído.'); recarregar();
    }
    if (e.target.closest('[data-editar]')) {
      modal(`<h2>Editar envio do lote ${esc(env.numero_lote)}</h2><form><div class="grade">
        <div class="campo"><label>Nº do lote</label><input name="numeroLote" value="${esc(env.numero_lote)}" required></div>
        <div class="campo"><label>Convênio</label><select name="convenioId">${opcoesConvenio(env.convenio_id, false)}</select></div>
        <div class="campo"><label>Data do envio</label><input name="dataEnvio" type="date" value="${env.data_envio}" required></div>
        <div class="campo"><label>Protocolo do portal</label><input name="protocolo" value="${esc(env.protocolo)}"></div>
        <div class="campo"><label>Valor no protocolo (R$)</label><input name="valorProtocolo" inputmode="decimal" value="${env.valor_protocolo != null ? valorBR(env.valor_protocolo) : ''}"></div>
        <div class="campo"><label>Quantidade de guias</label><input name="qtdGuias" type="number" min="1" value="${esc(env.qtd_guias ?? env.lote_guias ?? '')}"></div></div>
        <div class="campo"><label>Observação</label><textarea name="observacao" rows="2">${esc(env.observacao)}</textarea></div>
        <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`,
      (el, fechar) => $('form', el).addEventListener('submit', tentar(async (ev) => {
        ev.preventDefault();
        const r = await api(`/api/xml/${env.id}`, { method: 'PUT', corpo: Object.fromEntries(new FormData(ev.target)) });
        fechar(); avisar(r.amarrado ? 'Envio salvo. O lote já está lançado na Fatura.' : 'Envio salvo. O lote ainda não foi lançado na Fatura.'); recarregar();
      })));
    }
  }));
  carregarPendentes();
  carregarEnvios();
}

// ---------- Aba: Minha produção ----------
// O faturista vê rapidamente o que produziu: lotes lançados (Faturamento) e lotes anexados (Envio de XML).
// ---------- Visão geral: a produção da própria pessoa, os prazos e os últimos lotes ----------
const vg = { periodo: '', busca: '', convenio: '', status: '', pagina: 1 };
const mesISO = (d) => d.toISOString().slice(0, 7);
const nomeMes = (ym) => { const [a, m] = ym.split('-').map(Number); const t = new Date(a, m - 1, 1).toLocaleDateString('pt-BR', { month: 'long', year: 'numeric' }); return t[0].toUpperCase() + t.slice(1); };

async function telaInicio() {
  const eu = estado.usuario;
  const agora = new Date();
  const meses = [mesISO(agora), mesISO(new Date(agora.getFullYear(), agora.getMonth() - 1, 1)), mesISO(new Date(agora.getFullYear(), agora.getMonth() - 2, 1))];
  if (!vg.periodo) vg.periodo = meses[0];
  const [lotes, cal] = await Promise.all([api(`/api/lotes?faturista=${eu.id}`), api('/api/calendario/proximos').catch(() => ({ entregas: [] }))]);
  const meus = lotes.filter((l) => l.faturista_id === eu.id && !l.demo);
  const doPeriodo = () => meus.filter((l) => vg.periodo === 'todos' || (l.data_lancamento || '').startsWith(vg.periodo));
  const prazos = cal.entregas.filter((e) => !e.concluido);
  const meusPrazos = prazos.filter((e) => e.meu);
  const proximo = (meusPrazos[0] || prazos[0]);
  const primeiroNome = eu.nome.split(' ')[0];

  $('#conteudo').innerHTML = `
    <div class="topo vg-topo"><div><div class="vg-sobre">PORTAL DO COLABORADOR</div><h1>Olá, ${esc(primeiroNome)}</h1><p>Sua produção, seus lotes e seus prazos em um só lugar.</p></div>
      <div class="vg-acoes"><label class="vg-periodo">Período<select id="vg-periodo">${meses.map((m) => `<option value="${m}">${nomeMes(m)}</option>`).join('')}<option value="todos">Todos os períodos</option></select></label>
        <button class="btn btn-primario" data-ir-aba="faturamento">${icone('mais')} Nova produção</button></div></div>
    ${proximo ? `<div class="vg-aviso">${icone('relogio')}<div><b>${esc(proximo.convenio)}: entrega em ${dataBR(proximo.data)}</b><span>${meusPrazos.length ? 'Convênio seu no calendário.' : 'Próxima entrega da equipe no calendário.'} Entregue ao setor 1 dia antes.</span></div><button class="link-faq" data-ir-aba="calendario">Ver calendário</button></div>` : ''}
    <div class="vg-metricas" id="vg-metricas"></div>
    <div class="vg-grade">
      <section class="cartao vg-grafico"><h2>Produção por semana <small class="apagado">valor lançado, por dias do mês</small></h2><div id="vg-barras" class="vg-barras"></div></section>
      <section class="cartao vg-prazos"><h2>Próximos prazos</h2>${prazos.length ? prazos.slice(0, 6).map((e) => `<div class="vg-prazo ${e.meu ? 'meu' : ''}">${icone('calendario')}<span>${esc(e.convenio)}</span><b>${dataBR(e.data).slice(0, 5)}</b></div>`).join('') : '<div class="vazio">Nenhuma entrega marcada nos próximos dias.</div>'}
        <button class="link-faq" data-ir-aba="calendario">Ver calendário completo</button></section>
    </div>
    <section class="cartao"><h2>Últimos lotes <span class="acoes"><button class="btn btn-claro btn-mini" id="vg-csv">${icone('baixar')} Exportar CSV</button></span></h2>
      <div class="vg-filtros"><label class="vg-busca">${icone('busca')}<input id="vg-busca" type="search" placeholder="Buscar lote ou unidade" value="${esc(vg.busca)}"></label>
        <select id="vg-conv"><option value="">Todos os convênios</option>${[...new Set(meus.map((l) => l.convenio))].sort().map((c) => `<option ${vg.convenio === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
        <select id="vg-status"><option value="">Todas as situações</option>${Object.entries(STATUS).map(([k, v]) => `<option value="${k}" ${vg.status === k ? 'selected' : ''}>${v}</option>`).join('')}</select>
        <button class="link-faq" id="vg-limpar">Limpar filtros</button></div>
      <div id="vg-tabela"></div></section>`;
  $('#vg-periodo').value = vg.periodo;

  const filtrados = () => {
    const q = vg.busca.trim().toLowerCase();
    return doPeriodo().filter((l) => (!q || `${l.numero_lote} ${l.unidade}`.toLowerCase().includes(q)) && (!vg.convenio || l.convenio === vg.convenio) && (!vg.status || l.status === vg.status));
  };
  const metricas = () => {
    const rows = doPeriodo();
    const total = rows.reduce((s, l) => s + l.valor_total, 0), guias = rows.reduce((s, l) => s + (l.qtd_guias || 0), 0);
    const devolvidos = rows.filter((l) => l.status === 'devolvido').length;
    const card = (ic, rot, val, dica, cls = '') => `<article class="vg-metrica ${cls}"><span class="vg-ic">${icone(ic)}</span><small>${rot}</small><b>${val}</b><span>${dica}</span></article>`;
    $('#vg-metricas').innerHTML = card('dinheiro', 'Produção do período', moeda(total), `${num(rows.length)} lote(s)`)
      + card('guias', 'Guias lançadas', num(guias), vg.periodo === 'todos' ? 'desde o início' : nomeMes(vg.periodo))
      + card('alerta', 'Devolvidos', num(devolvidos), devolvidos ? 'precisam de correção' : 'nenhum lote devolvido', devolvidos ? 'atencao' : '');
    // Semanas do mês (1–7, 8–14, 15–21, 22–28, 29–31)
    const sem = [0, 0, 0, 0, 0];
    rows.forEach((l) => { sem[Math.min(4, Math.floor((Number((l.data_lancamento || '').slice(8, 10)) - 1) / 7))] += l.valor_total; });
    const max = Math.max(...sem, 1);
    $('#vg-barras').innerHTML = rows.length ? sem.map((v, i) => `<div class="vg-barra"><small>${v ? moedaCurta(v) : ''}</small><div style="height:${Math.max(v ? 4 : 0, (v / max) * 100)}%" title="${moeda(v)}"></div><span>${['1-7', '8-14', '15-21', '22-28', '29-31'][i]}</span></div>`).join('')
      : '<div class="vazio">Nenhum lote lançado neste período.</div>';
  };
  const POR_PAGINA = 8;
  const tabela = () => {
    const rows = filtrados(), paginas = Math.max(1, Math.ceil(rows.length / POR_PAGINA));
    vg.pagina = Math.min(vg.pagina, paginas);
    const fatia = rows.slice((vg.pagina - 1) * POR_PAGINA, vg.pagina * POR_PAGINA);
    $('#vg-tabela').innerHTML = `<div class="tabela-caixa"><table><thead><tr><th>Lote</th><th>Convênio / unidade</th><th>Data</th><th class="num">Guias</th><th class="num">Valor</th><th>Situação</th><th></th></tr></thead>
      <tbody>${fatia.map((l) => `<tr><td><b>${esc(l.numero_lote)}</b></td><td>${esc(l.convenio)}${l.unidade ? `<br><small class="apagado">${esc(l.unidade)}</small>` : ''}</td><td>${dataBR(l.data_lancamento)}</td>
        <td class="num">${num(l.qtd_guias)}</td><td class="num">${moeda(l.valor_total)}</td><td><span class="selo ${l.status}">${STATUS[l.status]}</span></td>
        <td><button class="btn btn-claro btn-mini" data-vg-lote="${l.id}">Detalhes</button></td></tr>`).join('') || '<tr><td colspan="7" class="vazio">Nenhum lote encontrado. Ajuste os filtros ou lance uma nova produção.</td></tr>'}</tbody></table></div>
      <div class="vg-rodape"><span class="apagado">${rows.length ? `Mostrando ${(vg.pagina - 1) * POR_PAGINA + 1}–${Math.min(vg.pagina * POR_PAGINA, rows.length)} de ${rows.length} lote(s)` : '0 lotes'}</span>
        <span class="vg-paginas"><button class="btn btn-claro btn-mini" data-vg-pag="-1" ${vg.pagina === 1 ? 'disabled' : ''}>‹</button> ${vg.pagina} / ${paginas} <button class="btn btn-claro btn-mini" data-vg-pag="1" ${vg.pagina === paginas ? 'disabled' : ''}>›</button></span></div>`;
  };
  const tudo = () => { metricas(); tabela(); };
  $('#vg-periodo').addEventListener('change', (e) => { vg.periodo = e.target.value; vg.pagina = 1; tudo(); });
  $('#vg-busca').addEventListener('input', (e) => { vg.busca = e.target.value; vg.pagina = 1; tabela(); });
  $('#vg-conv').addEventListener('change', (e) => { vg.convenio = e.target.value; vg.pagina = 1; tabela(); });
  $('#vg-status').addEventListener('change', (e) => { vg.status = e.target.value; vg.pagina = 1; tabela(); });
  $('#vg-limpar').addEventListener('click', () => { Object.assign(vg, { busca: '', convenio: '', status: '', pagina: 1 }); $('#vg-busca').value = ''; $('#vg-conv').value = ''; $('#vg-status').value = ''; tabela(); });
  $('#vg-tabela').addEventListener('click', (e) => {
    const p = e.target.closest('[data-vg-pag]');
    if (p) { vg.pagina += Number(p.dataset.vgPag); tabela(); return; }
    const b = e.target.closest('[data-vg-lote]');
    if (!b) return;
    const l = meus.find((x) => String(x.id) === b.dataset.vgLote);
    modal(`<h2>Lote ${esc(l.numero_lote)}</h2><dl class="md-lista">${[['Convênio', l.convenio], ['Unidade', l.unidade || '—'], ['Competência', l.competencia || '—'], ['Lançado em', dataBR(l.data_lancamento)],
      ['Guias', num(l.qtd_guias)], ['Valor', moeda(l.valor_total)], ['Situação', STATUS[l.status]], ['Lançado por', l.lancado_por || '—']].map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
      ${l.observacao ? `<p class="conv-obs">${esc(l.observacao)}</p>` : ''}
      <div class="rodape">${l.arquivo ? `<a class="btn btn-claro" href="/api/lotes/${l.id}/pdf" target="_blank" rel="noopener">Ver PDF</a>` : ''}<button type="button" class="btn btn-primario" data-fechar>Fechar</button></div>`);
  });
  $('#vg-csv').addEventListener('click', () => {
    const rows = filtrados();
    if (!rows.length) return avisar('Não há lotes para exportar com esses filtros.', true);
    const cel = (v) => `"${String(v ?? '').replace(/^[=+@\-\t\r]/, "'$&").replace(/"/g, '""')}"`;
    const linhas = [['Lote', 'Convênio', 'Unidade', 'Data', 'Guias', 'Valor', 'Situação'],
      ...rows.map((l) => [l.numero_lote, l.convenio, l.unidade, dataBR(l.data_lancamento), l.qtd_guias, l.valor_total.toFixed(2).replace('.', ','), STATUS[l.status]])];
    const url = URL.createObjectURL(new Blob([`\uFEFF${linhas.map((r) => r.map(cel).join(';')).join('\r\n')}`], { type: 'text/csv;charset=utf-8' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: `meus-lotes-${vg.periodo}.csv` });
    document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 2000);
    avisar('CSV exportado com os filtros atuais.');
  });
  tudo();
}

async function telaMinha() {
  const per = estadoPeriodo;
  const p = await api(`/api/minha-producao?${qs({ inicio: per.inicio, fim: per.fim })}`);
  const kpis = (d, rotulo) => `<div class="kpis">
      <div class="kpi destaque"><span>Valor · ${esc(rotuloPeriodo())}</span><b>${moeda(d.valor)}</b></div>
      <div class="kpi"><span>Guias</span><b>${num(d.guias)}</b></div>
      <div class="kpi"><span>${rotulo}</span><b>${num(d.qtd)}</b></div>
      <div class="kpi"><span>Valor médio por guia</span><b>${moeda(d.guias ? d.valor / d.guias : 0)}</b></div></div>`;
  const valorDe = (g) => (p.fatura ? g.lotes : g.xmls);
  const maxV = Math.max(1, ...p.serie.map(valorDe));
  const rot = (k) => (p.porMes ? mesCurto(k) : `${Number(k.slice(8))}`);
  const grafico = !p.serie.length ? '<div class="vazio">Sem produção no período.</div>' : `<div class="dias-mes">${p.serie.map((g) => {
    const v = valorDe(g);
    const fds = !p.porMes && new Date(`${g.periodo}T12:00:00`).getDay() % 6 === 0;
    const atual = p.porMes ? g.periodo === p.hoje.slice(0, 7) : g.periodo === p.hoje;
    return `<div class="dia-col ${atual ? 'hoje' : ''} ${fds ? 'fds' : ''}" title="${p.porMes ? mesCurto(g.periodo) : dataBR(g.periodo)}: ${p.fatura ? `${moeda(g.lotes)} · ${g.lotesQtd} lote(s)` : ''}${p.xml ? ` · ${g.xmls} anexado(s)` : ''}">
      <em>${v ? (p.fatura ? moedaCurta(v).replace('R$ ', '') : v) : ''}</em><div class="pilar" style="height:${(v / maxV) * 100}%"></div><small>${rot(g.periodo)}</small></div>`;
  }).join('')}</div>`;
  const tabela = (linhas, xml) => (!linhas.length ? '<div class="vazio">Nada no período.</div>' : `<div class="tabela-caixa" style="max-height:460px;overflow:auto"><table>
    <thead><tr><th>Lote</th><th>Convênio</th><th>Data</th><th class="num">Guias</th><th class="num">Valor</th><th>${xml ? 'Situação' : 'Status'}</th></tr></thead>
    <tbody>${linhas.map((l) => `<tr><td><b>${esc(l.numero_lote)}</b></td><td>${esc(l.convenio)}</td><td>${dataBR(l.data)}</td>
      <td class="num">${l.guias ? num(l.guias) : '—'}</td><td class="num">${l.valor ? moeda(l.valor) : '—'}</td>
      <td>${xml ? (l.amarrado ? '<span class="selo conferido">Lançado na Fatura</span>' : '<span class="selo lancado">Ainda não lançado na Fatura</span>') : `<span class="selo ${l.status}">${STATUS[l.status]}</span>`}</td></tr>`).join('')}</tbody></table></div>`);

  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Minha produção</h1><p>O que você produziu, ${esc(estado.usuario.nome)}. Escolha o período.</p></div></div>
    ${barraPeriodo()}
    ${p.fatura ? `<h2 class="secao">Fatura <small>lotes lançados na aba Fatura</small></h2>${kpis(p.lotes, 'Lotes')}` : ''}
    ${p.xml ? `<h2 class="secao">XML <small>lotes que você anexou na aba XML</small></h2>${kpis(p.xmls, 'Lotes anexados')}` : ''}
    <div class="cartao"><h2>${p.porMes ? 'Mês a mês' : 'Dia a dia'} <small class="apagado">${p.fatura ? 'valor lançado' : 'lotes anexados'}</small></h2>${grafico}</div>
    <div class="duas">
      ${p.fatura ? `<div class="cartao"><h2>Convênios · Fatura</h2>${barras(p.convenios.map((c) => ({ grupo: c.grupo, valor: c.valor, guias: c.qtd })))}</div>` : ''}
      ${p.xml ? `<div class="cartao"><h2>Convênios · XML</h2>${barras(p.conveniosXml.map((c) => ({ grupo: c.grupo, valor: c.valor, guias: c.qtd })))}</div>` : ''}
    </div>
    ${p.fatura ? `<div class="cartao"><h2>Lotes lançados no período</h2>${tabela(p.listaLotes, false)}</div>` : ''}
    ${p.xml ? `<div class="cartao"><h2>Lotes anexados no período (XML)</h2>${tabela(p.listaXmls, true)}</div>` : ''}`;
  ligarPeriodo(telaMinha);
}

// ---------- Filtro de período (Fatura e Minha produção usam o mesmo) ----------
const estadoPeriodo = { rapido: 'mes', inicio: inicioMes(), fim: hoje() };
const PERIODOS_RAPIDOS = [['hoje', 'Hoje'], ['semana', 'Semana'], ['mes', 'Mês'], ['ano', 'Ano'], ['tudo', 'Tudo']];
function aplicarRapido(k) {
  const d = new Date();
  const seg = new Date(d); seg.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  Object.assign(estadoPeriodo, { rapido: k, fim: hoje(),
    inicio: { hoje: hoje(), semana: isoLocal(seg), mes: inicioMes(), ano: inicioAno(), tudo: '' }[k] });
}
function rotuloPeriodo() {
  const p = estadoPeriodo;
  const nomes = { hoje: 'hoje', semana: 'nesta semana', mes: 'neste mês', ano: 'neste ano', tudo: 'todo o período' };
  if (p.rapido && nomes[p.rapido]) return nomes[p.rapido];
  return `${p.inicio ? dataBR(p.inicio) : 'início'} a ${dataBR(p.fim)}`;
}
function barraPeriodo(titulo = '') {
  const p = estadoPeriodo;
  return `<div class="periodo">${titulo ? `<b>${titulo}</b>` : ''}
    <div class="alternar">${PERIODOS_RAPIDOS.map(([k, v]) => `<button type="button" data-periodo="${k}" class="${p.rapido === k ? 'ativo' : ''}">${v}</button>`).join('')}</div>
    <label>De <input type="date" data-per="inicio" value="${p.inicio || ''}"></label>
    <label>Até <input type="date" data-per="fim" value="${p.fim || ''}"></label></div>`;
}
function ligarPeriodo(redesenhar) {
  $$('[data-periodo]').forEach((b) => b.addEventListener('click', () => { aplicarRapido(b.dataset.periodo); redesenhar(); }));
  $$('[data-per]').forEach((i) => i.addEventListener('change', () => {
    estadoPeriodo[i.dataset.per] = i.value || (i.dataset.per === 'fim' ? hoje() : '');
    estadoPeriodo.rapido = '';
    redesenhar();
  }));
}

// ---------- Aba: Calendário de entregas ----------
// Quais convênios entregar em cada dia. A pessoa marca como entregue o que é dela;
// a coordenação monta o mês (adiciona, tira, marca feriado).
const REGRAS_CALENDARIO = [
  'Entregar os protocolos com as guias na ORDEM do relatório (alfabética ou por data de atendimento).',
  'Entregar as faturas pelo menos 1 dia antes da data de envio, conforme o calendário.',
  'Sempre conferir o VALOR do protocolo impresso com o do sistema (Tasy): os dois precisam estar iguais.',
  'Protocolo com erro: corrigir as guias. Nunca tirar guias do protocolo sem arrumá-las.',
  'Não deixar protocolo em provisório; se for o caso, pedir a exclusão. Facilita o fechamento.',
];
const DIAS_SEMANA = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];
const NOMES_MES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'];
const estadoCal = { mes: '', filtro: '', pessoa: '' };

async function telaCalendario() {
  const s = estadoCal;
  const coord = estado.usuario.abas.includes('gestao'); // supervisão e coordenação montam o calendário
  if (!s.mes) s.mes = hoje().slice(0, 7);
  if (!s.filtro) s.filtro = veTodos() ? 'todos' : 'meus';
  if (estado.usuario.publico) s.filtro = 'todos';
  const [cal, prox] = await Promise.all([api(`/api/calendario?mes=${s.mes}`), api('/api/calendario/proximos')]);
  const [ano, mes] = s.mes.split('-').map(Number);

  const visivel = (e) => {
    if (s.pessoa) return e.faturista_id === Number(s.pessoa) || e.xml_id === Number(s.pessoa);
    return s.filtro === 'meus' ? e.meu : true;
  };
  const porDia = {};
  for (const e of cal.entregas) (porDia[e.data] ||= []).push(e);
  const feriados = Object.fromEntries(cal.feriados.map((f) => [f.data, f.descricao]));

  const linhaEntrega = (e, comData = false) => `<div class="entrega ${e.meu ? 'minha' : ''} ${e.concluido ? 'feita' : ''}" data-id="${e.id}"
      title="${estado.usuario.publico ? '' : esc(`Fatura: ${e.faturista || '—'} · XML: ${e.tem_xml ? e.responsavel_xml || '—' : 'sem XML'}${e.concluido ? ` · entregue por ${e.concluido_por}` : ''}`)}">
      ${e.pode_concluir ? `<input type="checkbox" data-concluir ${e.concluido ? 'checked' : ''} aria-label="Marcar ${esc(e.convenio)} como entregue">` : '<span class="ponto"></span>'}
      <span class="nome">${esc(e.convenio)}${e.observacao ? ` <small>${esc(e.observacao)}</small>` : ''}${comData && !estado.usuario.publico ? ` <small>· ${esc(e.faturista || 'sem faturista')}</small>` : ''}</span>
      ${coord ? '<button class="tirar" data-tirar title="Tirar do calendário">×</button>' : ''}</div>`;

  // Grade do mês
  const primeiro = new Date(ano, mes - 1, 1);
  const diasNoMes = new Date(ano, mes, 0).getDate();
  const celulas = [];
  for (let i = 0; i < primeiro.getDay(); i++) celulas.push('<div class="dia vazio"></div>');
  for (let d = 1; d <= diasNoMes; d++) {
    const iso = `${s.mes}-${String(d).padStart(2, '0')}`;
    const todas = porDia[iso] || [];
    const mostrar = todas.filter(visivel);
    const ocultas = todas.length - mostrar.length;
    const semana = new Date(ano, mes - 1, d).getDay();
    celulas.push(`<div class="dia ${iso === cal.hoje ? 'hoje' : ''} ${semana === 0 || semana === 6 ? 'fds' : ''} ${feriados[iso] ? 'feriado' : ''} ${todas.length ? '' : 'sem'}" data-dia="${iso}">
      <div class="dia-topo"><b>${d}</b><span class="dsem">${DIAS_SEMANA[semana]}</span>${feriados[iso] ? `<span class="selo devolvido">${esc(feriados[iso])}</span>` : ''}
        ${coord ? '<button class="mais" data-adicionar title="Adicionar convênio neste dia">+</button>' : ''}</div>
      ${mostrar.map((e) => linhaEntrega(e)).join('')}
      ${ocultas ? `<small class="apagado">+${ocultas} de outras pessoas</small>` : ''}</div>`);
  }

  // Próximas entregas (hoje e os próximos dias com entrega)
  const proxDias = [...new Set(prox.entregas.map((e) => e.data))];
  const amanhaIso = isoLocal(new Date(Date.now() + 864e5));
  const rotuloDia = (iso) => {
    const dt = new Date(`${iso}T12:00:00`);
    const base = `${DIAS_SEMANA[dt.getDay()]} ${dataBR(iso).slice(0, 5)}`;
    return iso === prox.hoje ? `Hoje · ${base}` : iso === amanhaIso ? `Amanhã · ${base}` : base;
  };
  const proxHtml = proxDias.map((iso) => {
    const lista = prox.entregas.filter((e) => e.data === iso).filter(visivel);
    if (!lista.length) return '';
    const feitas = lista.filter((e) => e.concluido).length;
    return `<div class="prox-dia"><h3>${rotuloDia(iso)} <small>${feitas}/${lista.length} entregues</small></h3>${lista.map((e) => linhaEntrega(e, true)).join('')}</div>`;
  }).join('') || '<div class="apagado">Nada para entregar nos próximos dias.</div>';

  const portais = estado.convenios.filter((c) => c.ativo && c.prazo_texto && (s.filtro !== 'meus' || c.faturista_id === estado.usuario.id || c.xml_id === estado.usuario.id));
  const mesAnt = new Date(ano, mes - 2, 1);
  const mesProx = new Date(ano, mes, 1);
  const ym = (dt) => `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, '0')}`;
  const totalVisiveis = cal.entregas.filter(visivel);

  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Calendário de entregas</h1><p>Quais convênios entregar em cada dia. Entregue a fatura ao setor pelo menos 1 dia antes.</p></div>
      <div class="acoes">
        <div class="alternar ${estado.usuario.publico ? 'oculto' : ''}"><button data-filtro="meus" class="${s.filtro === 'meus' && !s.pessoa ? 'ativo' : ''}">Meus convênios</button><button data-filtro="todos" class="${s.filtro === 'todos' && !s.pessoa ? 'ativo' : ''}">Todos</button></div>
        ${veTodos() ? `<select id="cal-pessoa" style="width:auto">${opcoesPessoa(s.pessoa, 'Filtrar por pessoa')}</select>` : ''}
        <button class="btn btn-claro" data-imprimir>Imprimir</button>
      </div></div>
    <div class="cartao"><h2>Próximas entregas <small class="apagado">marque quando entregar</small></h2><div class="prox">${proxHtml}</div></div>
    <div class="cartao">
      <h2><span class="mes-nav"><button class="btn btn-claro btn-mini" data-mes="${ym(mesAnt)}">‹</button>
        <span>${NOMES_MES[mes - 1][0].toUpperCase() + NOMES_MES[mes - 1].slice(1)} de ${ano}</span><button class="btn btn-claro btn-mini" data-mes="${ym(mesProx)}">›</button>
        ${s.mes !== hoje().slice(0, 7) ? `<button class="btn btn-claro btn-mini" data-mes="${hoje().slice(0, 7)}">Hoje</button>` : ''}</span>
        <small class="apagado">${totalVisiveis.filter((e) => e.concluido).length}/${totalVisiveis.length} entregues no mês</small></h2>
      ${cal.entregas.length || cal.feriados.length ? '' : `<div class="avisos">Este mês ainda não tem calendário.${coord ? ' Use o + em cada dia para montar.' : ' A coordenação ainda vai montar.'}</div>`}
      <div class="cal-cabeca">${DIAS_SEMANA.map((d) => `<span>${d}</span>`).join('')}</div>
      <div class="cal-grade">${celulas.join('')}</div>
      <p class="apagado legenda"><span class="entrega minha exemplo"><span class="ponto"></span><span class="nome">Seu convênio</span></span>
        <span class="entrega exemplo"><span class="ponto"></span><span class="nome">De outra pessoa</span></span> Passe o mouse para ver quem fatura e quem passa o XML.</p>
    </div>
    <div class="duas">
      <div class="cartao"><h2>Portais fixos <small class="apagado">${coord ? 'clique num convênio para mudar o prazo' : 'prazo de cada portal no mês'}</small></h2>
        <div class="chips">${portais.map((c) => `<${coord ? 'button type="button"' : 'span'} class="chip ${c.aberto_hoje ? 'aberto' : ''} ${coord ? 'editavel' : ''}" data-prazo-conv="${c.id}"><b>${esc(c.nome)}</b><small>${esc(c.prazo_texto)}${c.aberto_hoje ? ' · aberto hoje' : ''}</small></${coord ? 'button' : 'span'}>`).join('') || '<span class="apagado">Nenhum.</span>'}</div>
        ${coord ? `<div class="campo" style="margin:14px 0 0;max-width:320px"><label>Definir prazo de outro convênio</label>
          <select id="prazo-outro"><option value="">Escolha…</option>${estado.convenios.filter((c) => c.ativo && !c.prazo_texto).map((c) => `<option value="${c.id}">${esc(c.nome)}</option>`).join('')}</select></div>` : ''}</div>
      <div class="cartao"><h2>Regras do calendário</h2><ol class="regras">${REGRAS_CALENDARIO.map((r) => `<li>${esc(r)}</li>`).join('')}</ol></div>
    </div>`;

  // Navegação e filtros
  $('#conteudo').onclick = tentar(async (e) => {
    const alvo = e.target;
    if (alvo.closest('[data-mes]')) { s.mes = alvo.closest('[data-mes]').dataset.mes; return telaCalendario(); }
    if (alvo.closest('[data-filtro]')) { s.filtro = alvo.closest('[data-filtro]').dataset.filtro; s.pessoa = ''; return telaCalendario(); }
    const linha = alvo.closest('.entrega[data-id]');
    if (alvo.closest('[data-tirar]') && linha) {
      const ent = cal.entregas.find((x) => x.id === Number(linha.dataset.id)) || prox.entregas.find((x) => x.id === Number(linha.dataset.id));
      if (!confirm(`Tirar ${ent.convenio} do dia ${dataBR(ent.data)}?`)) return;
      await api(`/api/calendario/${ent.id}`, { method: 'DELETE' });
      return telaCalendario();
    }
    if (alvo.closest('[data-adicionar]')) adicionarNoDia(alvo.closest('[data-dia]').dataset.dia, feriados);
    const chip = alvo.closest('[data-prazo-conv]');
    if (chip && coord) editarPrazo(estado.convenios.find((c) => c.id === Number(chip.dataset.prazoConv)), telaCalendario);
  });
  $('#conteudo').onchange = tentar(async (e) => {
    if (e.target.id === 'cal-pessoa') { s.pessoa = e.target.value; return telaCalendario(); }
    if (e.target.id === 'prazo-outro' && e.target.value) return editarPrazo(estado.convenios.find((c) => c.id === Number(e.target.value)), telaCalendario);
    const caixa = e.target.closest('[data-concluir]');
    if (!caixa) return;
    const id = Number(caixa.closest('.entrega').dataset.id);
    try {
      const r = await api(`/api/calendario/${id}`, { method: 'PATCH', corpo: { concluido: caixa.checked } });
      avisar(r.concluido ? `${r.convenio}: entregue.` : `${r.convenio}: desmarcado.`);
    } finally { telaCalendario(); carregarAlertas(); }
  });
}

// Prazo do portal: "de X a Y", "dias X e Y", "até o Nº dia útil" ou texto livre.
// Supervisão e coordenação podem mudar.
function editarPrazo(c, depois) {
  const t = c.prazo_tipo && c.prazo_texto ? c.prazo_tipo : 'intervalo';
  const opcao = (v, rotulo) => `<label class="opcao"><input type="radio" name="tipo" value="${v}" ${t === v ? 'checked' : ''}> ${rotulo}</label>`;
  modal(`<h2>Prazo do portal · ${esc(c.nome)}</h2><form class="form-prazo">
    ${opcao('intervalo', 'De um dia a outro <small class="apagado">ex.: de 1 a 7</small>')}
    <div class="sub" data-para="intervalo">De <input name="inicio" type="number" min="1" max="31" value="${c.prazo_inicio ?? ''}"> a <input name="fim" type="number" min="1" max="31" value="${c.prazo_fim ?? ''}"></div>
    ${opcao('dias', 'Dias específicos <small class="apagado">ex.: 9 e 27</small>')}
    <div class="sub" data-para="dias">Dias <input name="dias" placeholder="9 e 27" value="${(c.prazo_dias || []).join(' e ')}" style="width:160px"></div>
    ${opcao('dia_util', 'Até o Nº dia útil <small class="apagado">ex.: até o 5º dia útil (desconta os feriados do calendário)</small>')}
    <div class="sub" data-para="dia_util">Até o <input name="dia_util" type="number" min="1" max="23" value="${c.prazo_dia_util ?? ''}">º dia útil</div>
    ${opcao('livre', 'Outro <small class="apagado">texto livre, ex.: diário até as 17h</small>')}
    <div class="sub" data-para="livre"><input name="livre" value="${c.prazo_tipo === 'livre' ? esc(c.prazo_texto) : ''}" style="width:100%"></div>
    <div class="campo" data-hora style="margin-top:10px;max-width:200px"><label>Até que horas? (opcional)</label><input name="hora" placeholder="17h" value="${esc(c.prazo_hora || '')}"></div>
    <p class="apagado" id="previa" style="margin:6px 0 0"></p>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar prazo</button></div></form>`,
  (el, fechar) => {
    const form = $('form', el);
    const atualizar = () => {
      const tipo = form.tipo.value;
      $$('.sub', el).forEach((d) => d.classList.toggle('oculto', d.dataset.para !== tipo));
      $('[data-hora]', el).classList.toggle('oculto', tipo === 'livre');
      const dias = [...new Set((form.dias.value.match(/\d+/g) || []).map(Number).filter((n) => n >= 1 && n <= 31))].sort((a, b) => a - b);
      const base = tipo === 'intervalo' ? (form.inicio.value && form.fim.value ? `${form.inicio.value} a ${form.fim.value}` : '')
        : tipo === 'dias' ? (dias.length > 1 ? `${dias.slice(0, -1).join(', ')} e ${dias.at(-1)}` : dias.join(''))
        : tipo === 'dia_util' ? (form.dia_util.value ? `até o ${form.dia_util.value}º dia útil` : '') : form.livre.value;
      $('#previa', el).textContent = base ? `Vai aparecer: ${base}${tipo !== 'livre' && form.hora.value ? `, até as ${form.hora.value}` : ''}` : '';
    };
    form.addEventListener('input', atualizar);
    atualizar();
    form.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const prazo = Object.fromEntries(new FormData(form));
      const novo = await api(`/api/convenios/${c.id}`, { method: 'PUT', corpo: { prazo } });
      estado.convenios = estado.convenios.map((x) => (x.id === c.id ? novo : x));
      fechar(); avisar(`${novo.nome}: ${novo.prazo_texto}.`); depois();
    }));
  });
}

// Coordenação: adicionar convênio num dia, ou marcar o dia como feriado
function adicionarNoDia(dia, feriados) {
  modal(`<h2>${dataBR(dia)}</h2><form>
    <div class="grade">
      <div class="campo"><label>Convênio</label><select name="convenioId"><option value="">Escolha…</option>${opcoesConvenio('', false)}</select></div>
      <div class="campo"><label>…ou um convênio novo</label><input name="convenioNome" placeholder="Nome"></div>
      <div class="campo"><label>Observação</label><input name="observacao" placeholder="ex.: até as 10h"></div>
    </div>
    <label style="display:flex;gap:8px;align-items:center;margin-top:4px"><input type="checkbox" name="feriado" style="width:auto" ${feriados[dia] ? 'checked' : ''}>
      Este dia é feriado <input name="descricao" placeholder="Descrição" value="${esc(feriados[dia] || '')}" style="max-width:200px;margin-left:8px"></label>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`,
  (el, fechar) => $('form', el).addEventListener('submit', tentar(async (e) => {
    e.preventDefault();
    const f = Object.fromEntries(new FormData(e.target));
    if (!!f.feriado !== !!feriados[dia] || (f.feriado && f.descricao !== feriados[dia])) {
      await api('/api/calendario/feriado', { method: 'POST', corpo: { data: dia, feriado: !!f.feriado, descricao: f.descricao || 'Feriado' } });
    }
    if (f.convenioId || f.convenioNome.trim()) {
      await api('/api/calendario', { method: 'POST', corpo: { data: dia, convenioId: f.convenioId || null, convenioNome: f.convenioNome, observacao: f.observacao } });
      await carregarListas();
    }
    fechar(); avisar('Calendário atualizado.'); telaCalendario();
  })));
}

// ---------- Aba: Convênios ----------
// "Todos os convênios": a lista completa com as particularidades de cada um (pacote, autorização,
// nº da guia, senha e observações). Supervisão e coordenação editam; os demais consultam.
// "Meus convênios": o que a pessoa fatura e o que passa de XML.
const estadoConv = { sub: 'todos', busca: '', pessoa: '', tag: '', pop: [], popBusca: '' };
const TAGS = [
  ['pacote', 'Pacote', 'Sem pacote'],
  ['precisa_autorizacao', 'Precisa de autorização', 'Sem autorização'],
  ['precisa_guia', 'Precisa de nº da guia', 'Sem nº da guia'],
  ['precisa_senha', 'Precisa de senha', 'Sem senha'],
];
// Portal diário: prazo em texto livre que vale todo dia (ex.: "diário até as 17h", "até as 17h (dias úteis)")
const ehDiario = (c) => c.prazo_tipo === 'livre' && /di[áa]ri|dias? [úu]te|todo(s os)? dia|at[ée] [àa]s? \d/i.test(c.prazo_texto || '');
const vaiHoje = (c) => c.aberto_hoje || (ehDiario(c) && ![0, 6].includes(new Date().getDay()));
const prazoOper = (c) => (c.sem_vencimento ? '<span class="tag prazo">Sem vencimento</span>'
  : c.prazo_operadora ? `<span class="tag prazo" title="Prazo da operadora">Prazo: ${c.prazo_operadora} dias</span>` : '');
function etiquetas(c) {
  return prazoOper(c) + TAGS.map(([k, sim, nao]) => (c[k] === true ? `<span class="tag sim">${sim}</span>`
    : c[k] === false ? `<span class="tag nao">${nao}</span>` : '')).join('')
    || (prazoOper(c) ? '' : '<span class="tag vazio">Particularidades não informadas</span>');
}

function telaConvenios() {
  const eu = estado.usuario;
  const s = estadoConv;
  const podeEditar = eu.abas.includes('gestao');
  if (eu.publico) s.sub = 'todos';
  const fatura = estado.convenios.filter((c) => c.ativo && c.faturista_id === eu.id);
  const passaXml = estado.convenios.filter((c) => c.ativo && c.xml_id === eu.id);
  const ninguem = '<span class="apagado">—</span>';

  let corpo;
  if (s.sub === 'pop' && !eu.publico) { telaPop(); return; }
  if (s.sub === 'todos') {
    const termo = s.busca.trim().toLowerCase();
    const lista = estado.convenios.filter((c) => c.ativo
      && (!termo || c.nome.toLowerCase().includes(termo) || (c.particularidades || '').toLowerCase().includes(termo))
      && (!s.pessoa || c.faturista_id === Number(s.pessoa) || c.xml_id === Number(s.pessoa))
      && (!s.tag || (s.tag === 'vazio' ? TAGS.every(([k]) => c[k] == null) && !c.particularidades
        : s.tag === 'diario' ? ehDiario(c) : s.tag === 'hoje' ? vaiHoje(c) : c[s.tag] === true)));
    const semInfo = estado.convenios.filter((c) => c.ativo && TAGS.every(([k]) => c[k] == null) && !c.particularidades).length;
    corpo = `<div class="cartao">
      <div class="filtros">
        <div class="campo"><label>Buscar</label><input id="cv-busca" value="${esc(s.busca)}" placeholder="Convênio ou texto das observações"></div>
        <div class="campo"><label>Mostrar</label><select id="cv-tag"><option value="">Todos</option>
          <option value="hoje" ${s.tag === 'hoje' ? 'selected' : ''}>Vai hoje (portal aberto hoje)</option>
          <option value="diario" ${s.tag === 'diario' ? 'selected' : ''}>Diários</option>
          ${TAGS.map(([k, sim]) => `<option value="${k}" ${s.tag === k ? 'selected' : ''}>${sim}</option>`).join('')}
          <option value="vazio" ${s.tag === 'vazio' ? 'selected' : ''}>Sem particularidades informadas</option></select></div>
        <div class="campo ${eu.publico ? 'oculto' : ''}"><label>Pessoa</label><select id="cv-pessoa">${opcoesPessoa(s.pessoa, 'Todas')}</select></div>
      </div>
      <p class="apagado" style="margin:-4px 0 12px;font-size:12px">${lista.length} convênio(s)${semInfo ? ` · ${semInfo} ainda sem particularidades` : ''}${podeEditar ? ' · clique em "Editar" para preencher' : ''}</p>
      <div class="conv-grade">${lista.map((c) => `<article class="conv-card ${c.faturista_id === eu.id || c.xml_id === eu.id ? 'meu' : ''}" data-id="${c.id}">
          <header><b>${esc(c.nome)}</b><span class="acoes">
            <button class="btn btn-claro btn-mini" data-duvida title="Perguntar ou ver as dúvidas sobre este convênio">💬 Dúvida${c.duvidas_abertas ? ` <span class="chat-conta">${c.duvidas_abertas}</span>` : c.duvidas_total ? ` <small class="apagado">(${c.duvidas_total})</small>` : ''}</button>
            ${podeEditar ? '<button class="btn btn-claro btn-mini" data-part>Editar</button>' : ''}</span></header>
          <div class="tags">${etiquetas(c)}${popTags(c)}</div>
          ${c.pop || c.pop_passos?.length ? '<button class="link-faq" data-ver-pop>Ver o POP da remessa</button>' : ''}
          ${c.particularidades ? `<p class="conv-obs">${esc(c.particularidades).replace(/\n/g, '<br>')}</p>` : ''}
          ${(c.faq || []).length ? `<div class="faq">${c.faq.slice(-3).map((f) => `<div class="faq-item"><p class="faq-p">${esc(f.pergunta)}</p><p class="faq-r">${esc(f.resposta).replace(/\n/g, '<br>')}</p></div>`).join('')}
            ${c.faq.length > 3 ? `<button class="link-faq" data-duvida>Ver as ${c.faq.length} perguntas e respostas</button>` : ''}</div>` : ''}
          <footer>${eu.publico ? '' : `<span>Fatura: ${c.faturista ? esc(c.faturista) : ninguem}</span><span>XML: ${c.tem_xml ? (c.responsavel_xml ? esc(c.responsavel_xml) : ninguem) : 'sem XML'}</span>`}
            <span>Portal: ${c.prazo_texto ? esc(c.prazo_texto) : ninguem}${vaiHoje(c) ? ' <span class="selo conferido">aberto hoje</span>' : ''}</span></footer>
        </article>`).join('') || '<div class="vazio">Nenhum convênio nesse filtro.</div>'}</div></div>`;
  } else {
    const ordenar = (l) => [...l].sort((x, y) => y.aberto_hoje - x.aberto_hoje || x.nome.localeCompare(y.nome));
    const tabelaMeus = (lista, parceiro) => (!lista.length ? '<div class="vazio">Nenhum convênio.</div>' : `<div class="tabela-caixa"><table>
      <thead><tr><th>Convênio</th><th>Particularidades</th><th>Prazo do portal</th><th>${parceiro === 'xml' ? 'Quem passa o XML' : 'Quem fatura'}</th></tr></thead>
      <tbody>${ordenar(lista).map((c) => `<tr><td><b>${esc(c.nome)}</b></td><td><div class="tags">${etiquetas(c)}</div></td><td>${prazo(c)}</td>
        <td>${parceiro === 'xml' ? (c.tem_xml ? (c.responsavel_xml ? esc(c.responsavel_xml) : ninguem) : 'sem XML') : (c.faturista ? esc(c.faturista) : ninguem)}</td></tr>`).join('')}</tbody></table></div>`);
    corpo = `
      ${fatura.length || eu.funcao !== 'xml' ? `<div class="cartao"><h2>Convênios que eu faturo <small class="apagado">${fatura.length}</small></h2>${tabelaMeus(fatura, 'xml')}</div>` : ''}
      ${passaXml.length || eu.funcao !== 'faturamento' ? `<div class="cartao"><h2>Convênios em que passo o XML <small class="apagado">${passaXml.length}</small></h2>${tabelaMeus(passaXml, 'fatura')}</div>` : ''}
      <p class="apagado" style="font-size:12px">A divisão é feita pela coordenação. Se algum convênio estiver faltando ou sobrando, fale com ela.</p>`;
  }

  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Convênios</h1><p>As particularidades de cada convênio: pacote, autorização, nº da guia, senha e observações.</p></div></div>
    ${podeEditar && s.sub === 'todos' ? '<div id="duv-abertas"></div>' : ''}
    <div class="subabas ${eu.publico ? 'oculto' : ''}">${[['todos', 'Todos os convênios'], ['meus', 'Meus convênios'], ['pop', 'POP da remessa']].map(([k, v]) => `<button data-sub="${k}" class="${s.sub === k ? 'ativa' : ''}">${v}</button>`).join('')}</div>
    ${corpo}`;
  $('.subabas').addEventListener('click', (e) => { const b2 = e.target.closest('[data-sub]'); if (b2) { s.sub = b2.dataset.sub; telaConvenios(); } });
  $('#cv-busca')?.addEventListener('input', (e) => { s.busca = e.target.value; const pos = e.target.selectionStart; telaConvenios(); const i = $('#cv-busca'); i.focus(); i.setSelectionRange(pos, pos); });
  $('#cv-pessoa')?.addEventListener('change', (e) => { s.pessoa = e.target.value; telaConvenios(); });
  $('#cv-tag')?.addEventListener('change', (e) => { s.tag = e.target.value; telaConvenios(); });
  $('.conv-grade')?.addEventListener('click', (e) => {
    const card = e.target.closest('[data-id]');
    if (!card) return;
    const conv = estado.convenios.find((c) => c.id === Number(card.dataset.id));
    if (e.target.closest('[data-part]')) editarParticularidades(conv);
    if (e.target.closest('[data-duvida]')) abrirDuvidas(conv);
    if (e.target.closest('[data-ver-pop]')) verPop(conv);
  });
  if (podeEditar && s.sub === 'todos') carregarDuvidasAbertas();
}

// ---------- POP da remessa (aba Convênios) ----------
// Texto do POP por convênio + etiquetas (portal, motoboy, escaneado, NF...). Senhas não entram no Faturale.
let popInfo = null;      // {texto, arquivo, atualizadoEm, atualizadoPor, etiquetas}
let popPrevia = null;    // importação em andamento
const ROT_POP = () => Object.fromEntries((popInfo?.etiquetas || []).map(([k, v]) => [k, v]));
const popTags = (c) => (c.pop_etiquetas || []).map((k) => `<span class="tag pop">${esc(ROT_POP()[k] || k)}</span>`).join('');
const textoPop = (t) => esc(t || '').replace(/\[acesso fora do Faturale\]/g, '<span class="pop-oculto">acesso no Tasy / grupo de senhas</span>').replace(/(https?:\/\/[^\s<]+)/g, '<a href="$1" target="_blank" rel="noopener noreferrer">$1</a>').replace(/\n/g, '<br>');

const carregarPopInfo = async () => { if (!popInfo) popInfo = await api('/api/pop'); return popInfo; };

function verPop(c) {
  carregarPopInfo().then(() => modal(`<h2>POP da remessa · ${esc(c.nome)}</h2>
    <div class="tags" style="margin-bottom:10px">${popTags(c)}</div>
    ${c.pop ? `<div class="pop-texto">${textoPop(c.pop)}</div>` : ''}
    ${passosPop(c)}
    <div class="rodape"><button class="btn btn-claro" data-fechar>Fechar</button></div>`, (el) => $('.modal', el).classList.toggle('pop-largo', !!c.pop_passos?.length))).catch((e) => avisar(e.message, true));
}

const baixarPassos = (c) => `<a class="btn btn-claro btn-mini" href="/api/convenios/${c.id}/passos/pdf" download>Baixar PDF</a>`;

const passosPop = (c) => (c.pop_passos?.length ? `<div class="passos-topo"><h3 class="passos-titulo">Passo a passo</h3>${baixarPassos(c)}</div><ol class="passos">${c.pop_passos.map((p, i) => `<li>
    <div class="passo-cab"><span class="passo-n">${i + 1}</span><div>${p.titulo ? `<b>${esc(p.titulo)}</b>` : ''}${p.texto ? `<p>${textoPop(p.texto)}</p>` : ''}</div></div>
    ${p.imagem ? `<a href="/api/pop/passos/${p.id}/imagem" target="_blank" rel="noopener" title="Abrir a imagem maior"><img loading="lazy" src="/api/pop/passos/${p.id}/imagem" alt="Passo ${i + 1}${p.titulo ? `: ${esc(p.titulo)}` : ''}"></a>` : ''}</li>`).join('')}</ol>` : '');

// Editor do passo a passo: títulos e textos são gravados no "Salvar"; imagem nova, ordem e exclusão valem na hora.
function editarPassos(c) {
  modal('<div id="ed-passos"></div>', (el, fechar) => {
    const caixa = $('#ed-passos', el);
    $('.modal', el).classList.add('pop-largo');
    let passos = (c.pop_passos || []).map((p) => ({ ...p }));
    const guardar = () => $$('[data-passo]', caixa).forEach((l) => { const p = passos[+l.dataset.passo]; p.novoTitulo = $('[name=titulo]', l).value; p.novoTexto = $('[name=texto]', l).value; });
    const desenhar = () => {
      caixa.innerHTML = `<h2>Passo a passo · ${esc(c.nome)}</h2>
        ${passos.map((p, i) => `<div class="passo-ed" data-passo="${i}"><span class="passo-n">${i + 1}</span>
          ${p.imagem ? `<img src="/api/pop/passos/${p.id}/imagem" alt="Imagem do passo ${i + 1}">` : '<span class="passo-sem">sem imagem</span>'}
          <div class="passo-campos"><input name="titulo" maxlength="120" placeholder="O que fazer" value="${esc(p.novoTitulo ?? p.titulo)}"><textarea name="texto" rows="2" maxlength="2000" placeholder="Detalhes">${esc(p.novoTexto ?? p.texto)}</textarea></div>
          <div class="passo-acoes"><button class="btn btn-claro btn-mini" data-sobe title="Subir" ${i ? '' : 'disabled'}>↑</button><button class="btn btn-claro btn-mini" data-desce title="Descer" ${i < passos.length - 1 ? '' : 'disabled'}>↓</button><button class="btn btn-claro btn-mini" data-tira title="Excluir o passo">×</button></div></div>`).join('') || '<p class="apagado">Nenhum passo ainda. Envie as imagens na ordem ou crie um passo só com texto.</p>'}
        <div class="passo-novo"><label class="btn btn-claro btn-mini">Adicionar imagens<input type="file" id="passo-imagens" accept="image/png,image/jpeg" multiple hidden></label>
          <button class="btn btn-claro btn-mini" data-so-texto>Adicionar passo sem imagem</button> <small class="apagado">PNG ou JPG até 5 MB. Cubra nome e número de paciente antes de enviar.</small></div>
        <div class="rodape"><button class="btn btn-claro" data-sair>Fechar</button><button class="btn btn-primario" data-salvar>Salvar</button></div>`;
    };
    const novo = async (campos) => {
      const fd = new FormData();
      Object.entries(campos).forEach(([k, v]) => fd.append(k, v));
      passos.push(await api(`/api/convenios/${c.id}/passos`, { method: 'POST', body: fd }));
    };
    const ordenar = () => api(`/api/convenios/${c.id}/passos`, { method: 'PUT', corpo: { ids: passos.map((p) => p.id) } });
    const sair = async () => { fechar(); await carregarListas(); telaConvenios(); };
    caixa.addEventListener('change', tentar(async (e) => {
      if (e.target.id !== 'passo-imagens') return;
      guardar();
      try { for (const f of [...e.target.files]) await novo({ imagem: f }); } finally { desenhar(); }
    }));
    caixa.addEventListener('click', tentar(async (e) => {
      const b = e.target.closest('button');
      if (!b) return;
      const i = +b.closest('[data-passo]')?.dataset.passo;
      if (b.hasAttribute('data-sair')) return sair();
      guardar();
      if (b.hasAttribute('data-so-texto')) { await novo({ titulo: 'Novo passo' }); desenhar(); }
      if (b.hasAttribute('data-sobe') || b.hasAttribute('data-desce')) {
        const j = b.hasAttribute('data-sobe') ? i - 1 : i + 1;
        [passos[i], passos[j]] = [passos[j], passos[i]];
        await ordenar(); desenhar();
      }
      if (b.hasAttribute('data-tira')) {
        if (!confirm(`Excluir o passo ${i + 1}?`)) return;
        await api(`/api/pop/passos/${passos[i].id}`, { method: 'DELETE' });
        passos.splice(i, 1); desenhar();
      }
      if (b.hasAttribute('data-salvar')) {
        for (const p of passos) {
          if (p.novoTitulo === p.titulo && p.novoTexto === p.texto) continue;
          const fd = new FormData(); fd.append('titulo', p.novoTitulo); fd.append('texto', p.novoTexto);
          await api(`/api/pop/passos/${p.id}`, { method: 'POST', body: fd });
        }
        avisar('Passo a passo salvo.'); await sair();
      }
    }));
    desenhar();
  });
}

function editarPop(c) {
  const rot = popInfo.etiquetas;
  modal(`<h2>POP da remessa · ${esc(c.nome)}</h2><form class="form-pop">
    <div class="pop-marcar">${rot.map(([k, v]) => `<label><input type="checkbox" name="e" value="${k}" ${(c.pop_etiquetas || []).includes(k) ? 'checked' : ''}> ${esc(v)}</label>`).join('')}</div>
    <div class="campo"><label>Como finalizar e enviar</label><textarea name="pop" rows="12" maxlength="20000">${esc(c.pop || '')}</textarea>
      <small class="apagado">Não escreva senhas aqui: elas são tiradas ao salvar e ficam no Tasy / grupo de senhas.</small></div>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`,
  (el, fechar) => {
    $('form', el).addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const f = e.target;
      await api(`/api/convenios/${c.id}`, { method: 'PUT', corpo: { particularidades: { pop: f.pop.value, pop_etiquetas: $$('input[name=e]:checked', f).map((i) => i.value) } } });
      fechar(); avisar('POP salvo.'); await carregarListas(); telaConvenios();
    }));
  });
}

function telaPop() {
  const eu = estado.usuario;
  const s = estadoConv;
  const podeEditar = eu.abas.includes('gestao');
  const podeImportar = podeEditar || eu.perfil === 'ti';
  if (!popInfo) { carregarPopInfo().then(telaPop).catch((e) => avisar(e.message, true)); $('#conteudo').innerHTML = '<div class="vazio">Carregando…</div>'; return; }
  const rot = popInfo.etiquetas;
  const termo = s.popBusca.trim().toLowerCase();
  const ativos = estado.convenios.filter((c) => c.ativo);
  const passa = (c) => s.pop.every((k) => (k === 'diario' ? ehDiario(c) : k === 'hoje' ? vaiHoje(c) : k === 'sem_pop' ? !c.pop : (c.pop_etiquetas || []).includes(k)));
  const lista = ativos.filter((c) => passa(c) && (!termo || c.nome.toLowerCase().includes(termo) || (c.pop || '').toLowerCase().includes(termo)));
  const conta = (k) => ativos.filter((c) => (k === 'diario' ? ehDiario(c) : k === 'hoje' ? vaiHoje(c) : k === 'sem_pop' ? !c.pop : (c.pop_etiquetas || []).includes(k))).length;
  const chip = (k, v) => `<button class="pop-filtro ${s.pop.includes(k) ? 'ativo' : ''}" data-pop-filtro="${k}">${esc(v)} <small>${conta(k)}</small></button>`;
  const quando = popInfo.atualizadoEm ? `${dataBR(popInfo.atualizadoEm.slice(0, 10))}${popInfo.atualizadoPor ? ` por ${esc(popInfo.atualizadoPor)}` : ''}${popInfo.arquivo ? ` · ${esc(popInfo.arquivo)}` : ''}` : 'ainda não importado';
  $('#conteudo').innerHTML = `<div id="tela-pop">
    <div class="topo"><div><h1>Convênios</h1><p>POP da remessa: como finalizar e enviar cada convênio.</p></div></div>
    <div class="subabas">${[['todos', 'Todos os convênios'], ['meus', 'Meus convênios'], ['pop', 'POP da remessa']].map(([k, v]) => `<button data-sub="${k}" class="${s.sub === k ? 'ativa' : ''}">${v}</button>`).join('')}</div>
    ${popPrevia ? previaPop() : ''}
    <div class="cartao">
      <div class="pop-cab"><div><b>POP</b> <small class="apagado">${quando}</small></div>
        ${podeImportar ? `<label class="btn btn-claro btn-mini">Importar POP (.odt)<input type="file" accept=".odt" id="pop-arquivo" hidden></label>` : ''}</div>
      ${popInfo.texto ? `<details class="pop-geral"><summary>Regras gerais do POP</summary><div class="pop-texto">${textoPop(popInfo.texto)}</div></details>` : ''}
      <div class="campo" style="margin:10px 0"><input id="pop-busca" value="${esc(s.popBusca)}" placeholder="Buscar convênio ou texto do POP (ex.: Benner, certidão, quinta)"></div>
      <div class="pop-filtros">${chip('hoje', 'Vai hoje')}${chip('diario', 'Diários')}${rot.map(([k, v]) => chip(k, v)).join('')}${chip('sem_pop', 'Sem POP')}
        ${s.pop.length ? '<button class="link-faq" data-pop-limpar>limpar filtros</button>' : ''}</div>
      <p class="apagado" style="font-size:12px;margin:8px 0 12px">${lista.length} convênio(s)${s.pop.length > 1 ? ' com todas as etiquetas escolhidas' : ''}</p>
      <div class="conv-grade">${lista.map((c) => `<article class="conv-card" data-id="${c.id}">
          <header><b>${esc(c.nome)}</b><span class="acoes">${podeEditar ? '<button class="btn btn-claro btn-mini" data-editar-pop>Editar POP</button>' : ''}${podeImportar ? ' <button class="btn btn-claro btn-mini" data-editar-passos>Passo a passo</button>' : ''}</span></header>
          <div class="tags">${popTags(c) || '<span class="tag vazio">Sem POP</span>'}${ehDiario(c) ? '<span class="tag prazo">Diário</span>' : ''}</div>
          ${c.pop ? `<div class="pop-texto curto">${textoPop(c.pop)}</div>` : ''}
          ${c.pop || c.pop_passos?.length ? `<button class="link-faq" data-ver-pop>Ver tudo${c.pop_passos?.length ? ` · passo a passo com ${c.pop_passos.length} etapa(s)` : ''}</button>` : ''}${c.pop_passos?.length ? ` ${baixarPassos(c)}` : ''}
          <footer><span>Portal: ${c.prazo_texto ? esc(c.prazo_texto) : '—'}${vaiHoje(c) ? ' <span class="selo conferido">aberto hoje</span>' : ''}</span></footer>
        </article>`).join('') || '<div class="vazio">Nenhum convênio nesse filtro.</div>'}</div>
    </div></div>`;
  $('.subabas').addEventListener('click', (e) => { const b = e.target.closest('[data-sub]'); if (b) { s.sub = b.dataset.sub; telaConvenios(); } });
  $('#pop-busca').addEventListener('input', (e) => { s.popBusca = e.target.value; const pos = e.target.selectionStart; telaPop(); const i = $('#pop-busca'); i.focus(); i.setSelectionRange(pos, pos); });
  $('#pop-arquivo')?.addEventListener('change', tentar(async (e) => {
    const arq = e.target.files[0];
    if (!arq) return;
    const fd = new FormData(); fd.append('arquivo', arq, arq.name);
    popPrevia = await api('/api/pop/ler', { method: 'POST', body: fd });
    popPrevia.secoes.forEach((x) => { x.ids = [...x.convenios]; x.usar = true; });
    telaPop();
  }));
  $('#tela-pop').addEventListener('click', cliquePop);
  $('#tela-pop').addEventListener('change', mudancaPop);
}

function previaPop() {
  const p = popPrevia;
  const nomes = Object.fromEntries(estado.convenios.map((c) => [c.id, c.nome]));
  const rot = Object.fromEntries(p.etiquetas);
  const usados = new Set(p.secoes.filter((x) => x.usar).flatMap((x) => x.ids));
  const semPop = estado.convenios.filter((c) => c.ativo && !usados.has(c.id));
  const opcoes = estado.convenios.filter((c) => c.ativo).map((c) => `<option value="${c.id}">${esc(c.nome)}</option>`).join('');
  return `<div class="cartao pop-previa"><h2>Conferir antes de gravar <small class="apagado">${esc(p.arquivo)} · ${p.secoes.length} seções</small></h2>
    <p class="apagado" style="margin-top:-6px">Senhas e logins já foram tirados. Confira de qual convênio do Faturale é cada seção do POP. O que não for marcado não muda.</p>
    <div class="tabela-caixa"><table><thead><tr><th></th><th>No POP</th><th>Convênio no Faturale</th><th>Etiquetas</th></tr></thead><tbody>
    ${p.secoes.map((x, i) => `<tr class="${x.usar ? '' : 'apagado'}" data-i="${i}">
      <td><input type="checkbox" data-pop-usar ${x.usar ? 'checked' : ''}></td>
      <td><b>${esc(x.titulo)}</b><br><small class="apagado">${esc(x.tipo)}</small> <button class="link-faq" data-pop-texto>ver texto</button>
        ${x.aberto ? `<div class="pop-texto">${textoPop(x.texto)}</div>` : ''}</td>
      <td>${x.ids.map((id) => `<span class="pop-conv">${esc(nomes[id] || id)} <button data-pop-tirar="${id}" title="Tirar">×</button></span>`).join('')}
        <select data-pop-add><option value="">${x.ids.length ? '+ outro convênio' : 'escolha o convênio…'}</option>${opcoes}</select></td>
      <td><div class="tags">${x.etiquetas.map((k) => `<span class="tag pop">${esc(rot[k] || k)}</span>`).join('')}</div></td></tr>`).join('')}
    </tbody></table></div>
    ${semPop.length ? `<p class="apagado" style="font-size:12px">Convênios ativos sem seção neste POP (ficam como estão): ${semPop.map((c) => esc(c.nome)).join(', ')}</p>` : ''}
    <div class="rodape"><button class="btn btn-claro" data-pop-cancelar>Cancelar</button><button class="btn btn-primario" data-pop-gravar>Gravar POP em ${usados.size} convênio(s)</button></div></div>`;
}

const cliquePop = tentar(async (e) => {
  const s = estadoConv;
  const b = e.target.closest('button');
  if (!b) return;
  const card = b.closest('.conv-card');
  const conv = card && estado.convenios.find((c) => c.id === Number(card.dataset.id));
  const linha = b.closest('tr[data-i]');
  const sec = linha && popPrevia?.secoes[+linha.dataset.i];
  if (b.dataset.popFiltro) { const k = b.dataset.popFiltro; s.pop = s.pop.includes(k) ? s.pop.filter((x) => x !== k) : [...s.pop, k]; telaPop(); }
  else if (b.hasAttribute('data-pop-limpar')) { s.pop = []; telaPop(); }
  else if (b.hasAttribute('data-ver-pop') && conv) verPop(conv);
  else if (b.hasAttribute('data-editar-pop') && conv) editarPop(conv);
  else if (b.hasAttribute('data-editar-passos') && conv) editarPassos(conv);
  else if (b.hasAttribute('data-pop-texto') && sec) { sec.aberto = !sec.aberto; telaPop(); }
  else if (b.dataset.popTirar && sec) { sec.ids = sec.ids.filter((id) => id !== Number(b.dataset.popTirar)); telaPop(); }
  else if (b.hasAttribute('data-pop-cancelar')) { popPrevia = null; telaPop(); }
  else if (b.hasAttribute('data-pop-gravar')) {
    const porConv = new Map();
    popPrevia.secoes.filter((x) => x.usar).forEach((x) => x.ids.forEach((id) => {
      const a = porConv.get(id) || { id, pop: [], etiquetas: new Set() };
      a.pop.push(x.texto); x.etiquetas.forEach((k) => a.etiquetas.add(k)); porConv.set(id, a);
    }));
    if (!porConv.size) return avisar('Nenhum convênio marcado.', true);
    if (!confirm(`Gravar o POP em ${porConv.size} convênio(s)? O POP anterior desses convênios é substituído.`)) return;
    const r = await api('/api/pop/gravar', { method: 'POST', corpo: { geral: popPrevia.geral, arquivo: popPrevia.arquivo,
      convenios: [...porConv.values()].map((a) => ({ id: a.id, pop: a.pop.join('\n\n'), etiquetas: [...a.etiquetas] })) } });
    popPrevia = null; popInfo = null;
    await carregarListas(); avisar(`POP gravado em ${r.convenios} convênio(s).`); telaPop();
  }
});

function mudancaPop(e) {
  const linha = e.target.closest('tr[data-i]');
  const sec = linha && popPrevia?.secoes[+linha.dataset.i];
  if (!sec) return;
  if (e.target.matches('[data-pop-usar]')) sec.usar = e.target.checked;
  if (e.target.matches('[data-pop-add]') && e.target.value) { const id = Number(e.target.value); if (!sec.ids.includes(id)) sec.ids.push(id); }
  telaPop();
}

// ---------- Remessa ----------
// Caixas: arquivo morto. O número vem do sistema (a partir de 2500) e nunca se repete.
const estadoCaixas = { usuario: null, busca: '', filtros: {} };
const numCaixa = (n) => String(n).padStart(4, '0');
const mesCaixa = (m) => m.split('-').reverse().join('-');

const nomesCaixa = (c) => c.convenios.map((x) => x.nome).join(' · ');
// Muitos convênios: a letra diminui para a etiqueta continuar em uma folha
const letraConvenios = (n) => (n <= 70 ? '' : n <= 180 ? 'media' : n <= 500 ? 'pequena' : 'minima');

function etiquetaCaixa(c) {
  const convs = nomesCaixa(c).toUpperCase();
  const celulas = Array.from({ length: 96 }, (_, i) => c.itens[i] || '');
  const linhas = Array.from({ length: 16 }, (_, l) => `<tr>${celulas.slice(l * 6, l * 6 + 6).map((x) => `<td${x.length > 11 ? ' class="longo"' : x.length > 6 ? ' class="medio"' : ''}>${esc(x)}</td>`).join('')}</tr>`).join('');
  return `<div class="etiqueta">
    <div class="et-topo"><img src="/static/faturamento/logo-faturale.png" alt="Faturale"><b class="${c.unidades.join(' / ').length > 36 ? 'pequena' : c.unidades.join(' / ').length > 9 ? 'longa' : ''}">${esc(c.unidades.join(' / '))}</b><img src="/static/faturamento/logo-opty.png" alt="Opty"></div>
    <div class="et-linha"><span>SETOR:</span><b>FATURAMENTO</b></div>
    <div class="et-convenio ${letraConvenios(convs.length)}">${esc(convs)}</div>
    <div class="et-mes">${mesCaixa(c.competencia)}</div>
    <table><tbody>${linhas}</tbody></table>
    <div class="et-linha et-caixa"><span>CAIXA:</span><b>${numCaixa(c.numero)}</b></div></div>`;
}

async function imprimirEtiqueta(c) {
  const d = document.createElement('div');
  d.id = 'area-etiqueta';
  d.innerHTML = etiquetaCaixa(c);
  document.body.append(d);
  await Promise.all($$('img', d).map((i) => i.decode().catch(() => {}))); // sem isto a logo pode sair em branco
  document.body.classList.add('imprimindo-etiqueta');
  window.addEventListener('afterprint', () => { document.body.classList.remove('imprimindo-etiqueta'); d.remove(); }, { once: true });
  window.print();
}

function verEtiqueta(c) {
  modal(`<h2>Etiqueta da caixa ${numCaixa(c.numero)}</h2>${etiquetaCaixa(c)}
    <div class="rodape"><button class="btn btn-claro" data-fechar>Fechar</button><button class="btn btn-primario" data-imprimir-etiqueta>Imprimir</button></div>`,
  (el) => $('[data-imprimir-etiqueta]', el).addEventListener('click', tentar(() => imprimirEtiqueta(c))));
}

// A caixa aberta fica no login de quem abriu. Ao sair: "segurar" = continua com a pessoa; senão é liberada.
const acaoCaixa = (c, acao, dados = {}) => api(`/api/caixas/${c.id}`, { method: 'PUT', corpo: { acao, ...dados } });

// Um campo por valor, com "+" para abrir outro. Enter também abre; colar vários números de uma vez já separa em campos.
function camposMais(caixa, valores, { rotulo, max, limite, lista = [], numero = false, aoMudar }) {
  const id = `lista-${rotulo.toLowerCase()}-cx`;
  caixa.classList.add('campos-mais');
  caixa.innerHTML = `<button type="button" class="btn btn-claro btn-mini cm-mais" title="Adicionar ${rotulo.toLowerCase()}">+ ${rotulo}</button>${lista.length ? `<datalist id="${id}">${lista.map((x) => `<option value="${esc(x)}">`).join('')}</datalist>` : ''}`;
  const mais = $('.cm-mais', caixa);
  const campos = () => $$('input', caixa);
  const arrumar = () => { mais.disabled = campos().length >= limite; $$('.cm-tira', caixa).forEach((b) => b.classList.toggle('oculto', campos().length === 1)); };
  const criar = (valor = '') => {
    if (campos().length >= limite) { avisar(`Dá para colocar até ${limite}.`, true); return null; }
    const d = document.createElement('span');
    d.className = 'cm-campo';
    d.innerHTML = `<input maxlength="${max}" autocomplete="off" aria-label="${rotulo}" placeholder="${rotulo}" ${lista.length ? `list="${id}"` : ''} value="${esc(valor)}"><button type="button" class="cm-tira" title="Tirar">×</button>`;
    mais.before(d);
    arrumar();
    return $('input', d);
  };
  const outro = () => { const vazio = campos().find((i) => !i.value.trim()); (vazio || criar())?.focus(); };
  (valores.length ? valores : ['']).forEach((v) => criar(v));
  mais.addEventListener('click', outro);
  caixa.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.matches('input')) { e.preventDefault(); if (e.target.value.trim()) outro(); } });
  caixa.addEventListener('click', (e) => { const b = e.target.closest('.cm-tira'); if (b) { b.parentElement.remove(); arrumar(); aoMudar(); } });
  if (numero) caixa.addEventListener('paste', (e) => {
    const partes = (e.clipboardData?.getData('text') || '').split(/[\s,;]+/).filter(Boolean);
    if (!e.target.matches('input') || partes.length < 2) return;
    e.preventDefault();
    e.target.value = partes.shift().slice(0, max);
    for (const p of partes) if (!criar(p)) break;
    aoMudar();
  });
  return { valores: () => campos().map((i) => i.value.trim()).filter(Boolean) };
}

function formCaixa(inicial, depois) {
  let c = inicial;
  let escolhidos = c.convenios.map((x) => ({ ...x }));
  let mudou = false;
  modal(`<h2>Caixa <span id="cx-num">${numCaixa(c.numero)}</span> <span class="selo conferido">com você</span></h2><form>
    <div class="cx-segurar"><b>Segurar caixa?</b>
      <label><input type="radio" name="segurar" value="1" ${c.segurar ? 'checked' : ''}> Sim</label><label><input type="radio" name="segurar" value="" ${c.segurar ? '' : 'checked'}> Não</label>
      <small class="apagado" id="cx-ajuda"></small></div>
    <div class="campo"><label>Convênios na caixa <small class="apagado">(quantos quiser)</small></label><div id="cx-convs"></div><select id="cx-add"></select></div>
    <div class="grade">
      <div class="campo"><label>Mês</label><input name="competencia" type="month" required value="${esc(c.competencia)}"></div>
      <div class="campo"><label>Unidade</label><div id="cx-unidades"></div></div>
    </div>
    <div class="campo"><label>Lotes e protocolos na caixa <small class="apagado">(opcional, até 96)</small></label>
      <div id="cx-itens"></div>
      <small class="apagado">Clique em + ou aperte Enter para abrir outro. Só números, sem nome de paciente. Em branco, a etiqueta sai com os quadros vazios para escrever à mão.</small></div>
    <div class="rodape"><button type="button" class="btn btn-claro" id="cx-sair">Sair</button><button class="btn btn-primario">${c.aberta ? 'Finalizar caixa' : 'Salvar'}</button></div></form>`,
  (el, fechar) => {
    const f = $('form', el);
    const segura = () => f.segurar.value === '1';
    const dados = () => ({ convenioIds: escolhidos.map((x) => x.id), competencia: f.competencia.value, unidades: unidades.valores(), itens: itens.valores().join('\n') });
    const ajuda = () => {
      $('#cx-ajuda', el).textContent = segura() ? 'Ao sair, ela continua com você, com o que já preencheu, até finalizar.' : 'Ao sair, ela é liberada para outra pessoa.';
      $('#cx-sair', el).textContent = segura() ? 'Guardar e sair' : 'Sair e liberar';
    };
    const desenhar = () => {
      $('#cx-convs', el).innerHTML = escolhidos.map((x) => `<span class="pop-conv">${esc(x.nome)} <button type="button" data-cx-tirar="${x.id}" title="Tirar ${esc(x.nome)}">×</button></span>`).join('');
      $('#cx-add', el).innerHTML = `<option value="">${escolhidos.length ? '+ outro convênio' : 'Escolha o convênio…'}</option>${estado.convenios.filter((x) => x.ativo && !escolhidos.some((y) => y.id === x.id)).map((x) => `<option value="${x.id}">${esc(x.nome)}</option>`).join('')}`;
    };
    // Ficou parada demais e foi liberada: abre outro número e leva os dados
    const enviar = async (acao, extra = {}) => {
      let r = await acaoCaixa(c, acao, { ...dados(), ...extra });
      if (r.perdida) {
        const velho = c.numero;
        c = await api('/api/caixas', { method: 'POST', corpo: {} });
        $('#cx-num', el).textContent = numCaixa(c.numero);
        r = await acaoCaixa(c, acao, { ...dados(), ...extra });
        if (c.numero !== velho) avisar(`A caixa ${numCaixa(velho)} foi liberada por ficar parada. Seus dados foram para a ${numCaixa(c.numero)}.`, true);
      }
      return r;
    };
    // Um envio por vez, para um não passar na frente do outro
    let fila = Promise.resolve();
    const naVez = (fn) => { const p = fila.then(fn); fila = p.catch(() => {}); return p; };
    let espera;
    const guardar = () => naVez(async () => { mudou = false; try { await enviar('guardar', { segurar: segura() }); } catch (e) { mudou = true; throw e; } });
    const aoMudar = () => { mudou = true; clearTimeout(espera); if (segura()) espera = setTimeout(() => { if (el.isConnected) guardar().catch(() => {}); }, 1500); };
    const sinal = setInterval(() => { if (el.isConnected) naVez(() => acaoCaixa(c, 'manter')).catch(() => {}); }, 60000);
    // Fechou a aba ou o navegador
    const aoFechar = () => fetch(`/api/caixas/${c.id}`, { method: 'PUT', keepalive: true, headers: { 'Content-Type': 'application/json', 'X-CSRFToken': cookie('csrftoken') || '' },
      body: JSON.stringify(segura() ? { acao: 'guardar', segurar: true, ...dados() } : { acao: 'soltar' }) }).catch(() => {});
    window.addEventListener('pagehide', aoFechar);
    const encerrar = () => { clearTimeout(espera); clearInterval(sinal); window.removeEventListener('pagehide', aoFechar); fechar(); };
    let saindo = false;
    const sair = tentar(async () => {
      if (saindo) return;
      if (!segura() && mudou && !confirm(c.aberta ? `Liberar a caixa ${numCaixa(c.numero)}? O que você preencheu se perde. Para guardar, marque "Segurar caixa: Sim".` : 'Sair sem salvar o que você mudou?')) return;
      saindo = true;
      clearTimeout(espera);
      try {
        if (segura()) await guardar(); else await naVez(() => acaoCaixa(c, 'soltar'));
        encerrar();
        avisar(segura() ? `Caixa ${numCaixa(c.numero)} segurada com você.` : `Caixa ${numCaixa(c.numero)} liberada.`);
        await depois();
      } finally { saindo = false; }
    });
    const unidades = camposMais($('#cx-unidades', el), c.unidades, { rotulo: 'Unidade', max: 20, limite: 8, lista: ['HOB', 'ISOB', 'HOG', 'INBOL'], aoMudar });
    const itens = camposMais($('#cx-itens', el), c.itens, { rotulo: 'Lote', max: 20, limite: 96, numero: true, aoMudar });
    ajuda();
    desenhar();
    el.addEventListener('mousedown', (e) => { if (e.target === el) { e.stopImmediatePropagation(); sair(); } }, true); // clicar fora = sair
    $('#cx-sair', el).addEventListener('click', sair);
    f.addEventListener('input', (e) => { if (e.target.name !== 'segurar' && e.target.id !== 'cx-add') aoMudar(); });
    $$('[name=segurar]', f).forEach((r) => r.addEventListener('change', tentar(async () => {
      ajuda();
      clearTimeout(espera);
      if (segura()) { await guardar(); avisar(`Caixa ${numCaixa(c.numero)} segurada com você.`); } else { mudou = true; await naVez(() => enviar('guardar', { segurar: false })); }
    })));
    $('#cx-add', el).addEventListener('change', (e) => { const x = estado.convenios.find((y) => y.id === Number(e.target.value)); if (x) { escolhidos.push({ id: x.id, nome: x.nome }); desenhar(); aoMudar(); } });
    $('#cx-convs', el).addEventListener('click', (e) => { const b = e.target.closest('[data-cx-tirar]'); if (b) { escolhidos = escolhidos.filter((x) => x.id !== Number(b.dataset.cxTirar)); desenhar(); aoMudar(); } });
    f.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      if (!escolhidos.length) throw new Error('Escolha pelo menos um convênio.');
      const b = $('.btn-primario', f);
      const nova = c.aberta;
      b.disabled = true;
      clearTimeout(espera);
      try {
        const r = await naVez(() => enviar('finalizar'));
        encerrar();
        if (r.repetidos.length) avisar(`Atenção: ${r.repetidos.slice(0, 5).map((x) => `${x.item} já está na caixa ${numCaixa(x.caixa)}`).join('; ')}.`, true);
        else avisar(nova ? `Caixa ${numCaixa(r.numero)} finalizada.` : 'Caixa salva.');
        await depois();
        if (nova) verEtiqueta(r);
      } finally { b.disabled = false; }
    }));
  });
}

function situacaoCaixa(c) {
  if (c.cancelada) return '<span class="selo devolvido">Cancelada</span>';
  if (c.minha) return `<span class="selo conferido">Com você${c.segurar ? ' · segurada' : ''}</span>`;
  if (c.dono) return `<span class="selo xml-pendente">Com ${esc(c.dono)}</span>`;
  return '';
}

// Quem autoriza (coordenação) vê os pedidos em cima da lista
const pedidosCaixa = (lista) => {
  const p = lista.flatMap((c) => c.pedidos.map((x) => ({ ...x, c })));
  return p.length ? `<div class="cartao"><h2>Pedidos para editar caixa</h2><div class="tabela-caixa"><table><thead><tr><th>Caixa</th><th>Quem pediu</th><th>O que quer mudar</th><th>Quando</th><th></th></tr></thead><tbody>
    ${p.map((x) => `<tr data-cx="${x.c.id}" data-pedido="${x.id}"><td><b>${numCaixa(x.c.numero)}</b></td><td>${esc(x.quem)}</td><td>${esc(x.motivo)}</td><td><small>${dataHora(x.em)}</small></td>
      <td><button class="btn btn-primario btn-mini" data-cx-autorizar>Autorizar</button> <button class="btn btn-claro btn-mini" data-cx-recusar>Recusar</button></td></tr>`).join('')}</tbody></table></div></div>` : '';
};

// Só a coordenação: tira lotes da caixa de qualquer pessoa (ex.: alguém foi desligado e outra pessoa refaz em caixa nova)
function retirarLotes(c, depois) {
  modal(`<h2>Retirar lotes da caixa ${numCaixa(c.numero)}</h2><form>
    <p class="apagado">${c.dono ? `A caixa está com ${esc(c.dono)} e continua com essa pessoa. ` : ''}Marque o que sai da caixa. Depois, os lotes podem entrar em outra caixa.</p>
    <label class="cx-todos"><input type="checkbox" data-todos> <b>Marcar todos (${c.itens.length})</b></label>
    <div class="cx-retirar">${c.itens.map((i) => `<label><input type="checkbox" name="item" value="${esc(i)}"> ${esc(i)}</label>`).join('')}</div>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Fechar</button><button class="btn btn-primario">Retirar</button></div></form>`,
  (el, fechar) => {
    const f = $('form', el);
    $('[data-todos]', el).addEventListener('change', (e) => $$('[name=item]', el).forEach((x) => { x.checked = e.target.checked; }));
    f.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const itens = $$('[name=item]', el).filter((x) => x.checked).map((x) => x.value);
      if (!itens.length) throw new Error('Marque pelo menos um lote.');
      if (!confirm(`Retirar ${itens.length} lote(s) da caixa ${numCaixa(c.numero)}?`)) return;
      const b = $('.btn-primario', el);
      b.disabled = true;
      try { await acaoCaixa(c, 'retirar', { itens }); fechar(); avisar(`${itens.length} lote(s) retirado(s) da caixa ${numCaixa(c.numero)}.`); await depois(); } finally { b.disabled = false; }
    }));
  });
}

function pedirEdicao(c, depois) {
  modal(`<h2>Editar a caixa ${numCaixa(c.numero)}</h2><form>
    <p class="apagado">Esta caixa já foi finalizada. O pedido vai para a coordenação autorizar.</p>
    <div class="campo"><label>O que precisa mudar?</label><textarea name="motivo" rows="3" maxlength="300" required placeholder="Ex.: corrigir a unidade, incluir um lote. Não coloque nome de paciente."></textarea></div>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Fechar</button><button class="btn btn-primario">Enviar pedido</button></div></form>`,
  (el, fechar) => $('form', el).addEventListener('submit', tentar(async (e) => {
    e.preventDefault();
    const b = $('.btn-primario', el);
    b.disabled = true;
    try { await acaoCaixa(c, 'pedir', { motivo: e.target.motivo.value }); fechar(); avisar('Pedido enviado para a coordenação.'); await depois(); } finally { b.disabled = false; }
  })));
}

function botoesCaixa(c) {
  if (c.cancelada) return '';
  const b = [];
  if (c.minha) b.push('<button class="btn btn-primario btn-mini" data-cx-editar>Continuar</button>', '<button class="btn btn-claro btn-mini" data-cx-soltar>Liberar</button>');
  if (!c.aberta) b.push('<button class="btn btn-claro btn-mini" data-cx-etiqueta>Etiqueta</button>');
  if (!c.dono) {
    if (c.podeEditar) b.push('<button class="btn btn-claro btn-mini" data-cx-editar>Editar</button>');
    else if (c.meuPedido === 'pendente') b.push('<span class="selo xml-pendente">Aguardando autorização</span>');
    else b.push('<button class="btn btn-claro btn-mini" data-cx-pedir>Pedir para editar</button>', c.meuPedido === 'recusado' ? '<span class="selo devolvido">Pedido recusado</span>' : '');
  }
  if (c.podeRetirar) b.push('<button class="btn btn-claro btn-mini" data-cx-retirar>Retirar lotes</button>');
  return b.join(' ');
}

// Dev e coordenação veem todas as caixas e de quem são (a trava é no servidor)
const veTodasCaixas = () => ['ti', 'coordenadora'].includes(estado.usuario.perfil);
// O lote procurado vem na frente, em negrito
const lotesCaixa = (c, busca) => {
  const achou = (i) => busca && i.toLowerCase().includes(busca.toLowerCase());
  return [...c.itens.filter(achou), ...c.itens.filter((i) => !achou(i))].slice(0, 3).map((i) => (achou(i) ? `<b>${esc(i)}</b>` : esc(i))).join(', ');
};

async function telaRemessa() {
  const s = estadoCaixas;
  if (s.usuario !== estado.usuario.id) Object.assign(s, { usuario: estado.usuario.id, busca: '', filtros: {} }); // outra pessoa entrou: começa limpo
  $('#conteudo').innerHTML = `<div class="topo"><div><h1>Remessa</h1><p>Caixas do arquivo: ao abrir, a caixa recebe um número único e fica no seu login até você finalizar ou liberar. ${veTodasCaixas() ? 'Você vê as caixas de todos.' : 'Aqui aparecem só as suas.'}</p></div>
      <button class="btn btn-primario" id="cx-nova">Nova caixa</button></div>
    <div class="subabas"><button class="ativa">Caixas</button></div>
    <div class="cartao"><div class="campo"><input id="cx-busca" type="search" value="${esc(s.busca)}" placeholder="Buscar por número da caixa, convênio, lote, protocolo ou mês (12-2026)"></div>
      <div class="cx-filtros" id="cx-filtros">
        <label>Criada de<input type="date" name="de"></label><label>até<input type="date" name="ate"></label>
        ${veTodasCaixas() ? '<label>Faturista<select name="pessoa"></select></label>' : ''}
        <label>Convênio<select name="convenio"></select></label><label>Unidade<select name="unidade"></select></label>
        <label>Situação<select name="situacao"></select></label>
        <button type="button" class="link-faq oculto" id="cx-limpar">limpar filtros</button></div>
      <p class="apagado" id="cx-resumo"></p><div id="cx-lista"></div></div>`;
  $('.subabas').insertAdjacentHTML('afterend', '<div id="cx-pedidos"></div>');
  let lista = [];
  let vez = 0;
  const campo = (n) => $(`#cx-filtros [name=${n}]`);
  const opcoes = (n, todos, itens) => { const el = campo(n); if (el) { el.innerHTML = `<option value="">${todos}</option>${itens.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('')}`; el.value = s.filtros[n] || ''; } };
  ['de', 'ate'].forEach((n) => { campo(n).value = s.filtros[n] || ''; });
  opcoes('convenio', 'Todos', estado.convenios.filter((x) => x.ativo).map((x) => [x.id, x.nome]));
  opcoes('situacao', 'Todas', [['finalizada', 'Finalizadas'], ['aberta', 'Em preenchimento'], ...(veTodasCaixas() ? [['pedido', 'Com pedido para editar']] : [])]);
  const carregar = async () => {
    const minha = ++vez;
    const filtrando = Object.values(s.filtros).some(Boolean);
    const r = await api(`/api/caixas?${qs({ busca: s.busca, ...s.filtros })}`);
    const caixa = $('#cx-lista');
    if (minha !== vez || !caixa) return;
    lista = r.caixas;
    $('#cx-pedidos').innerHTML = pedidosCaixa(r.comPedido);
    opcoes('pessoa', 'Todos', r.opcoes.pessoas.map((p) => [p.id, p.nome]));
    opcoes('unidade', 'Todas', r.opcoes.unidades.map((x) => [x, x]));
    $('#cx-limpar').classList.toggle('oculto', !filtrando);
    $('#cx-resumo').textContent = r.total ? `${r.total} caixa(s) · ${r.lotes} lote(s) e protocolo(s)` : '';
    caixa.innerHTML = lista.length ? `<div class="tabela-caixa"><table><thead><tr><th>Caixa</th><th>Convênios</th><th>Mês</th><th>Unidade</th><th>Lotes e protocolos</th><th>Criada</th><th></th></tr></thead><tbody>
      ${lista.map((c) => `<tr data-cx="${c.id}" class="${c.cancelada ? 'cx-cancelada' : ''}"><td><b>${numCaixa(c.numero)}</b> ${situacaoCaixa(c)}</td><td>${esc(nomesCaixa(c)) || '<span class="apagado">em preenchimento</span>'}</td><td>${mesCaixa(c.competencia)}</td><td>${esc(c.unidades.join(' / '))}</td>
        <td>${c.itens.length ? `<span title="${esc(c.itens.join(', '))}">${c.itens.length} · ${lotesCaixa(c, s.busca)}${c.itens.length > 3 ? '…' : ''}</span>` : '<span class="apagado">em branco</span>'}</td>
        <td><small>${dataHora(c.criadoEm)}${c.fechadaPor ? `<br>Fechada por <b>${esc(c.fechadaPor)}</b>${c.fechadaEm ? `<br>em ${dataHora(c.fechadaEm)}` : ''}` : c.criadoPor ? `<br>${esc(c.criadoPor)}` : ''}</small></td>
        <td>${botoesCaixa(c)}</td></tr>`).join('')}</tbody></table></div>
      ${r.total > lista.length ? `<p class="apagado">Mostrando ${lista.length} de ${r.total}. Use a busca ou os filtros para achar as outras.</p>` : ''}`
      : `<div class="vazio">${s.busca || filtrando ? (veTodasCaixas() ? 'Nenhuma caixa encontrada.' : 'Nenhuma caixa sua com essa busca. Para saber de outra caixa, fale com a coordenação.') : (veTodasCaixas() ? 'Nenhuma caixa ainda.' : 'Você ainda não tem caixa. Clique em Nova caixa.')}</div>`;
  };
  $('#cx-nova').addEventListener('click', tentar(async () => {
    const b = $('#cx-nova');
    b.disabled = true;
    try { formCaixa(await api('/api/caixas', { method: 'POST', corpo: {} }), carregar); } finally { b.disabled = false; }
  }));
  $('#cx-filtros').addEventListener('change', tentar(async (e) => {
    s.filtros[e.target.name] = e.target.value;
    if (s.filtros.de && s.filtros.ate && s.filtros.de > s.filtros.ate) throw new Error('A data inicial está depois da final.');
    await carregar();
  }));
  $('#cx-limpar').addEventListener('click', tentar(async () => { s.filtros = {}; $$('input,select', $('#cx-filtros')).forEach((x) => { x.value = ''; }); await carregar(); }));
  let espera;
  $('#cx-busca').addEventListener('input', (e) => { s.busca = e.target.value.trim(); clearTimeout(espera); espera = setTimeout(tentar(carregar), 300); });
  $('#cx-lista').addEventListener('click', tentar(async (e) => {
    const b = e.target.closest('button');
    const c = b && lista.find((x) => x.id === Number(b.closest('[data-cx]')?.dataset.cx));
    if (!c) return;
    if (b.hasAttribute('data-cx-etiqueta')) verEtiqueta(c);
    try {
      if (b.hasAttribute('data-cx-editar')) formCaixa(await acaoCaixa(c, 'abrir'), carregar);
    } catch (e2) { await carregar(); throw e2; }
    if (b.hasAttribute('data-cx-soltar')) {
      if (c.aberta && (c.convenios.length || c.itens.length) && !confirm(`Liberar a caixa ${numCaixa(c.numero)}? O que você preencheu se perde.`)) return;
      await acaoCaixa(c, 'soltar'); avisar(`Caixa ${numCaixa(c.numero)} liberada.`); await carregar();
    }
    if (b.hasAttribute('data-cx-pedir')) pedirEdicao(c, carregar);
    if (b.hasAttribute('data-cx-retirar')) retirarLotes(c, carregar);
  }));
  $('#cx-pedidos').addEventListener('click', tentar(async (e) => {
    const b = e.target.closest('[data-cx-autorizar],[data-cx-recusar]');
    if (!b) return;
    const linha = b.closest('[data-pedido]');
    const ok = b.hasAttribute('data-cx-autorizar');
    b.disabled = true;
    try {
      await acaoCaixa({ id: Number(linha.dataset.cx) }, ok ? 'autorizar' : 'recusar', { pedido: Number(linha.dataset.pedido) });
      avisar(ok ? 'Edição autorizada.' : 'Pedido recusado.');
    } finally { await carregar(); carregarAlertas(); }
  }));
  await carregar();
}

// ---------- BH+ (banco de horas) ----------
// A pessoa lança "dia, das X às Y" (já combinado) e envia. A coordenação aprova ou recusa.
// Nada se edita nem se apaga: errou, cancela (enquanto aguarda) e lança de novo. Tudo fica no histórico.
const horas = (min) => { const m = Math.max(0, Number(min) || 0); return `${Math.floor(m / 60)}h${String(m % 60).padStart(2, '0')}`; };
const SELO_BH = { pendente: 'xml-pendente', aprovado: 'conferido', recusado: 'devolvido', cancelado: 'xml-na' };
const minutosEntre = (a, b) => { if (!a || !b) return 0; const [h1, m1] = a.split(':').map(Number); const [h2, m2] = b.split(':').map(Number); return h2 * 60 + m2 - (h1 * 60 + m1); };

function linhasBh(lista, { pessoa = false, acoes = true, decidir = false } = {}) {
  if (!lista.length) return '<p class="apagado">Nenhum lançamento.</p>';
  return `<div class="tabela-caixa"><table><thead><tr>${pessoa ? '<th>Pessoa</th>' : ''}<th>Dia</th><th>Horário</th><th>Total</th><th>Situação</th><th></th></tr></thead><tbody>
    ${lista.map((l) => `<tr>
      ${pessoa ? `<td>${esc(l.usuario)}</td>` : ''}
      <td>${dataBR(l.data)}</td><td>${esc(l.inicio)} às ${esc(l.fim)}</td><td><b>${horas(l.minutos)}</b></td>
      <td><span class="selo ${SELO_BH[l.situacao]}">${esc(l.rotulo)}</span>${l.decididoPor ? `<br><small class="apagado">${esc(l.decididoPor)} · ${dataHora(l.decididoEm)}</small>` : ''}${l.resposta ? `<br><small>${esc(l.resposta)}</small>` : ''}</td>
      <td class="bh-acoes">${acoes && decidir && l.podeAprovar ? `<button class="btn btn-primario btn-mini" data-bh-aprovar="${l.id}">Aprovar</button> <button class="btn btn-claro btn-mini" data-bh-recusar="${l.id}">Recusar</button> ` : ''}${acoes && l.podeCancelar ? `<button class="btn btn-claro btn-mini" data-bh-cancelar="${l.id}">Cancelar</button> ` : ''}<button class="link-faq" data-bh-historico="${l.id}">histórico</button></td>
    </tr>`).join('')}</tbody></table></div>`;
}

async function telaBh() {
  const d = await api('/api/bh');
  const c = $('#conteudo');
  const aprovar = d.paraAprovar || [];
  c.innerHTML = `
    <div class="topo"><div><h1>BH+ ${d.emTeste ? '<span class="selo xml-pendente">em teste</span>' : ''}</h1>
      <p>Lance as horas a mais já combinadas com a coordenação: o dia e de que horas a que horas. Vai para a coordenação autorizar.
      Depois de enviado não dá para editar: se errar, cancele enquanto aguarda e lance de novo. Tudo fica registrado.</p></div></div>
    <div class="kpis">
      <div class="kpi"><span>Minhas horas aprovadas</span><b>${horas(d.saldoMinutos)}</b></div>
      <div class="kpi"><span>Aprovadas neste mês</span><b>${horas(d.mesMinutos)}</b></div>
      <div class="kpi"><span>Aguardando aprovação</span><b>${horas(d.pendentesMinutos)}</b></div>
      ${d.aprova ? `<div class="kpi"><span>Para você aprovar</span><b>${aprovar.length}</b></div>` : ''}
    </div>
    ${d.aprova && aprovar.length ? `<div class="cartao"><h2>Para aprovar</h2>${linhasBh(aprovar, { pessoa: true, decidir: true })}</div>` : ''}
    <div class="cartao"><h2>Lançar horas</h2>
      <form id="form-bh">
        <div class="grade">
          <div class="campo"><label>Dia</label><input name="data" type="date" value="${hoje()}" max="${hoje()}" required></div>
          <div class="campo"><label>Das</label><input name="inicio" type="time" required></div>
          <div class="campo"><label>Às</label><input name="fim" type="time" required></div>
          <div class="campo"><label>Total</label><div class="bh-total" id="bh-total">—</div></div>
        </div>
        <button class="btn btn-primario">Enviar para aprovação</button>
      </form></div>
    ${d.porMes.length ? `<div class="cartao"><h2>Minhas horas por mês (aprovadas)</h2><div class="tabela-caixa"><table><thead><tr><th>Mês</th><th>Horas</th></tr></thead><tbody>
      ${d.porMes.map((x) => `<tr><td>${x.mes.split('-').reverse().join('/')}</td><td><b>${horas(x.minutos)}</b></td></tr>`).join('')}</tbody></table></div></div>` : ''}
    <div class="cartao"><h2>Meus lançamentos</h2>${linhasBh(d.meus)}</div>
    ${d.veEquipe ? `
      <div class="cartao"><h2>Saldo da equipe (aprovado)</h2>${d.saldos.length ? `<div class="tabela-caixa"><table><thead><tr><th>Pessoa</th><th>Saldo</th></tr></thead><tbody>
        ${d.saldos.map((x) => `<tr><td>${esc(x.usuario_nome)}</td><td><b>${horas(x.minutos)}</b></td></tr>`).join('')}</tbody></table></div>` : '<p class="apagado">Nada aprovado ainda.</p>'}</div>
      <div class="cartao"><h2>Todos os lançamentos <button class="btn btn-claro btn-mini" data-bh-conferir>Conferir registros</button></h2>
        <div id="bh-conferencia"></div>${linhasBh(d.equipe, { pessoa: true, acoes: false })}</div>` : ''}`;
  const f = $('#form-bh');
  const total = () => { const m = minutosEntre(f.inicio.value, f.fim.value); $('#bh-total').textContent = m > 0 ? horas(m) : '—'; };
  f.inicio.addEventListener('input', total);
  f.fim.addEventListener('input', total);
  f.addEventListener('submit', tentar(async (e) => {
    e.preventDefault();
    const m = minutosEntre(f.inicio.value, f.fim.value);
    if (m <= 0) throw new Error('O fim tem que ser depois do início.');
    f.querySelector('button').disabled = true;
    try {
      await api('/api/bh', { method: 'POST', corpo: { data: f.data.value, inicio: f.inicio.value, fim: f.fim.value } });
    } finally { f.querySelector('button').disabled = false; }
    avisar(`Enviado: ${horas(m)} em ${dataBR(f.data.value)}. Aguardando aprovação.`);
    telaBh();
  }));
  c.onclick = tentar(async (e) => {
    const b = e.target.closest('[data-bh-aprovar],[data-bh-recusar],[data-bh-cancelar],[data-bh-historico],[data-bh-conferir]');
    if (!b) return;
    if (b.dataset.bhAprovar) {
      await api(`/api/bh/${b.dataset.bhAprovar}/decidir`, { method: 'POST', corpo: { aprovar: true } });
      avisar('Aprovado.'); return telaBh();
    }
    if (b.dataset.bhRecusar) {
      return modal(`<h2>Recusar lançamento</h2><form><div class="campo"><label>Motivo (a pessoa vai ver)</label><textarea name="resposta" rows="3" maxlength="500" required></textarea></div>
        <div class="acoes"><button type="button" class="btn btn-claro" data-fechar>Voltar</button><button class="btn btn-primario">Recusar</button></div></form>`, (fundo, fechar) => {
        $('form', fundo).addEventListener('submit', tentar(async (ev) => {
          ev.preventDefault();
          await api(`/api/bh/${b.dataset.bhRecusar}/decidir`, { method: 'POST', corpo: { aprovar: false, resposta: ev.target.resposta.value } });
          fechar(); avisar('Recusado.'); telaBh();
        }));
      });
    }
    if (b.dataset.bhCancelar) {
      return modal(`<h2>Cancelar lançamento?</h2><p>Ele continua no histórico como cancelado. Se precisar, lance de novo com os horários certos.</p>
        <div class="acoes"><button class="btn btn-claro" data-fechar>Voltar</button><button class="btn btn-primario" data-sim>Cancelar lançamento</button></div>`, (fundo, fechar) => {
        $('[data-sim]', fundo).addEventListener('click', tentar(async () => {
          await api(`/api/bh/${b.dataset.bhCancelar}/cancelar`, { method: 'POST' });
          fechar(); avisar('Cancelado.'); telaBh();
        }));
      });
    }
    if (b.dataset.bhHistorico) {
      const r = await api(`/api/bh/${b.dataset.bhHistorico}/registro`);
      return modal(`<h2>Histórico do lançamento</h2><ul class="bh-historico">${r.registros.map((x) => `<li><b>${esc(x.acao)}</b> · ${esc(x.quem)} · ${dataHora(x.quando)}${x.ip ? ` · IP ${esc(x.ip)}` : ''}<br><small class="apagado">selo ${esc(x.hash)}</small></li>`).join('')}</ul>
        <div class="acoes"><button class="btn btn-claro" data-fechar>Fechar</button></div>`);
    }
    if (b.hasAttribute('data-bh-conferir')) {
      const r = await api('/api/bh/conferir');
      $('#bh-conferencia').innerHTML = r.ok
        ? `<p class="bh-ok">✓ ${r.registros} registro(s) conferidos: nada foi alterado nem apagado.</p>`
        : `<div class="bh-alerta"><b>Atenção: o registro não bate.</b><ul>${r.problemas.map((x) => `<li>${esc(x)}</li>`).join('')}</ul></div>`;
    }
  });
}

// ---------- Dúvidas sobre convênios ----------
// Qualquer pessoa pergunta pelo botão "💬 Dúvida" do convênio; supervisão, coordenação e diretoria
// respondem (caixa "Dúvidas em aberto" no topo e alerta). As respostas ficam no convênio para todos verem.
const quando = (iso) => `${dataBR(iso.slice(0, 10))} ${iso.slice(11, 16)}`;
function itemDuvida(d, responder) {
  return `<div class="duvida" data-duvida-id="${d.id}">
    <div class="duvida-pergunta"><b>${esc(d.autor)}</b> <small class="apagado">${quando(d.criado_em)}</small>${responder === 'lista' ? ` · <b>${esc(d.convenio)}</b>` : ''}
      <p>${esc(d.texto).replace(/\n/g, '<br>')}</p></div>
    ${d.resposta ? `<div class="duvida-resposta"><small>Resposta de <b>${esc(d.respondida_por || '')}</b> · ${quando(d.respondida_em)}</small><p>${esc(d.resposta).replace(/\n/g, '<br>')}</p></div>`
      : responder ? `<form class="duvida-responder"><textarea name="resposta" rows="2" placeholder="Escreva a resposta…" required></textarea>
          <div class="acoes"><button type="button" class="btn btn-perigo btn-mini" data-apagar-duvida>Apagar</button><button class="btn btn-primario btn-mini">Responder</button></div></form>`
      : '<small class="apagado">Aguardando resposta.</small>'}</div>`;
}
function ligarRespostas(caixa, depois) {
  caixa.addEventListener('submit', tentar(async (e) => {
    const f = e.target.closest('.duvida-responder');
    if (!f) return;
    e.preventDefault();
    await api(`/api/duvidas/${f.closest('[data-duvida-id]').dataset.duvidaId}`, { method: 'PATCH', corpo: { resposta: f.resposta.value } });
    avisar('Resposta enviada.'); await carregarListas(); carregarAlertas(); depois();
  }));
  caixa.addEventListener('click', tentar(async (e) => {
    if (!e.target.closest('[data-apagar-duvida]')) return;
    if (!confirm('Apagar esta dúvida?')) return;
    await api(`/api/duvidas/${e.target.closest('[data-duvida-id]').dataset.duvidaId}`, { method: 'DELETE' });
    avisar('Dúvida apagada.'); await carregarListas(); carregarAlertas(); depois();
  }));
}
const carregarDuvidasAbertas = tentar(async () => {
  const caixa = $('#duv-abertas');
  if (!caixa) return;
  const lista = await api('/api/duvidas?abertas=1');
  caixa.innerHTML = !lista.length ? '' : `<div class="cartao duvidas-abertas"><h2>Dúvidas em aberto <span class="chat-conta">${lista.length}</span>
      <small class="apagado">responda aqui; se mudar alguma regra, ajuste também as particularidades do convênio</small></h2>
    ${lista.map((d) => itemDuvida(d, 'lista')).join('')}</div>`;
  ligarRespostas(caixa, telaConvenios);
});
function abrirDuvidas(c) {
  const eu = estado.usuario;
  const podeResponder = eu.abas.includes('gestao');
  modal(`<h2>💬 Dúvidas · ${esc(c.nome)}</h2>
    <div class="duvidas-lista"><div class="vazio">Carregando…</div></div>
    <form class="form-duvida">
      ${eu.publico ? '<div class="campo"><label>Seu nome</label><input name="nome" required maxlength="80"></div>' : ''}
      <div class="campo"><label>Sua dúvida sobre ${esc(c.nome)}</label><textarea name="texto" rows="3" required maxlength="2000" placeholder="Ex.: precisa de senha para exame de imagem?"></textarea></div>
      <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Fechar</button><button class="btn btn-primario">Enviar dúvida</button></div>
    </form>`, (el, fechar) => {
    const lista = $('.duvidas-lista', el);
    const carregar = tentar(async () => {
      const ds = await api(`/api/duvidas?convenio=${c.id}`);
      lista.innerHTML = ds.length ? ds.map((d) => itemDuvida(d, podeResponder)).join('')
        : '<p class="apagado" style="margin:0 0 10px">Ninguém perguntou nada ainda sobre este convênio.</p>';
    });
    ligarRespostas(lista, () => { carregar(); if (estado.aba === 'convenios') telaConvenios(); });
    carregar();
    $('.form-duvida', el).addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(e.target));
      await api('/api/duvidas', { method: 'POST', corpo: { convenioId: c.id, texto: v.texto, nome: v.nome } });
      e.target.texto.value = '';
      avisar('Dúvida enviada. Quem cuida dos convênios vai responder aqui.');
      await carregar(); await carregarListas();
      if (estado.aba === 'convenios') telaConvenios(); // atualiza o número no cartão
    }));
  });
}

// Janela de edição: Sim / Não / Não informado para cada etiqueta + observações
function editarParticularidades(c) {
  const opcao = (k, valor, rotulo) => `<label class="seg ${c[k] === valor ? 'ativo' : ''}"><input type="radio" name="${k}" value="${valor === null ? 'nd' : valor}" ${c[k] === valor ? 'checked' : ''}>${rotulo}</label>`;
  modal(`<h2>Particularidades · ${esc(c.nome)}</h2><form class="form-part">
    ${TAGS.map(([k, sim]) => `<div class="linha-part"><span>${sim.replace('Precisa de ', 'Precisa de ').replace('Pacote', 'Trabalha com pacote?')}</span>
      <div class="segmentos">${opcao(k, true, 'Sim')}${opcao(k, false, 'Não')}${opcao(k, null, 'Não sei')}</div></div>`).join('')}
    <div class="linha-part"><span>Prazo da operadora</span><div class="prazo-oper">
      <input name="prazo_operadora" type="number" min="1" max="999" value="${c.prazo_operadora ?? ''}" ${c.sem_vencimento ? 'disabled' : ''}> dias
      <label><input type="checkbox" name="sem_vencimento" ${c.sem_vencimento ? 'checked' : ''}> Sem vencimento</label></div></div>
    <div class="campo" style="margin-top:12px"><label>Observações / particularidades</label>
      <textarea name="texto" rows="5" placeholder="Ex.: guia só com assinatura do paciente; autorização pelo portal X; senha vale 30 dias…">${esc(c.particularidades || '')}</textarea></div>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`,
  (el, fechar) => {
    const form = $('form', el);
    form.addEventListener('change', (e) => {
      if (e.target.name === 'sem_vencimento') form.prazo_operadora.disabled = e.target.checked;
      const r = e.target.closest('input[type=radio]');
      if (r) $$(`input[name="${r.name}"]`, form).forEach((i) => i.closest('.seg').classList.toggle('ativo', i.checked));
    });
    form.addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const v = Object.fromEntries(new FormData(form));
      const particularidades = { texto: v.texto, sem_vencimento: !!v.sem_vencimento, prazo_operadora: v.sem_vencimento ? '' : (v.prazo_operadora || '') };
      for (const [k] of TAGS) particularidades[k] = v[k] === 'nd' || v[k] === undefined ? null : v[k] === 'true';
      const novo = await api(`/api/convenios/${c.id}`, { method: 'PUT', corpo: { particularidades } });
      estado.convenios = estado.convenios.map((x) => (x.id === c.id ? novo : x));
      fechar(); avisar(`${novo.nome}: particularidades salvas.`); telaConvenios();
    }));
  });
}

// ---------- Aba: Gestão ----------
let subGestao = 'lotes';
async function telaGestao() {
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Gestão</h1><p>Conferência dos lotes da equipe e cadastros.</p></div></div>
    <div class="subabas">${[['lotes', 'Lotes da equipe'], ['usuarios', 'Usuários']]
      .map(([k, v]) => `<button data-sub="${k}" class="${subGestao === k ? 'ativa' : ''}">${v}</button>`).join('')}</div>
    <div id="sub"></div>`;
  $('.subabas').addEventListener('click', (e) => { const b = e.target.closest('[data-sub]'); if (b) { subGestao = b.dataset.sub; telaGestao(); } });
  await ({ lotes: gestaoLotes, usuarios: gestaoUsuarios }[subGestao] || gestaoLotes)();
}

// Aba Usuários (perfil TI): só o cadastro de pessoas, sem a produção da equipe
async function telaUsuarios() {
  $('#conteudo').innerHTML = `<div class="topo"><div><h1>Usuários</h1><p>Liberar cadastros, criar usuários, gerar senhas temporárias e responder pedidos de privacidade.</p></div></div><div id="sub"></div><div id="pedidos-lgpd"></div>`;
  await gestaoUsuarios();
  await pedidosLgpd();
}

async function gestaoLotes() {
  $('#sub').innerHTML = `<div class="cartao">
    <h2>Lotes <span class="acoes"><button class="btn btn-perigo btn-mini" id="apagar-demo">Apagar dados de demonstração</button></span></h2>
    <div class="filtros">
      <div class="campo"><label>Faturista</label><select id="g-fat">${opcoesFaturista('')}</select></div>
      <div class="campo"><label>Convênio</label><select id="g-conv">${opcoesConvenio('')}</select></div>
      <div class="campo"><label>Competência</label><input type="month" id="g-comp"></div>
      <div class="campo"><label>Status</label><select id="g-status"><option value="">Todos</option>${Object.entries(STATUS).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></div>
      <div class="campo"><label>De</label><input type="date" id="g-ini"></div>
      <div class="campo"><label>Até</label><input type="date" id="g-fim"></div>
      <div class="campo"><label>XML</label><select id="g-xml"><option value="">Todos</option>${Object.entries(XML).map(([k, v]) => `<option value="${k}">${v}</option>`).join('')}</select></div>
      <div class="campo"><label>Buscar lote</label><input id="g-busca" placeholder="Nº do lote"></div>
    </div>
    <div id="g-lista"></div></div>`;
  let lotes = [];
  const carregar = tentar(async () => {
    lotes = await api(`/api/lotes?${qs({ faturista: $('#g-fat').value, convenio: $('#g-conv').value, competencia: $('#g-comp').value, status: $('#g-status').value, xml: $('#g-xml').value, inicio: $('#g-ini').value, fim: $('#g-fim').value, busca: $('#g-busca').value })}`);
    $('#g-lista').innerHTML = tabelaLotes(lotes, { gestao: true });
  });
  $$('#sub .filtros select, #sub .filtros input[type=month], #sub .filtros input[type=date]').forEach((el) => el.addEventListener('change', carregar));
  $('#g-busca').addEventListener('input', carregar);
  ligarAcoesLotes($('#g-lista'), () => lotes, carregar);
  $('#apagar-demo').addEventListener('click', tentar(async () => {
    if (!confirm('Apagar todos os lotes de demonstração? Os lotes lançados de verdade ficam.')) return;
    const r = await api('/api/demonstracao', { method: 'DELETE' });
    avisar(`${r.apagados} lote(s) de demonstração apagados.`); carregar();
  }));
  carregar();
}

// Senha temporária: aparece uma vez só, para a gestão passar à pessoa
function mostrarSenhaTemporaria(r) {
  if (!r?.senhaTemporaria) return;
  modal(`<h2>Senha temporária</h2>
    <p>Passe estes dados <b>só para a própria pessoa</b>. No primeiro acesso ela cria a senha dela.</p>
    <div class="senha-temp"><div><small>Usuário</small><b>${esc(r.login)}</b></div><div><small>Senha temporária</small><b>${esc(r.senhaTemporaria)}</b></div></div>
    <p class="apagado">Esta senha não aparece de novo. Se perder, use "Gerar uma senha temporária nova".</p>
    <div class="rodape"><button type="button" class="btn btn-claro" data-copiar>Copiar</button><button type="button" class="btn btn-primario" data-fechar>Pronto</button></div>`,
  (el) => $('[data-copiar]', el).addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(`Usuário: ${r.login}\nSenha temporária: ${r.senhaTemporaria}`); avisar('Copiado.'); } catch { avisar('Não deu para copiar. Anote a senha.', true); }
  }));
}

async function gestaoUsuarios() {
  const todos = await api('/api/usuarios');
  const pendentes = todos.filter((u) => u.aguardando);
  const usuarios = todos.filter((u) => !u.aguardando);
  // Quem pode dar qual perfil: diretoria todos; coordenação faturista e supervisora; supervisão faturista
  const todosPerfis = ['faturista', 'supervisora', 'coordenadora', 'diretor', 'ti'];
  const perfis = { diretor: todosPerfis, ti: todosPerfis, coordenadora: ['faturista', 'supervisora'] }[estado.usuario.perfil] || ['faturista'];
  // Excluir: coordenação, supervisão e diretoria (nunca o próprio usuário)
  const podeExcluir = (u) => ['coordenadora', 'supervisora', 'diretor', 'ti'].includes(estado.usuario.perfil) && perfis.includes(u.perfil) && u.id !== estado.usuario.id;
  $('#sub').innerHTML = `${pendentes.length ? `<div class="cartao cadastros-pendentes">
    <h2>Cadastros aguardando liberação <span class="chat-conta">${pendentes.length}</span></h2>
    <p class="apagado" style="margin:-4px 0 10px">Confira se a pessoa é da equipe, escolha o perfil e libere. Quem não for, recuse.</p>
    ${pendentes.map((u) => `<div class="pendente" data-id="${u.id}">
      <div><b>${esc(u.nome)}</b><small>usuário <b>${esc(u.login)}</b>${u.email ? ` · ${esc(u.email)}` : ''} · ${dataBR(u.criado_em.slice(0, 10))} · ${u.diz_faturista === false ? 'disse que <b>não</b> é faturista' : 'disse que é faturista'}</small></div>
      ${u.reivindica ? `<div class="reivindica">Diz que é <b>${esc(u.reivindica.nome)}</b> (${esc(PERFIS[u.reivindica.perfil])}). ${estado.usuario.perfil === 'ti' ? 'Confirmando, esta pessoa assume esse perfil.' : 'Só o TI confirma.'}</div>`
        : `<label>Perfil <select data-perfil>${perfis.map((pf) => `<option value="${pf}" ${pf === 'faturista' && u.diz_faturista !== false ? 'selected' : ''}>${PERFIS[pf]}</option>`).join('')}</select></label>
      <label>Função <select data-funcao>${Object.entries(FUNCOES).map(([k, v]) => `<option value="${k}" ${u.funcao === k ? 'selected' : ''}>${v}</option>`).join('')}</select></label>`}
      <div class="acoes"><button class="btn btn-perigo btn-mini" data-recusar>Recusar</button>${u.reivindica && estado.usuario.perfil !== 'ti' ? '' : `<button class="btn btn-primario btn-mini" data-liberar>${u.reivindica ? `Confirmar que é ${esc(u.reivindica.nome)}` : 'Liberar acesso'}</button>`}</div>
    </div>`).join('')}</div>` : ''}
    <div class="cartao">
    <h2>Usuários <button class="btn btn-primario btn-mini" id="novo-usuario">Novo usuário</button></h2>
    <div class="tabela-caixa"><table><thead><tr><th>Nome</th><th>Login</th><th>Perfil</th><th>Função</th><th>Situação</th><th>Criado em</th><th></th></tr></thead>
    <tbody>${usuarios.map((u) => `<tr data-id="${u.id}"><td><b>${esc(u.nome)}</b></td><td>${esc(u.login)}</td><td>${rotuloPerfil(u.perfil)}</td><td>${u.perfil === 'faturista' ? FUNCOES[u.funcao] : '—'}</td>
      <td><span class="selo ${u.ativo ? 'conferido' : 'devolvido'}">${u.ativo ? 'Ativo' : 'Inativo'}</span>${u.trocar_senha ? ' <span class="selo lancado" title="Ainda não criou a própria senha">senha inicial</span>' : ''}</td><td>${dataBR(u.criado_em.slice(0, 10))}</td>
      <td><div class="acoes">${perfis.includes(u.perfil) && (u.perfil !== 'ti' || u.id === estado.usuario.id) ? '<button class="btn btn-claro btn-mini" data-editar>Editar</button>' : ''}${u.perfil !== 'ti' && podeExcluir(u) ? '<button class="btn btn-perigo btn-mini" data-excluir>Excluir</button>' : ''}</div></td></tr>`).join('')}</tbody></table></div></div>`;

  $('.cadastros-pendentes')?.addEventListener('click', tentar(async (e) => {
    const linha = e.target.closest('.pendente');
    if (!linha) return;
    const u = pendentes.find((x) => x.id === Number(linha.dataset.id));
    if (e.target.closest('[data-liberar]')) {
      await api(`/api/usuarios/${u.id}/liberar`, { method: 'POST', corpo: u.reivindica ? {} : { perfil: $('[data-perfil]', linha).value, funcao: $('[data-funcao]', linha).value } });
      avisar(`${u.nome} liberado(a). Já pode entrar com o usuário ${u.login}.`);
    } else if (e.target.closest('[data-recusar]')) {
      if (!confirm(`Recusar o cadastro de ${u.nome}? O cadastro será apagado.`)) return;
      await api(`/api/usuarios/${u.id}/liberar`, { method: 'DELETE' });
      avisar('Cadastro recusado.');
    } else return;
    await carregarListas(); carregarAlertas(); gestaoUsuarios();
  }));

  const form = (u = {}) => `<form>
    <div class="grade">
      <div class="campo"><label>Nome</label><input name="nome" value="${esc(u.nome)}" required></div>
      <div class="campo"><label>Login</label><input name="login" value="${esc(u.login)}" ${u.id ? 'disabled' : 'required'}></div>
      <div class="campo"><label>Perfil</label><select name="perfil">${perfis.map((p) => `<option value="${p}" ${u.perfil === p ? 'selected' : ''}>${PERFIS[p]}</option>`).join('')}</select></div>
      <div class="campo"><label>Função (equipe)</label><select name="funcao">${Object.entries(FUNCOES).map(([k, v]) => `<option value="${k}" ${(u.funcao || 'faturamento') === k ? 'selected' : ''}>${v}</option>`).join('')}</select></div>

    </div>
    ${u.id ? `<label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="ativo" style="width:auto" ${u.ativo ? 'checked' : ''}> Usuário ativo</label>
      <label style="display:flex;gap:8px;align-items:center;margin-top:8px"><input type="checkbox" name="redefinir" style="width:auto"> Gerar uma senha temporária nova (a pessoa cria outra no próximo acesso)</label>`
      : '<p class="apagado" style="margin:0">Ao salvar, aparece uma senha temporária para você passar à pessoa. Ela cria a dela no primeiro acesso.</p>'}
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`;

  $('#novo-usuario').addEventListener('click', () => modal(`<h2>Novo usuário</h2>${form()}`, (el, fechar) => {
    $('form', el).addEventListener('submit', tentar(async (e) => {
      e.preventDefault();
      const r = await api('/api/usuarios', { method: 'POST', corpo: Object.fromEntries(new FormData(e.target)) });
      fechar(); avisar('Usuário criado.'); await carregarListas(); gestaoUsuarios();
      mostrarSenhaTemporaria(r);
    }));
  }));
  $('#sub tbody').addEventListener('click', tentar(async (e) => {
    const linha = e.target.closest('tr');
    if (e.target.closest('[data-excluir]')) {
      const alvo = usuarios.find((x) => x.id === Number(linha.dataset.id));
      if (!confirm(`Excluir o usuário ${alvo.nome} (${alvo.login})? Não dá para desfazer.`)) return;
      await api(`/api/usuarios/${alvo.id}`, { method: 'DELETE' });
      avisar(`${alvo.nome} excluído(a).`); await carregarListas(); gestaoUsuarios();
      return;
    }
    if (!e.target.closest('[data-editar]')) return;
    const u = usuarios.find((x) => x.id === Number(linha.dataset.id));
    modal(`<h2>Editar ${esc(u.nome)}</h2>${form(u)}`, (el, fechar) => {
      $('form', el).addEventListener('submit', tentar(async (ev) => {
        ev.preventDefault();
        const f = Object.fromEntries(new FormData(ev.target));
        const r = await api(`/api/usuarios/${u.id}`, { method: 'PUT', corpo: { ...f, ativo: !!f.ativo, redefinir: !!f.redefinir } });
        fechar(); avisar('Usuário atualizado.'); await carregarListas(); gestaoUsuarios();
        mostrarSenhaTemporaria(r);
      }));
    });
  }));
}

// ---------- Coordenação: convênios e responsáveis ----------
// A coordenação define, por convênio: tem XML (sim/não), quem fatura, quem passa o XML e o prazo do portal.
// Cada mudança salva na hora.
const filtroDist = { busca: '', pessoa: '', xml: '', faltando: '' };

async function coordConvenios(caixa) {
  await carregarListas();
  const f = filtroDist;
  const lista = estado.convenios.filter((c) => {
    if (f.busca && !c.nome.toLowerCase().includes(f.busca.toLowerCase())) return false;
    if (f.pessoa && c.faturista_id !== Number(f.pessoa) && c.xml_id !== Number(f.pessoa)) return false;
    if (f.xml && String(Number(c.tem_xml)) !== f.xml) return false;
    if (f.faltando === 'faturista' && c.faturista_id) return false;
    if (f.faltando === 'xml' && (c.xml_id || !c.tem_xml)) return false;
    return true;
  });
  const ativos = estado.convenios.filter((c) => c.ativo);
  const semFat = ativos.filter((c) => !c.faturista_id).length;
  const semXml = ativos.filter((c) => c.tem_xml && !c.xml_id).length;
  const semXmlConv = ativos.filter((c) => !c.tem_xml).length;
  caixa.innerHTML = `
    <div class="kpis">
      <div class="kpi"><span>Convênios ativos</span><b>${num(ativos.length)}</b><small>${num(semXmlConv)} sem XML</small></div>
      <div class="kpi"><span>Sem quem fature</span><b class="${semFat ? 'desce' : ''}">${num(semFat)}</b></div>
      <div class="kpi"><span>Sem quem passe o XML</span><b class="${semXml ? 'desce' : ''}">${num(semXml)}</b></div>
    </div>
    <div class="cartao">
      <h2>Convênios e responsáveis <button class="btn btn-primario btn-mini" id="novo-conv">Novo convênio</button></h2>
      <div class="filtros">
        <div class="campo"><label>Buscar</label><input id="d-busca" value="${esc(f.busca)}" placeholder="Nome do convênio"></div>
        <div class="campo"><label>Pessoa</label><select id="d-pessoa">${opcoesPessoa(f.pessoa, 'Todas')}</select></div>
        <div class="campo"><label>XML</label><select id="d-xml"><option value="">Todos</option>
          <option value="1" ${f.xml === '1' ? 'selected' : ''}>Com XML</option><option value="0" ${f.xml === '0' ? 'selected' : ''}>Sem XML</option></select></div>
        <div class="campo"><label>Mostrar</label><select id="d-faltando"><option value="">Todos</option>
          <option value="faturista" ${f.faltando === 'faturista' ? 'selected' : ''}>Sem quem fature</option>
          <option value="xml" ${f.faltando === 'xml' ? 'selected' : ''}>Sem quem passe XML</option></select></div>
      </div>
      <div class="tabela-caixa"><table class="editavel">
        <thead><tr><th>Convênio</th><th>Tem XML?</th><th>Quem fatura</th><th>Quem passa o XML</th><th>Prazo do portal</th><th>Ativo</th><th></th></tr></thead>
        <tbody>${lista.map((c) => `<tr data-id="${c.id}" class="${c.ativo ? '' : 'inativo'}">
          <td><b>${esc(c.nome)}</b>${c.codigo ? `<br><small class="apagado">${esc(c.codigo)}</small>` : ''}</td>
          <td><label class="interruptor"><input type="checkbox" data-campo="tem_xml" ${c.tem_xml ? 'checked' : ''}><span>${c.tem_xml ? 'Sim' : 'Não'}</span></label></td>
          <td><select data-campo="faturista_id" class="${c.faturista_id ? '' : 'falta'}">${opcoesPessoa(c.faturista_id, '— ninguém —', 'fatura')}</select></td>
          <td><select data-campo="xml_id" class="${c.xml_id || !c.tem_xml ? '' : 'falta'}" ${c.tem_xml ? '' : 'disabled'}>${opcoesPessoa(c.xml_id, c.tem_xml ? '— ninguém —' : 'não tem XML', 'xml')}</select></td>
          <td class="prazo-cel">${prazo(c)} <button class="btn btn-claro btn-mini" data-prazo>Editar</button></td>
          <td><input type="checkbox" data-campo="ativo" ${c.ativo ? 'checked' : ''} style="width:auto"></td>
          <td><div class="acoes"><button class="btn btn-claro btn-mini" data-editar>Renomear</button><button class="btn btn-perigo btn-mini" data-excluir>Excluir</button></div></td>
        </tr>`).join('') || '<tr><td colspan="7" class="vazio">Nenhum convênio nesse filtro.</td></tr>'}</tbody></table></div>
      <p class="apagado" style="font-size:12px;margin:12px 0 0">Cada mudança salva na hora. Convênios novos que aparecem nos PDFs entram sozinhos (com XML, sem responsáveis).</p>
    </div>`;

  const redesenhar = () => coordConvenios(caixa);
  $('#d-busca').addEventListener('change', (e) => { f.busca = e.target.value; redesenhar(); });
  $('#d-pessoa').addEventListener('change', (e) => { f.pessoa = e.target.value; redesenhar(); });
  $('#d-xml').addEventListener('change', (e) => { f.xml = e.target.value; redesenhar(); });
  $('#d-faltando').addEventListener('change', (e) => { f.faltando = e.target.value; redesenhar(); });

  // Salva o campo que mudou
  $('tbody', caixa).addEventListener('change', tentar(async (e) => {
    const el = e.target.closest('[data-campo]');
    if (!el) return;
    const id = Number(el.closest('tr').dataset.id);
    const campo = el.dataset.campo;
    const valor = el.type === 'checkbox' ? el.checked : el.value;
    try {
      const novo = await api(`/api/convenios/${id}`, { method: 'PUT', corpo: { [campo]: valor } });
      estado.convenios = estado.convenios.map((c) => (c.id === id ? novo : c));
      avisar(`${novo.nome}: salvo.`);
      if (['tem_xml', 'ativo', 'faturista_id', 'xml_id'].includes(campo)) redesenhar();
    } catch (err) { redesenhar(); throw err; }
  }));

  const form = (c = {}) => `<form><div class="grade">
      <div class="campo"><label>Nome</label><input name="nome" value="${esc(c.nome)}" required></div>
      <div class="campo"><label>Código</label><input name="codigo" value="${esc(c.codigo)}"></div></div>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`;
  const salvar = (c) => (el, fechar) => $('form', el).addEventListener('submit', tentar(async (e) => {
    e.preventDefault();
    await api(c ? `/api/convenios/${c.id}` : '/api/convenios', { method: c ? 'PUT' : 'POST', corpo: Object.fromEntries(new FormData(e.target)) });
    fechar(); avisar('Convênio salvo.'); redesenhar();
  }));
  $('#novo-conv').addEventListener('click', () => modal('<h2>Novo convênio</h2>' + form(), salvar(null)));
  $('tbody', caixa).addEventListener('click', tentar(async (e) => {
    const tr = e.target.closest('tr[data-id]');
    if (!tr) return;
    const c = estado.convenios.find((x) => x.id === Number(tr.dataset.id));
    if (e.target.closest('[data-prazo]')) return editarPrazo(c, redesenhar);
    if (e.target.closest('[data-editar]')) modal(`<h2>Renomear ${esc(c.nome)}</h2>${form(c)}`, salvar(c));
    if (e.target.closest('[data-excluir]') && confirm(`Excluir o convênio ${c.nome}?`)) {
      await api(`/api/convenios/${c.id}`, { method: 'DELETE' });
      avisar('Convênio excluído.'); redesenhar();
    }
  }));
}

// ---------- Coordenação: divisão da equipe (como a planilha) ----------
function coordDivisao(caixa) {
  const ativos = estado.convenios.filter((c) => c.ativo);
  const quadro = (titulo, campo, nomeCampo, filtro = () => true) => {
    const lista = ativos.filter(filtro);
    const pessoas = estado.faturistas.filter((p) => lista.some((c) => c[campo] === p.id));
    const sem = lista.filter((c) => !c[campo]);
    const coluna = (nome, itens, falta = false) => `<div class="coluna-div ${falta ? 'falta' : ''}"><h3>${esc(nome)} <small>${itens.length}</small></h3>
      <ul>${itens.map((c) => `<li>${esc(c.nome)}${c.prazo_texto ? `<small>${esc(c.prazo_texto)}</small>` : ''}</li>`).join('')}</ul></div>`;
    return `<div class="cartao"><h2>${titulo}</h2><div class="divisao">
      ${pessoas.map((p) => coluna(p.nome, lista.filter((c) => c[campo] === p.id))).join('')}
      ${sem.length ? coluna('Sem responsável', sem, true) : ''}</div></div>`;
  };
  const semXml = ativos.filter((c) => !c.tem_xml);
  caixa.innerHTML = `
    <div class="acoes" style="margin-bottom:14px"><button class="btn btn-claro" data-imprimir>Imprimir</button></div>
    ${quadro('Envio de XML — divisão de convênios', 'xml_id', 'responsavel_xml', (c) => c.tem_xml)}
    ${quadro('Fatura — quem fatura cada convênio', 'faturista_id', 'faturista')}
    <div class="cartao"><h2>Convênios sem XML</h2>${semXml.length
      ? `<div class="chips">${semXml.map((c) => `<span class="chip"><b>${esc(c.nome)}</b></span>`).join('')}</div>`
      : '<div class="apagado">Todos os convênios ativos têm XML.</div>'}</div>`;
}

// ---------- Gráficos simples ----------
function barras(linhas, rotulo = (l) => l.grupo) {
  if (!linhas.length) return '<div class="vazio">Sem dados no período.</div>';
  const max = Math.max(...linhas.map((l) => l.valor)) || 1;
  return `<div class="barras">${linhas.map((l) => `<div class="barra"><span class="rot" title="${esc(rotulo(l))}">${esc(rotulo(l))}</span>
    <div class="trilho"><div class="cheio" style="width:${(l.valor / max) * 100}%"></div></div>
    <span class="val">${moedaCurta(l.valor)} <small style="color:var(--texto-2);font-weight:400">· ${num(l.guias)} g</small></span></div>`).join('')}</div>`;
}
function colunas(linhas, atual) {
  if (!linhas.length) return '<div class="vazio">Sem dados.</div>';
  const max = Math.max(...linhas.map((l) => l.valor)) || 1;
  return `<div class="colunas">${linhas.map((l) => `<div class="coluna ${l.grupo === atual ? 'atual' : ''}" title="${mesCurto(l.grupo)}: ${moeda(l.valor)} · ${num(l.guias)} guias">
    <em>${moedaCurta(l.valor).replace('R$ ', '')}</em><div class="pilar" style="height:${(l.valor / max) * 78}%"></div><small>${mesCurto(l.grupo)}</small></div>`).join('')}</div>`;
}

// ---------- Aba: Coordenação ----------
const filtroCoord = { inicio: inicioMes(), fim: hoje(), competencia: '', convenio: '', faturista: '', por: 'convenio', producao: 'dia' };
// ---------- Convênio PM: corrige os lotes XML TISS (SP-SADT) barrados. Roda no navegador (pm.js) ----------
const CHAVE_PM = 'faturale-pm-lotes';
const lerListaPm = () => { try { return JSON.parse(localStorage.getItem(CHAVE_PM) || '[]'); } catch { return []; } };
const gravarListaPm = (l) => { try { localStorage.setItem(CHAVE_PM, JSON.stringify(l)); } catch {} };
let unidadePm = '';
let resultadosPm = [];
let selecionadosPm = [];

async function telaPm() {
  const pm = await import(`./pm.js${new URL(import.meta.url).search}`);
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>PM · correção do XML</h1><p>Jogue os XML dos lotes barrados da Polícia Militar. O sistema aplica as regras, recalcula o hash e devolve <b>nomedoarquivo_corrigido.xml</b>. O arquivo não sai do seu computador, nada é enviado ao convênio e, depois de baixar, nada fica guardado.</p></div></div>
    <div class="cartao">
      <h2>XML dos lotes</h2>
      <div class="pm-unidade"><span>Unidade:</span>
        ${[['', 'Pelo CNPJ do arquivo'], ['ISOB', 'ISOB'], ['HOB', 'HOB'], ['HOG', 'HOG'], ['INBOL', 'INBOL']].map(([v, n]) => `<button type="button" class="btn btn-mini ${unidadePm === v ? 'btn-primario' : 'btn-claro'}" data-unidade="${v}">${n}</button>`).join('')}
      </div>
      <label class="solta" id="pm-solta">
        ${icone('upload')}
        <b>Arraste aqui um ou mais XML (guia SP-SADT)</b>
        <span>ISOB, HOG e INBOL padrão 4.01.00 · HOB padrão 3.05.00 · ISO-8859-1</span>
        <input type="file" accept=".xml,text/xml" multiple hidden id="pm-arquivo">
      </label>
      <div class="pm-acao"><span id="pm-escolhidos" class="apagado">Nenhum arquivo escolhido</span>
        <button type="button" class="btn btn-primario" id="pm-corrigir" disabled>Corrigir TISS</button></div>
    </div>
    <div id="pm-resultado"></div>
    <div class="cartao" id="pm-prontos"></div>
    <details class="cartao pm-detalhes"><summary><b>Regras aplicadas</b></summary>
      <ol class="pm-regras">
        <li>tipoAtendimento <b>11 → 04</b> (os outros ficam).</li>
        <li>Código que começa com <b>9</b> é pacote: tabela <b>98</b>.</li>
        <li>Consultas de oftalmologia <b>10101304 a 10101313</b>: o código fica, tabela <b>00</b>.</li>
        <li>Pronto-socorro <b>10101039</b> (tabela 22): não mexe.</li>
        <li>Se vier <b>10101012</b>: tabela 22 e a tag <b>senha</b> da guia é apagada.</li>
        <li>Capsulotomia YAG <b>30306019</b> na ISOB, HOG e INBOL → <b>90300240</b>, tabela 98.</li>
        <li><b>90300240</b> e <b>90300239</b>: inclui viaAcesso 1 e tecnicaUtilizada 1 depois da quantidade.</li>
        <li>Guia repetida no lote: um <b>0</b> na frente de uma delas.</li>
        <li>Executante: ISOB código 03056609000170 e CNES 7766777 · HOB CNPJ 00649756000166 · INBOL código 37114071000125 e CNES 7980221 · HOG CNPJ 02769526000166.</li>
      </ol>
      <p><b>Para e não devolve o arquivo:</b> <b class="pm-vermelho">A</b> código 41501144 no código do procedimento (na descrição é ignorado) · <b class="pm-amarelo">B</b> exame aberto com código TUSS (tabela 22, fora consulta e pronto-socorro) · <b>C</b> qualquer situação fora das regras, hash original que não confere, unidade desconhecida.</p>
      <p>Nunca altera valores, quantidades, datas, carteira, materiais e medicamentos. O total do lote tem que ficar igual.</p>
    </details>`;

  document.querySelectorAll('[data-unidade]').forEach((b) => b.addEventListener('click', () => { unidadePm = b.dataset.unidade; telaPm(); }));
  const ler = tentar(async (arquivos) => {
    if (!arquivos?.length) return;
    const novos = [];
    for (const arq of arquivos) {
      const r = pm.corrigirPm(new Uint8Array(await arq.arrayBuffer()), arq.name, unidadePm);
      novos.push(r);
    }
    // Lote repetido entre arquivos
    const porLote = {};
    for (const r of [...novos]) (porLote[r.numeroLote] ||= []).push(r);
    for (const [lote, lista] of Object.entries(porLote)) {
      if (lote && lista.length > 1) lista.forEach((r) => r.observacoes.push({ guia: '—', texto: `O lote ${lote} veio em ${lista.length} arquivos (${lista.map((x) => x.arquivo).join(', ')}).` }));
    }
    resultadosPm = novos;
    const lista = lerListaPm().filter((x) => !novos.some((r) => r.numeroLote && r.numeroLote === x.lote));
    for (const r of novos) {
      lista.push({ lote: r.numeroLote || r.arquivo, unidade: r.unidade, guias: r.guias, valor: r.valorDepois, quando: new Date().toISOString(),
        grupo: r.avisosB.length && !r.avisosA.length && !r.avisosC.length ? 'aberto' : r.bloqueado ? 'decisao' : 'pronto' });
    }
    gravarListaPm(lista);
    mostrarPm();
  });
  const solta = $('#pm-solta');
  solta.addEventListener('dragover', (e) => { e.preventDefault(); solta.classList.add('arrastando'); });
  solta.addEventListener('dragleave', () => solta.classList.remove('arrastando'));
  // Escolhe os arquivos; a correção só roda no botão "Corrigir TISS"
  const escolher = (arquivos) => {
    selecionadosPm = arquivos.filter((a) => /\.xml$/i.test(a.name));
    if (arquivos.length && !selecionadosPm.length) avisar('Escolha arquivos .xml.', true);
    const nomes = selecionadosPm.map((a) => esc(a.name));
    $('#pm-escolhidos').innerHTML = nomes.length ? `<b>${nomes.length} arquivo(s):</b> ${nomes.join(', ')}` : 'Nenhum arquivo escolhido';
    $('#pm-escolhidos').classList.toggle('apagado', !nomes.length);
    $('#pm-corrigir').disabled = !nomes.length;
  };
  solta.addEventListener('drop', (e) => { e.preventDefault(); solta.classList.remove('arrastando'); escolher([...e.dataTransfer.files]); });
  $('#pm-arquivo').addEventListener('change', (e) => { escolher([...e.target.files]); e.target.value = ''; });
  $('#pm-corrigir').addEventListener('click', async () => {
    const arquivos = selecionadosPm;
    escolher([]);
    await ler(arquivos);
    $('#pm-resultado').scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
  escolher(selecionadosPm);
  mostrarPm();
}

// ---------- Validador TISS: estrutura (esquema oficial da ANS, no servidor) e hash ----------
// O servidor lê o arquivo na memória e descarta. Os bytes ficam só nesta aba, para baixar com o hash certo.
let resultadosVal = [];

const tamanhoTxt = (n) => (n >= 1048576 ? `${(n / 1048576).toFixed(1).replace('.', ',')} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
const NOMES_GUIA = { 'guiaSP-SADT': 'SP-SADT', guiaConsulta: 'Consulta', guiaResumoInternacao: 'Resumo de internação', guiaHonorarios: 'Honorários', guiaOdonto: 'Odonto' };

async function telaValidador() {
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Validador TISS</h1><p>Confere o XML com o esquema oficial da ANS e o hash, antes de mandar ao convênio. O arquivo é lido e descartado: nada fica guardado.</p></div></div>
    <div class="cartao">
      <label class="solta val-solta" id="val-solta">
        ${icone('validador')}
        <b>Arraste os XML aqui ou clique para escolher</b>
        <span>Valida na hora · TISS <span id="val-versoes">3.02.00 a 4.03.00</span> · até 15 MB por arquivo</span>
        <input type="file" accept=".xml,text/xml" multiple hidden id="val-arquivo">
      </label>
    </div>
    <div id="val-lista"></div>`;
  const solta = $('#val-solta');
  solta.addEventListener('dragover', (e) => { e.preventDefault(); solta.classList.add('arrastando'); });
  solta.addEventListener('dragleave', () => solta.classList.remove('arrastando'));
  solta.addEventListener('drop', (e) => { e.preventDefault(); solta.classList.remove('arrastando'); validarArquivos([...e.dataTransfer.files]); });
  $('#val-arquivo').addEventListener('change', (e) => { validarArquivos([...e.target.files]); e.target.value = ''; });
  $('#val-lista').addEventListener('click', cliqueValidador);
  $('#val-lista').addEventListener('change', mudouConversao);
  $('#val-lista').addEventListener('input', (e) => {
    if (e.target.matches('[data-val-busca]')) filtrarErros(e.target);
    if (e.target.matches('[data-item-q], [data-item-u]')) previaItem(e.target.closest('tr'));
  });
  const marcar = (e) => { const el = e.target.closest('[data-orig]'); if (el) e.target.classList.toggle('mudou', e.target.value.trim() !== el.dataset.orig); };
  $('#val-lista').addEventListener('input', marcar);
  $('#val-lista').addEventListener('change', marcar);
  $('#val-lista').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && e.target.matches('[data-val-numero]')) { e.preventDefault(); e.target.parentElement.querySelector('[data-val-buscar-guia]').click(); }
    if (e.key === 'Enter' && e.target.matches('.val-fix input')) { e.preventDefault(); e.target.closest('.val-cartao').querySelector('[data-val-aplicar]')?.click(); }
  });
  mostrarValidador();
}

async function validarArquivos(arquivos) {
  const xmls = arquivos.filter((a) => /\.xml$/i.test(a.name));
  if (arquivos.length && !xmls.length) return avisar('Escolha arquivos .xml.', true);
  const novos = xmls.map((a) => ({ id: `${Date.now()}-${Math.random()}`, nome: a.name, arquivo: a, carregando: true }));
  resultadosVal = [...novos, ...resultadosVal].slice(0, 20);
  mostrarValidador();
  for (const item of novos) {
    try {
      const fd = new FormData();
      fd.append('arquivo', item.arquivo);
      item.r = await api('/api/validador', { method: 'POST', body: fd });
      if (item.r.versoes?.length && $('#val-versoes')) $('#val-versoes').textContent = `${item.r.versoes[0]} a ${item.r.versoes.at(-1)}`;
    } catch (e) {
      item.falha = e.message;
    }
    item.carregando = false;
    mostrarValidador();
  }
}

function situacaoVal(r) {
  if (!r.bemFormado) return { cls: 'erro', titulo: 'XML com defeito', selo: 'Não abre' };
  if (r.avisos.length && !r.temEsquema) return { cls: 'val-incerto', titulo: 'Não conferido', selo: 'Sem esquema' };
  const n = r.errosTotal + (r.hash && !r.hash.confere ? 1 : 0) + (r.divergencias?.length || 0);
  return n ? { cls: 'erro', titulo: 'Com problemas', selo: `${n} problema${n > 1 ? 's' : ''}` } : { cls: 'ok', titulo: 'Válido', selo: 'Pronto para enviar' };
}

function checkVal(estado, titulo, texto, extra = '') {
  const simbolo = { ok: '✓', erro: '!', 'val-incerto': '?', neutro: '–' }[estado];
  return `<div class="val-check ${estado}"><span class="val-bola">${simbolo}</span><div><b>${titulo}</b><span>${texto}</span>${extra}</div></div>`;
}

function cartaoVal(item) {
  if (item.carregando) return `<div class="cartao val-cartao carregando"><div class="val-cab"><span class="val-status neutro"><span class="val-giro"></span></span>
    <div class="val-titulo"><b>Validando…</b><small>${esc(item.nome)}</small></div></div></div>`;
  if (item.falha) return `<div class="cartao val-cartao erro"><div class="val-cab"><span class="val-status erro">!</span>
    <div class="val-titulo"><b>Não deu para validar</b><small>${esc(item.nome)} · ${esc(item.falha)}</small></div>
    <button class="btn btn-claro btn-mini" data-val-tirar="${item.id}">Tirar</button></div></div>`;
  const r = item.r;
  const s = situacaoVal(r);
  const res = r.resumo || {};
  const h = r.hash;
  const estrutura = !r.bemFormado ? checkVal('neutro', 'Estrutura TISS', 'Não conferida: o XML não abre.')
    : !r.temEsquema ? checkVal('val-incerto', `Estrutura TISS ${esc(r.versao || '')}`, 'Sem o esquema desta versão.')
      : r.estruturaOk ? checkVal('ok', `Estrutura TISS ${esc(r.versao)}`, 'Igual ao esquema da ANS.')
        : checkVal('erro', `Estrutura TISS ${esc(r.versao)}`, `${r.errosTotal} erro${r.errosTotal > 1 ? 's' : ''} de estrutura.`);
  const hashCheck = !h ? checkVal('neutro', 'Hash', 'Não conferido.')
    : !h.informado ? checkVal('erro', 'Hash', 'O arquivo não tem hash.')
      : h.confere ? checkVal('ok', 'Hash', 'Confere com o conteúdo.')
        : checkVal('erro', 'Hash', h.variante === 'utf8' ? 'Calculado em UTF-8: a ANS usa os bytes do arquivo.' : 'Não confere com o conteúdo.',
          `<code class="val-hash">no arquivo ${esc(h.informado)}<br>correto ${esc(h.calculado.toUpperCase())}</code>
           <button class="btn btn-primario btn-mini" data-val-hash="${item.id}">Baixar com o hash certo</button>`);
  const chips = [
    ['Lote', res.numeroLote], ['Transação', res.tipoTransacao?.replace(/_/g, ' ').toLowerCase()],
    ['Guias', res.guias ? `${res.guias} ${(res.tiposGuia || []).map((t) => NOMES_GUIA[t] || t).join(', ')}` : ''],
    ['Valor total', res.valorTotal ? moeda(res.valorTotal) : ''], ['Prestador', res.prestador], ['Registro ANS', res.registroANS],
    ['Encoding', r.encoding], ['Tamanho', tamanhoTxt(r.tamanho)],
  ].filter(([, v]) => v).map(([k, v]) => `<span class="val-chip"><small>${k}</small>${esc(String(v))}</span>`).join('');

  // Erros agrupados por guia
  const grupos = new Map();
  for (const e of r.erros) {
    const k = e.guia ? `Guia ${e.guia.numero || 's/ número'} · ${NOMES_GUIA[e.guia.tipo] || e.guia.tipo}` : 'Cabeçalho e lote';
    if (!grupos.has(k)) grupos.set(k, []);
    grupos.get(k).push(e);
  }
  const erros = !r.erros.length ? '' : `
    <div class="val-erros">
      <div class="val-erros-topo"><b>O que corrigir</b>
        ${r.erros.length > 4 ? '<input type="search" data-val-busca placeholder="Filtrar por campo, guia ou texto">' : ''}
        <button class="btn btn-claro btn-mini" data-val-copiar="${item.id}">Copiar lista</button></div>
      ${[...grupos].map(([g, lista]) => `<details class="val-grupo" ${grupos.size <= 3 ? 'open' : ''}><summary><b>${esc(g)}</b><span>${lista.length}</span></summary>
        ${lista.map((e) => `<div class="val-erro" data-busca="${esc(`${g} ${e.campo} ${e.mensagem}`.toLowerCase())}">
          <span class="val-linha">linha ${e.linha}</span>
          <div><b>${esc(e.campo || 'Arquivo')}</b> <span>${esc(e.mensagem)}</span>
          ${campoCorrecao(e, r.erros.indexOf(e))}
          <details class="val-tecnico"><summary>detalhe técnico</summary><code>${esc(e.tecnico)}</code></details></div></div>`).join('')}
      </details>`).join('')}
      ${r.errosTotal > r.erros.length ? `<p class="apagado">Mostrando ${r.erros.length} de ${r.errosTotal} erros. Corrija estes e valide de novo.</p>` : ''}
      ${r.erros.some((e) => e.correcao) ? `<div class="val-aplicar"><span>Preencha o que souber e aplique. O hash é recalculado sozinho.</span>
        <button class="btn btn-primario btn-mini" data-val-aplicar="${item.id}">Aplicar correções e validar</button></div>` : ''}
    </div>`;
  return `<div class="cartao val-cartao ${s.cls}">
    <div class="val-cab"><span class="val-status ${s.cls}">${s.cls === 'ok' ? '✓' : s.cls === 'val-incerto' ? '?' : '!'}</span>
      <div class="val-titulo"><b>${res.numeroLote ? `Lote ${esc(res.numeroLote)}` : esc(item.nome)} <span class="val-selo ${s.cls}">${s.selo}</span></b>
        <small>${esc(item.nome)}${r.versao ? ` · TISS ${esc(r.versao)}` : ''}${item.alteracoes ? ` · <span class="val-corrigido">corrigido aqui: ${item.alteracoes} alteraç${item.alteracoes > 1 ? 'ões' : 'ão'}</span>` : ''}</small></div>
      <div class="acoes">${item.alteracoes ? `<button class="btn btn-primario btn-mini" data-val-baixar="${item.id}">Baixar corrigido</button>
        <button class="btn btn-claro btn-mini" data-val-desfazer="${item.id}">Desfazer tudo</button>` : ''}
        <button class="btn btn-claro btn-mini" data-val-refazer="${item.id}">Validar de novo</button>
        <button class="btn btn-claro btn-mini" data-val-tirar="${item.id}">Tirar</button></div></div>
    <div class="val-checks">
      ${checkVal(r.bemFormado ? 'ok' : 'erro', 'XML bem formado', r.bemFormado ? 'Abre sem erro de sintaxe.' : 'Tem erro de sintaxe.')}
      ${estrutura}${hashCheck}
    </div>
    ${r.avisos.map((a) => `<div class="val-aviso">${esc(a)}</div>`).join('')}
    ${chips ? `<div class="val-resumo">${chips}</div>` : ''}
    ${avisoRegras(item)}
    ${avisoDivergencias(item)}
    ${converterVersao(item)}
    ${editarGuia(item)}
    ${ajusteLote(item)}
    ${erros}
  </div>`;
}

// ---------- Trocar a versão do TISS ----------
function converterVersao(item) {
  const r = item.r, c = item.conv;
  if (!r.bemFormado || !r.resumo?.guias || !/^([3-9]|\d\d)\./.test(r.versao || '')) return '';
  const linhas = (titulo, lista, txt) => (!lista.length ? '' : `<div class="val-conv-bloco"><b>${titulo}</b>${lista.map((x) => `<span>${txt(x)}</span>`).join('')}</div>`);
  const vezes = (n) => `<small>${n}×</small>`;
  const erros = c ? [...new Set(c.resp.resultado.erros.map((e) => (e.correcao?.tipo === 'inserir' ? nomeCampo(e.correcao.campos[0]) : nomeCampo(e.campo))))] : [];
  const relato = !c ? '' : `
    ${c.resp.perguntas.length ? `<div class="val-conv-bloco val-conv-perguntas"><b>O arquivo não diz. Você escolhe:</b>
      ${c.resp.perguntas.map((p) => `<label>${esc(p.pergunta)} ${vezes(p.qtd)}
        ${p.opcoes.length ? `<select data-conv-resp="${esc(p.chave)}"><option value="">Escolha…</option>${p.opcoes.map((o) => `<option value="${esc(o.valor)}" ${o.valor === p.resposta ? 'selected' : ''}>${esc(opcaoTxt(o))}</option>`).join('')}</select>`
    : `<input data-conv-resp="${esc(p.chave)}" value="${esc(p.resposta)}" maxlength="70" placeholder="nome">`}</label>`).join('')}</div>` : ''}
    <div class="val-conv-relato">
      ${linhas('Sai do arquivo', c.resp.sai, (x) => `${esc(x.nome)} ${vezes(x.qtd)}${x.valores ? ` <small>(${esc(x.valores)})</small>` : ''}`)}
      ${linhas('Entra', c.resp.entra, (x) => `${esc(x.nome)} ${vezes(x.qtd)}`)}
      ${linhas('Muda', c.resp.muda, (x) => (x.para ? `${esc(x.nome)}: ${esc(x.de)} → ${esc(x.para)} ${vezes(x.qtd)}` : `${esc(x.nome)}: muda de lugar ${vezes(x.qtd)}`))}
    </div>
    <div class="val-aplicar"><span>${c.resp.pendentes ? 'Responda o que falta para continuar.'
    : erros.length ? `Depois de trocar, falta corrigir: ${esc(erros.slice(0, 4).join(', '))}${erros.length > 4 ? ' e outros' : ''}. Os campos aparecem em "O que corrigir".`
      : 'Fica válido na versão nova. Guias, itens e valores não mudam.'}</span>
      <button class="btn btn-primario btn-mini" data-val-usar-conv="${item.id}" ${c.resp.pendentes ? 'disabled' : ''}>Trocar para ${esc(c.para)}</button></div>`;
  return `<details class="val-ajuste" ${item.convAberto ? 'open' : ''}>
    <summary data-val-ajuste="${item.id}" data-qual="convAberto"><b>Trocar a versão do TISS</b><span>hoje ${esc(r.versao)}: mostra o que muda antes de trocar</span></summary>
    <div class="val-troca"><label>Para a versão <select data-conv-para="${item.id}"><option value="">Escolha…</option>
      ${[...r.versoes].reverse().filter((v) => v !== r.versao).map((v) => `<option ${c?.para === v ? 'selected' : ''}>${esc(v)}</option>`).join('')}</select></label></div>
    ${relato}
  </details>`;
}

async function previaConversao(item, para, escolhas) {
  item.convAberto = true;
  if (!para) { item.conv = null; return mostrarValidador(); }
  const pedido = item.convPedido = (item.convPedido || 0) + 1;
  const fd = new FormData();
  fd.append('arquivo', item.arquivo, item.nome);
  fd.append('para', para);
  fd.append('escolhas', JSON.stringify(escolhas));
  try {
    const resp = await api('/api/validador/converter', { method: 'POST', body: fd });
    if (item.convPedido === pedido) item.conv = { para, escolhas, resp };
  } catch (e) {
    if (item.convPedido === pedido) item.conv = null;
    mostrarValidador();
    throw e;
  }
  mostrarValidador();
}

function mudouConversao(e) {
  const cartao = e.target.closest('.val-ajuste');
  const sel = cartao?.querySelector('[data-conv-para]');
  if (!sel || !e.target.matches('[data-conv-para], [data-conv-resp]')) return;
  const item = resultadosVal.find((i) => i.id === sel.dataset.convPara);
  const escolhas = { ...(item.conv?.escolhas || {}) };
  cartao.querySelectorAll('[data-conv-resp]').forEach((c) => { escolhas[c.dataset.convResp] = c.value.trim(); });
  tentar(previaConversao)(item, sel.value, escolhas);
}

async function usarConversao(item) {
  const { para, resp } = item.conv;
  trocarArquivo(item, resp.xml, 1, resp.resultado);
  item.convertido = para;
  item.conv = null; item.convAberto = false; item.guia = null;
  mostrarValidador();
  avisar(`Agora é TISS ${para}. Hash recalculado.${resp.resultado.errosTotal ? ' Veja o que falta corrigir.' : ''}`);
}

// ---------- Correções na tela ----------
const CAMPOS_VAL = {
  nomeBeneficiario: 'Nome do beneficiário', codigoTabela: 'Código da tabela', tipoAtendimento: 'Tipo de atendimento', caraterAtendimento: 'Caráter do atendimento',
  regimeAtendimento: 'Regime de atendimento', indicacaoAcidente: 'Indicação de acidente', tipoConsulta: 'Tipo de consulta',
  viaAcesso: 'Via de acesso', tecnicaUtilizada: 'Técnica utilizada', conselhoProfissional: 'Conselho profissional', UF: 'UF do conselho',
  grauPart: 'Grau de participação', numeroCarteira: 'Carteirinha', quantidadeExecutada: 'Quantidade executada', senha: 'Senha',
  numeroGuiaOperadora: 'Guia da operadora', dataExecucao: 'Data de execução', valorTotalGeral: 'Valor total geral',
};
const nomeCampo = (c) => CAMPOS_VAL[c] ? `${CAMPOS_VAL[c]} (${c})` : c;
const opcaoTxt = (o) => (o.rotulo ? `${o.valor} · ${o.rotulo}` : o.valor);

function selectOpcoes(opcoes, atual, attrs) {
  return `<select ${attrs}><option value="">${atual ? `${esc(atual)} (atual)` : 'Escolha…'}</option>
    ${opcoes.map((o) => `<option value="${esc(o.valor)}" ${o.valor === atual ? 'disabled' : ''}>${esc(opcaoTxt(o))}</option>`).join('')}</select>`;
}

function campoCorrecao(e, i) {
  const c = e.correcao;
  if (!c) return '';
  if (c.tipo === 'valor') {
    const ctrl = c.opcoes?.length ? selectOpcoes(c.opcoes, e.valor, 'data-val-novo')
      : `<input data-val-novo value="${esc(e.valor ?? '')}" placeholder="novo valor" maxlength="500">`;
    return `<div class="val-fix" data-i="${i}"><small>Corrigir para</small>${ctrl}</div>`;
  }
  const guia = e.guia?.numero ? ` Procure a guia <b>${esc(e.guia.numero)}</b> no sistema de origem e preencha:` : ' Preencha:';
  const escolha = c.campos.length > 1
    ? `<select data-val-campo>${c.campos.map((x) => `<option value="${esc(x)}">${esc(nomeCampo(x))}</option>`).join('')}</select>`
    : `<b class="val-fix-nome">${esc(nomeCampo(c.campos[0]))}</b><input type="hidden" data-val-campo value="${esc(c.campos[0])}">`;
  return `<div class="val-fix inserir" data-i="${i}"><small>Falta campo.${guia}</small>${escolha}
    <input data-val-novo placeholder="valor" maxlength="500"></div>`;
}

function ajusteLote(item) {
  const r = item.r;
  const campos = Object.entries(r.campos || {});
  if (!r.bemFormado || !r.resumo?.guias) return '';
  const guias = r.resumo?.numerosGuia || [];
  const opGuias = (todas) => `${todas ? '<option value="">todas as guias</option>' : '<option value="">escolha a guia</option>'}${guias.map((g) => `<option value="${esc(g)}">guia ${esc(g)}</option>`).join('')}`;
  const senhas = `<div class="val-troca val-senhas">
      <div class="val-troca-nome"><b>Senha</b><small>${r.resumo.comSenha || 0} de ${r.resumo.guias} guia${r.resumo.guias > 1 ? 's' : ''} com senha</small></div>
      <label>Remover de <select data-senha-guia-rem>${opGuias(true)}</select></label>
      <button class="btn btn-claro btn-mini" data-val-remover-senha="${item.id}" ${r.resumo.comSenha ? '' : 'disabled'}>Remover senhas</button>
    </div>
    <div class="val-troca val-senhas">
      <div class="val-troca-nome"><b>Colocar ou trocar senha</b><small>numa guia, pelo número no prestador</small></div>
      <label>Guia <select data-senha-guia-por>${opGuias(false)}</select></label>
      <label>Senha <input data-senha-valor maxlength="20" placeholder="senha"></label>
      <button class="btn btn-claro btn-mini" data-val-colocar-senha="${item.id}">Colocar senha</button>
    </div>`;
  return `<details class="val-ajuste" ${item.ajusteAberto ? 'open' : ''}>
    <summary data-val-ajuste="${item.id}"><b>Ajustar em todo o lote</b><span>senhas, código da tabela, tipo de atendimento e outros de uma vez</span></summary>
    ${(r.regras || []).filter((g) => !g.doConvenio).length ? `<div class="val-troca val-regras-outras">${r.regras.filter((g) => !g.doConvenio).map((g) => linhaRegra(item, g)).join('')}</div>` : ''}
    ${senhas}
    ${campos.map(([campo, d]) => `<div class="val-troca" data-campo="${esc(campo)}">
      <div class="val-troca-nome"><b>${esc(CAMPOS_VAL[campo] || campo)}</b>
        <small>${d.valores.map((v) => `${esc(v.valor || '(vazio)')} ×${v.qtd}`).join(' · ')}</small></div>
      <label>De <select data-de>${d.valores.map((v) => `<option value="${esc(v.valor)}">${esc(v.valor || '(vazio)')} (${v.qtd})</option>`).join('')}</select></label>
      <label>Para ${d.opcoes.length ? selectOpcoes(d.opcoes, '', 'data-para') : '<input data-para placeholder="novo valor" maxlength="500">'}</label>
      ${guias.length > 1 ? `<label>Em <select data-guia><option value="">todas as guias</option>${guias.map((g) => `<option value="${esc(g)}">guia ${esc(g)}</option>`).join('')}</select></label>` : ''}
      <button class="btn btn-claro btn-mini" data-val-trocar="${item.id}">Trocar</button>
    </div>`).join('')}
  </details>`;
}

const valorTxt = (v) => (v === '' || v == null || Number.isNaN(+v) ? (v || '—') : moeda(+v));
const NOMES_TOTAL = { valorProcedimentos: 'Procedimentos', valorDiarias: 'Diárias', valorTaxasAlugueis: 'Taxas e aluguéis', valorMateriais: 'Materiais',
  valorMedicamentos: 'Medicamentos', valorOPME: 'OPME', valorGasesMedicinais: 'Gases medicinais', valorTotalGeral: 'Total geral', valorTotalHonorarios: 'Total de honorários' };

// Regras temporárias por convênio (ex.: CASSI, voltar o reajuste de 3%)
function linhaRegra(item, g) {
  const feita = item.regrasFeitas?.includes(g.chave);
  const info = feita ? 'Já aplicada neste arquivo.'
    : `${g.noPeriodo} guia${g.noPeriodo === 1 ? '' : 's'} no período${g.depois ? ` · ${g.depois} depois (ficam como estão)` : ''}${g.semData ? ` · ${g.semData} sem data` : ''}`;
  return `<div class="val-diverg-linha"><span><b>${esc(g.nome)}</b> · ${esc(g.descricao)}<br><small>${info}</small></span>
    <button class="btn btn-claro btn-mini" data-val-regra="${item.id}" data-chave="${esc(g.chave)}" ${feita || !g.noPeriodo ? 'disabled' : ''}>${feita ? 'Aplicada' : 'Aplicar regra'}</button></div>`;
}
function avisoRegras(item) {
  const regras = (item.r.regras || []).filter((g) => g.doConvenio);
  if (!regras.length) return '';
  return `<div class="val-diverg val-regra"><b>Regra temporária deste convênio</b>${regras.map((g) => linhaRegra(item, g)).join('')}</div>`;
}

function avisoDivergencias(item) {
  const d = item.r.divergencias || [];
  if (!d.length) return '';
  return `<div class="val-diverg"><b>Total da guia não bate com a soma dos itens</b>
    ${d.slice(0, 30).map((x) => `<div class="val-diverg-linha"><span>Guia <b>${esc(x.guia || 's/ número')}</b>: soma dos itens ${moeda(x.soma)}, total informado ${moeda(x.informado)}</span>
      <button class="btn btn-claro btn-mini" data-val-abrir-guia="${item.id}" data-numero="${esc(x.guia)}">Ver itens</button>
      <button class="btn btn-primario btn-mini" data-val-totais="${item.id}" data-caminho="${esc(x.caminho)}">Recalcular totais</button></div>`).join('')}
    ${d.length > 30 ? `<small>e mais ${d.length - 30} guias.</small>` : ''}</div>`;
}

function editarGuia(item) {
  const r = item.r;
  if (!r.bemFormado || !r.resumo?.guias) return '';
  const lista = r.resumo.numerosGuia || [];
  const g = item.guia;
  const tabela = !g ? '' : g.guias.map((gg) => `<div class="val-guia">
      <div class="val-guia-cab"><b>Guia ${esc(gg.numero || 's/ número')} · ${esc(NOMES_GUIA[gg.tipo] || gg.tipo)}</b>
        <span>${gg.guiaOperadora ? `Guia na operadora ${esc(gg.guiaOperadora)}` : 'sem guia da operadora'}${gg.achadaPor === 'operadora' ? ' · achada pela guia da operadora' : ''}</span></div>
      ${gg.campos.length ? `<div class="val-guia-campos">${gg.campos.map((c) => `<label data-caminho="${esc(c.caminho)}" data-orig="${esc(c.valor)}">
          <small>${esc(c.rotulo)}</small>${campoEdicao(c.campo, c.valor, c.opcoes)}</label>`).join('')}</div>` : ''}
      ${gg.itens.length ? `<div class="tabela-rolagem"><table class="val-itens"><thead><tr><th>Data</th><th>Tabela</th><th>Código</th><th>Descrição</th><th>Qtd.</th><th>Valor unit.</th><th>Total</th><th>Seq.</th><th>Red./Acr.</th></tr></thead><tbody>
        ${gg.itens.map((it) => `<tr data-caminho="${esc(it.caminho)}" data-q="${esc(it.quantidade)}" data-u="${esc(it.valorUnitario)}" data-t="${esc(it.valorTotal)}" data-red="${esc(it.reducao || '1')}">
          <td>${celulaItem(it, 'dataExecucao', it.data, `<input type="date" class="val-cel" value="${esc(it.data)}">`)}</td>
          <td>${celulaItem(it, 'codigoTabela', it.tabela, gg.opcoesTabela.length ? selectSimples(gg.opcoesTabela, it.tabela, 'val-cel') : `<input class="val-cel curto" value="${esc(it.tabela)}">`)}</td>
          <td>${celulaItem(it, 'codigoProcedimento', it.codigo, `<input class="val-cel codigo" value="${esc(it.codigo)}" maxlength="10">`)}</td>
          <td class="val-desc">${celulaItem(it, 'descricaoProcedimento', it.descricao, `<input class="val-cel desc" value="${esc(it.descricao)}" maxlength="150">`)}${it.tipo === 'despesa' ? ` <small class="apagado">(${esc(NOMES_TOTAL[it.categoria] || 'despesa')})</small>` : ''}</td>
          <td><input class="val-num" data-item-q value="${esc(it.quantidade)}" inputmode="decimal"></td>
          <td><input class="val-num largo" data-item-u value="${esc(it.valorUnitario)}" inputmode="decimal"></td>
          <td class="val-total-item">${valorTxt(it.valorTotal)}</td>
          <td>${esc(it.sequencial)}</td><td>${esc(it.reducao)}</td></tr>`).join('')}
        </tbody></table></div>` : '<p class="apagado">Esta guia não tem itens com quantidade.</p>'}
      <div class="val-guia-pe"><span class="val-totais">${Object.entries(gg.totais).filter(([, v]) => v !== '').map(([k, v]) => `<span>${NOMES_TOTAL[k] || k}: <b>${valorTxt(v)}</b></span>`).join('')}</span>
        <button class="btn btn-primario btn-mini" data-val-salvar-guia="${item.id}">Salvar e recalcular totais</button>
        <button class="btn btn-perigo btn-mini" data-val-tirar-guia="${item.id}" data-caminho="${esc(gg.caminho)}" data-numero="${esc(gg.numero || '')}"
          data-carteira="${esc(gg.carteira || '')}" data-valor="${esc(gg.totais?.valorTotalGeral || '')}" ${(r.resumo.guias || 0) > 1 ? '' : 'disabled title="É a única guia do lote"'}>Tirar atendimento do lote</button></div>
    </div>`).join('');
  return `<details class="val-ajuste" ${item.guiaAberto ? 'open' : ''}>
    <summary data-val-ajuste="${item.id}" data-qual="guiaAberto"><b>Editar uma guia</b><span>pelo número no prestador ou na operadora: carteirinha, atendimento, datas, códigos, quantidades e valores</span></summary>
    <div class="val-guia-busca"><input list="val-guias-${item.id}" data-val-numero placeholder="Nº da guia (prestador ou operadora)" value="${esc(g?.numero || '')}">
      <datalist id="val-guias-${item.id}">${lista.slice(0, 2000).map((n) => `<option value="${esc(n)}">`).join('')}</datalist>
      <button class="btn btn-claro btn-mini" data-val-buscar-guia="${item.id}">Abrir guia</button></div>
    ${tabela}
  </details>`;
}

function selectSimples(opcoes, atual, cls) {
  const tem = opcoes.some((o) => o.valor === atual);
  return `<select class="${cls}">${tem ? '' : `<option value="${esc(atual)}">${esc(atual || '(vazio)')} (atual)</option>`}
    ${opcoes.map((o) => `<option value="${esc(o.valor)}" ${o.valor === atual ? 'selected' : ''}>${esc(opcaoTxt(o))}</option>`).join('')}</select>`;
}

function campoEdicao(campo, valor, opcoes) {
  if (opcoes?.length) return selectSimples(opcoes, valor, 'val-cel');
  if (/^data/.test(campo) || /^validade/.test(campo)) return `<input type="date" class="val-cel" value="${esc(valor)}">`;
  return `<input class="val-cel" value="${esc(valor)}" maxlength="500">`;
}

// Célula de item editável só se o campo existe no arquivo
function celulaItem(it, campo, valor, controle) {
  const caminho = it.caminhos?.[campo];
  if (!caminho) return esc(valor || '');
  return `<span class="val-editavel" data-caminho="${esc(caminho)}" data-orig="${esc(valor)}">${controle}</span>`;
}

async function abrirGuia(item, numero, rolar = true) {
  if (!numero) return avisar('Digite o número da guia no prestador.', true);
  const fd = new FormData();
  fd.append('arquivo', item.arquivo, item.nome);
  fd.append('numero', numero);
  const resp = await api('/api/validador/guia', { method: 'POST', body: fd });
  item.guia = { numero, guias: resp.guias };
  item.guiaAberto = true;
  mostrarValidador();
  if (rolar) document.querySelector(`[data-val-salvar-guia="${item.id}"]`)?.closest('.val-guia')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
}

// Prévia do total enquanto digita (a conta de verdade é feita no servidor)
function previaItem(linha) {
  const num = (v) => parseFloat(String(v).replace(',', '.'));
  const q0 = num(linha.dataset.q), u0 = num(linha.dataset.u), t0 = num(linha.dataset.t), red = num(linha.dataset.red) || 1;
  const q = num(linha.querySelector('[data-item-q]').value), u = num(linha.querySelector('[data-item-u]').value);
  const cel = linha.querySelector('.val-total-item');
  if (!(q > 0) || !(u >= 0)) { cel.textContent = '—'; return; }
  const t = (u === u0 && q0 > 0) ? t0 * q / q0 : q * u * red;
  const mudou = Math.abs(t - t0) >= 0.005 || q !== q0 || u !== u0;
  cel.innerHTML = mudou ? `<s>${moeda(t0)}</s> <b>${moeda(Math.round(t * 100) / 100)}</b>` : moeda(t0);
  linha.classList.toggle('mudou', mudou);
}

async function salvarGuia(item, caixa) {
  const lista = [];
  caixa.querySelectorAll('[data-orig]').forEach((el) => {
    const ctrl = el.querySelector('input, select');
    const v = ctrl.value.trim();
    if (v !== el.dataset.orig) lista.push({ tipo: 'valor', caminho: el.dataset.caminho, valor: v });
  });
  caixa.querySelectorAll('tr[data-caminho]').forEach((tr) => {
    const q = tr.querySelector('[data-item-q]').value.trim().replace(',', '.');
    const u = tr.querySelector('[data-item-u]').value.trim().replace(',', '.');
    if (q !== tr.dataset.q || u !== tr.dataset.u) {
      lista.push({ tipo: 'item', caminho: tr.dataset.caminho, quantidade: q, ...(u !== tr.dataset.u ? { valorUnitario: u } : {}) });
    }
  });
  // Mesmo sem mexer em item, recalcula os totais da guia (acerta divergência)
  if (!lista.length) {
    const g = item.guia.guias[[...caixa.parentElement.querySelectorAll('.val-guia')].indexOf(caixa)];
    lista.push({ tipo: 'totais', caminho: g.caminho });
  }
  await aplicarCorrecoes(item, lista);
}

function trocarArquivo(item, xml, alteracoes, resultado) {
  const bytes = Uint8Array.from(atob(xml), (ch) => ch.charCodeAt(0));
  item.original ||= item.arquivo;
  item.arquivo = new File([bytes], item.nome, { type: 'text/xml' });
  item.alteracoes = (item.alteracoes || 0) + alteracoes;
  item.r = resultado;
}

async function aplicarCorrecoes(item, alteracoes) {
  const fd = new FormData();
  fd.append('arquivo', item.arquivo, item.nome);
  fd.append('alteracoes', JSON.stringify(alteracoes));
  const resp = await api('/api/validador/corrigir', { method: 'POST', body: fd });
  trocarArquivo(item, resp.xml, resp.aplicadas, resp.resultado);
  item.conv = null;
  mostrarValidador();
  // A guia aberta é relida do arquivo novo (valores e totais atualizados)
  if (item.guia) { try { await abrirGuia(item, item.guia.numero, false); } catch { item.guia = null; mostrarValidador(); } }
  const feito = resp.aplicadas ? `${resp.aplicadas} alteraç${resp.aplicadas > 1 ? 'ões aplicadas' : 'ão aplicada'}. Hash recalculado.` : 'Nada mudou.';
  avisar([feito, ...(resp.avisos || [])].join(' '), !resp.aplicadas);
}

function correcoesDoCartao(item, cartao) {
  const lista = [];
  cartao.querySelectorAll('.val-fix').forEach((f) => {
    const e = item.r.erros[+f.dataset.i];
    const valor = f.querySelector('[data-val-novo]').value.trim();
    if (!e || !valor) return;
    if (e.correcao.tipo === 'valor') {
      if (valor !== e.valor) lista.push({ tipo: 'valor', caminho: e.caminho, valor });
    } else {
      lista.push({ tipo: 'inserir', caminho: e.caminho, onde: e.correcao.onde, campo: f.querySelector('[data-val-campo]').value, valor });
    }
  });
  return lista;
}

function baixarArquivo(arquivo, nome) {
  const url = URL.createObjectURL(arquivo);
  const a = Object.assign(document.createElement('a'), { href: url, download: nome });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

function mostrarValidador() {
  const el = $('#val-lista');
  if (!el) return;
  const prontos = resultadosVal.filter((i) => i.r);
  const ok = prontos.filter((i) => situacaoVal(i.r).cls === 'ok').length;
  el.innerHTML = (prontos.length > 1 ? `<div class="val-placar"><b>${prontos.length} arquivos</b><span class="val-selo ok">${ok} válido${ok === 1 ? '' : 's'}</span>
      ${prontos.length - ok ? `<span class="val-selo erro">${prontos.length - ok} com problema</span>` : ''}
      <button class="btn btn-claro btn-mini" data-val-limpar>Limpar</button></div>` : '')
    + resultadosVal.map(cartaoVal).join('');
}

function filtrarErros(campo) {
  const t = campo.value.trim().toLowerCase();
  const caixa = campo.closest('.val-erros');
  caixa.querySelectorAll('.val-erro').forEach((e) => e.classList.toggle('oculto', !!t && !e.dataset.busca.includes(t)));
  caixa.querySelectorAll('.val-grupo').forEach((g) => {
    const algum = g.querySelector('.val-erro:not(.oculto)');
    g.classList.toggle('oculto', !algum);
    if (t && algum) g.open = true;
  });
}

async function baixarComHash(item) {
  const pm = await import(`./pm.js${new URL(import.meta.url).search}`);
  const texto = pm.bytesParaTexto(new Uint8Array(await item.arquivo.arrayBuffer()));
  if (!/<ans:hash>[\s\S]*?<\/ans:hash>/.test(texto)) return avisar('O arquivo não tem a tag ans:hash.', true);
  const hash = pm.hashTiss(texto);
  const novo = texto.replace(/(<ans:hash>)[\s\S]*?(<\/ans:hash>)/, `$1${hash.toUpperCase()}$2`);
  const url = URL.createObjectURL(new Blob([pm.textoParaBytes(novo)], { type: 'text/xml' }));
  const a = Object.assign(document.createElement('a'), { href: url, download: item.nome.replace(/\.xml$/i, '') + '_hash.xml' });
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  avisar('Arquivo baixado com o hash recalculado.');
}

function cliqueValidador(e) {
  const resumo = e.target.closest('summary[data-val-ajuste]');
  if (resumo) { const it = resultadosVal.find((i) => i.id === resumo.dataset.valAjuste); if (it) it[resumo.dataset.qual || 'ajusteAberto'] = !resumo.parentElement.open; return; }
  const b = e.target.closest('button');
  if (!b) return;
  const achar = (id) => resultadosVal.find((i) => i.id === id);
  if (b.dataset.valTirar) { resultadosVal = resultadosVal.filter((i) => i.id !== b.dataset.valTirar); mostrarValidador(); }
  else if (b.dataset.valLimpar !== undefined) { resultadosVal = []; mostrarValidador(); }
  else if (b.dataset.valRefazer) {
    const item = achar(b.dataset.valRefazer);
    resultadosVal = resultadosVal.filter((i) => i !== item);
    validarArquivos([item.arquivo]);
  } else if (b.dataset.valHash) tentar(baixarComHash)(achar(b.dataset.valHash));
  else if (b.dataset.valBuscarGuia) {
    const item = achar(b.dataset.valBuscarGuia);
    tentar(abrirGuia)(item, b.parentElement.querySelector('[data-val-numero]').value.trim());
  } else if (b.dataset.valAbrirGuia) tentar(abrirGuia)(achar(b.dataset.valAbrirGuia), b.dataset.numero);
  else if (b.dataset.valUsarConv) tentar(usarConversao)(achar(b.dataset.valUsarConv));
  else if (b.dataset.valTotais) tentar(aplicarCorrecoes)(achar(b.dataset.valTotais), [{ tipo: 'totais', caminho: b.dataset.caminho }]);
  else if (b.dataset.valSalvarGuia) tentar(salvarGuia)(achar(b.dataset.valSalvarGuia), b.closest('.val-guia'));
  else if (b.dataset.valRegra) {
    const item = achar(b.dataset.valRegra);
    const g = (item.r.regras || []).find((x) => x.chave === b.dataset.chave);
    if (!g) return;
    const outro = g.doConvenio ? '' : '\n\nAtenção: este lote não parece ser desse convênio (registro ANS diferente).';
    if (!confirm(`${g.nome}\n\n${g.descricao}\n\nVale para ${g.noPeriodo} guia${g.noPeriodo === 1 ? '' : 's'}. Totais e hash são recalculados. Dá para desfazer com "Desfazer tudo".${outro}`)) return;
    tentar(async () => {
      await aplicarCorrecoes(item, [{ tipo: 'regra', regra: g.chave }]);
      item.regrasFeitas = [...(item.regrasFeitas || []), g.chave];
      mostrarValidador();
    })();
  }
  else if (b.dataset.valTirarGuia) {
    const item = achar(b.dataset.valTirarGuia);
    const { numero, carteira, valor, caminho } = b.dataset;
    const det = [carteira && `carteirinha ${carteira}`, valor && `total ${valorTxt(valor)}`].filter(Boolean).join(', ');
    if (!confirm(`Tirar do lote a guia ${numero || 's/ número'}${det ? ` (${det})` : ''} inteira, com todos os procedimentos e despesas?

O hash é recalculado. Dá para desfazer com "Desfazer tudo".`)) return;
    item.guia = null;
    tentar(aplicarCorrecoes)(item, [{ tipo: 'tirar_guia', caminho }]);
  }
  else if (b.dataset.valAplicar) {
    const item = achar(b.dataset.valAplicar);
    const lista = correcoesDoCartao(item, b.closest('.val-cartao'));
    if (!lista.length) return avisar('Preencha pelo menos um campo para corrigir.', true);
    tentar(aplicarCorrecoes)(item, lista);
  } else if (b.dataset.valRemoverSenha) {
    const item = achar(b.dataset.valRemoverSenha);
    const guia = b.closest('.val-troca').querySelector('[data-senha-guia-rem]').value;
    const qual = guia ? `da guia ${guia}` : `de todas as ${item.r.resumo.comSenha} guias com senha`;
    if (!confirm(`Remover a senha ${qual}? Dá para desfazer com "Desfazer tudo".`)) return;
    tentar(aplicarCorrecoes)(item, [{ tipo: 'remover', campo: 'senha', guia }]);
  } else if (b.dataset.valColocarSenha) {
    const item = achar(b.dataset.valColocarSenha);
    const linha = b.closest('.val-troca');
    const guia = linha.querySelector('[data-senha-guia-por]').value, valor = linha.querySelector('[data-senha-valor]').value.trim();
    if (!guia || !valor) return avisar('Escolha a guia e digite a senha.', true);
    tentar(aplicarCorrecoes)(item, [{ tipo: 'senha', guia, valor }]);
  } else if (b.dataset.valTrocar) {
    const item = achar(b.dataset.valTrocar);
    const linha = b.closest('.val-troca');
    const para = linha.querySelector('[data-para]').value.trim();
    if (!para) return avisar('Escolha o valor novo.', true);
    tentar(aplicarCorrecoes)(item, [{ tipo: 'trocar', campo: linha.dataset.campo, de: linha.querySelector('[data-de]').value,
      para, guia: linha.querySelector('[data-guia]')?.value || '' }]);
  } else if (b.dataset.valBaixar) {
    const item = achar(b.dataset.valBaixar);
    baixarArquivo(item.arquivo, item.nome.replace(/\.xml$/i, '') + (item.convertido ? `_TISS_${item.convertido}.xml` : '_corrigido.xml'));
  } else if (b.dataset.valDesfazer) {
    const item = achar(b.dataset.valDesfazer);
    resultadosVal = resultadosVal.filter((i) => i !== item);
    validarArquivos([item.original || item.arquivo]);
  } else if (b.dataset.valCopiar) {
    const item = achar(b.dataset.valCopiar);
    const txt = item.r.erros.map((x) => `${x.guia ? `Guia ${x.guia.numero} · ` : ''}linha ${x.linha} · ${x.campo}: ${x.mensagem}`).join('\n');
    navigator.clipboard.writeText(`${item.nome}\n${txt}`).then(() => avisar('Lista copiada.'), () => avisar('Não deu para copiar.', true));
  }
}

const ROTULOS_PM = { pacote98: 'Pacote → 98', consulta: 'Consulta (tabela)', senha: 'Senha removida', tipoAtendimento: 'tipoAtendimento', duplicadas: 'Duplicadas', viaAcesso: 'Via de acesso', capsulotomia: 'Capsulotomia', executante: 'Executante' };

function cartaoLotePm(r, i) {
  const aviso = (cls, letra, titulo, itens) => !itens.length ? '' : `<div class="alerta ${cls}"><span class="alerta-icone">${letra}</span><div><b>${titulo}</b>${itens.map((x) => `<span>${x}</span>`).join('')}</div></div>`;
  const guiaTxt = (g) => (g && g !== '—' ? `Guia ${esc(g)}: ` : '');
  const contagem = Object.entries(r.contagem).filter(([, n]) => n).map(([k, n]) => `<span class="pm-chip">${ROTULOS_PM[k]} <b>${n}</b></span>`).join('') || '<span class="apagado">Nenhuma alteração</span>';
  return `<div class="cartao pm-lote ${r.bloqueado ? 'pm-bloqueado' : ''}">
    <h2>Lote ${esc(r.numeroLote || '—')} <small class="apagado">${esc(r.arquivo)} · ${esc(r.unidade || 'unidade?')}${r.padrao ? ` · TISS ${esc(r.padrao)}` : ''}</small>
      <span class="acoes">${r.travado ? '<span class="pm-parado">Parado: o arquivo não pode ser liberado</span>'
        : r.bloqueado ? `<span class="pm-parado">Tem avisos: confira antes de mandar</span><button class="btn btn-claro btn-mini" data-baixar-pm="${i}">Baixar ${esc(r.nomeSaida)} mesmo assim</button>`
          : `<button class="btn btn-primario btn-mini" data-baixar-pm="${i}">Baixar ${esc(r.nomeSaida)}</button>`}</span></h2>
    <div class="pm-numeros">
      <div><span>Guias</span><b>${num(r.guias)}</b></div>
      <div><span>Total antes</span><b>${moeda(r.valorAntes)}</b></div>
      <div><span>Total depois</span><b>${moeda(r.valorDepois)}</b> ${r.valorAntes === r.valorDepois ? '<small class="pm-ok">igual ✓</small>' : '<small class="pm-vermelho">mudou!</small>'}</div>
    </div>
    <div class="pm-chips">${contagem}</div>
    <div class="pm-alertas">
      ${aviso('urgente', 'A', 'A · Código 41501144: aguardando sua decisão', r.avisosA.map((a) => guiaTxt(a.guia) + esc(a.texto)))}
      ${aviso('atencao', 'B', 'B · Exame aberto com código TUSS: não mexer neste lote', r.avisosB.map((b) => `Lote ${esc(r.numeroLote)} · guia ${esc(b.guia)} · ${esc(b.codigo)} ${esc(b.descricao)} · qtd ${esc(b.qtd)} · ${moeda(b.valor)}`))}
      ${aviso('urgente', 'C', 'C · Fora das regras: mantido como veio', r.avisosC.map((c) => guiaTxt(c.guia) + esc(c.texto)))}
      ${aviso('info', 'i', 'Para conferir', r.observacoes.map((o) => guiaTxt(o.guia) + esc(o.texto)))}
    </div>
    ${r.alteracoes.length ? `<details><summary>Ver as ${r.alteracoes.length} alterações por guia</summary><div class="tabela-caixa"><table>
      <thead><tr><th>Guia</th><th>Alteração</th></tr></thead>
      <tbody>${r.alteracoes.map((a) => `<tr><td>${esc(a.guia)}</td><td>${esc(a.texto)}</td></tr>`).join('')}</tbody></table></div></details>` : ''}
    <p class="apagado pm-hash">Hash: ${esc(r.hashAntigo || '—')} → <b>${esc(r.hashNovo || '—')}</b></p>
  </div>`;
}

function mostrarPm() {
  const caixa = $('#pm-resultado');
  if (!caixa) return;
  const novo = resultadosPm.length ? `<div class="pm-novo"><span>${resultadosPm.some(Boolean) ? 'Confira e baixe os arquivos corrigidos.' : 'Tudo baixado ✓'}</span>
      <button type="button" class="btn btn-primario" id="pm-novo">Corrigir novo TISS</button></div>` : '';
  caixa.innerHTML = novo + resultadosPm.map((r, i) => (r ? cartaoLotePm(r, i) : '')).join('');
  $('#pm-novo')?.addEventListener('click', () => {
    resultadosPm = [];
    mostrarPm();
    $('#pm-solta').scrollIntoView({ behavior: 'smooth', block: 'center' });
    $('#pm-arquivo').click(); // já abre a escolha do próximo arquivo
  });
  caixa.querySelectorAll('[data-baixar-pm]').forEach((b) => b.addEventListener('click', () => {
    const r = resultadosPm[Number(b.dataset.baixarPm)];
    const url = URL.createObjectURL(new Blob([r.xml], { type: 'application/xml' }));
    const a = Object.assign(document.createElement('a'), { href: url, download: r.nomeSaida });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    // Baixou: o lote sai da tela e o arquivo não fica guardado em lugar nenhum
    resultadosPm[Number(b.dataset.baixarPm)] = null;
    avisar(`${r.nomeSaida} baixado.`);
    mostrarPm();
  }));

  // Lista para a remessa (fica guardada neste navegador)
  const lista = lerListaPm();
  const grupo = (g, titulo) => {
    const itens = lista.filter((x) => x.grupo === g);
    return `<div class="pm-grupo"><h3>${titulo} <small>${itens.length}</small></h3>${!itens.length ? '<div class="apagado">Nenhum.</div>' : `<ul>${itens.map((x) => `<li><b>${esc(x.lote)}</b> · ${esc(x.unidade || '?')} · ${num(x.guias)} guias · ${moeda(x.valor)}</li>`).join('')}</ul>`}</div>`;
  };
  $('#pm-prontos').innerHTML = `<h2>Lotes para a remessa <span class="acoes">${lista.length ? '<button class="btn btn-claro btn-mini" id="pm-limpar">Limpar lista</button>' : ''}</span></h2>
    <p class="apagado">"Pronto" quer dizer só que o XML foi corrigido pelas regras e não caiu em aviso A, B ou C. O sistema não sabe se o convênio aceitou o lote.</p>
    <div class="pm-grupos">${grupo('pronto', 'Prontos para levar')}${grupo('aberto', 'Com exame aberto (não mexer)')}${grupo('decisao', 'Aguardando sua decisão')}</div>`;
  $('#pm-limpar')?.addEventListener('click', () => { if (confirm('Limpar a lista de lotes da remessa?')) { gravarListaPm([]); mostrarPm(); } });
}

// ---------- Aba: Regras dos convênios ----------
const EDITAM_REGRAS = ['coordenadora', 'supervisora', 'diretor', 'ti'];
const filtroRegras = { convenio: '', unidade: '' };

function cartaoRegra(r, editar) {
  const aut = r.precisa_autorizacao === true ? 'Sim' : r.precisa_autorizacao === false ? 'Não' : '';
  const linhaTabela = r.codigo_envio || r.descricao || r.composicao;
  return `<div class="cartao regra" data-id="${r.id}">
    <h2>${esc(r.convenio)} <small class="apagado">${r.unidade ? `unidade ${esc(r.unidade)}` : 'todas as unidades'}</small>
      ${editar ? `<span class="acoes"><button class="btn btn-claro btn-mini" data-editar-regra>Editar</button><button class="btn btn-perigo btn-mini" data-apagar-regra>Apagar</button></span>` : ''}</h2>
    ${r.titulo ? `<h3 class="regra-titulo">${esc(r.titulo)}</h3>` : ''}
    ${r.titulo === 'Pacote de consulta' ? `<div class="tabela-caixa"><table class="regra-tabela"><thead><tr><th>Dentro do pacote de consulta</th><th>Fora do pacote</th></tr></thead>
      <tbody><tr><td class="regra-texto">${esc(r.composicao) || '—'}</td><td class="regra-texto">${esc(String(r.observacao || '').replace(/^Fora do pacote: /, '')) || '—'}</td></tr></tbody></table></div>
      ${r.descricao ? `<details class="regra-conferencia"><summary>Conferência dos exames com a tabela de pacotes</summary><p class="regra-texto">${esc(r.descricao.replace(/^Conferência dos exames com a tabela de pacotes:\n/, ''))}</p></details>` : ''}` : ''}
    ${linhaTabela && r.titulo !== 'Pacote de consulta' ? `<div class="tabela-caixa"><table class="regra-tabela"><thead><tr><th>Código de envio para o convênio</th><th>Descrição</th><th>Composição do pacote</th></tr></thead>
      <tbody><tr><td class="regra-codigo">${esc(r.codigo_envio)}</td><td>${esc(r.descricao)}</td><td class="regra-texto">${esc(r.composicao)}</td></tr></tbody></table></div>` : ''}
    <div class="regra-dados">
      ${r.codigo_autorizacao ? `<div><span>Código na autorização</span><b>${esc(r.codigo_autorizacao)}</b></div>` : ''}
      ${aut ? `<div><span>Precisa de autorização</span><b>${aut}</b></div>` : ''}
    </div>
    ${r.observacao && r.titulo !== 'Pacote de consulta' ? `<p class="regra-texto">${esc(r.observacao)}</p>` : ''}
    ${r.imagem ? `<a href="/api/regras/${r.id}/imagem" target="_blank" rel="noopener"><img class="regra-imagem" src="/api/regras/${r.id}/imagem" alt="Imagem da regra"></a>` : ''}
    <p class="apagado regra-rodape">${r.atualizado_por ? `Atualizado por ${esc(r.atualizado_por)} em ${dataBR(String(r.atualizado_em).slice(0, 10))}` : ''}</p>
  </div>`;
}

function formRegra(r = {}) {
  const sel = (v) => (r.precisa_autorizacao === v ? 'selected' : '');
  return `<form class="form-regra">
    <div class="grade">
      <div class="campo"><label>Convênio</label><input name="convenioNome" list="lista-convenios-regra" required value="${esc(r.convenio || '')}" placeholder="ex.: Cassi">
        <datalist id="lista-convenios-regra">${estado.convenios.filter((c) => c.ativo).map((c) => `<option value="${esc(c.nome)}">`).join('')}</datalist></div>
      <div class="campo"><label>Unidade <small class="apagado">(em branco = todas)</small></label><input name="unidade" maxlength="80" value="${esc(r.unidade || '')}" placeholder="ex.: ISOB"></div>
      <div class="campo"><label>Título</label><input name="titulo" maxlength="120" value="${esc(r.titulo || '')}" placeholder="ex.: Novo pacote"></div>
      <div class="campo"><label>Código de envio para o convênio</label><input name="codigoEnvio" maxlength="40" value="${esc(r.codigo_envio || '')}" placeholder="ex.: 1.01.01.012"></div>
      <div class="campo"><label>Código na autorização</label><input name="codigoAutorizacao" maxlength="40" value="${esc(r.codigo_autorizacao || '')}" placeholder="ex.: 10101012"></div>
      <div class="campo"><label>Precisa de autorização?</label><select name="precisaAutorizacao"><option value="">Não informado</option><option value="sim" ${sel(true)}>Sim</option><option value="nao" ${sel(false)}>Não</option></select></div>
    </div>
    <div class="campo"><label>Descrição</label><textarea name="descricao" rows="2" placeholder="ex.: Consulta em consultório (no horário normal ou preestabelecido)">${esc(r.descricao || '')}</textarea></div>
    <div class="campo"><label>Composição do pacote</label><textarea name="composicao" rows="3" placeholder="ex.: Inclui honorários médicos: 41301250 - Mapeamento de retina; 41301323 - Tonometria">${esc(r.composicao || '')}</textarea></div>
    <div class="campo"><label>Observação</label><textarea name="observacao" rows="2">${esc(r.observacao || '')}</textarea></div>
    <div class="campo"><label>Imagem <small class="apagado">(opcional, PNG ou JPG até 5 MB)</small></label><input type="file" name="imagem" accept="image/png,image/jpeg">
      ${r.imagem ? '<label style="display:flex;gap:8px;align-items:center;margin-top:6px"><input type="checkbox" name="tirarImagem" value="1" style="width:auto"> Tirar a imagem atual</label>' : ''}</div>
    <div class="rodape"><button type="button" class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario">Salvar</button></div></form>`;
}

async function salvarRegra(form, id) {
  const fd = new FormData(form);
  const chave = (t) => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').trim().toLowerCase();
  const conv = estado.convenios.find((c) => chave(c.nome) === chave(fd.get('convenioNome')));
  if (!conv) throw new Error('Convênio não encontrado. Comece a digitar e escolha um da lista.');
  fd.set('convenioId', conv.id);
  if (!fd.get('imagem')?.size) fd.delete('imagem');
  return api(id ? `/api/regras/${id}` : '/api/regras', { method: 'POST', body: fd });
}

async function telaRegras() {
  const editar = EDITAM_REGRAS.includes(estado.usuario.perfil);
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Regras dos convênios</h1><p>Escolha o convênio e a unidade para ver o pacote, os códigos e o que precisa na autorização.</p></div>
      ${editar ? '<div class="acoes"><label class="btn btn-claro">Importar planilha de pacotes (.xlsx)<input type="file" id="pacotes-arquivo" accept=".xlsx" hidden></label><button class="btn btn-primario" id="nova-regra">Nova regra</button></div>' : ''}</div>
    <div class="cartao"><div class="filtros">
      <div class="campo"><label>Convênio</label><input id="r-conv" list="lista-convenios-filtro" placeholder="ex.: Cassi" value="${esc(filtroRegras.convenio)}">
        <datalist id="lista-convenios-filtro">${estado.convenios.filter((c) => c.ativo).map((c) => `<option value="${esc(c.nome)}">`).join('')}</datalist></div>
      <div class="campo"><label>Unidade</label><input id="r-unid" placeholder="ex.: ISOB" value="${esc(filtroRegras.unidade)}"></div>
    </div></div>
    <div id="r-lista"></div>
    <div class="cartao" id="r-pacotes"><h2>Pacotes de cirurgia (HOB)</h2>
      <div class="filtros"><div class="campo"><label>Procedimento ou código</label><input id="p-busca" placeholder="ex.: facectomia ou 30306027"></div>
        <div class="campo"><label>Estabelecimento</label><select id="p-unid"><option value="">Todos</option></select></div></div>
      <div id="p-lista"></div></div>`;
  const carregarPacotes = tentar(async () => {
    const r = await api(`/api/regras/pacotes?${qs({ convenio: $('#r-conv').value.trim(), busca: $('#p-busca').value.trim(), unidade: $('#p-unid').value })}`);
    const sel = $('#p-unid'); const atual = sel.value;
    if (r.unidades.length) sel.innerHTML = '<option value="">Todos</option>' + r.unidades.map((u) => `<option ${u === atual ? 'selected' : ''}>${esc(u)}</option>`).join('');
    const origem = r.importacao ? `<p class="apagado">Planilha ${esc(r.importacao.arquivo)} · importada em ${dataHora(r.importacao.importadoEm)}${r.importacao.importadoPor ? ` por ${esc(r.importacao.importadoPor)}` : ''}</p>` : '';
    if (!r.itens.length) {
      $('#p-lista').innerHTML = origem + `<p class="apagado">${!r.total && !$('#r-conv').value.trim() && !$('#p-busca').value.trim() ? 'Nenhum pacote importado ainda.' : $('#r-conv').value.trim() || $('#p-busca').value.trim().length >= 3 ? 'Nenhum pacote encontrado.' : `${r.total} pacotes. Escolha o convênio acima ou busque o procedimento.`}</p>`;
      return;
    }
    $('#p-lista').innerHTML = `${origem}<p class="apagado">${r.total} pacote(s)${r.total > r.itens.length ? `, mostrando ${r.itens.length}: refine a busca` : ''}</p>
      <div class="tabela-caixa"><table><thead><tr><th>Convênio</th><th>Pacote</th><th>Código</th><th>Procedimento</th><th>Estabelecimento</th><th></th></tr></thead><tbody>
      ${r.itens.map((p, i) => `<tr><td>${esc(p.convenio)}</td><td>${esc(p.numero)}</td><td class="regra-codigo">${esc(p.codigo)}</td><td>${esc(p.procedimento)}</td>
        <td>${esc(p.unidade.replace(/^HOB Brasilia - /, ''))}</td><td><button class="link-faq" data-pacote="${i}">o que inclui</button></td></tr>`).join('')}</tbody></table></div>`;
    $('#p-lista').onclick = (e) => {
      const b = e.target.closest('[data-pacote]');
      if (!b) return;
      const p = r.itens[Number(b.dataset.pacote)];
      const bloco = (t, v) => (v ? `<h3 class="regra-titulo">${t}</h3><p class="regra-texto">${esc(v).replace(/; /g, '\n')}</p>` : '');
      modal(`<h2>${esc(p.procedimento)}</h2><p class="apagado">${esc(p.convenio)} · pacote ${esc(p.numero)} · código ${esc(p.codigo)} · ${esc(p.unidade)}</p>
        ${bloco('Itens incluídos', p.itensIncluidos)}${bloco('Categorias incluídas', p.categoriasIncluidas)}
        ${bloco('Itens excluídos (fora do pacote)', p.itensExcluidos)}${bloco('Categorias excluídas (fora do pacote)', p.categoriasExcluidas)}
        <div class="acoes"><button class="btn btn-claro" data-fechar>Fechar</button></div>`);
    };
  });
  let tp = null;
  $('#p-busca').addEventListener('input', () => { clearTimeout(tp); tp = setTimeout(carregarPacotes, 300); });
  $('#p-unid').addEventListener('change', carregarPacotes);
  $('#pacotes-arquivo')?.addEventListener('change', tentar(async (e) => {
    const arq = e.target.files[0];
    e.target.value = '';
    if (!arq) return;
    const fd = new FormData(); fd.append('arquivo', arq);
    avisar('Lendo a planilha…');
    const d = await api('/api/regras/pacotes/ler', { method: 'POST', body: fd });
    const opcoes = (sel) => '<option value="">não importar</option>' + estado.convenios.filter((c) => c.ativo)
      .map((c) => `<option value="${c.id}" ${String(sel) === String(c.id) ? 'selected' : ''}>${esc(c.nome)}</option>`).join('');
    modal(`<h2>Conferir antes de gravar</h2><p class="apagado">${esc(d.arquivo)} · ${d.totais.resumo} no resumo · ${d.totais.cruzamento} no cruzamento · ${d.totais.pacotes} pacotes de cirurgia do HOB</p>
      <p>Confira de qual convênio do Faturale é cada nome da planilha. A regra "Pacote de consulta" de cada convênio é refeita; as outras regras não mudam. Os pacotes de cirurgia são trocados pelos da planilha.</p>
      <div class="tabela-caixa pacotes-previa"><table><thead><tr><th>Na planilha</th><th>Tem</th><th>Convênio no Faturale</th></tr></thead><tbody>
      ${d.nomes.map((x, i) => `<tr><td><b>${esc(x.nome)}</b></td><td><small>${[x.resumo ? 'resumo' : '', x.cruzamento ? `${x.cruzamento} exame(s)` : '', x.pacotes ? `${x.pacotes} pacote(s)` : ''].filter(Boolean).join(' · ')}</small></td>
        <td><select data-nome="${i}">${opcoes(x.convenios[0])}</select>${x.convenios.length > 1 ? `<br><small class="apagado">também: ${x.convenios.slice(1).map((id) => esc(estado.convenios.find((c) => c.id === id)?.nome || '')).join(', ')}</small>` : ''}</td></tr>`).join('')}
      </tbody></table></div>
      <div class="acoes"><button class="btn btn-claro" data-fechar>Cancelar</button><button class="btn btn-primario" data-gravar-pacotes>Gravar</button></div>`, (fundo, fechar) => {
      $('[data-gravar-pacotes]', fundo).addEventListener('click', tentar(async (ev) => {
        const mapa = {};
        d.nomes.forEach((x, i) => {
          const v = $(`[data-nome="${i}"]`, fundo).value;
          mapa[x.nome] = v ? [Number(v), ...x.convenios.slice(1).filter((id) => id !== Number(v))] : [];
        });
        const g = new FormData(); g.append('arquivo', arq); g.append('mapa', JSON.stringify(mapa));
        ev.target.disabled = true;
        try {
          const r = await api('/api/regras/pacotes/gravar', { method: 'POST', body: g });
          fechar(); avisar(`Gravado: ${r.regras} regra(s) de pacote de consulta e ${r.pacotes} pacotes de cirurgia.`);
          carregar();
        } finally { ev.target.disabled = false; }
      }));
    });
  }));
  const carregar = tentar(async () => {
    carregarPacotes();
    filtroRegras.convenio = $('#r-conv').value.trim();
    filtroRegras.unidade = $('#r-unid').value.trim();
    const lista = await api(`/api/regras?${qs({ convenio: filtroRegras.convenio, unidade: filtroRegras.unidade })}`);
    $('#r-lista').innerHTML = lista.length ? lista.map((r) => cartaoRegra(r, editar)).join('')
      : `<div class="cartao"><div class="vazio">${filtroRegras.convenio ? 'Nenhuma regra cadastrada para este convênio e unidade.' : 'Nenhuma regra cadastrada ainda.'}</div></div>`;
    $('#r-lista').onclick = tentar(async (e) => {
      const card = e.target.closest('.regra');
      if (!card) return;
      const r = lista.find((x) => x.id === Number(card.dataset.id));
      if (e.target.closest('[data-apagar-regra]')) {
        if (!confirm(`Apagar a regra de ${r.convenio}${r.unidade ? ` (${r.unidade})` : ''}?`)) return;
        await api(`/api/regras/${r.id}`, { method: 'DELETE' });
        avisar('Regra apagada.'); carregar();
      } else if (e.target.closest('[data-editar-regra]')) {
        modal(`<h2>Editar regra</h2>${formRegra(r)}`, (el, fechar) => $('form', el).addEventListener('submit', tentar(async (ev) => {
          ev.preventDefault(); await salvarRegra(ev.target, r.id); fechar(); avisar('Regra salva.'); carregar();
        })));
      }
    });
  });
  let t = null;
  ['#r-conv', '#r-unid'].forEach((s) => $(s).addEventListener('input', () => { clearTimeout(t); t = setTimeout(carregar, 300); }));
  $('#nova-regra')?.addEventListener('click', () => modal(`<h2>Nova regra</h2>${formRegra({ convenio: filtroRegras.convenio, unidade: filtroRegras.unidade })}`,
    (el, fechar) => $('form', el).addEventListener('submit', tentar(async (ev) => {
      ev.preventDefault(); await salvarRegra(ev.target); fechar(); avisar('Regra salva.'); carregar();
    }))));
  carregar();
}

// No "Lançar produção": ao escolher convênio + unidade, mostra as regras logo abaixo
let regrasLancarTimer = null;
function ligarRegrasNoLancar(form) {
  const caixa = $('#regras-lancar');
  if (!form || !caixa) return;
  const atualizar = () => {
    clearTimeout(regrasLancarTimer);
    regrasLancarTimer = setTimeout(async () => {
      const conv = form.convenioNome?.value.trim();
      if (!conv) { caixa.innerHTML = ''; return; }
      try {
        const lista = await api(`/api/regras?${qs({ convenio: conv, unidade: form.unidade?.value.trim() })}`);
        caixa.innerHTML = lista.length ? `<div class="regras-lancar"><b>Regras de ${esc(lista[0].convenio)}</b>${lista.map((r) => cartaoRegra(r, false)).join('')}</div>` : '';
      } catch { caixa.innerHTML = ''; }
    }, 350);
  };
  form.convenioNome?.addEventListener('input', atualizar);
  form.unidade?.addEventListener('input', atualizar);
  form.addEventListener('reset', () => { caixa.innerHTML = ''; });
}

const ROTULOS_POR = { dia: 'Dia', mes: 'Mês', ano: 'Ano', convenio: 'Convênio', competencia: 'Competência', faturista: 'Faturista' };
const rotuloGrupo = (por, g) => (por === 'dia' ? dataBR(g) : por === 'mes' || por === 'competencia' ? compBR(g) : g);

// A mesma tela serve duas abas: "Relatórios" (produção) e "Coordenação" (convênios e divisão da equipe)
let subCoord = 'convenios';
const SUBS_COORD = [['convenios', 'Convênios e responsáveis'], ['divisao', 'Divisão da equipe']];

async function telaCoordenacao() {
  const f = filtroCoord;
  const soProducao = estado.aba === 'producao';
  const sub = soProducao ? 'relatorios' : subCoord;
  const cabeca = `
    <div class="topo"><div><h1>${soProducao ? 'Relatórios' : 'Coordenação'}</h1><p>${soProducao ? 'Produção de cada faturista por dia, mês e ano, e relatórios por convênio, competência ou período.' : 'Quem fatura e quem passa o XML de cada convênio, e a divisão da equipe.'}</p></div>
      ${sub === 'relatorios' ? '<div class="acoes"><button class="btn btn-claro" id="csv">Exportar planilha (CSV)</button><button class="btn btn-claro" data-imprimir>Imprimir</button></div>' : ''}</div>
    <div class="subabas ${soProducao ? 'oculto' : ''}">${SUBS_COORD.map(([k, v]) => `<button data-sub="${k}" class="${subCoord === k ? 'ativa' : ''}">${v}</button>`).join('')}</div>`;
  const ligarSub = () => $('.subabas').addEventListener('click', (e) => {
    const b = e.target.closest('[data-sub]');
    if (b) { subCoord = b.dataset.sub; telaCoordenacao(); }
  });
  if (sub !== 'relatorios') {
    $('#conteudo').innerHTML = `${cabeca}<div id="csub"></div>`;
    ligarSub();
    await carregarListas();
    return subCoord === 'convenios' ? coordConvenios($('#csub')) : coordDivisao($('#csub'));
  }
  $('#conteudo').innerHTML = `${cabeca}
    <div class="cartao">
      <div class="acoes" style="justify-content:flex-start;margin-bottom:12px">
        <button class="btn btn-claro btn-mini" data-rapido="hoje">Hoje</button>
        <button class="btn btn-claro btn-mini" data-rapido="mes">Este mês</button>
        <button class="btn btn-claro btn-mini" data-rapido="ano">Este ano</button>
        <button class="btn btn-claro btn-mini" data-rapido="tudo">Tudo</button>
      </div>
      <div class="filtros" style="margin:0">
        <div class="campo"><label>De</label><input type="date" data-f="inicio" value="${f.inicio}"></div>
        <div class="campo"><label>Até</label><input type="date" data-f="fim" value="${f.fim}"></div>
        <div class="campo"><label>Competência</label><input type="month" data-f="competencia" value="${f.competencia}"></div>
        <div class="campo"><label>Convênio</label><select data-f="convenio">${opcoesConvenio(f.convenio)}</select></div>
        <div class="campo"><label>Faturista</label><select data-f="faturista">${opcoesFaturista(f.faturista)}</select></div>
      </div>
    </div>
    <div class="kpis" id="c-kpis"></div>
    <div class="cartao"><h2>Produção por pessoa <small class="apagado">no período escolhido · só coordenação, supervisão e diretoria veem</small></h2>
      <div id="c-equipe"></div></div>
    <div class="cartao"><h2>Produção por faturista
      <span class="acoes">${['dia', 'mes', 'ano'].map((p) => `<button class="btn btn-mini ${f.producao === p ? 'btn-primario' : 'btn-claro'}" data-producao="${p}">${ROTULOS_POR[p]}</button>`).join('')}</span></h2>
      <div id="c-producao"></div></div>
    <div class="cartao"><h2>Relatório por
      <span class="acoes">${['convenio', 'competencia', 'faturista', 'dia', 'mes', 'ano'].map((p) => `<button class="btn btn-mini ${f.por === p ? 'btn-primario' : 'btn-claro'}" data-por="${p}">${ROTULOS_POR[p]}</button>`).join('')}</span></h2>
      <div id="c-barras" style="margin-bottom:18px"></div><div id="c-tabela"></div></div>`;
  ligarSub();

  const params = () => ({ inicio: f.inicio, fim: f.fim, competencia: f.competencia, convenio: f.convenio, faturista: f.faturista });
  const carregar = tentar(async () => {
    const [rel, prod, equipe] = await Promise.all([
      api(`/api/relatorios?${qs({ ...params(), por: f.por })}`),
      api(`/api/relatorios/producao?${qs({ ...params(), por: f.producao })}`),
      api(`/api/relatorios/equipe?${qs({ inicio: f.inicio, fim: f.fim })}`),
    ]);
    // Produção de cada pessoa da equipe (quem ainda não produziu aparece zerado)
    const zero = (v) => (v ? '' : ' class="zero"');
    const tot = equipe.reduce((a, r) => ({ fl: a.fl + r.fatura.lotes, fg: a.fg + r.fatura.guias, fv: a.fv + r.fatura.valor,
      xl: a.xl + r.xml.lotes, xg: a.xg + r.xml.guias, xv: a.xv + r.xml.valor }), { fl: 0, fg: 0, fv: 0, xl: 0, xg: 0, xv: 0 });
    $('#c-equipe').innerHTML = !equipe.length ? '<div class="vazio">Ninguém na equipe.</div>' : `<div class="tabela-caixa"><table class="tabela-equipe">
      <thead><tr><th>Pessoa</th><th>Função</th><th class="num">Fatura · lotes</th><th class="num">Fatura · guias</th><th class="num">Fatura · valor</th>
        <th class="num">XML · lotes</th><th class="num">XML · guias</th><th class="num">XML · valor</th></tr></thead>
      <tbody>${equipe.map((r) => `<tr${zero(r.fatura.lotes + r.xml.lotes)}><td><b>${esc(r.nome)}</b></td><td>${r.funcao ? FUNCOES[r.funcao] : '—'}</td>
        <td class="num">${num(r.fatura.lotes)}</td><td class="num">${num(r.fatura.guias)}</td><td class="num">${moeda(r.fatura.valor)}</td>
        <td class="num">${num(r.xml.lotes)}</td><td class="num">${num(r.xml.guias)}</td><td class="num">${moeda(r.xml.valor)}</td></tr>`).join('')}</tbody>
      <tfoot><tr><td>Total</td><td></td><td class="num">${num(tot.fl)}</td><td class="num">${num(tot.fg)}</td><td class="num">${moeda(tot.fv)}</td>
        <td class="num">${num(tot.xl)}</td><td class="num">${num(tot.xg)}</td><td class="num">${moeda(tot.xv)}</td></tr></tfoot></table></div>`;
    const t = rel.totais;
    $('#c-kpis').innerHTML = `
      <div class="kpi destaque"><span>Valor faturado</span><b>${moeda(t.valor)}</b><small>no filtro atual</small></div>
      <div class="kpi"><span>Guias</span><b>${num(t.guias)}</b><small>${num(t.lotes)} lotes</small></div>
      <div class="kpi"><span>Valor médio por guia</span><b>${moeda(t.guias ? t.valor / t.guias : 0)}</b></div>
      <div class="kpi"><span>Guias por lote</span><b>${t.lotes ? (t.guias / t.lotes).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) : 0}</b></div>`;

    // Produção: uma linha por período, uma coluna por faturista
    const nomes = [...new Set(prod.map((p) => p.faturista))].sort();
    const grupos = [...new Set(prod.map((p) => p.grupo))];
    const cel = (g, n) => prod.find((p) => p.grupo === g && p.faturista === n);
    const totalNome = (n) => prod.filter((p) => p.faturista === n).reduce((s, p) => ({ guias: s.guias + p.guias, valor: s.valor + p.valor, lotes: s.lotes + p.lotes }), { guias: 0, valor: 0, lotes: 0 });
    const celula = (c) => (c ? `${moeda(c.valor)}<br><small style="color:var(--texto-2)">${num(c.guias)} guias · ${num(c.lotes)} lotes</small>` : '<span style="color:#c0c8d6">—</span>');
    $('#c-producao').innerHTML = !prod.length ? '<div class="vazio">Sem produção no período.</div>' : `<div class="tabela-caixa"><table>
      <thead><tr><th>${ROTULOS_POR[f.producao]}</th>${nomes.map((n) => `<th class="num">${esc(n)}</th>`).join('')}<th class="num">Total</th></tr></thead>
      <tbody>${grupos.map((g) => {
        const linha = prod.filter((p) => p.grupo === g);
        const tot = linha.reduce((s, p) => ({ guias: s.guias + p.guias, valor: s.valor + p.valor, lotes: s.lotes + p.lotes }), { guias: 0, valor: 0, lotes: 0 });
        return `<tr><td><b>${rotuloGrupo(f.producao, g)}</b></td>${nomes.map((n) => `<td class="num">${celula(cel(g, n))}</td>`).join('')}<td class="num"><b>${celula(tot)}</b></td></tr>`;
      }).join('')}</tbody>
      <tfoot><tr><td>Total</td>${nomes.map((n) => `<td class="num">${celula(totalNome(n))}</td>`).join('')}<td class="num">${celula(t)}</td></tr></tfoot></table></div>`;

    const rot = (l) => rotuloGrupo(f.por, l.grupo);
    $('#c-barras').innerHTML = barras(rel.linhas.slice(0, 15), rot) + (rel.linhas.length > 15 ? `<p style="color:var(--texto-2);font-size:12px">Mostrando 15 de ${rel.linhas.length}. A tabela ao lado tem todos.</p>` : '');
    $('#c-tabela').innerHTML = !rel.linhas.length ? '' : `<div class="tabela-caixa" style="max-height:420px;overflow:auto"><table>
      <thead><tr><th>${ROTULOS_POR[f.por]}</th><th class="num">Lotes</th><th class="num">Guias</th><th class="num">Valor</th><th class="num">%</th></tr></thead>
      <tbody>${rel.linhas.map((l) => `<tr><td>${esc(rot(l))}</td><td class="num">${num(l.lotes)}</td><td class="num">${num(l.guias)}</td><td class="num">${moeda(l.valor)}</td>
        <td class="num">${t.valor ? ((l.valor / t.valor) * 100).toLocaleString('pt-BR', { maximumFractionDigits: 1 }) : 0}%</td></tr>`).join('')}</tbody>
      <tfoot><tr><td>Total</td><td class="num">${num(t.lotes)}</td><td class="num">${num(t.guias)}</td><td class="num">${moeda(t.valor)}</td><td class="num">100%</td></tr></tfoot></table></div>`;
  });

  $$('[data-f]').forEach((el) => el.addEventListener('change', () => { f[el.dataset.f] = el.value; carregar(); }));
  $('#conteudo').onclick = (e) => {
    const r = e.target.closest('[data-rapido]');
    const p = e.target.closest('[data-por]');
    const pr = e.target.closest('[data-producao]');
    if (r) {
      const k = r.dataset.rapido;
      f.inicio = k === 'hoje' ? hoje() : k === 'mes' ? inicioMes() : k === 'ano' ? inicioAno() : '';
      f.fim = k === 'tudo' ? '' : hoje();
      if (k === 'hoje') f.producao = 'dia'; else if (k === 'ano') f.producao = 'mes'; else if (k === 'tudo') f.producao = 'ano';
      telaCoordenacao();
    }
    if (p) { f.por = p.dataset.por; telaCoordenacao(); }
    if (pr) { f.producao = pr.dataset.producao; telaCoordenacao(); }
  };
  $('#csv').addEventListener('click', tentar(async () => {
    const r = await fetch(`/api/relatorios/csv?${qs(params())}`);
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(await r.blob()), download: 'faturale-relatorio.csv' });
    a.click();
  }));
  carregar();
}

// ---------- Aba: Diretoria ----------
async function telaDiretoria() {
  const p = await api('/api/diretoria/painel');
  const a = p.mesAtual;
  const b = p.mesAnterior;
  const c = p.mesAnteriorAteHoje; // mesmo trecho do mês anterior (dia 1 até o dia de hoje)
  const varia = (x, y) => {
    if (!y) return '';
    const v = ((x - y) / y) * 100;
    return `<small class="${v >= 0 ? 'sobe' : 'desce'}">${v >= 0 ? '▲' : '▼'} ${Math.abs(v).toLocaleString('pt-BR', { maximumFractionDigits: 1 })}% vs 1–${p.diaHoje} de ${mesCurto(p.anterior)}</small>`;
  };
  const statusTotal = p.status.reduce((s, x) => s + x.lotes, 0) || 1;
  $('#conteudo').innerHTML = `
    <div class="topo"><div><h1>Diretoria</h1><p>Visão geral do faturamento · ${mesCurto(p.atual)}</p></div>
      <div class="acoes"><button class="btn btn-claro" data-imprimir>Imprimir</button></div></div>
    <div class="kpis">
      <div class="kpi destaque"><span>Faturado no mês</span><b>${moeda(a.valor)}</b>${varia(a.valor, c.valor)}</div>
      <div class="kpi"><span>Guias no mês</span><b>${num(a.guias)}</b>${varia(a.guias, c.guias)}</div>
      <div class="kpi"><span>Lotes no mês</span><b>${num(a.lotes)}</b>${varia(a.lotes, c.lotes)}</div>
      <div class="kpi"><span>${mesCurto(p.anterior)} fechado</span><b>${moeda(b.valor)}</b><small>${num(b.guias)} guias · ${num(b.lotes)} lotes</small></div>
      <div class="kpi"><span>Lotes sem XML enviado</span><b class="${p.xmlPendentes.lotes ? 'desce' : ''}">${num(p.xmlPendentes.lotes)}</b><small>${moeda(p.xmlPendentes.valor)}</small></div>
    </div>
    <div class="cartao"><h2>Evolução mensal (últimos 12 meses)</h2>${colunas(p.evolucao, p.atual)}</div>
    <div class="duas">
      <div class="cartao"><h2>Convênios no ano</h2>${barras(p.convenios)}</div>
      <div class="cartao"><h2>Equipe no mês</h2>${barras(p.equipe)}
        <h2 style="margin-top:22px">Situação dos lotes</h2>
        <div class="barras">${p.status.map((s) => `<div class="barra"><span class="rot"><span class="selo ${s.grupo}">${STATUS[s.grupo]}</span></span>
          <div class="trilho"><div class="cheio" style="width:${(s.lotes / statusTotal) * 100}%"></div></div><span class="val">${num(s.lotes)} lotes</span></div>`).join('')}</div>
      </div>
    </div>`;
}

// ---------- Início ----------
api('/api/eu').then((u) => { estado.usuario = u; entrar(); }).catch(() => mostrarLogin());
