'use strict';

const state = {
  tags: [],
  latest: {},
  history: {},        // tagId -> [{ts, value}]
  status: null,
  selectedChartTags: new Set(),
  chartWindow: 300,
  chartPaused: false,
  ws: null,
  historyTagId: null,
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const fmt = (v, d = 2) => {
  if (v === null || v === undefined) return '--';
  if (typeof v === 'number') return v.toFixed(d);
  return String(v);
};
const timeStr = (ts) => new Date(ts * 1000).toLocaleTimeString('zh-CN', { hour12: false });

function toast(msg, ms = 2600) {
  const el = $('#toast');
  el.textContent = msg;
  el.classList.add('show');
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove('show'), ms);
}

async function api(url, options = {}) {
  const opts = { ...options };
  if (opts.body && typeof opts.body !== 'string') {
    opts.headers = { 'Content-Type': 'application/json', ...(opts.headers || {}) };
    opts.body = JSON.stringify(opts.body);
  }
  const res = await fetch(url, opts);
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    try { msg = (await res.json()).detail || msg; } catch (_) {}
    throw new Error(msg);
  }
  const ct = res.headers.get('content-type') || '';
  return ct.includes('json') ? res.json() : res.text();
}

// ---------------- 标签页 ----------------
$$('.tab').forEach((tab) => tab.addEventListener('click', () => {
  $$('.tab').forEach((t) => t.classList.toggle('active', t === tab));
  $$('.tab-panel').forEach((p) => p.classList.toggle('active', p.id === `tab-${tab.dataset.tab}`));
  if (tab.dataset.tab === 'history') loadLogs();
  if (tab.dataset.tab === 'settings') loadConnection();
}));

// ---------------- 连接状态 ----------------
function renderStatus(s) {
  if (!s) return;
  state.status = s;
  const dot = $('#status-dot');
  dot.className = `status-dot ${s.state}`;
  const labels = { connected: '已连接', connecting: '连接中', error: '连接异常', disconnected: '未连接' };
  $('#status-text').textContent = s.message || labels[s.state] || s.state;
  $('#status-endpoint').textContent = s.endpoint || '';
  $('#btn-connect').disabled = s.state === 'connected' || s.state === 'connecting';
  $('#btn-disconnect').disabled = s.state === 'disconnected';
}

$('#btn-connect').addEventListener('click', async () => {
  try { await api('/api/connection/connect', { method: 'POST' }); toast('正在连接服务器…'); }
  catch (e) { toast(`连接失败: ${e.message}`); }
});
$('#btn-disconnect').addEventListener('click', async () => {
  try { await api('/api/connection/disconnect', { method: 'POST' }); toast('已断开'); }
  catch (e) { toast(e.message); }
});

// ---------------- WebSocket ----------------
function connectWS() {
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${proto}//${location.host}/ws`);
  state.ws = ws;
  ws.onmessage = (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch (_) { return; }
    if (msg.type === 'status') renderStatus(msg.data);
    else if (msg.type === 'snapshot') {
      state.latest = msg.data || {};
      Object.keys(state.latest).forEach((id) => appendHistory(id, state.latest[id]));
      renderAll();
    } else if (msg.type === 'point') {
      state.latest[msg.data.id] = msg.data;
      appendHistory(msg.data.id, msg.data);
      renderLiveTable();
      renderSummary();
      if (!state.chartPaused && state.selectedChartTags.has(msg.data.id)) drawChart();
    }
  };
  ws.onclose = () => setTimeout(connectWS, 2000);
  ws.onerror = () => ws.close();
}

function appendHistory(id, point) {
  if (typeof point.value !== 'number') return;
  const arr = state.history[id] || (state.history[id] = []);
  arr.push({ ts: point.ts, value: point.value });
  const cutoff = Date.now() / 1000 - 1200;
  while (arr.length && arr[0].ts < cutoff) arr.shift();
}

// ---------------- 渲染 ----------------
function renderAll() { renderSummary(); renderLiveTable(); renderChartSelector(); renderTagsTable(); drawChart(); }

const SUMMARY_IDS = ['spindle_speed', 'spindle_load', 'spindle_power', 'axis_x_pos', 'axis_y_pos', 'axis_z_pos', 'feed_rate', 'tool_no'];
function tagById(id) { return state.tags.find((t) => t.id === id); }

