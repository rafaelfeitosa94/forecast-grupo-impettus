/* Forecast · Grupo Impettus — front-end (filtros em sidebar, 4 abas, ECharts) */
(() => {
'use strict';
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const T = window.BRAND_THEMES;

// ------------------------------------------------------------------ formatação
const nf = (d) => new Intl.NumberFormat('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d });
const N0 = nf(0), N1 = nf(1), N2 = nf(2);
const brl = (v) => v == null ? '—' : 'R$ ' + N0.format(v);
const brl2 = (v) => v == null ? '—' : 'R$ ' + N2.format(v);
const int = (v) => v == null ? '—' : N0.format(v);
function compacto(v, moeda) {
  if (v == null) return '—';
  const a = Math.abs(v), p = moeda ? 'R$ ' : '';
  if (a >= 1e6) return p + N1.format(v / 1e6) + ' mi';
  if (a >= 1e4) return p + N0.format(v / 1e3) + ' mil';
  return p + N0.format(v);
}
const pct = (v) => v == null ? '—' : (v > 0 ? '+' : '') + N1.format(v) + '%';
const dBR = (s) => s ? s.slice(8, 10) + '/' + s.slice(5, 7) + '/' + s.slice(0, 4) : '—';
const dCurta = (s) => s.slice(8, 10) + '/' + s.slice(5, 7);
const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
function delta(v, inverso) {
  if (v == null) return '<span class="delta nul">sem ano −1</span>';
  const pos = inverso ? v < 0 : v >= 0;
  return `<span class="delta ${pos ? 'pos' : 'neg'}">${v >= 0 ? '▲' : '▼'} ${pct(v)}</span>`;
}
const addDias = (s, n) => { const d = new Date(s + 'T12:00:00'); d.setDate(d.getDate() + n); return d.toISOString().slice(0, 10); };
const difDias = (a, b) => Math.round((new Date(b + 'T12:00:00') - new Date(a + 'T12:00:00')) / 864e5);

// ------------------------------------------------------------------ estado
const st = {
  meta: null, aba: 'geral', metrica: 'faturamento',
  f: { marcas: [], lojas: [], de: null, ate: null, produtos: [], cupom_min: null, cupom_max: null },
  dados: {}, tema: document.documentElement.dataset.theme || 'light', graficos: {},
};
const tok = () => T[marcaAtual()][st.tema];
function marcaAtual() { return st.f.marcas.length === 1 && T[st.f.marcas[0]] ? st.f.marcas[0] : 'IMPETTUS'; }
const corMarca = (m) => (window.BRAND_SERIES[m] || { light: '#888', dark: '#999' })[st.tema];
const nomeMarca = (m) => (st.meta && st.meta.marcas_nome[m]) || m;

// ------------------------------------------------------------------ tema / marca
function aplicarTema() {
  const m = marcaAtual(), th = T[m], tk = th[st.tema], r = document.documentElement;
  r.dataset.theme = st.tema;
  for (const k of Object.keys(tk)) r.style.setProperty('--' + k, tk[k]);
  const S = window.STATUS[st.tema];
  r.style.setProperty('--good', S.good); r.style.setProperty('--bad', S.bad);
  r.style.setProperty('--f-titulo', th.fontes.titulo); r.style.setProperty('--f-corpo', th.fontes.corpo);
  document.body.dataset.brand = m;
  $('#topoLogo').src = th.logo[st.tema]; $('#topoLogo').style.height = Math.min(th.logo.altura, 44) + 'px';
  $('#sbLogo').src = T.IMPETTUS.logo[st.tema];
  $('#marcaNome').textContent = th.nome + (m === 'IMPETTUS' ? '' : ' · ' + th.sub);
  $('#faixa').innerHTML = th.paleta.map((c) => `<i style="background:${c}"></i>`).join('');
  const arte = $('#topoArte'), a = th.arte;
  arte.style.backgroundImage = a ? `url(${a.src})` : '';
  arte.style.backgroundSize = a && a.contain ? 'auto 140%' : '420px auto';
  arte.style.backgroundRepeat = a && a.contain ? 'no-repeat' : 'repeat';
  arte.style.backgroundPosition = a && a.contain ? 'right center' : 'center';
  arte.style.opacity = a ? a[st.tema].opacity * 0.5 : 0;
  arte.style.filter = (a && a[st.tema].filter) || '';
  $('#btnTema').textContent = st.tema === 'dark' ? '☀' : '☾';
}

// ------------------------------------------------------------------ multiselect
function multiSelect(el, { placeholder, opcoes, onChange, maxLista = 300, busca = true }) {
  el.innerHTML = `<button type="button" class="ms-botao"></button>
    <div class="ms-painel">${busca ? '<input class="inp ms-busca" placeholder="Buscar…">' : ''}
    <div class="ms-acoes"><button type="button" data-a="todos">Marcar visíveis</button><button type="button" data-a="limpar">Limpar</button></div>
    <div class="ms-lista"></div></div><div class="ms-tags"></div>`;
  let sel = [];
  const botao = $('.ms-botao', el), lista = $('.ms-lista', el), inp = $('.ms-busca', el), tags = $('.ms-tags', el);
  const visiveis = () => {
    const q = inp ? inp.value.trim().toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '') : '';
    const termos = q.split(/\s+/).filter(Boolean);
    return opcoes().filter((o) => termos.every((t) => o.busca.includes(t)));
  };
  function desenhar() {
    const vs = visiveis(), mostra = vs.slice(0, maxLista);
    lista.innerHTML = mostra.map((o) => `<label class="ms-item"><input type="checkbox" value="${esc(o.v)}" ${sel.includes(o.v) ? 'checked' : ''}>
      <span>${esc(o.label)}</span>${o.extra ? `<small>${esc(o.extra)}</small>` : ''}</label>`).join('')
      + (vs.length > maxLista ? `<div class="f-ajuda">+${int(vs.length - maxLista)} itens — refine a busca</div>` : '')
      + (!vs.length ? '<div class="f-ajuda">Nada encontrado.</div>' : '');
  }
  function rotulo() {
    const all = opcoes();
    botao.textContent = sel.length ? (sel.length === 1 ? (all.find((o) => o.v === sel[0]) || { label: sel[0] }).label : sel.length + ' selecionados') : placeholder;
    botao.classList.toggle('tem', sel.length > 0);
    tags.innerHTML = sel.length > 1 ? sel.slice(0, 8).map((v) => `<span class="ms-tag">${esc((all.find((o) => o.v === v) || { label: v }).label)}<button data-v="${esc(v)}" aria-label="remover">×</button></span>`).join('')
      + (sel.length > 8 ? `<span class="ms-tag">+${sel.length - 8}</span>` : '') : '';
  }
  botao.addEventListener('click', (e) => { e.stopPropagation(); $$('.ms.aberto').forEach((m) => m !== el && m.classList.remove('aberto')); el.classList.toggle('aberto'); if (el.classList.contains('aberto')) { desenhar(); inp && inp.focus(); } });
  $('.ms-painel', el).addEventListener('click', (e) => e.stopPropagation());
  inp && inp.addEventListener('input', desenhar);
  lista.addEventListener('change', (e) => {
    const v = e.target.value;
    sel = e.target.checked ? [...sel, v] : sel.filter((x) => x !== v);
    rotulo(); onChange(sel);
  });
  $('.ms-acoes', el).addEventListener('click', (e) => {
    const a = e.target.dataset.a; if (!a) return;
    sel = a === 'limpar' ? [] : [...new Set([...sel, ...visiveis().slice(0, maxLista).map((o) => o.v)])];
    desenhar(); rotulo(); onChange(sel);
  });
  tags.addEventListener('click', (e) => { const v = e.target.dataset.v; if (v == null) return; sel = sel.filter((x) => x !== v); rotulo(); onChange(sel); });
  rotulo();
  return { set(v) { sel = [...v]; rotulo(); if (el.classList.contains('aberto')) desenhar(); }, get: () => sel, refresh() { const ok = new Set(opcoes().map((o) => o.v)); const antes = sel.length; sel = sel.filter((v) => ok.has(v)); rotulo(); return antes !== sel.length; } };
}
document.addEventListener('click', () => $$('.ms.aberto').forEach((m) => m.classList.remove('aberto')));

// ------------------------------------------------------------------ slider duplo
function duplo(el, { min, max, step = 1, onInput, onChange }) {
  el.innerHTML = '<div class="trilho"></div><div class="faixa-sel"></div><input type="range" aria-label="início"><input type="range" aria-label="fim">';
  const [r1, r2] = $$('input', el), fx = $('.faixa-sel', el);
  for (const r of [r1, r2]) { r.min = min; r.max = max; r.step = step; }
  const pinta = () => {
    const a = +r1.value, b = +r2.value, w = (+r1.max - +r1.min) || 1;
    fx.style.left = ((Math.min(a, b) - r1.min) / w * 100) + '%';
    fx.style.width = (Math.abs(b - a) / w * 100) + '%';
  };
  const ev = (fn) => () => { if (+r1.value > +r2.value) [r1.value, r2.value] = [r2.value, r1.value]; pinta(); fn && fn(+r1.value, +r2.value); };
  for (const r of [r1, r2]) { r.addEventListener('input', ev(onInput)); r.addEventListener('change', ev(onChange)); }
  return { set(a, b) { r1.value = a; r2.value = b; pinta(); }, limites(a, b) { for (const r of [r1, r2]) { r.min = a; r.max = b; } pinta(); } };
}

// ------------------------------------------------------------------ filtros
let msMarca, msLoja, msProd, slData, slCup;
const opMarcas = () => st.meta.marcas.map((m) => ({ v: m, label: nomeMarca(m), busca: (m + ' ' + nomeMarca(m)).toUpperCase() }));
function opLojas() {
  const ms = st.f.marcas;
  return st.meta.lojas.filter((l) => !ms.length || ms.includes(l.marca))
    .map((l) => ({ v: l.chave, label: l.nome, extra: l.metodo === 'inativa' ? 'inativa' : '', busca: l.chave }));
}
let _opProdCache = null;
function opProdutos() {
  const ms = st.f.marcas;
  const mask = ms.reduce((acc, m) => acc | (1 << st.meta.marcas.indexOf(m)), 0);
  const chave = mask;
  if (_opProdCache && _opProdCache.k === chave) return _opProdCache.v;
  const v = st.meta.produtos.filter((p) => !mask || (p[1] & mask))
    .map((p) => ({ v: p[0], label: p[0], extra: p[2] ? compacto(p[2], true) : '', busca: p[0] }));
  _opProdCache = { k: chave, v };
  return v;
}

function montarFiltros() {
  msMarca = multiSelect($('#fMarca'), { placeholder: 'Todas as marcas', opcoes: opMarcas, busca: false, onChange: (v) => {
    st.f.marcas = v; _opProdCache = null;
    if (msLoja.refresh()) st.f.lojas = msLoja.get();
    if (msProd.refresh()) st.f.produtos = msProd.get();
    aplicarTema(); recarregar();
  } });
  msLoja = multiSelect($('#fLoja'), { placeholder: 'Todas as lojas', opcoes: opLojas, onChange: (v) => { st.f.lojas = v; recarregar(); } });
  msProd = multiSelect($('#fProduto'), { placeholder: 'Todos os produtos', opcoes: opProdutos, maxLista: 250, onChange: (v) => { st.f.produtos = v; recarregar(); } });

  // datas: estações + atalhos
  const corte = st.meta.data_corte, hoje = addDias(corte, 1);
  const atalhos = [
    ...st.meta.estacoes.map((e) => ({ id: e.id, nome: e.nome, de: e.de, ate: e.ate, estacao: true })),
    { id: 'u30', nome: 'Últimos 30 dias', de: addDias(corte, -29), ate: corte },
    { id: 'p30', nome: 'Próximos 30 dias', de: hoje, ate: addDias(corte, 30) },
    { id: 'p90', nome: 'Próximos 90 dias', de: hoje, ate: addDias(corte, 90) },
    { id: 'a26', nome: 'Ano 2026', de: '2026-01-01', ate: '2026-12-31' },
  ];
  st.atalhos = atalhos;
  $('#fEstacoes').innerHTML = atalhos.map((a) => `<button class="chip" data-id="${a.id}" title="${dBR(a.de)} a ${dBR(a.ate)}">${a.estacao ? estacaoIcone(a.id) + ' ' : ''}${a.nome}</button>`).join('');
  $('#fEstacoes').addEventListener('click', (e) => {
    const b = e.target.closest('.chip'); if (!b) return;
    const a = atalhos.find((x) => x.id === b.dataset.id);
    definirPeriodo(a.de, a.ate);
  });
  const min = st.meta.data_min, max = st.meta.data_max, total = difDias(min, max);
  $('#fDe').min = $('#fAte').min = min; $('#fDe').max = $('#fAte').max = max;
  slData = duplo($('#fDataDuplo'), { min: 0, max: total, step: 1,
    onInput: (a, b) => { $('#fDe').value = addDias(min, a); $('#fAte').value = addDias(min, b); },
    onChange: (a, b) => definirPeriodo(addDias(min, a), addDias(min, b)) });
  for (const id of ['#fDe', '#fAte']) $(id).addEventListener('change', () => definirPeriodo($('#fDe').value, $('#fAte').value));

  // valor do cupom
  slCup = duplo($('#fCupDuplo'), { min: 0, max: 600, step: 10,
    onInput: (a, b) => { $('#fCupMin').value = a || ''; $('#fCupMax').value = b >= 600 ? '' : b; },
    onChange: (a, b) => definirCupom(a || null, b >= 600 ? null : b) });
  slCup.set(0, 600);
  const faixas = st.faixasCup = [[null, 50, 'até R$ 50'], [50, 100, 'R$ 50–100'], [100, 200, 'R$ 100–200'], [200, 400, 'R$ 200–400'], [400, null, 'acima de R$ 400']];
  $('#fCupFaixas').innerHTML = faixas.map((f, i) => `<button class="chip" data-i="${i}">${f[2]}</button>`).join('');
  $('#fCupFaixas').addEventListener('click', (e) => { const b = e.target.closest('.chip'); if (!b) return; const f = faixas[+b.dataset.i]; definirCupom(f[0], f[1]); });
  for (const id of ['#fCupMin', '#fCupMax']) $(id).addEventListener('change', () => {
    const v = (x) => x === '' ? null : Math.max(0, +x);
    definirCupom(v($('#fCupMin').value), v($('#fCupMax').value));
  });
  $('#btnLimpar').addEventListener('click', () => {
    st.f = { marcas: [], lojas: [], de: null, ate: null, produtos: [], cupom_min: null, cupom_max: null };
    msMarca.set([]); msLoja.set([]); msProd.set([]); _opProdCache = null;
    definirCupom(null, null, false); padraoPeriodo(false); aplicarTema(); recarregar();
  });
}
function estacaoIcone(id) { return id.startsWith('verao') ? '☀️' : id.startsWith('outono') ? '🍂' : id.startsWith('inverno') ? '❄️' : '🌸'; }

function definirPeriodo(de, ate, rec = true) {
  if (!de || !ate) return;
  if (de > ate) [de, ate] = [ate, de];
  const min = st.meta.data_min, max = st.meta.data_max;
  de = de < min ? min : de > max ? max : de; ate = ate > max ? max : ate < min ? min : ate;
  st.f.de = de; st.f.ate = ate;
  $('#fDe').value = de; $('#fAte').value = ate;
  slData.set(difDias(min, de), difDias(min, ate));
  $$('#fEstacoes .chip').forEach((c) => { const a = st.atalhos.find((x) => x.id === c.dataset.id); c.classList.toggle('ativo', a.de === de && a.ate === ate); });
  const corte = st.meta.data_corte;
  const real = Math.max(0, Math.min(difDias(de, corte) + 1, difDias(de, ate) + 1));
  $('#fDataAjuda').textContent = `${difDias(de, ate) + 1} dias · ${real} realizados, ${difDias(de, ate) + 1 - real} projetados`;
  if (rec) recarregar();
}
function padraoPeriodo(rec) {
  const corte = st.meta.data_corte;
  const atual = st.meta.estacoes.find((e) => e.de <= corte && corte <= e.ate) || st.meta.estacoes[st.meta.estacoes.length - 1];
  definirPeriodo(atual.de, atual.ate, rec);
}
function definirCupom(a, b, rec = true) {
  st.f.cupom_min = a; st.f.cupom_max = b;
  $('#fCupMin').value = a ?? ''; $('#fCupMax').value = b ?? '';
  slCup.set(a ?? 0, b ?? 600);
  $$('#fCupFaixas .chip').forEach((c, i) => c.classList.toggle('ativo', !!st.faixasCup && st.faixasCup[i][0] === a && st.faixasCup[i][1] === b));
  if (rec) recarregar();
}

// ------------------------------------------------------------------ dados
let _timer = null, _ctrl = {};
function recarregar() { st.dados = {}; clearTimeout(_timer); _timer = setTimeout(carregarAba, 250); }
async function api(rota, corpo) {
  _ctrl[rota] && _ctrl[rota].abort();
  const c = (_ctrl[rota] = new AbortController());
  const r = await fetch(rota, { method: corpo ? 'POST' : 'GET', headers: { 'Content-Type': 'application/json' }, body: corpo ? JSON.stringify(corpo) : undefined, signal: c.signal });
  if (r.status === 401) { location.replace('/login'); throw new Error('login'); }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || 'Erro ' + r.status);
  return r.json();
}
async function carregarAba() {
  const aba = st.aba;
  const rota = { geral: '/api/painel', produtos: '/api/painel', foco: '/api/foco', apres: '/api/apresentacao' }[aba];
  const chave = rota;
  $('#carregando').hidden = false;
  try {
    if (!st.dados[chave]) st.dados[chave] = await api(rota, st.f);
    if (st.aba !== aba) return;
    const d = st.dados[chave];
    renderPeriodo(d.periodo, aba);
    ({ geral: renderGeral, produtos: renderProdutos, foco: renderFoco, apres: renderApres })[aba](d);
    observarGrades();
  } catch (e) {
    if (e.name !== 'AbortError' && e.message !== 'login') { console.error(e); $('#periodo').innerHTML = `<span class="delta neg">Erro: ${esc(e.message)}</span>`; }
  } finally { $('#carregando').hidden = true; }
}

function renderPeriodo(p, aba) {
  const fs = [];
  if (aba !== 'apres') {
    if (st.f.lojas.length) fs.push(st.f.lojas.length + ' loja(s)');
    if (st.f.produtos.length && aba !== 'geral') fs.push(st.f.produtos.length + ' produto(s)');
    if ((st.f.cupom_min != null || st.f.cupom_max != null) && aba === 'geral') fs.push('cupom ' + (st.f.cupom_min != null ? 'de R$ ' + st.f.cupom_min : '') + (st.f.cupom_max != null ? ' até R$ ' + st.f.cupom_max : ' ou mais'));
  }
  const marcas = st.f.marcas.length ? st.f.marcas.map(nomeMarca).join(', ') : 'Todas as marcas';
  $('#periodo').innerHTML = `<span class="pill">📅 ${dBR(p.de)} – ${dBR(p.ate)}</span>
    <span><b>${p.dias_realizados}</b> dias realizados · <b>${p.dias_projetados}</b> projetados</span>
    <span>Ano −1: ${p.tem_ano1 ? dBR(p.ano1_de) + ' – ' + dBR(p.ano1_ate) : 'sem histórico'}</span>
    <span>${esc(marcas)}${fs.length ? ' · ' + esc(fs.join(' · ')) : ''}</span>`;
}

// ------------------------------------------------------------------ gráficos
function grafico(id) {
  const el = document.getElementById(id);
  if (!el) return null;
  let g = st.graficos[id];
  if (g && g.getDom() !== el) { g.dispose(); g = null; }
  if (!g) {
    g = echarts.init(el, null, { renderer: 'canvas' }); st.graficos[id] = g;
    new ResizeObserver(() => !g.isDisposed() && g.resize()).observe(el);
  }
  return g;
}
addEventListener('resize', () => Object.values(st.graficos).forEach((g) => !g.isDisposed() && g.resize()));
/** Cards e blocos ficam lado a lado só quando todos cabem inteiros; senão, um abaixo do outro. */
const LARGURA_MIN = { cards: 210, 'grade-2': 460, 'grade-3': 300 };
const roGrade = new ResizeObserver((ents) => ents.forEach((e) => ajustarGrade(e.target)));
function ajustarGrade(el) {
  const tipo = Object.keys(LARGURA_MIN).find((c) => el.classList.contains(c));
  const n = [...el.children].filter((c) => !c.hidden).length;
  const gap = parseFloat(getComputedStyle(el).columnGap) || 0;
  el.style.setProperty('--n', Math.max(1, n));
  el.classList.toggle('empilhado', n > 1 && (el.clientWidth - gap * (n - 1)) / n < LARGURA_MIN[tipo]);
}
function observarGrades(raiz = document) {
  $$('.cards, .grade-2, .grade-3', raiz).forEach((el) => { ajustarGrade(el); roGrade.observe(el); });
}
function baseEixos() {
  const t = tok();
  return {
    textStyle: { fontFamily: getComputedStyle(document.body).fontFamily, color: t.ink2 },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', backgroundColor: t.card, borderColor: t.line, textStyle: { color: t.ink, fontSize: 12 }, axisPointer: { type: 'line', lineStyle: { color: t.muted } } },
    legend: { top: 0, left: 0, textStyle: { color: t.ink2, fontSize: 12 }, itemWidth: 18, itemHeight: 3, icon: 'roundRect' },
  };
}
/** Legenda de gráfico de linhas: o ícone repete a cor e o traço (cheio/tracejado) da própria linha. */
function legendaLinhas() {
  const { icon, ...l } = baseEixos().legend; void icon;
  return { ...l, itemWidth: 26, itemHeight: 10, itemStyle: { opacity: 0 }, lineStyle: { width: 2.5, opacity: 1 } };
}
function eixoValor(fmt) { const t = tok(); return { type: 'value', axisLabel: { color: t.muted, formatter: fmt }, splitLine: { lineStyle: { color: t.grid } } }; }
function eixoCat(dados, fmt) { const t = tok(); return { type: 'category', data: dados, axisLabel: { color: t.muted, formatter: fmt, hideOverlap: true }, axisLine: { lineStyle: { color: t.line } }, axisTick: { show: false } }; }

/** Agrupa a série diária por semana quando o período é longo. */
function agrupar(datas, series, porSemana) {
  if (!porSemana) return { datas, series };
  const nd = [], ns = Object.fromEntries(Object.keys(series).map((k) => [k, []]));
  for (let i = 0; i < datas.length; i += 7) {
    nd.push(datas[i]);
    for (const k in series) {
      const pedaco = series[k].slice(i, i + 7).filter((v) => v != null);
      ns[k].push(pedaco.length ? pedaco.reduce((a, b) => a + b, 0) : null);
    }
  }
  return { datas: nd, series: ns };
}

function graficoSerie(id, datas, s, { moeda = false, nomes = {}, cor } = {}) {
  const g = grafico(id); if (!g) return;
  const t = tok(), c = cor || t.s1;
  const semanal = datas.length > 120;
  // emenda: o último ponto realizado também começa a linha projetada
  const { datas: ds, series } = agrupar(datas, { atual: s.atual, prev: s.prev, lo: s.lo || s.prev, hi: s.hi || s.prev, ano1: s.ano1 }, semanal);
  const ultimoReal = series.atual.reduce((u, v, i) => (v != null ? i : u), -1);
  const prev = series.prev.map((v, i) => (i === ultimoReal && v == null ? series.atual[i] : v));
  const fmt = (v) => moeda ? compacto(v, true) : compacto(v);
  const lo = series.lo.map((v, i) => (i === ultimoReal && v == null ? series.atual[i] : v));
  const hi = series.hi.map((v, i) => (i === ultimoReal && v == null ? series.atual[i] : v));
  const banda = hi.map((v, i) => (v == null || lo[i] == null ? null : v - lo[i]));
  const temBanda = s.lo && banda.some((v) => v);
  g.setOption({
    ...baseEixos(),
    xAxis: eixoCat(ds, (v) => dCurta(v)),
    yAxis: eixoValor(fmt),
    tooltip: { ...baseEixos().tooltip, formatter: (ps) => {
      const i = ps[0].dataIndex;
      const linhas = [[nomes.atual || 'Realizado', series.atual[i], c], [nomes.prev || 'Projeção', series.prev[i], c], [nomes.ano1 || 'Ano −1', series.ano1[i], t.muted]]
        .filter((l) => l[1] != null).map((l) => `<span style="display:inline-block;width:10px;height:3px;background:${l[2]};margin-right:6px;vertical-align:middle"></span>${l[0]}: <b>${moeda ? brl(l[1]) : int(l[1])}</b>`);
      if (temBanda && series.lo[i] != null && series.prev[i] != null) linhas.push(`<span style="color:${t.muted}">faixa 80%: ${fmt(series.lo[i])} – ${fmt(series.hi[i])}</span>`);
      return `<b>${semanal ? 'Semana de ' : ''}${dBR(ds[i])}</b><br>` + linhas.join('<br>');
    } },
    series: [
      ...(temBanda ? [
        { name: '_lo', type: 'line', data: lo, stack: 'banda', symbol: 'none', lineStyle: { opacity: 0 }, silent: true, tooltip: { show: false } },
        { name: 'Faixa 80%', type: 'line', data: banda, stack: 'banda', symbol: 'none', lineStyle: { opacity: 0 }, itemStyle: { color: c, opacity: 0.35 }, areaStyle: { color: c, opacity: 0.12 }, silent: true },
      ] : []),
      { name: nomes.ano1 || 'Ano −1', type: 'line', data: series.ano1, symbol: 'none', lineStyle: { width: 1.5, color: t.muted }, itemStyle: { color: t.muted } },
      { name: nomes.atual || 'Realizado', type: 'line', data: series.atual, symbol: 'none', lineStyle: { width: 2, color: c }, itemStyle: { color: c } },
      { name: nomes.prev || 'Projeção', type: 'line', data: prev, symbol: 'none', lineStyle: { width: 2, color: c, type: [6, 4] }, itemStyle: { color: c } },
    ],
    legend: { ...legendaLinhas(), data: [
      { name: nomes.atual || 'Realizado' }, { name: nomes.prev || 'Projeção' },
      ...(temBanda ? [{ name: 'Faixa 80%', icon: 'roundRect', itemStyle: { color: c, opacity: 0.3 } }] : []),
      { name: nomes.ano1 || 'Ano −1' }] },
  }, true);
  return semanal;
}

function sparkline(ev, futuras, w = 120, h = 30, cor) {
  const tot = ev.real.map((v, i) => (v || 0) + (ev.prev[i] || 0));
  const a1 = ev.ano1;
  const max = Math.max(1, ...tot, ...a1.map((v) => v || 0));
  const n = tot.length;
  if (n < 2) return '';
  const x = (i) => (i / (n - 1)) * (w - 4) + 2, y = (v) => h - 3 - (v / max) * (h - 6);
  const path = (arr, de, ate) => arr.slice(de, ate + 1).map((v, k) => `${k ? 'L' : 'M'}${x(de + k).toFixed(1)},${y(v || 0).toFixed(1)}`).join('');
  const t = tok();
  const pf = futuras.indexOf(true);
  const ultPassada = pf === -1 ? n - 1 : Math.max(0, pf - 1);
  let svg = `<svg class="spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true">`;
  svg += `<path d="${path(a1, 0, n - 1)}" fill="none" stroke="${t.muted}" stroke-width="1.2" opacity=".8"/>`;
  const c = cor || t.s1;
  if (pf !== 0) svg += `<path d="${path(tot, 0, ultPassada)}" fill="none" stroke="${c}" stroke-width="2" stroke-linecap="round"/>`;
  if (pf !== -1) svg += `<path d="${path(tot, ultPassada, n - 1)}" fill="none" stroke="${c}" stroke-width="2" stroke-dasharray="3 2"/>`;
  return svg + '</svg>';
}

// ------------------------------------------------------------------ VISÃO GERAL
function cardKpi(nome, k, moeda, extra = '') {
  const f = moeda ? brl : int;
  return `<div class="card kpi">
    <div class="kpi-nome">${nome}</div>
    <div class="kpi-proj"><small>Projeção do período</small>${moeda ? compacto(k.projecao, true) : compacto(k.projecao)}</div>
    <div class="kpi-faixa">${k.restante ? `faixa provável: ${moeda ? compacto(k.faixa[0], true) : compacto(k.faixa[0])} – ${moeda ? compacto(k.faixa[1], true) : compacto(k.faixa[1])}` : 'período encerrado: projeção = realizado'}</div>
    <div class="kpi-linhas">
      <div><span>Atual (realizado)</span><b>${f(k.atual)}</b></div>
      <div><span>Ano −1 (período todo)</span><b>${f(k.ano1)}</b></div>
    </div>
    <div class="kpi-rodape">Projeção vs ano −1 ${delta(k.cresc_proj)} ${k.restante && k.ano1_trecho ? `· Atual vs ano −1 no mesmo trecho ${delta(k.cresc_atual)}` : ''}${extra}</div>
  </div>`;
}
function renderGeral(d) {
  const k = d.kpis;
  $('#cardsKpi').innerHTML =
    cardKpi('Faturamento', k.faturamento, true) + cardKpi('TC (clientes)', k.tc, false) + cardKpi('Cupons', k.cupons, false)
    + `<div class="card kpi"><div class="kpi-nome">Ticket médio projetado</div>
       <div class="kpi-proj"><small>por TC</small>${brl2(k.tm_tc.projecao)}</div>
       <div class="kpi-linhas"><div><span>por cupom (proj.)</span><b>${brl2(k.tm_cupom.projecao)}</b></div><div><span>por TC ano −1</span><b>${brl2(k.tm_tc.ano1)}</b></div></div>
       <div class="kpi-rodape">TM por TC vs ano −1 ${delta(k.tm_tc.ano1 ? (k.tm_tc.projecao / k.tm_tc.ano1 - 1) * 100 : null)}</div></div>`;
  desenharSerieGeral();
  // marcas
  const ms = d.marcas.sort((a, b) => b.fat_proj - a.fat_proj);
  const g = grafico('gMarcas'), t = tok();
  g.setOption({
    ...baseEixos(), grid: { left: 8, right: 70, top: 30, bottom: 8, containLabel: true },
    xAxis: eixoValor((v) => compacto(v, true)), yAxis: { ...eixoCat(ms.map((m) => nomeMarca(m.marca))), inverse: true },
    tooltip: { ...baseEixos().tooltip, trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (ps) => {
      const m = ms[ps[0].dataIndex];
      return `<b>${esc(nomeMarca(m.marca))}</b><br>Projeção: <b>${brl(m.fat_proj)}</b><br>Ano −1: ${brl(m.fat_ano1)}<br>Crescimento: ${pct(m.cresc)}`;
    } },
    series: [
      { name: 'Projeção', type: 'bar', barWidth: 12, barGap: '30%', data: ms.map((m) => m.fat_proj), itemStyle: { color: t.s1, borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: 'right', color: t.ink2, fontSize: 11, formatter: (p) => pct(ms[p.dataIndex].cresc) } },
      { name: 'Ano −1', type: 'bar', barWidth: 12, data: ms.map((m) => m.fat_ano1), itemStyle: { color: t.muted, opacity: .45, borderRadius: [0, 4, 4, 0] } },
    ],
    legend: { ...baseEixos().legend, data: ['Projeção', 'Ano −1'], itemHeight: 8 },
  }, true);
  // lojas
  tabela($('#tLojas'), d.lojas, [
    { k: 'loja', t: 'Loja', f: (v, r) => `<span class="marca-ponto" style="background:${corMarca(r.marca)}"></span>${esc(v)}`, esq: true },
    { k: 'fat_atual', t: 'Atual', f: brl }, { k: 'fat_proj', t: 'Projeção', f: brl }, { k: 'fat_ano1', t: 'Ano −1', f: brl },
    { k: 'cresc', t: 'Δ%', f: (v) => (v == null ? '—' : delta(v)) }, { k: 'tc_proj', t: 'TC proj.', f: int }, { k: 'cup_proj', t: 'Cupons proj.', f: int },
  ], 'fat_proj');
  // destaques
  $('#insGeral').innerHTML = insightsGerais(d);
  const avisos = d.avisos.lojas_sem_valor_cupom;
  if (d.avisos.filtro_cupom && avisos.length) $('#insGeral').insertAdjacentHTML('beforeend', `<div class="ins"><div class="ins-icone">ℹ️</div><h3>Filtro de valor do cupom</h3><p>${avisos.length} loja(s) sem valor por cupom ficaram de fora: ${esc(avisos.slice(0, 6).join(', '))}${avisos.length > 6 ? '…' : ''}.</p></div>`);
}
function desenharSerieGeral() {
  const d = st.dados['/api/painel']; if (!d) return;
  const m = st.metrica;
  const sem = graficoSerie('gSerie', d.serie.datas, d.serie[m], { moeda: m === 'faturamento' });
  const mod = st.meta.modelo;
  $('#notaSerie').textContent = `${sem ? 'Valores semanais. ' : ''}Projeção: ${mod.biblioteca}. Faixa = intervalo de 80% do modelo. Ano −1 = mesmas datas 52 semanas antes. Validação (modelo treinado sem o período e comparado ao realizado, faturamento do grupo): ${mod.backtest.estacoes.map((b) => `${b.periodo} ${pct(b.erro_total)}`).join(' · ')} — erro médio ${N1.format(mod.backtest.erro_medio_abs)}%.`;
}
function insightsGerais(d) {
  const k = d.kpis, out = [];
  const add = (icone, titulo, txt) => out.push(`<div class="ins"><div class="ins-icone">${icone}</div><h3>${titulo}</h3><p>${txt}</p></div>`);
  const f = k.faturamento;
  if (f.ano1) add(f.cresc_proj >= 0 ? '📈' : '📉', 'Faturamento projetado', `O período deve fechar em <b>${brl(f.projecao)}</b>, ${f.cresc_proj >= 0 ? 'um adicional de' : 'uma redução de'} <b>${brl(Math.abs(f.adicional))}</b> (${pct(f.cresc_proj)}) sobre o ano anterior.`);
  else add('📈', 'Faturamento projetado', `O período deve fechar em <b>${brl(f.projecao)}</b>.`);
  if (k.tc.ano1) add('👥', 'Clientes (TC)', `Projeção de <b>${int(k.tc.projecao)}</b> clientes, <b>${pct(k.tc.cresc_proj)}</b> vs ano −1 (${k.tc.adicional >= 0 ? '+' : ''}${int(k.tc.adicional)}). Cupons: <b>${int(k.cupons.projecao)}</b> (${pct(k.cupons.cresc_proj)}).`);
  if (k.tm_tc.ano1 && k.tm_tc.projecao) {
    const v = (k.tm_tc.projecao / k.tm_tc.ano1 - 1) * 100;
    add('🧾', 'Ticket médio', `TM por TC projetado de <b>${brl2(k.tm_tc.projecao)}</b> contra ${brl2(k.tm_tc.ano1)} no ano −1 (${pct(v)}): o crescimento vem ${Math.abs(v) > Math.abs(k.tc.cresc_proj || 0) ? 'mais do ticket do que do fluxo' : 'mais do fluxo de clientes do que do ticket'}.`);
  }
  const ls = d.lojas.filter((l) => l.comparavel && l.cresc != null);
  if (ls.length > 2) {
    const top = [...ls].sort((a, b) => b.cresc - a.cresc)[0], pior = [...ls].sort((a, b) => a.cresc - b.cresc)[0];
    add('🏆', 'Lojas em destaque', `Entre as ${ls.length} lojas comparáveis (abertas nos dois períodos), <b>${esc(top.loja)}</b> lidera o crescimento projetado (${pct(top.cresc)}); <b>${esc(pior.loja)}</b> pede atenção (${pct(pior.cresc)}).`);
  }
  const ins = d.insights;
  if (ins.maior_volume_adicional.length) {
    const p = ins.maior_volume_adicional[0];
    add('🍺', 'Produto com maior volume adicional', `<b>${esc(p.produto)}</b>: +${int(p.qtd_adic)} unidades projetadas (${pct(p.cresc_qtd)}), chegando a ${int(p.qtd_proj)} no período. ${primeira(p.primeira_venda)}`);
  }
  return out.join('');
}

// ------------------------------------------------------------------ tabela genérica (ordenável)
function tabela(el, linhas, cols, ordInicial, desc = true) {
  let ord = ordInicial, dsc = desc;
  function pinta() {
    const ls = [...linhas].sort((a, b) => { const x = a[ord], y = b[ord]; if (x == null) return 1; if (y == null) return -1; return (typeof x === 'string' ? x.localeCompare(y) : x - y) * (dsc ? -1 : 1); });
    el.innerHTML = `<thead><tr>${cols.map((c) => `<th data-k="${c.k}" class="${c.k === ord ? 'ord' + (dsc ? '' : ' asc') : ''}">${c.t}</th>`).join('')}</tr></thead>
      <tbody>${ls.map((r) => `<tr>${cols.map((c) => `<td class="${c.esq ? 'esq' : ''} ${c.cls || ''}">${c.f ? c.f(r[c.k], r) : esc(r[c.k])}</td>`).join('')}</tr>`).join('')}</tbody>`;
  }
  el.onclick = (e) => { const th = e.target.closest('th'); if (!th || !th.dataset.k || th.dataset.k.startsWith('_')) return; if (ord === th.dataset.k) dsc = !dsc; else { ord = th.dataset.k; dsc = true; } pinta(); };
  pinta();
}

// ------------------------------------------------------------------ PRODUTOS
/** Data da primeira venda (nas lojas do recorte); a base começa em 01/01/2025. */
function primeira(d) {
  if (!d) return '';
  const inicio = st.meta && d === st.meta.data_min;
  return `<span class="primeira" title="Primeira venda nas lojas do recorte${inicio ? '. A base de dados começa em 01/01/2025: pode vender desde antes' : ''}">1ª venda ${dBR(d)}${inicio ? ' (início da base)' : ''}</span>`;
}
const miniLeg = (cor) => `<div class="mini-leg"><span><i style="border-color:${cor}"></i>realizado</span><span><i class="tr" style="border-color:${cor}"></i>projeção</span><span><i style="border-color:${tok().muted}"></i>ano −1</span></div>`;
function listaIns(titulo, sub, itens, campo, futuras, cor) {
  const c = cor || tok().s1;
  if (!itens.length) return `<div class="card lista-ins"><h2>${titulo}</h2><div class="sub">${sub}</div><p class="muted">Sem dados no recorte.</p></div>`;
  return `<div class="card lista-ins"><h2>${titulo}</h2><div class="sub">${sub}</div>${miniLeg(c)}${itens.map((p) => `
    <div class="li-prod"><div class="li-nome" title="${esc(p.produto)}">${esc(p.produto)}</div>
      <div class="li-val">${campo(p)}</div>
      <div class="li-det">${sparkline(p.ev, futuras, 130, 26, c)}<span>${int(p.qtd_ano1)} → ${int(p.qtd_proj)} un. ${primeira(p.primeira_venda)}</span></div></div>`).join('')}</div>`;
}
function renderProdutos(d) {
  const tp = d.produtos.total, fut = d.produtos.semana_futura;
  const c = (nome, proj, atual, ano1, cresc, adic, moeda) => `<div class="card kpi"><div class="kpi-nome">${nome}</div>
    <div class="kpi-proj"><small>Projeção do período</small>${compacto(proj, moeda)}</div>
    <div class="kpi-linhas"><div><span>Atual</span><b>${moeda ? brl(atual) : int(atual)}</b></div><div><span>Ano −1</span><b>${moeda ? brl(ano1) : int(ano1)}</b></div></div>
    <div class="kpi-rodape">${delta(cresc)} · adicional projetado <b>${adic >= 0 ? '+' : ''}${moeda ? brl(adic) : int(adic)}</b></div></div>`;
  $('#cardsProd').innerHTML = c('Quantidade vendida', tp.qtd_proj, tp.qtd, tp.qtd_ano1, tp.cresc_qtd, tp.qtd_adic, false)
    + c('Valor vendido', tp.valor_proj, tp.valor, tp.valor_ano1, tp.cresc_valor, tp.valor_adic, true)
    + `<div class="card kpi"><div class="kpi-nome">Mix</div><div class="kpi-proj"><small>Produtos com venda</small>${int(tp.n_produtos)}</div>
       <div class="kpi-linhas"><div><span>Preço médio proj.</span><b>${brl2(tp.qtd_proj ? tp.valor_proj / tp.qtd_proj : null)}</b></div><div><span>Preço médio ano −1</span><b>${brl2(tp.qtd_ano1 ? tp.valor_ano1 / tp.qtd_ano1 : null)}</b></div></div>
       <div class="kpi-rodape">${d.avisos.filtro_produto ? 'Filtrado pelos produtos escolhidos' : 'Todos os produtos do recorte'}</div></div>`;
  const ins = d.insights;
  $('#insProd').innerHTML =
    listaIns('📦 Volume adicional projetado', 'maiores ganhos de unidades vs ano −1', ins.maior_volume_adicional, (p) => `<span class="delta pos">+${int(p.qtd_adic)} un.</span>${delta(p.cresc_qtd)}`, fut)
    + listaIns('🚀 Maior crescimento (%)', 'produtos com ao menos 30 un. no ano −1', ins.maior_crescimento, (p) => `${delta(p.cresc_qtd)}<span class="muted">${p.qtd_adic >= 0 ? '+' : ''}${int(p.qtd_adic)} un.</span>`, fut)
    + listaIns('⚠️ Atenção: queda projetada', 'maiores perdas de unidades vs ano −1', ins.maior_queda, (p) => `<span class="delta neg">${int(p.qtd_adic)} un.</span>${delta(p.cresc_qtd)}`, fut);
  st._prodLinhas = d.produtos.linhas; st._prodFut = fut; st._sparkCor = null;
  desenharTabelaProd();
}
const colsProd = () => [
  { k: 'produto', t: 'Produto', esq: true, cls: 'nome', f: (v, r) => `${esc(v)} <span class="tag-fmt">${esc(r.formato)}</span>` },
  { k: 'qtd', t: 'Qtd', f: (v) => int(v) }, { k: 'valor', t: 'Valor', f: brl },
  { k: 'qtd_proj', t: 'Proj. qtd', f: (v) => `<b>${int(v)}</b>` }, { k: 'valor_proj', t: 'Proj. valor', f: (v) => `<b>${brl(v)}</b>` },
  { k: 'qtd_ano1', t: 'Qtd ano −1', f: int }, { k: 'qtd_adic', t: 'Vol. adicional', f: (v) => v == null ? '—' : (v >= 0 ? '+' : '') + int(v) },
  { k: 'cresc_qtd', t: 'Cresc. %', f: (v) => (v == null ? '<span class="muted">novo</span>' : delta(v)) },
  { k: 'primeira_venda', t: '1ª venda', f: (v) => (v ? dBR(v) : '—') },
  { k: '_ev', t: 'Evolução esperada', f: (v, r) => sparkline(r.ev, st._prodFut, 120, 30, st._sparkCor) },
];
function desenharTabelaProd() {
  const q = $('#buscaProd').value.trim().toUpperCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
  const ls = (st._prodLinhas || []).filter((l) => !q || l.produto.includes(q));
  tabela($('#tProd'), ls, colsProd(), 'valor_proj');
}

function csv() {
  const ls = st._prodLinhas || [];
  const cab = ['produto', 'formato', 'primeira_venda', 'qtd', 'valor', 'qtd_proj', 'valor_proj', 'qtd_ano1', 'valor_ano1', 'qtd_adic', 'valor_adic', 'cresc_qtd', 'cresc_valor'];
  const txt = [cab.join(';'), ...ls.map((l) => cab.map((c) => typeof l[c] === 'number' ? String(l[c]).replace('.', ',') : '"' + String(l[c] ?? '').replace(/"/g, '""') + '"').join(';'))].join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob(['﻿' + txt], { type: 'text/csv;charset=utf-8' }));
  a.download = `forecast_produtos_${st.f.de}_${st.f.ate}.csv`; a.click();
}

// ------------------------------------------------------------------ AMSTEL & PRAYA
const corFam = (k) => getComputedStyle(document.querySelector('.fam-' + k.toLowerCase()) || document.body).getPropertyValue('--fam').trim() || tok().s1;
function renderFoco(d) {
  const el = $('#focoConteudo');
  el.innerHTML = d.familias.map((f) => {
    const t = f.total, k = f.chave;
    const fut = f.semana_futura;
    return `<div class="familia fam-${k.toLowerCase()}">
      <div class="familia-cab">${logoCerveja(k, f.nome)}<h2>${f.nome}</h2>
        <span class="pill">${int(t.n_itens)} itens padronizados</span><span class="pill">${int(t.n_produtos)} produtos do PDV</span>${primeira(t.primeira_venda)}
        <span class="fam-desc">Quantidades pelo de-para: baldes desmembrados (balde de 4 × 600 ml = 4 unidades de 600 ml; balde de long neck soma em long neck) e, nos combos com comida, só a parte da bebida entra no valor.</span></div>
      <div class="cards">
        ${cardSimples('Quantidade projetada', compacto(t.qtd_proj) + ' un.', `Atual ${int(t.qtd)} · Ano −1 ${int(t.qtd_ano1)}`, t.cresc_qtd)}
        ${cardSimples('Valor projetado', compacto(t.valor_proj, true), `Atual ${brl(t.valor)} · Ano −1 ${brl(t.valor_ano1)}`, t.cresc_valor)}
        ${cardSimples('Volume adicional projetado', (t.qtd_adic >= 0 ? '+' : '') + int(t.qtd_adic) + ' un.', `${t.valor_adic >= 0 ? '+' : ''}${brl(t.valor_adic)} em valor vs ano −1`, null)}
        ${cardSimples('Preço médio projetado', brl2(t.qtd_proj ? t.valor_proj / t.qtd_proj : null), `Ano −1 ${brl2(t.qtd_ano1 ? t.valor_ano1 / t.qtd_ano1 : null)} por unidade`, t.qtd_ano1 && t.qtd_proj ? ((t.valor_proj / t.qtd_proj) / (t.valor_ano1 / t.qtd_ano1) - 1) * 100 : null)}
      </div>
      <div class="grade-2">
        <div class="card bloco"><h2>Evolução semanal: realizado, projeção e ano −1 (unidades)</h2><div class="grafico" id="gFam${k}" style="height:300px"></div></div>
        <div class="card bloco"><h2>Por item: projeção × ano −1 (unidades)</h2><div class="grafico" id="gFmt${k}" style="height:300px"></div></div>
      </div>
      <div class="card bloco"><h2>Itens por marca (de-para)</h2>
        <div class="sub muted" style="font-size:11px;margin:-6px 0 8px">Cada linha soma os produtos do PDV daquela marca que viram o mesmo item. Passe o mouse em "produtos" para ver quais.</div>
        ${miniLeg(corFam(k))}
        <div class="tabela-wrap altura-600"><table class="tabela" id="tIm${k}"></table></div></div>
      <div class="grade-3">
        ${listaIns('📦 Volume adicional', 'item × marca com maior ganho de unidades', f.insights.maior_volume_adicional, (p) => `<span class="delta pos">+${int(p.qtd_adic)} un.</span>${delta(p.cresc_qtd)}`, fut, corFam(k))}
        ${listaIns('🚀 Maior crescimento', 'mín. 50 un. no ano −1', f.insights.maior_crescimento, (p) => `${delta(p.cresc_qtd)}<span class="muted">${p.qtd_adic >= 0 ? '+' : ''}${int(p.qtd_adic)} un.</span>`, fut, corFam(k))}
        ${listaIns('⚠️ Queda projetada', 'item × marca com maior perda de unidades', f.insights.maior_queda, (p) => `<span class="delta neg">${int(p.qtd_adic)} un.</span>${delta(p.cresc_qtd)}`, fut, corFam(k))}
      </div>
      <div class="grade-2">
        <div class="card bloco"><h2>Produtos do PDV · ${f.nome}</h2><div class="tabela-wrap altura-300"><table class="tabela" id="tFam${k}"></table></div>
          <p class="nota">Quantidade como vem do PDV (1 balde = 1). A coluna "Item" mostra para onde o produto vai no de-para e quantas unidades cada venda vale.</p></div>
        <div class="card bloco"><h2>Lojas · ${f.nome}</h2><div class="tabela-wrap altura-300"><table class="tabela" id="tLoj${k}"></table></div>
          <p class="nota">Unidades pelo de-para (baldes desmembrados).</p></div>
      </div>
    </div>`;
  }).join('');
  for (const f of d.familias) {
    const k = f.chave, cor = corFam(k);
    graficoSemanal('gFam' + k, f, cor);
    graficoItens('gFmt' + k, f.itens, cor);
    st._prodFut = f.semana_futura; st._sparkCor = cor;
    tabela($('#tIm' + k), f.itens_marca, [
      { k: 'marca', t: 'Marca', esq: true, f: (v) => `<span class="marca-ponto" style="background:${corMarca(v)}"></span>${esc(nomeMarca(v))}` },
      { k: 'item', t: 'Item', esq: true, cls: 'nome', f: (v, r) => comDica(esc(v), r) },
      { k: 'n_produtos', t: 'Produtos', f: (v, r) => `<span title="${esc(r.produtos.join('\n'))}" style="border-bottom:1px dotted var(--muted);cursor:help">${int(v)}</span>` },
      { k: 'qtd', t: 'Atual', f: int }, { k: 'qtd_proj', t: 'Proj. qtd', f: (v) => `<b>${int(v)}</b>` },
      { k: 'valor_proj', t: 'Proj. valor', f: (v) => `<b>${brl(v)}</b>` }, { k: 'qtd_ano1', t: 'Qtd ano −1', f: int },
      { k: 'qtd_adic', t: 'Vol. adicional', f: (v) => v == null ? '—' : (v >= 0 ? '+' : '') + int(v) },
      { k: 'cresc_qtd', t: 'Cresc. %', f: (v) => (v == null ? '<span class="muted">novo</span>' : delta(v)) },
      { k: 'preco_medio', t: 'Preço médio', f: brl2 },
      { k: 'primeira_venda', t: '1ª venda', f: (v) => (v ? dBR(v) : '—') },
      { k: '_ev', t: 'Evolução esperada', f: (v, r) => sparkline(r.ev, f.semana_futura, 120, 30, cor) },
    ], 'qtd_proj');
    const cols = colsProd().filter((c) => c.k !== 'valor');
    cols.splice(1, 0, { k: 'item', t: 'Item (de-para)', esq: true, f: (v) => `<span class="tag-fmt">${esc(v)}</span>` });
    cols[0] = { ...cols[0], f: (v) => esc(v) };
    tabela($('#tFam' + k), f.produtos, cols, 'qtd_proj');
    tabela($('#tLoj' + k), f.lojas, [
      { k: 'loja', t: 'Loja', esq: true, f: (v, r) => `<span class="marca-ponto" style="background:${corMarca(r.marca)}"></span>${esc(v)}` },
      { k: 'qtd', t: 'Atual', f: int }, { k: 'qtd_proj', t: 'Projeção', f: (v) => `<b>${int(v)}</b>` }, { k: 'qtd_ano1', t: 'Ano −1', f: int },
      { k: 'adic', t: 'Adicional', f: (v) => v == null ? '—' : (v >= 0 ? '+' : '') + int(v) }, { k: 'cresc', t: 'Δ%', f: (v) => v == null ? '—' : delta(v) },
    ], 'qtd_proj');
  }
}
function cardSimples(nome, valor, sub, cresc) {
  return `<div class="card kpi fam-kpi"><div class="kpi-nome">${nome}</div><div class="kpi-proj">${valor}</div><div class="kpi-faixa">${sub}</div>${cresc !== null ? `<div class="kpi-rodape">vs ano −1 ${delta(cresc)}</div>` : ''}</div>`;
}
function graficoSemanal(id, f, cor) {
  const ev = f.evolucao, n = ev.real.length;
  const atual = ev.real.map((v, i) => (f.semana_futura[i] && !v ? null : v + (f.semana_futura[i] ? ev.prev[i] : 0)));
  const prevS = ev.prev.map((v, i) => (f.semana_futura[i] ? v + ev.real[i] : null));
  // semana que mistura realizado e projetado: entra nas duas linhas para emendar
  const primeiraFut = f.semana_futura.indexOf(true);
  const at = atual.map((v, i) => (primeiraFut !== -1 && i >= primeiraFut ? null : v));
  if (primeiraFut > 0) prevS[primeiraFut - 1] = at[primeiraFut - 1];
  graficoSerie(id, f.semanas, { atual: at, prev: prevS, ano1: ev.ano1 }, { cor, nomes: { atual: 'Realizado (un.)', prev: 'Projeção (un.)', ano1: 'Ano −1 (un.)' } });
  void n;
}
function graficoItens(id, fmts, cor) {
  const g = grafico(id); if (!g) return;
  const t = tok();
  g.setOption({
    ...baseEixos(), grid: { left: 8, right: 64, top: 30, bottom: 8, containLabel: true },
    xAxis: eixoValor((v) => compacto(v)), yAxis: { ...eixoCat(fmts.map((x) => x.item)), inverse: true },
    tooltip: { ...baseEixos().tooltip, axisPointer: { type: 'shadow' }, formatter: (ps) => { const x = fmts[ps[0].dataIndex]; return `<b>${esc(x.item)}</b> (${x.n_produtos} produtos do PDV · ${x.marcas.map(nomeMarca).join(', ')})<br>Projeção: <b>${int(x.qtd_proj)}</b> un.<br>Ano −1: ${int(x.qtd_ano1)} un.<br>Adicional: ${x.adic >= 0 ? '+' : ''}${int(x.adic)} · ${pct(x.cresc_qtd)}<br>Valor proj.: ${brl(x.valor_proj)}<br>1ª venda: ${dBR(x.primeira_venda)}<div style="max-width:320px;white-space:normal;margin-top:6px">${dicaLojas(x)}</div>`; } },
    series: [
      { name: 'Projeção', type: 'bar', barWidth: 12, data: fmts.map((x) => x.qtd_proj), itemStyle: { color: cor, borderRadius: [0, 4, 4, 0] },
        label: { show: true, position: 'right', fontSize: 11, color: t.ink2, formatter: (p) => pct(fmts[p.dataIndex].cresc_qtd) } },
      { name: 'Ano −1', type: 'bar', barWidth: 12, data: fmts.map((x) => x.qtd_ano1), itemStyle: { color: t.muted, opacity: .45, borderRadius: [0, 4, 4, 0] } },
    ],
    legend: { ...baseEixos().legend, data: ['Projeção', 'Ano −1'], itemHeight: 8 },
  }, true);
}

// ------------------------------------------------------------------ APRESENTAÇÃO
function narrativa(f, p) {
  const t = f.total, b = [];
  const fm = f.itens.filter((x) => x.qtd_proj > 0);
  const totQ = fm.reduce((a, x) => a + x.qtd_proj, 0) || 1;
  if (fm.length) b.push(`<b>${esc(fm[0].item)}</b> concentra <b>${N0.format(fm[0].qtd_proj / totQ * 100)}%</b> do volume projetado de ${f.nome}${fm[0].cresc_qtd != null ? ` e varia <b>${pct(fm[0].cresc_qtd)}</b> sobre o ano anterior` : ''}.`);
  const crescFmt = fm.filter((x) => x.cresc_qtd != null && x.qtd_ano1 > 50).sort((a, c) => c.cresc_qtd - a.cresc_qtd);
  if (crescFmt.length > 1) b.push(`Item que mais cresce: <b>${esc(crescFmt[0].item)}</b> (${pct(crescFmt[0].cresc_qtd)}, vendido desde ${dBR(crescFmt[0].primeira_venda)}); o mais fraco é <b>${esc(crescFmt[crescFmt.length - 1].item)}</b> (${pct(crescFmt[crescFmt.length - 1].cresc_qtd)}).`);
  const va = f.insights.maior_volume_adicional[0];
  if (va) b.push(`Maior volume adicional: <b>${esc(va.produto)}</b>, com <b>+${int(va.qtd_adic)} un.</b> (${pct(va.cresc_qtd)}), indo de ${int(va.qtd_ano1)} para ${int(va.qtd_proj)} unidades (1ª venda em ${dBR(va.primeira_venda)}).`);
  const mc = f.insights.maior_crescimento[0];
  if (mc && (!va || mc.produto !== va.produto)) b.push(`Maior crescimento percentual: <b>${esc(mc.produto)}</b> (${pct(mc.cresc_qtd)}).`);
  const nv = f.insights.novos[0];
  if (nv) b.push(`Item sem venda no ano −1 que entra forte: <b>${esc(nv.produto)}</b>, vendido desde ${dBR(nv.primeira_venda)} (${int(nv.qtd_proj)} un. projetadas).`);
  const ms = f.marcas.filter((m) => m.qtd_proj > 0);
  if (ms.length > 1) {
    const lider = ms[0], cres = ms.filter((m) => m.cresc != null && m.qtd_ano1 > 50).sort((a, c) => c.cresc - a.cresc)[0];
    b.push(`<b>${esc(nomeMarca(lider.marca))}</b> lidera o volume (${N0.format(lider.qtd_proj / totQ * 100)}% do total)${cres && cres.marca !== lider.marca ? `; <b>${esc(nomeMarca(cres.marca))}</b> é a marca que mais acelera (${pct(cres.cresc)})` : ''}.`);
  }
  const lj = f.lojas.filter((l) => l.cresc != null && l.qtd_ano1 >= 100).sort((a, c) => c.adic - a.adic)[0];
  if (lj) b.push(`Loja com maior ganho: <b>${esc(lj.loja)}</b> (+${int(lj.adic)} un., ${pct(lj.cresc)}).`);
  const q = f.insights.maior_queda[0];
  if (q) b.push(`Ponto de atenção: <b>${esc(q.produto)}</b> deve vender <b>${int(-q.qtd_adic)} un. a menos</b> (${pct(q.cresc_qtd)}).`);
  if (!p.tem_ano1) b.push('O período não tem ano anterior na base (dados desde 01/01/2025): sem comparação.');
  return b;
}
const LOGO_CERVEJA = { AMSTEL: 'assets/amstel_logo.png', PRAYA: 'assets/praya_logo.png' };
const logoCerveja = (k, nome) => `<img class="logo-cerveja" src="${LOGO_CERVEJA[k]}" alt="${esc(nome)}">`;
/** Situação do item vs ano −1 (com rótulo: a cor nunca aparece sozinha). */
function situacao(it) {
  if (it.cresc_qtd == null) return it.qtd_proj > 0 ? ['novo', 'Novo'] : ['estavel', 'Sem venda'];
  if (it.cresc_qtd >= 5) return ['alta', '▲ Em alta'];
  if (it.cresc_qtd <= -5) return ['queda', '▼ Em queda'];
  return ['estavel', '● Estável'];
}
/** Uma frase objetiva para quem monta a ação. */
function fraseAcao(it, p) {
  const [s] = situacao(it);
  const ritmo = it.cresc_atual != null && p.dias_realizados ? ` Até agora vende ${pct(it.cresc_atual)} vs as mesmas datas do ano −1.` : '';
  if (s === 'novo') return `<b>Item novo</b> (desde ${dBR(it.primeira_venda)}): sem base de comparação. Vale dar visibilidade.${ritmo}`;
  if (s === 'queda') return `<b>Recuperar:</b> faltam ${int(-it.qtd_adic)} un. para igualar o ano −1.${ritmo}`;
  if (s === 'alta') return `<b>Potencializar:</b> +${int(it.qtd_adic)} un. projetadas acima do ano −1.${ritmo}`;
  return `<b>Manter:</b> volume em linha com o ano −1 (${pct(it.cresc_qtd)}).${ritmo}`;
}
function cardItem(it, escala, p) {
  const [cls, rot] = situacao(it);
  const w = (v) => `${Math.max(0, (v || 0) / escala * 100).toFixed(1)}%`;
  const marcas = (it.marcas || [it.marca]).map(nomeMarca).join(' · ');
  return `<div class="item-card">
    <div class="item-topo"><div><div class="item-nome">${comDica(esc(it.item), it)}</div><div class="item-marcas">${esc(marcas)}</div></div>
      <span class="status ${cls}">${rot}</span></div>
    <div class="vvv">
      <div><span>Vendeu</span><b>${int(it.qtd_ano1)}</b><small>ano −1<br>${compacto(it.valor_ano1, true)}</small></div>
      <div><span>Vende</span><b>${int(it.qtd)}</b><small>até ${dBR(st.meta.data_corte).slice(0, 5)}<br>${compacto(it.valor, true)}</small></div>
      <div><span>Venderá</span><b>${p.dias_projetados ? int(it.qtd_rest) : '—'}</b><small>${p.dias_projetados ? 'até ' + dBR(p.ate).slice(0, 5) + '<br>' + compacto(it.valor_rest, true) : 'período encerrado'}</small></div>
    </div>
    <div class="barras">
      <div class="barra"><span>Este ano</span><div class="trilho"><i class="vende" style="width:${w(it.qtd)}"></i><i class="vendera" style="width:${w(it.qtd_rest)}"></i></div></div>
      <div class="barra"><span>Ano −1</span><div class="trilho"><i class="vendeu" style="width:${w(it.qtd_ano1)}"></i></div></div>
    </div>
    <div class="vvv" style="grid-template-columns:1fr 1fr 1fr">
      <div><span>Fechamento</span><b>${int(it.qtd_proj)}</b><small>un. projetadas</small></div>
      <div><span>Vs ano −1</span><b>${it.cresc_qtd == null ? '—' : pct(it.cresc_qtd)}</b><small>${it.qtd_adic == null ? '' : (it.qtd_adic >= 0 ? '+' : '') + int(it.qtd_adic) + ' un.'}</small></div>
      <div><span>1ª venda</span><b style="font-size:15px">${dBR(it.primeira_venda)}</b><small>${it.primeira_venda === st.meta.data_min ? 'início da base' : 'nas lojas do recorte'}</small></div>
    </div>
    <div class="acao">${fraseAcao(it, p)}</div>
  </div>`;
}
function ajustarItens(el) {
  const n = el.children.length, gap = 16, min = 290;
  el.style.setProperty('--n', Math.max(1, Math.min(n, Math.floor((el.clientWidth + gap) / (min + gap)))));
}
const roItens = new ResizeObserver((es) => es.forEach((e) => ajustarItens(e.target)));

/** Período filtrado (fechamento: realizado + projeção) × projeção da janela fixa de 2027, por item e marca. */
function linhasJanela(f, p) {
  const j = f.janela, chave = (r) => r.marca + '|' + r.item, mapa = {};
  for (const r of f.itens_marca) mapa[chave(r)] = { marca: r.marca, item: r.item, produto: r.produto, lojas: r.lojas, filtrado: r.qtd_proj || 0, janela: 0 };
  for (const r of j.itens_marca) (mapa[chave(r)] ||= { marca: r.marca, item: r.item, filtrado: 0, janela: 0 }).janela = r.qtd_proj || 0;
  return Object.values(mapa).filter((r) => r.filtrado || r.janela).map((r) => ({ ...r,
    var: r.filtrado ? (r.janela / r.filtrado - 1) * 100 : null,
    dia_f: r.filtrado / p.dias, dia_j: r.janela / j.dias,
    var_dia: r.filtrado ? ((r.janela / j.dias) / (r.filtrado / p.dias) - 1) * 100 : null }));
}
function blocoJanela(f, p, jan) {
  // só quantidade, item a item: período filtrado (vendido + a vender no filtro) × projeção da janela fixa de 2027
  const j = f.janela, qf = f.total.qtd_proj || 0, qj = j.total.qtd_proj || 0;
  const v = qf ? (qj / qf - 1) * 100 : null, vd = qf ? ((qj / j.dias) / (qf / p.dias) - 1) * 100 : null;
  const jIt = Object.fromEntries(j.itens.map((x) => [x.item, x.qtd_proj || 0]));
  const itens = [...new Set([...f.itens.map((x) => x.item), ...j.itens.map((x) => x.item)])].map((nome) => {
    const x = f.itens.find((y) => y.item === nome) || { item: nome, qtd: 0, qtd_proj: 0, lojas: [] };
    return { ...x, jan: jIt[nome] || 0 };
  }).filter((x) => x.qtd_proj || x.jan).sort((a, b) => Math.max(b.qtd_proj, b.jan) - Math.max(a.qtd_proj, a.jan));
  const escala = Math.max(1, ...itens.map((x) => Math.max(x.qtd_proj, x.jan)));
  const w = (n) => `${Math.max(0, n / escala * 100).toFixed(1)}%`;
  const cards = itens.map((x) => {
    const vi = x.qtd_proj ? (x.jan / x.qtd_proj - 1) * 100 : null;
    const vdi = x.qtd_proj ? ((x.jan / j.dias) / (x.qtd_proj / p.dias) - 1) * 100 : null;
    const aVender = Math.max(0, x.qtd_proj - x.qtd);
    return `<div class="item-card" style="min-height:0">
      <div class="item-topo"><div class="item-nome">${comDica(esc(x.item), x)}</div>${vi == null ? '<span class="status novo">Novo</span>' : `<span class="status ${vi >= 0 ? 'alta' : 'queda'}">${vi >= 0 ? '▲' : '▼'} ${pct(vi)}</span>`}</div>
      <div class="vvv" style="grid-template-columns:1fr 1fr">
        <div><span>Período filtrado</span><b>${int(x.qtd_proj)}</b><small>${p.dias_projetados ? `${int(x.qtd)} vendidas + ${int(aVender)} a vender` : 'vendidas'}</small></div>
        <div><span>${esc(jan.nome)}</span><b>${int(x.jan)}</b><small>vai vender (projeção)</small></div>
      </div>
      <div class="barras">
        <div class="barra"><span>Filtrado</span><div class="trilho"><i class="vende" style="width:${w(x.qtd)}"></i><i class="vendera" style="width:${w(aVender)}"></i></div></div>
        <div class="barra"><span>2027</span><div class="trilho"><i class="vendera" style="width:${w(x.jan)}"></i></div></div>
      </div>
      <div class="acao">${vi == null ? `Sem venda no período filtrado: <b>${int(x.jan)} un.</b> previstas em 2027.` : `<b>${x.jan - x.qtd_proj >= 0 ? '+' : ''}${int(x.jan - x.qtd_proj)} un.</b> em 2027 vs o período filtrado. Por dia: ${N1.format(x.qtd_proj / p.dias)} → ${N1.format(x.jan / j.dias)} un. (${pct(vdi)}).`}</div>
    </div>`;
  }).join('');
  return `<h2 style="font-size:16px;margin:30px 0 4px">Período filtrado × ${esc(jan.nome)}: item a item</h2>
    <p class="nota" style="margin:0 0 12px">Só quantidade. Período filtrado: ${dBR(p.de)} a ${dBR(p.ate)} (${p.dias} dias)${p.dias_projetados ? ', o que já foi vendido mais o que falta vender até o fim do filtro' : ''}. ${esc(jan.nome)}: ${j.dias} dias, tudo projeção. Como os períodos têm tamanhos diferentes, a variação por dia compara o ritmo.</p>
    <div class="tempo" style="grid-template-columns:repeat(4,minmax(0,1fr))">
      <div><div class="rot">Período filtrado</div><div class="val">${int(qf)}</div><div class="sub">un.${p.dias_projetados ? ` · ${int(f.total.qtd)} vendidas + ${int(qf - f.total.qtd)} a vender` : ' vendidas'}</div></div>
      <div class="destaque"><div class="rot">${esc(jan.nome)}</div><div class="val">${int(qj)}</div><div class="sub">un. que vai vender (projeção)</div></div>
      <div><div class="rot">Variação</div><div class="val">${v == null ? '—' : pct(v)}</div><div class="sub">${v == null ? '' : (qj - qf >= 0 ? '+' : '') + int(qj - qf) + ' un.'}</div></div>
      <div><div class="rot">Variação por dia</div><div class="val">${vd == null ? '—' : pct(vd)}</div><div class="sub">${N0.format(qf / p.dias)} → ${N0.format(qj / j.dias)} un./dia</div></div>
    </div>
    <div class="leg-barras"><span><i style="background:var(--fam)"></i>vendido</span>
      <span><i style="background:repeating-linear-gradient(135deg,var(--fam) 0 4px,color-mix(in srgb,var(--fam) 35%,var(--card)) 4px 8px)"></i>a vender (projeção)</span><span>· barras na mesma escala</span></div>
    <div class="itens-grade">${cards}</div>
    <h2 style="font-size:14px;margin:22px 0 6px">Item a item por marca</h2>
    <div class="tabela-wrap"><table class="tabela" id="tAprJn${f.chave}"></table></div>`;
}
/** Insight ao passar o mouse: em quais lojas o item vende (período filtrado: realizado + projeção). */
function dicaLojas(it) {
  const ls = (it.lojas || []).filter((l) => l.qtd_proj > 0), nome = it.produto || it.item;
  if (!ls.length) return `<b>${esc(nome)}</b>: sem venda no período nas lojas do recorte${(it.lojas || []).length ? ` (vendia em ${it.lojas.length} loja(s) no ano −1)` : ''}.`;
  const tot = ls.reduce((a, l) => a + l.qtd_proj, 0), top = ls.slice(0, 8);
  const lista = top.map((l) => `<li>${esc(l.loja)}: <b>${int(l.qtd_proj)}</b> un. (${N0.format(l.qtd_proj / tot * 100)}%)</li>`).join('');
  const frase = ls.length === 1 ? `vende só em <b>${esc(ls[0].loja)}</b>` : `vende em <b>${ls.length} lojas</b>; ${esc(ls[0].loja)} responde por ${N0.format(ls[0].qtd_proj / tot * 100)}% do volume`;
  return `<b>${esc(nome)}</b> ${frase}.<ul style="margin:6px 0 0;padding-left:16px">${lista}</ul>${ls.length > 8 ? `<span class="muted">+ ${ls.length - 8} loja(s)</span>` : ''}`;
}
const comDica = (html, it) => `<span class="com-dica" data-dica="${esc(dicaLojas(it))}">${html}</span>`;
function renderApres(d) {
  const p = d.periodo, el = $('#apresConteudo');
  const marcas = st.f.marcas.length ? st.f.marcas.map(nomeMarca).join(' · ') : 'Todas as marcas do grupo';
  const est = (st.atalhos || []).find((a) => a.de === p.de && a.ate === p.ate);
  const nomePer = est ? est.nome : dBR(p.de) + ' a ' + dBR(p.ate);
  const logoMarca = T[marcaAtual()].logo.light;
  const verbo = p.dias_projetados ? 'deve vender' : 'vendeu';
  // ---------- capa
  let html = `<section class="slide slide-capa">
    <div class="kicker">Apresentação · ${esc(marcas)}</div>
    <div class="capa-logos">${d.familias.map((f, i) => (i ? '<span class="x">&amp;</span>' : '') + logoCerveja(f.chave, f.nome)).join('')}</div>
    <h2>Amstel &amp; Praya<br>${esc(nomePer)}</h2>
    <p>O que cada produto vendeu no ano anterior, o que vende agora e o que o modelo projeta até o fim do período${p.tem_ano1 ? ` (comparação: ${dBR(p.ano1_de)} a ${dBR(p.ano1_ate)})` : ''}. ${p.dias_projetados ? `${p.dias_realizados} dias realizados e ${p.dias_projetados} projetados.` : 'Período encerrado: números realizados.'}</p>
    <div class="capa-rodape"><div class="logo-placa"><img src="${logoMarca}" alt="${esc(T[marcaAtual()].nome)}"></div>
      <span style="font-size:12px;opacity:.8">Dados até ${dBR(st.meta.data_corte)} · projeção ${esc(st.meta.modelo.biblioteca.split(' ')[0])}</span></div></section>`;
  for (const f of d.familias) {
    const t = f.total, k = f.chave.toLowerCase();
    const manchete = t.cresc_qtd != null
      ? `${f.nome} ${verbo} <em>${compacto(t.qtd_proj)} unidades</em>, <em>${pct(t.cresc_qtd)}</em> ${t.cresc_qtd >= 0 ? 'acima' : 'abaixo'} do ano anterior`
      : `${f.nome} ${verbo} <em>${compacto(t.qtd_proj)} unidades</em> no período`;
    // ---------- resumo da cerveja
    html += `<section class="slide fam-${k}"><span class="slide-faixa"></span>
      <div class="slide-cab">${logoCerveja(f.chave, f.nome)}<div><div class="kicker">${f.nome} · resumo do período</div><h2 class="manchete">${manchete}</h2></div></div>
      <div class="tempo">
        <div><div class="rot">Vendeu · ano −1</div><div class="val">${compacto(t.qtd_ano1)}</div><div class="sub">un. · ${compacto(t.valor_ano1, true)}</div></div>
        <div><div class="rot">Vende · até ${dBR(st.meta.data_corte)}</div><div class="val">${compacto(t.qtd)}</div><div class="sub">un. · ${compacto(t.valor, true)}</div></div>
        <div><div class="rot">Venderá · até ${dBR(p.ate)}</div><div class="val">${p.dias_projetados ? compacto(t.qtd_proj - t.qtd) : '—'}</div><div class="sub">${p.dias_projetados ? 'un. · ' + compacto(t.valor_proj - t.valor, true) : 'período encerrado'}</div></div>
        <div class="destaque"><div class="rot">Fechamento projetado</div><div class="val">${compacto(t.qtd_proj)}</div><div class="sub">un. · ${compacto(t.valor_proj, true)} · ${f.share_valor == null ? '' : N1.format(f.share_valor) + '% da venda de produtos'}</div></div>
      </div>
      <div class="slide-grade"><ul class="bullets">${narrativa(f, p).map((x) => `<li>${x}</li>`).join('')}</ul>
        <div><div class="grafico" id="gApr${f.chave}" style="height:300px"></div></div></div></section>`;
    // ---------- produto a produto
    const corteMin = Math.max(50, (t.qtd_proj || 0) * 0.005);          // itens com menos de 0,5% do volume viram nota
    const its = f.itens.filter((x) => Math.max(x.qtd_proj || 0, x.qtd_ano1 || 0) >= corteMin);
    const escala = Math.max(1, ...its.map((x) => Math.max(x.qtd_proj || 0, x.qtd_ano1 || 0)));
    const fora = f.itens.length - its.length;
    html += `<section class="slide fam-${k}"><span class="slide-faixa"></span>
      <div class="slide-cab">${logoCerveja(f.chave, f.nome)}<div><div class="kicker">${f.nome} · produto a produto</div>
        <h2 class="manchete">O que cada produto vendeu, vende e venderá</h2></div></div>
      <div class="leg-barras"><span><i class="barra-leg" style="background:var(--fam)"></i>vende (realizado)</span>
        <span><i style="background:repeating-linear-gradient(135deg,var(--fam) 0 4px,color-mix(in srgb,var(--fam) 35%,var(--card)) 4px 8px)"></i>venderá (projeção)</span>
        <span><i style="background:var(--muted);opacity:.55"></i>vendeu (ano −1)</span><span>· barras na mesma escala</span></div>
      <div class="itens-grade">${its.map((x) => cardItem(x, escala, p)).join('')}</div>
      ${fora ? `<p class="nota">${fora} item(ns) com volume muito pequeno (menos de ${int(corteMin)} un.) ficaram só na tabela abaixo.</p>` : ''}
      <h2 style="font-size:16px;margin:26px 0 8px">Por marca</h2>
      <div class="tabela-wrap"><table class="tabela" id="tAprIm${f.chave}"></table></div>
      ${blocoJanela(f, p, d.janela)}</section>`;
  }
  // ---------- comparativo
  html += `<section class="slide"><div class="kicker">Comparativo</div><h2 class="manchete">Amstel × Praya por marca e por produto</h2>
    <div class="slide-grade"><div class="grafico" id="gAprMarcas" style="height:340px"></div>
    <div class="grafico" id="gAprFmt" style="height:340px"></div></div>
    <p class="nota">Projeção = realizado até ${dBR(st.meta.data_corte)} + previsão Prophet até ${dBR(p.ate)}. Unidades pelo de-para Amstel/Praya: baldes desmembrados (balde de 600 ml soma em 600 ml, de long neck em long neck) e, nos combos com comida, só a bebida entra no valor. Chopp liberado do Buteco fora da análise.</p></section>`;
  el.innerHTML = html;
  $$('.itens-grade', el).forEach((g) => { ajustarItens(g); roItens.observe(g); });
  for (const f of d.familias) {
    graficoSemanal('gApr' + f.chave, f, corFam(f.chave));
    tabela($('#tAprIm' + f.chave), f.itens_marca, [
      { k: 'marca', t: 'Marca', esq: true, f: (v) => `<span class="marca-ponto" style="background:${corMarca(v)}"></span>${esc(nomeMarca(v))}` },
      { k: 'item', t: 'Produto', esq: true, f: (v, r) => comDica(`<b>${esc(v)}</b>`, r) },
      { k: 'qtd_ano1', t: 'Vendeu (ano −1)', f: int }, { k: 'qtd', t: 'Vende (atual)', f: int },
      { k: 'qtd_rest', t: 'Venderá', f: (v) => (p.dias_projetados ? int(v) : '—') }, { k: 'qtd_proj', t: 'Fechamento', f: (v) => `<b>${int(v)}</b>` },
      { k: 'cresc_qtd', t: 'Vs ano −1', f: (v) => (v == null ? '<span class="muted">novo</span>' : delta(v)) },
      { k: 'valor_proj', t: 'Valor proj.', f: brl }, { k: 'primeira_venda', t: '1ª venda', f: (v) => (v ? dBR(v) : '—') },
    ], 'qtd_proj');
    tabela($('#tAprJn' + f.chave), linhasJanela(f, p), [
      { k: 'marca', t: 'Marca', esq: true, f: (v) => `<span class="marca-ponto" style="background:${corMarca(v)}"></span>${esc(nomeMarca(v))}` },
      { k: 'item', t: 'Produto', esq: true, f: (v, r) => comDica(`<b>${esc(v)}</b>`, r) },
      { k: 'filtrado', t: 'Período filtrado', f: int }, { k: 'janela', t: d.janela.nome, f: (v) => `<b>${int(v)}</b>` },
      { k: 'var', t: 'Variação', f: (v) => (v == null ? '<span class="muted">—</span>' : delta(v)) },
      { k: 'dia_f', t: 'Média/dia filtrado', f: (v) => N1.format(v) }, { k: 'dia_j', t: 'Média/dia 2027', f: (v) => N1.format(v) },
      { k: 'var_dia', t: 'Variação por dia', f: (v) => (v == null ? '<span class="muted">—</span>' : delta(v)) },
    ], 'janela');
  }
  const marcasTodas = [...new Set(d.familias.flatMap((f) => f.marcas.map((m) => m.marca)))];
  const g = grafico('gAprMarcas');
  g.setOption({
    ...baseEixos(), grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
    xAxis: eixoCat(marcasTodas.map(nomeMarca)), yAxis: eixoValor((v) => compacto(v)),
    tooltip: { ...baseEixos().tooltip, axisPointer: { type: 'shadow' } },
    series: d.familias.map((f) => ({ name: f.nome + ' (proj. un.)', type: 'bar', barWidth: 16, itemStyle: { color: corFam(f.chave), borderRadius: [4, 4, 0, 0] },
      data: marcasTodas.map((m) => (f.marcas.find((x) => x.marca === m) || {}).qtd_proj || 0) })),
    legend: { ...baseEixos().legend, itemHeight: 8 },
  }, true);
  const fmts = [...new Set(d.familias.flatMap((f) => f.itens.map((x) => x.item)))];
  grafico('gAprFmt').setOption({
    ...baseEixos(), grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
    xAxis: eixoCat(fmts), yAxis: eixoValor((v) => compacto(v)),
    tooltip: { ...baseEixos().tooltip, axisPointer: { type: 'shadow' } },
    series: d.familias.map((f) => ({ name: f.nome + ' por produto', type: 'bar', barWidth: 16, itemStyle: { color: corFam(f.chave), borderRadius: [4, 4, 0, 0] },
      data: fmts.map((x) => (f.itens.find((y) => y.item === x) || {}).qtd_proj || 0) })),
    legend: { ...baseEixos().legend, itemHeight: 8 },
  }, true);
}

/** Excel da Apresentação: uma planilha por visão da página (mesmos dados e filtros da tela). */
function exportarApres() {
  const d = st.dados['/api/apresentacao'];
  if (!d) return;
  const p = d.periodo, jan = d.janela, fams = d.familias, proj = p.dias_projetados > 0;
  const marcasF = st.f.marcas.length ? st.f.marcas.map(nomeMarca).join(', ') : 'Todas as marcas';
  const porFam = (fn) => fams.flatMap((f) => fn(f).map((r) => ({ cerveja: f.nome, ...r })));
  const cCerv = { t: 'Cerveja', k: 'cerveja' }, cMarca = { t: 'Marca', v: (r) => nomeMarca(r.marca) };
  const abas = [];
  abas.push({ nome: 'Filtros', titulo: 'Forecast Grupo Impettus · Apresentação Amstel & Praya', cols: [{ t: 'Campo', k: 'a', w: 34 }, { t: 'Valor', k: 'b', w: 60 }], linhas: [
    { a: 'Período filtrado', b: `${dBR(p.de)} a ${dBR(p.ate)} (${p.dias} dias)` },
    { a: 'Dias realizados / projetados', b: `${p.dias_realizados} / ${p.dias_projetados}` },
    { a: 'Comparação (ano −1)', b: p.tem_ano1 ? `${dBR(p.ano1_de)} a ${dBR(p.ano1_ate)}` : 'sem histórico' },
    { a: 'Marcas', b: marcasF },
    { a: 'Dados até', b: dBR(st.meta.data_corte) },
    { a: 'Projeção', b: st.meta.modelo.biblioteca },
    { a: 'Janela de comparação', b: jan.nome },
    { a: 'Unidades', b: 'De-para Amstel/Praya: baldes desmembrados, growler = 2 canecas, combos com comida só com a bebida no valor; chopp liberado do Buteco e Amstel Vibes fora.' },
    { a: 'Gerado em', b: new Date().toLocaleString('pt-BR') },
  ] });
  abas.push({ nome: 'Resumo', cols: [cCerv,
    { t: 'Vendeu ano −1 (un.)', k: 'qtd_ano1', fmt: 'int' }, { t: 'Vendeu ano −1 (R$)', k: 'valor_ano1', fmt: 'brl' },
    { t: `Vende até ${dBR(st.meta.data_corte)} (un.)`, k: 'qtd', fmt: 'int' }, { t: 'Vende (R$)', k: 'valor', fmt: 'brl' },
    { t: `Venderá até ${dBR(p.ate)} (un.)`, v: (r) => proj ? r.qtd_proj - r.qtd : null, fmt: 'int' }, { t: 'Venderá (R$)', v: (r) => proj ? r.valor_proj - r.valor : null, fmt: 'brl' },
    { t: 'Fechamento projetado (un.)', k: 'qtd_proj', fmt: 'int' }, { t: 'Fechamento projetado (R$)', k: 'valor_proj', fmt: 'brl' },
    { t: 'Vs ano −1 un. (%)', k: 'cresc_qtd', fmt: 'pct' }, { t: 'Vs ano −1 R$ (%)', k: 'cresc_valor', fmt: 'pct' },
    { t: '% da venda de produtos', k: 'share', fmt: 'dec' }, { t: 'Itens', k: 'n_itens', fmt: 'int' }, { t: 'Produtos do PDV', k: 'n_produtos', fmt: 'int' },
    { t: '1ª venda', k: 'primeira_venda', fmt: 'data' }],
    linhas: fams.map((f) => ({ cerveja: f.nome, ...f.total, share: f.share_valor })) });
  abas.push({ nome: 'Evolução semanal', cols: [cCerv, { t: 'Semana (início)', k: 'semana', fmt: 'data' }, { t: 'Tipo', k: 'tipo' },
    { t: 'Realizado (un.)', k: 'real', fmt: 'int' }, { t: 'Projeção (un.)', k: 'prev', fmt: 'int' }, { t: 'Total (un.)', v: (r) => r.real + r.prev, fmt: 'int' }, { t: 'Ano −1 (un.)', k: 'ano1', fmt: 'int' }],
    linhas: porFam((f) => f.semanas.map((s, i) => ({ semana: s, tipo: f.semana_futura[i] ? (f.evolucao.real[i] ? 'Realizado + projeção' : 'Projeção') : 'Realizado',
      real: f.evolucao.real[i] || 0, prev: f.evolucao.prev[i] || 0, ano1: f.evolucao.ano1[i] }))) });
  const colsItem = [
    { t: 'Vendeu ano −1 (un.)', k: 'qtd_ano1', fmt: 'int' }, { t: 'Vende atual (un.)', k: 'qtd', fmt: 'int' },
    { t: 'Venderá (un.)', v: (r) => proj ? r.qtd_rest : null, fmt: 'int' }, { t: 'Fechamento (un.)', k: 'qtd_proj', fmt: 'int' },
    { t: 'Vs ano −1 un. (%)', k: 'cresc_qtd', fmt: 'pct' },
    { t: 'Valor ano −1 (R$)', k: 'valor_ano1', fmt: 'brl' }, { t: 'Valor atual (R$)', k: 'valor', fmt: 'brl' },
    { t: 'Valor venderá (R$)', v: (r) => proj ? r.valor_rest : null, fmt: 'brl' }, { t: 'Valor projetado (R$)', k: 'valor_proj', fmt: 'brl' },
    { t: 'Vs ano −1 R$ (%)', k: 'cresc_valor', fmt: 'pct' }, { t: 'Preço médio (R$)', k: 'preco_medio', fmt: 'brl' },
    { t: 'Produtos do PDV', k: 'n_produtos', fmt: 'int' }, { t: '1ª venda', k: 'primeira_venda', fmt: 'data' }];
  abas.push({ nome: 'Produto a produto', cols: [cCerv, { t: 'Produto', k: 'item' }, ...colsItem, { t: 'Marcas', v: (r) => (r.marcas || []).map(nomeMarca).join(', ') }],
    linhas: porFam((f) => f.itens) });
  abas.push({ nome: 'Por marca', cols: [cCerv, cMarca, { t: 'Produto', k: 'item' }, ...colsItem,
    { t: 'Lojas com venda', v: (r) => (r.lojas || []).filter((l) => l.qtd_proj > 0).length, fmt: 'int' }],
    linhas: porFam((f) => [...f.itens_marca].sort((a, b) => (b.qtd_proj || 0) - (a.qtd_proj || 0))) });
  abas.push({ nome: 'Lojas por produto', cols: [cCerv, cMarca, { t: 'Produto', k: 'item' }, { t: 'Loja', k: 'loja' },
    { t: 'Fechamento (un.)', k: 'qtd_proj', fmt: 'int' }, { t: 'Ano −1 (un.)', k: 'qtd_ano1', fmt: 'int' }, { t: '% do produto na marca', k: 'part', fmt: 'dec' }],
    linhas: porFam((f) => f.itens_marca.flatMap((r) => { const tot = (r.lojas || []).reduce((a, l) => a + (l.qtd_proj || 0), 0);
      return (r.lojas || []).filter((l) => l.qtd_proj || l.qtd_ano1).map((l) => ({ marca: r.marca, item: r.item, ...l, part: tot ? l.qtd_proj / tot * 100 : null })); })) });
  // período filtrado × janela 2027, só quantidade (mesma conta do bloco da tela)
  abas.push({ nome: 'Filtrado x 2027 (itens)', cols: [cCerv, { t: 'Produto', k: 'item' },
    { t: 'Filtrado: vendidas (un.)', k: 'qtd', fmt: 'int' }, { t: 'Filtrado: a vender (un.)', v: (r) => Math.max(0, r.qtd_proj - r.qtd), fmt: 'int' },
    { t: `Período filtrado ${dBR(p.de)}–${dBR(p.ate)} (un.)`, k: 'qtd_proj', fmt: 'int' }, { t: `${jan.nome} projeção (un.)`, k: 'jan', fmt: 'int' },
    { t: 'Variação (un.)', v: (r) => r.jan - r.qtd_proj, fmt: 'int' }, { t: 'Variação (%)', v: (r) => r.qtd_proj ? (r.jan / r.qtd_proj - 1) * 100 : null, fmt: 'pct' },
    { t: 'Média/dia filtrado', v: (r) => r.qtd_proj / p.dias, fmt: 'dec' }, { t: 'Média/dia 2027', v: (r) => r.jan / r.dias_j, fmt: 'dec' },
    { t: 'Variação por dia (%)', v: (r) => r.qtd_proj ? ((r.jan / r.dias_j) / (r.qtd_proj / p.dias) - 1) * 100 : null, fmt: 'pct' }],
    linhas: porFam((f) => { const jIt = Object.fromEntries(f.janela.itens.map((x) => [x.item, x.qtd_proj || 0]));
      const nomes = [...new Set([...f.itens.map((x) => x.item), ...f.janela.itens.map((x) => x.item)])];
      return nomes.map((n) => { const x = f.itens.find((y) => y.item === n) || { item: n, qtd: 0, qtd_proj: 0 };
        return { item: n, qtd: x.qtd || 0, qtd_proj: x.qtd_proj || 0, jan: jIt[n] || 0, dias_j: f.janela.dias }; })
        .filter((x) => x.qtd_proj || x.jan).sort((a, b) => Math.max(b.qtd_proj, b.jan) - Math.max(a.qtd_proj, a.jan)); }) });
  abas.push({ nome: 'Filtrado x 2027 (por marca)', cols: [cCerv, cMarca, { t: 'Produto', k: 'item' },
    { t: 'Período filtrado (un.)', k: 'filtrado', fmt: 'int' }, { t: `${jan.nome} (un.)`, k: 'janela', fmt: 'int' },
    { t: 'Variação (%)', k: 'var', fmt: 'pct' }, { t: 'Média/dia filtrado', k: 'dia_f', fmt: 'dec' }, { t: 'Média/dia 2027', k: 'dia_j', fmt: 'dec' },
    { t: 'Variação por dia (%)', k: 'var_dia', fmt: 'pct' }],
    linhas: porFam((f) => linhasJanela(f, p).sort((a, b) => b.janela - a.janela)) });
  abas.push({ nome: 'Comparativo por marca', cols: [cCerv, cMarca, { t: 'Fechamento (un.)', k: 'qtd_proj', fmt: 'int' }, { t: 'Ano −1 (un.)', k: 'qtd_ano1', fmt: 'int' },
    { t: 'Valor projetado (R$)', k: 'valor_proj', fmt: 'brl' }, { t: 'Valor ano −1 (R$)', k: 'valor_ano1', fmt: 'brl' }, { t: 'Vs ano −1 (%)', k: 'cresc', fmt: 'pct' }],
    linhas: porFam((f) => f.marcas) });
  const fmts = [...new Set(fams.flatMap((f) => f.itens.map((x) => x.item)))];
  abas.push({ nome: 'Comparativo por produto', cols: [{ t: 'Produto', k: 'item' },
    ...fams.map((f) => ({ t: `${f.nome} fechamento (un.)`, v: (r) => r[f.chave] || 0, fmt: 'int' })), { t: 'Total (un.)', v: (r) => fams.reduce((a, f) => a + (r[f.chave] || 0), 0), fmt: 'int' }],
    linhas: fmts.map((x) => ({ item: x, ...Object.fromEntries(fams.map((f) => [f.chave, (f.itens.find((y) => y.item === x) || {}).qtd_proj || 0])) })) });
  abas.push({ nome: 'Lojas', cols: [cCerv, { t: 'Loja', k: 'loja' }, cMarca, { t: 'Fechamento (un.)', k: 'qtd_proj', fmt: 'int' }, { t: 'Ano −1 (un.)', k: 'qtd_ano1', fmt: 'int' },
    { t: 'Adicional (un.)', k: 'adic', fmt: 'int' }, { t: 'Vs ano −1 (%)', k: 'cresc', fmt: 'pct' }, { t: 'Valor projetado (R$)', k: 'valor_proj', fmt: 'brl' }],
    linhas: porFam((f) => f.lojas) });
  window.XLSX_MIN.baixar(`apresentacao_amstel_praya_${p.de}_a_${p.ate}.xlsx`, abas);
}

// ------------------------------------------------------------------ abas, tema, sidebar
function trocarAba(aba) {
  st.aba = aba;
  $$('.aba').forEach((b) => b.classList.toggle('ativa', b.dataset.aba === aba));
  $$('.painel').forEach((p) => (p.hidden = p.id !== 'aba-' + aba));
  // filtros que não valem na aba ficam esmaecidos
  const so = aba === 'apres';
  for (const id of ['#fLoja', '#fProduto', '#fCupMin']) $(id).closest('.filtro').style.opacity = so ? 0.4 : 1;
  $('#fCupMin').closest('.filtro').style.opacity = (so || aba === 'foco' || aba === 'produtos') ? 0.4 : 1;
  $('#fCupMin').closest('.filtro').title = aba === 'geral' ? '' : 'O valor do cupom só se aplica aos indicadores da Visão geral';
  carregarAba();
  setTimeout(() => Object.values(st.graficos).forEach((g) => !g.isDisposed() && g.resize()), 50);
}

let _dica;
document.addEventListener('mouseover', (e) => {
  const el = e.target.closest('[data-dica]');
  if (!el) { if (_dica) _dica.hidden = true; return; }
  if (!_dica) { _dica = document.createElement('div'); _dica.className = 'tooltip-spark dica'; document.body.appendChild(_dica); }
  _dica.innerHTML = el.dataset.dica; _dica.hidden = false;
  const r = el.getBoundingClientRect(), w = _dica.offsetWidth, h = _dica.offsetHeight;
  _dica.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left)) + 'px';
  _dica.style.top = (r.bottom + h + 12 > innerHeight ? r.top - h - 6 : r.bottom + 6) + 'px';
});
addEventListener('scroll', () => { if (_dica) _dica.hidden = true; }, true);
async function iniciar() {
  aplicarTema();
  $$('.aba').forEach((b) => b.addEventListener('click', () => trocarAba(b.dataset.aba)));
  $('#segMetrica').addEventListener('click', (e) => { const b = e.target.closest('button'); if (!b) return; st.metrica = b.dataset.m; $$('#segMetrica button').forEach((x) => x.classList.toggle('ativo', x === b)); desenharSerieGeral(); });
  $('#btnTema').addEventListener('click', () => { st.tema = st.tema === 'dark' ? 'light' : 'dark'; try { localStorage.setItem('fc_tema', st.tema); } catch (e) {} aplicarTema(); carregarAba(); });
  const alternaSb = () => { const o = document.documentElement.classList.toggle('sb-oculta'); try { localStorage.setItem('fc_sidebar', o ? '0' : '1'); } catch (e) {} setTimeout(() => Object.values(st.graficos).forEach((g) => !g.isDisposed() && g.resize()), 280); };
  $('#btnAbrirSb').addEventListener('click', alternaSb); $('#btnFecharSb').addEventListener('click', alternaSb);
  if (innerWidth < 860) document.documentElement.classList.add('sb-oculta');
  $('#btnSair').addEventListener('click', async () => { await fetch('/api/logout', { method: 'POST' }); location.replace('/login'); });
  $('#buscaProd').addEventListener('input', desenharTabelaProd);
  $('#btnCsv').addEventListener('click', csv);
  $('#btnExcelApres').addEventListener('click', exportarApres);
  $('#btnTelaCheia').addEventListener('click', () => { const el = $('#apresConteudo'); document.fullscreenElement ? document.exitFullscreen() : el.requestFullscreen && el.requestFullscreen(); });
  document.addEventListener('fullscreenchange', () => setTimeout(() => Object.values(st.graficos).forEach((g) => !g.isDisposed() && g.resize()), 100));

  st.meta = await api('/api/meta');
  const m = st.meta.modelo;
  $('#atualizado').innerHTML = `Dados até <b>${dBR(st.meta.data_corte)}</b><br>atualizado ${dBR(st.meta.atualizado_em.slice(0, 10))} ${st.meta.atualizado_em.slice(11)}`;
  $('#sbModelo').innerHTML = `<b>Modelo de projeção</b><br>${esc(m.biblioteca)}.<br>${m.lojas_prophet} lojas e ${int(m.produtos_prophet)} produtos com Prophet; ${m.lojas_media} lojas novas e ${int(m.produtos_media)} produtos de baixo giro pela média semanal recente.<br>Horizonte até ${dBR(m.horizonte_ate)}.`;
  montarFiltros();
  padraoPeriodo(false);
  carregarAba();
}
iniciar().catch((e) => { if (e.message !== 'login') { console.error(e); $('#periodo').textContent = 'Erro ao carregar: ' + e.message; } });
})();