function renderSummary() {
  const el = $('#summary-cards');
  let ids = SUMMARY_IDS.filter((id) => state.latest[id]);
  if (ids.length < 4) ids = Object.keys(state.latest).slice(0, 8);
  el.innerHTML = ids.map((id) => {
    const p = state.latest[id]; if (!p) return '';
    const val = typeof p.value === 'number' ? fmt(p.value, (tagById(id)?.decimals ?? 2)) : (p.value ?? '--');
    const progress = id === 'spindle_load' || id.endsWith('_load')
      ? `<div class="card-bar"><div class="card-bar-fill" style="width:${Math.min(100, Math.max(0, Number(p.value) || 0))}%;background:${p.value > 85 ? '#dc2626' : '#2563eb'}"></div></div>` : '';
    return `<div class="card">
      <div class="card-label">${p.name}</div>
      <div class="card-value">${val}<span class="card-unit">${p.unit || ''}</span></div>
      ${progress}</div>`;
  }).join('') || '<div class="card muted">等待数据采集…</div>';
}

function renderLiveTable() {
  const tbody = $('#live-table tbody');
  const tags = state.tags.filter((t) => t.enabled);
  tbody.innerHTML = tags.map((t) => {
    const p = state.latest[t.id];
    const val = p ? (typeof p.value === 'number' ? fmt(p.value, t.decimals) : (p.value ?? '--')) : '--';
    const q = p?.quality || 'bad';
    return `<tr><td>${t.name}</td><td>${t.group}</td>
      <td class="value-cell" style="color:${p ? '#1e293b' : '#94a3b8'}">${val}</td>
      <td>${t.unit}</td><td><span class="badge ${q === 'good' ? 'good' : 'bad'}">${q === 'good' ? '正常' : '异常'}</span></td>
      <td class="muted">${p ? timeStr(p.ts) : '--'}</td></tr>`;
  }).join('');
  $('#point-count').textContent = `${tags.length} 个启用点位`;
}

function renderChartSelector() {
  const el = $('#chart-selector');
  const numericTags = state.tags.filter((t) => t.enabled);
  if (state.selectedChartTags.size === 0) {
    ['spindle_speed', 'spindle_load', 'axis_x_pos'].forEach((id) => {
      if (numericTags.some((t) => t.id === id)) state.selectedChartTags.add(id);
    });
    if (state.selectedChartTags.size === 0 && numericTags.length) state.selectedChartTags.add(numericTags[0].id);
  }
  el.innerHTML = numericTags.map((t) =>
    `<div class="chart-chip ${state.selectedChartTags.has(t.id) ? 'active' : ''}" data-id="${t.id}">
       <span class="chip-dot" style="background:${t.color}"></span>${t.name}</div>`).join('');
  $$('.chart-chip').forEach((chip) => chip.addEventListener('click', () => {
    const id = chip.dataset.id;
    if (state.selectedChartTags.has(id)) state.selectedChartTags.delete(id);
    else state.selectedChartTags.add(id);
    renderChartSelector(); drawChart();
  }));
}

function setupCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const rect = canvas.getBoundingClientRect();
  if (canvas.width !== Math.round(rect.width * dpr) || canvas.height !== Math.round(rect.height * dpr)) {
    canvas.width = Math.round(rect.width * dpr);
    canvas.height = Math.round(rect.height * dpr);
  }
  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  return { ctx, w: rect.width, h: rect.height };
}

function drawLines(canvas, series, windowSec, legendEl) {
  const { ctx, w, h } = setupCanvas(canvas);
  ctx.clearRect(0, 0, w, h);
  const padL = 52, padR = 12, padT = 12, padB = 26;
  const cw = w - padL - padR, ch = h - padT - padB;
  const now = Date.now() / 1000;
  const tMin = now - windowSec, tMax = now;

  // 网格与坐标轴
  ctx.strokeStyle = '#e2e8f0'; ctx.fillStyle = '#94a3b8'; ctx.lineWidth = 1;
  ctx.font = '11px sans-serif'; ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  for (let i = 0; i <= 4; i++) {
    const y = padT + (ch / 4) * i;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y); ctx.stroke();
  }
  ctx.textAlign = 'center'; ctx.textBaseline = 'top';
  for (let i = 0; i <= 5; i++) {
    const x = padL + (cw / 5) * i;
    ctx.beginPath(); ctx.moveTo(x, padT); ctx.lineTo(x, padT + ch); ctx.stroke();
    ctx.fillText(timeStr(tMin + (windowSec / 5) * i), x, padT + ch + 6);
  }

  const active = series.filter((s) => s.points.length > 1);
  let vMin = Infinity, vMax = -Infinity;
  active.forEach((s) => s.points.forEach((p) => {
    if (p.ts >= tMin) { vMin = Math.min(vMin, p.value); vMax = Math.max(vMax, p.value); }
  }));
  if (!isFinite(vMin)) { vMin = 0; vMax = 1; }
  if (vMax - vMin < 1e-9) { const m = Math.abs(vMax) || 1; vMin -= m * 0.1; vMax += m * 0.1; }
  const range = vMax - vMin;

  ctx.textAlign = 'right'; ctx.textBaseline = 'middle'; ctx.fillStyle = '#94a3b8';
  for (let i = 0; i <= 4; i++) {
    const val = vMax - (range / 4) * i;
    ctx.fillText(Number(val.toFixed(2)).toString(), padL - 8, padT + (ch / 4) * i);
  }

  active.forEach((s) => {
    ctx.strokeStyle = s.color; ctx.lineWidth = 1.8; ctx.beginPath();
    let started = false;
    s.points.forEach((p) => {
      if (p.ts < tMin) return;
      const x = padL + ((p.ts - tMin) / windowSec) * cw;
      const y = padT + ((vMax - p.value) / range) * ch;
      if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
    });
    ctx.stroke();
  });

  if (legendEl) {
    legendEl.innerHTML = active.map((s) => {
      const last = s.points[s.points.length - 1];
      return `<div><span style="color:${s.color}">●</span> ${s.name} ${last ? fmt(last.value, 1) : ''}</div>`;
    }).join('');
  }
}

function drawChart() {
  const series = Array.from(state.selectedChartTags).map((id) => {
    const t = tagById(id);
    return { name: t?.name || id, color: t?.color || '#2563eb', points: state.history[id] || [] };
  });
  drawLines($('#chart'), series, state.chartWindow, $('#chart-legend'));
}

$('#chart-window').addEventListener('change', (e) => { state.chartWindow = Number(e.target.value); drawChart(); });
$('#pause-chart').addEventListener('change', (e) => { state.chartPaused = e.target.checked; });
setInterval(() => { if (!state.chartPaused) drawChart(); }, 5000);
window.addEventListener('resize', () => { drawChart(); if ($('#tab-history').classList.contains('active')) drawHistoryChart(); });

// ---------------- 点位配置 ----------------
function renderTagsTable() {
  const tbody = $('#tags-table tbody');
  tbody.innerHTML = state.tags.map((t, idx) => `<tr data-idx="${idx}">
    <td><input type="checkbox" class="tag-enabled" ${t.enabled ? 'checked' : ''}></td>
    <td>${t.name}</td><td>${t.group}</td>
    <td><input type="text" class="input-sm tag-nodeid" value="${escapeAttr(t.node_id)}" style="min-width:230px"></td>
    <td>${t.unit}</td>
    <td>${t.scale}</td><td>${t.offset}</td><td>${t.decimals}</td><td>${t.sample_interval}</td>
    <td class="muted">${t.note || ''}</td>
    <td><div class="row-actions">
      <button class="link-btn tag-edit">编辑</button>
      <button class="link-btn danger tag-del">删除</button>
    </div></td></tr>`).join('');

  $$('#tags-table .tag-enabled').forEach((el) => el.addEventListener('change', async () => {
    const t = state.tags[Number(el.closest('tr').dataset.idx)];
    try { await api(`/api/tags/${t.id}`, { method: 'PUT', body: { enabled: el.checked } }); t.enabled = el.checked; renderChartSelector(); }
    catch (e) { toast(e.message); el.checked = !el.checked; }
  }));
  $$('#tags-table .tag-nodeid').forEach((el) => el.addEventListener('change', async () => {
    const t = state.tags[Number(el.closest('tr').dataset.idx)];
    try { await api(`/api/tags/${t.id}`, { method: 'PUT', body: { node_id: el.value } }); toast('NodeId 已更新'); }
    catch (e) { toast(e.message); }
  }));
  $$('#tags-table .tag-edit').forEach((el) => el.addEventListener('click', () => openTagModal(state.tags[Number(el.closest('tr').dataset.idx)])));
  $$('#tags-table .tag-del').forEach((el) => el.addEventListener('click', async () => {
    const t = state.tags[Number(el.closest('tr').dataset.idx)];
    if (!confirm(`确定删除点位「${t.name}」？`)) return;
    try { await api(`/api/tags/${t.id}`, { method: 'DELETE' }); state.tags = state.tags.filter((x) => x.id !== t.id); renderAll(); toast('已删除'); }
    catch (e) { toast(e.message); }
  }));
}

function escapeAttr(s) { return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;'); }

function openTagModal(tag) {
  const form = $('#tag-form');
  form.reset();
  const t = tag || { id: '', name: '', group: '自定义', node_id: '', unit: '', scale: 1, offset: 0, decimals: 2, sample_interval: 200, color: '#2563eb', enabled: true, note: '' };
  Object.keys(t).forEach((k) => {
    const el = form.elements[k];
    if (!el) return;
    if (el.type === 'checkbox') el.checked = !!t[k]; else el.value = t[k];
  });
  $('#tag-modal-title').textContent = tag ? '编辑点位' : '新增点位';
  $('#tag-modal').classList.remove('hidden');
}
$('#btn-add-tag').addEventListener('click', () => openTagModal(null));
$('#btn-close-modal').addEventListener('click', () => $('#tag-modal').classList.add('hidden'));
$('#btn-cancel-tag').addEventListener('click', () => $('#tag-modal').classList.add('hidden'));

$('#tag-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const payload = {
    name: fd.get('name'), group: fd.get('group'), node_id: fd.get('node_id'),
    unit: fd.get('unit'), scale: Number(fd.get('scale')), offset: Number(fd.get('offset')),
    decimals: Number(fd.get('decimals')), sample_interval: Number(fd.get('sample_interval')),
    color: fd.get('color'), note: fd.get('note'), enabled: fd.has('enabled'),
  };
  try {
    const id = fd.get('id');
    if (id) {
      const updated = await api(`/api/tags/${id}`, { method: 'PUT', body: payload });
      const i = state.tags.findIndex((t) => t.id === id); state.tags[i] = updated;
    } else {
      const created = await api('/api/tags', { method: 'POST', body: payload });
      state.tags.push(created);
    }
    $('#tag-modal').classList.add('hidden');
    renderAll(); toast('点位已保存');
  } catch (err) { toast(err.message); }
});

$('#btn-import-preset').addEventListener('click', async () => {
  if (!confirm('导入 SINUTRAIN 4.95 点位预设会替换当前所有点位，确定继续？')) return;
  try {
    const r = await api('/api/presets/sinutrain495/apply', { method: 'POST' });
    state.tags = await api('/api/tags');
    state.latest = {}; state.history = {}; state.selectedChartTags.clear();
    renderAll();
    toast(`已导入 ${r.count} 个 SINUTRAIN 4.95 点位，请重新连接服务器`);
  } catch (e) { toast(e.message); }
});

$('#btn-namespace').addEventListener('click', async () => {
  const from = prompt('当前命名空间索引（例如 2）：', '2');
  if (from === null) return;
  const to = prompt('替换为（例如 4）：', '4');
  if (to === null) return;
  try {
    const r = await api('/api/tags/namespace', { method: 'POST', body: { old: Number(from), new: Number(to) } });
    state.tags = await api('/api/tags');
    renderAll(); toast(`已替换 ${r.changed} 个点位`);
  } catch (e) { toast(e.message); }
});

// ---------------- 节点浏览 ----------------
function renderTreeNode(node) {
  const hasChildren = node.children && node.children.length > 0;
  const typeBadge = node.node_class === 'Variable' ? `<span class="tree-type">${node.data_type || ''}</span>` : '';
  const value = node.readable && node.value !== null && typeof node.value !== 'object'
    ? `<span class="tree-value">= ${node.value}</span>` : '';
  const addBtn = node.node_class === 'Variable'
    ? `<span class="tree-add" title="加入采集点位" data-nid="${escapeAttr(node.node_id)}" data-name="${escapeAttr(node.name)}">+ 添加</span>` : '';
  return `<div class="tree-node">
    <div class="tree-row">
      <span class="tree-toggle" data-toggle>${hasChildren ? '▸' : '·'}</span>
      <span class="tree-name">${node.name}</span>${typeBadge}${value}${addBtn}
    </div>
    ${hasChildren ? `<div class="tree-children hidden-inner">${node.children.map(renderTreeNode).join('')}</div>` : ''}
  </div>`;
}

$('#btn-browse').addEventListener('click', doBrowse);
$('#btn-browse-refresh').addEventListener('click', doBrowse);
$('#browse-node-id').addEventListener('keydown', (e) => { if (e.key === 'Enter') doBrowse(); });

async function doBrowse() {
  const root = $('#browse-tree');
  root.innerHTML = '<div class="muted">正在读取地址空间…</div>';
  try {
    const r = await api('/api/browse', { method: 'POST', body: {
      node_id: $('#browse-node-id').value.trim(), max_per_node: 200, max_depth: 3,
    } });
    root.innerHTML = renderTreeNode(r.root);
    $$('.tree-toggle', root).forEach((el) => el.addEventListener('click', () => {
      const children = el.closest('.tree-node').querySelector(':scope > .tree-children');
      if (!children) return;
      children.classList.toggle('hidden-inner');
      el.textContent = children.classList.contains('hidden-inner') ? '▸' : '▾';
    }));
    $$('.tree-add', root).forEach((el) => el.addEventListener('click', () => {
      openTagModal({ id: '', name: el.dataset.name, group: '自定义', node_id: el.dataset.nid,
        unit: '', scale: 1, offset: 0, decimals: 2, sample_interval: 200, color: '#2563eb', enabled: true, note: '' });
    }));
  } catch (e) { root.innerHTML = `<div class="muted">浏览失败：${e.message}</div>`; }
}

// ---------------- 历史数据 ----------------
function loadLogs() {
  api('/api/logs?limit=100').then((logs) => {
    $('#log-list').innerHTML = logs.map((l) =>
      `<div class="log-row"><span class="log-time">${timeStr(l.ts)}</span><span class="log-level ${l.level}">${l.level}</span><span>${l.message}</span></div>`
    ).join('') || '<div class="muted">暂无日志</div>';
  }).catch(() => {});
}

function updateHistoryTagSelect() {
  const sel = $('#history-tag');
  const numericTags = state.tags.filter((t) => t.enabled);
  sel.innerHTML = numericTags.map((t) => `<option value="${t.id}">${t.name}</option>`).join('');
  if (!state.historyTagId || !numericTags.some((t) => t.id === state.historyTagId)) {
    state.historyTagId = numericTags[0]?.id || null;
  }
  if (state.historyTagId) sel.value = state.historyTagId;
}

async function queryHistory() {
  state.historyTagId = $('#history-tag').value;
  if (!state.historyTagId) { toast('没有可查询的点位'); return; }
  const range = $('#history-range').value;
  const params = new URLSearchParams({ tag_ids: state.historyTagId, limit: '5000' });
  if (range !== 'all') params.set('start', String(Date.now() / 1000 - Number(range)));
  try {
    const data = await api(`/api/history?${params}`);
    const points = data[state.historyTagId] || [];
    const t = tagById(state.historyTagId);
    drawLines($('#history-chart'), [{ name: t?.name || '', color: t?.color || '#2563eb', points }],
      range === 'all' ? Math.max(300, points.length ? points[points.length - 1].ts - points[0].ts : 300) : Number(range), null);
    $('#history-table tbody').innerHTML = points.slice(-300).reverse().map((p) =>
      `<tr><td>${new Date(p.ts * 1000).toLocaleString('zh-CN', { hour12: false })}</td>
       <td class="value-cell">${fmt(p.value, t?.decimals ?? 2)}</td>
       <td><span class="badge ${p.quality === 'good' ? 'good' : 'bad'}">${p.quality === 'good' ? '正常' : '异常'}</span></td></tr>`
    ).join('') || '<tr><td colspan="3" class="muted">暂无历史数据</td></tr>';
  } catch (e) { toast(e.message); }
}

function drawHistoryChart() { if ($('#history-tag').value) queryHistory(); }
$('#btn-history-query').addEventListener('click', queryHistory);
$('#history-tag').addEventListener('change', updateHistoryTagSelect);

$('#btn-export').addEventListener('click', async () => {
  const range = $('#history-range').value;
  const body = { tag_ids: state.tags.filter((t) => t.enabled).map((t) => t.id), limit: 20000 };
  if (range !== 'all') body.start = Date.now() / 1000 - Number(range);
  try {
    const blob = await fetch('/api/export', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then((r) => r.blob());
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url; a.download = `cnc_history_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.csv`;
    a.click(); URL.revokeObjectURL(url);
    toast('CSV 已导出');
  } catch (e) { toast(e.message); }
});

$('#btn-clear-history').addEventListener('click', async () => {
  if (!confirm('确定清空全部历史数据？此操作不可撤销。')) return;
  try { await api('/api/history', { method: 'DELETE' }); state.history = {}; toast('历史数据已清空'); loadLogs(); }
  catch (e) { toast(e.message); }
});

// ---------------- 连接设置 ----------------
function loadConnection() {
  api('/api/connection').then((cfg) => {
    const form = $('#conn-form');
    Object.keys(cfg).forEach((k) => {
      const el = form.elements[k];
      if (!el) return;
      if (el.type === 'checkbox') el.checked = !!cfg[k]; else el.value = cfg[k] ?? '';
    });
    $('#auth-fields').classList.toggle('hidden', cfg.auth !== 'username');
  }).catch(() => {});
}

$('#auth-select').addEventListener('change', (e) => {
  $('#auth-fields').classList.toggle('hidden', e.target.value !== 'username');
});

$('#conn-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const fd = new FormData(e.target);
  const cfg = {
    endpoint: fd.get('endpoint'), security_policy: fd.get('security_policy'),
    security_mode: fd.get('security_mode'), auth: fd.get('auth'),
    username: fd.get('username') || '', password: fd.get('password') || '',
    client_cert: fd.get('client_cert') || '', client_key: fd.get('client_key') || '',
    server_cert: fd.get('server_cert') || '', auto_reconnect: fd.has('auto_reconnect'),
    reconnect_interval: Number(fd.get('reconnect_interval')) || 5,
  };
  try { await api('/api/connection', { method: 'PUT', body: cfg }); toast('参数已保存，正在重连'); }
  catch (err) { toast(err.message); }
});

$('#btn-discover').addEventListener('click', async () => {
  const url = $('#conn-form').elements.endpoint.value.trim();
  const box = $('#discover-result');
  box.innerHTML = '<span class="muted">正在发现…</span>';
  try {
    const eps = await api('/api/connection/discover', { method: 'POST', body: { url } });
    box.innerHTML = eps.length ? eps.map((ep, i) =>
      `<div class="discover-item" data-url="${escapeAttr(ep.endpoint_url)}" data-policy="${escapeAttr(ep.security_policy)}" data-mode="${escapeAttr(ep.security_mode)}">
        ${ep.endpoint_url} · ${ep.security_policy} · ${ep.security_mode}</div>`).join('') : '未发现端点';
    $$('.discover-item', box).forEach((el) => el.addEventListener('click', () => {
      $('#conn-form').elements.endpoint.value = el.dataset.url;
      $('#conn-form').elements.security_policy.value = ['None', 'Basic128Rsa15', 'Basic256', 'Basic256Sha256', 'Aes128_Sha256_RsaOaep'].includes(el.dataset.policy) ? el.dataset.policy : 'None';
      $('#conn-form').elements.security_mode.value = el.dataset.mode;
      toast('已填入端点参数，请点击保存');
    }));
  } catch (e) { box.innerHTML = `<span style="color:#dc2626">发现失败：${e.message}</span>`; }
});

// ---------------- 初始化 ----------------
async function init() {
  try {
    state.tags = await api('/api/tags');
    const live = await api('/api/live');
    state.latest = live;
    Object.keys(live).forEach((id) => appendHistory(id, live[id]));
    const status = await api('/api/status');
    renderStatus(status);
    updateHistoryTagSelect();
    renderAll();
  } catch (e) { toast(`初始化失败: ${e.message}`); }
  connectWS();
}
init();
