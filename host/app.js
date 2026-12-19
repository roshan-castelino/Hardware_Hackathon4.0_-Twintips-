'use strict';
// Viewer: draws the board from the Gerbers, lists its test pads, shows a pad's position on hover.
const REACH = 59.5;                 // mm from the turntable centre the probe tips reach (host.py reach_radius)
const CLAMP = [39, 77], LOOSE = 92; // board edges the clamps hold; longest board with loose end supports
const COL = { board: '#1d3a33', copper: '#2c5a4d', pad: '#d2ab55', silk: '#e8ece7', edge: '#8fa8a0' };

const $ = s => document.querySelector(s);
const stage = $('#stage'), cv = $('#view'), ctx = cv.getContext('2d'), tip = $('#tip'), rows = $('#rows');
const off = document.createElement('canvas'), octx = off.getContext('2d');   // the board, redrawn when the view moves
const tmp = document.createElement('canvas'), tctx = tmp.getContext('2d');   // one layer at a time
let B = null, side = 'top', view = null, hover = null, drawn = '', queued = false, drag = null, picks = [];
const PROBE_GAP = 8.6;               // mm: the two probe noses can't come closer (firmware PROBE_GAP_MM)

const mm = v => (v < 0 ? '\u2212' : '') + Math.abs(v).toFixed(2);
const pads = () => (B ? B.pads[side] : []);

async function load(sources) {
  const msg = $('#msg');
  try {
    const files = [];
    for (const f of sources) {
      const buf = await f.arrayBuffer(), u8 = new Uint8Array(buf);
      if (u8[0] === 0x50 && u8[1] === 0x4b) files.push(...await Fab.unzip(buf));
      else files.push({ name: f.name, text: new TextDecoder().decode(u8) });
    }
    B = Fab.board(files);
    B.name = sources[0].name.replace(/\.[^.]*$/, "");
    B.netText = (files.find(f => BoardTest.isNetlist(f)) || {}).text || null;   // IPC-D-356 netlist for the whole-board test
  } catch (e) {
    msg.textContent = e.message; msg.classList.add('error');
    return;
  }
  document.body.classList.add('loaded');
  hover = null; picks = []; showPicks();
  fit(); list();
  dispatchEvent(new CustomEvent('board', { detail: B }));        // train.js trains the model for it
}

function fit() {
  const nav = $('.nav').getBoundingClientRect().bottom - stage.getBoundingClientRect().top, top = Math.max(0, nav) + 12;
  const W = stage.clientWidth, H = stage.clientHeight - top;
  const s = Math.min((W - 80) / B.w, (H - 80) / B.h);
  view = { s, ox: W / 2, oy: top + H / 2 };
  draw();
}

function list() {
  const P = pads(), far = P.reduce((m, p) => Math.max(m, Math.hypot(p.x, p.y)), 0), out = P.filter(p => Math.hypot(p.x, p.y) > REACH).length;
  const a = Math.min(B.w, B.h), b = Math.max(B.w, B.h);
  $('#s-size').textContent = `${B.w.toFixed(2)} \u00d7 ${B.h.toFixed(2)} mm`;
  $('#s-pads').textContent = `${P.length} on the ${side}`;
  $('#s-far').textContent = P.length ? `${far.toFixed(1)} mm` + (out ? `, ${out} out of reach` : '') : '–';
  $('#s-fit').textContent = a < CLAMP[0] ? 'Too small for the clamps'
    : b <= CLAMP[1] ? 'Fits the four clamps'
    : a <= CLAMP[1] && b <= LOOSE ? `Clamp across the ${a.toFixed(1)} mm width, loose clamps at the ends`
    : 'Too large for the turntable';
  $('#frame').textContent = `mm from the board centre, seen from the ${side}`;
  rows.innerHTML = P.map(p => `<tr data-n="${p.n}"${Math.hypot(p.x, p.y) > REACH ? ' class="far"' : ''}>` +
    `<td>${p.n}</td><td>${mm(p.x)}</td><td>${mm(p.y)}</td><td>${p.w.toFixed(1)}\u00d7${p.h.toFixed(1)}</td></tr>`).join('');
  $('#csv').disabled = !P.length;
  BoardTest.rebuild();                   // whole-board test plan for this side
}

function draw() { if (!queued) { queued = true; requestAnimationFrame(paint); } }

function layer(L, colour, m) {
  if (!L) return;
  tctx.setTransform(1, 0, 0, 1, 0, 0); tctx.clearRect(0, 0, tmp.width, tmp.height); tctx.setTransform(...m);
  tctx.fillStyle = tctx.strokeStyle = colour; tctx.lineCap = tctx.lineJoin = 'round';
  for (const b of L.batches) {
    tctx.globalCompositeOperation = b.clear ? 'destination-out' : 'source-over';
    if (b.fill) tctx.fill(b.path);
    else { tctx.lineWidth = Math.max(b.w, 0.7 / view.s); tctx.stroke(b.path); }
  }
  tctx.globalCompositeOperation = 'source-over';
  octx.setTransform(1, 0, 0, 1, 0, 0); octx.drawImage(tmp, 0, 0); octx.setTransform(...m);
}

function paint() {
  queued = false;
  const dpr = devicePixelRatio || 1, W = stage.clientWidth, H = stage.clientHeight;
  for (const c of [cv, off, tmp]) if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
  if (!B) return;
  const { s, ox, oy } = view, k = side === 'top' ? 1 : -1, key = [cv.width, cv.height, s, ox, oy, side].join();
  if (key !== drawn) {                     // board frame: x right, y up, mirrored in x when seen from the bottom
    const m = [k * s * dpr, 0, 0, -s * dpr, dpr * (ox - k * s * B.cx), dpr * (oy + s * B.cy)], t = side[0];
    octx.setTransform(1, 0, 0, 1, 0, 0); octx.clearRect(0, 0, off.width, off.height); octx.setTransform(...m);
    octx.fillStyle = COL.board; octx.fill(B.outline, 'evenodd');
    layer(B.layers[t + 'cu'], COL.copper, m);
    layer(B.layers[t + 'mask'], COL.pad, m);     // an opening in the solder mask shows the pad
    layer(B.layers[t + 'silk'], COL.silk, m);
    octx.globalCompositeOperation = 'destination-out';
    for (const h of B.holes) { octx.beginPath(); octx.arc(h.x, h.y, h.d / 2, 0, 2 * Math.PI); octx.fill(); }
    octx.globalCompositeOperation = 'source-over';
    octx.strokeStyle = COL.edge; octx.lineWidth = 1.2 / s; octx.stroke(B.outline);
    drawn = key;
  }
  ctx.drawImage(off, 0, 0);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.strokeStyle = 'rgba(255,255,255,.4)'; ctx.lineWidth = 1;             // origin of the pad positions
  ctx.beginPath(); ctx.moveTo(ox - 7, oy); ctx.lineTo(ox + 7, oy); ctx.moveTo(ox, oy - 7); ctx.lineTo(ox, oy + 7); ctx.stroke();
  for (const p of pads()) {
    ctx.fillStyle = Math.hypot(p.x, p.y) > REACH ? '#ff8f7d' : 'rgba(22,24,27,.6)';
    ctx.beginPath(); ctx.arc(ox + s * p.x, oy - s * p.y, 1.6, 0, 2 * Math.PI); ctx.fill();
  }
  if (picks.length === 2) {
    ctx.setLineDash([4, 4]); ctx.strokeStyle = '#8ee6cb'; ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(ox + s * picks[0].x, oy - s * picks[0].y); ctx.lineTo(ox + s * picks[1].x, oy - s * picks[1].y); ctx.stroke();
    ctx.setLineDash([]);
  }
  picks.forEach((p, i) => {
    const x = ox + s * p.x, y = oy - s * p.y;
    ctx.fillStyle = '#0e7c66'; ctx.strokeStyle = '#fff'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(x, y, 9, 0, 2 * Math.PI); ctx.fill(); ctx.stroke();
    ctx.fillStyle = '#fff'; ctx.font = '600 11px system-ui, sans-serif'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('AB'[i], x, y + 0.5);
  });
  BoardTest.paint(ctx, view);
  if (hover) {
    const x = ox + s * hover.x, y = oy - s * hover.y, w = Math.max(hover.w * s, 8) + 8, h = Math.max(hover.h * s, 8) + 8;
    ctx.setLineDash([3, 3]); ctx.strokeStyle = 'rgba(255,255,255,.45)';
    ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ox, y); ctx.lineTo(x, y); ctx.stroke(); ctx.setLineDash([]);
    ctx.lineWidth = 2; ctx.strokeStyle = '#fff';
    ctx.beginPath(); ctx.roundRect(x - w / 2, y - h / 2, w, h, 4); ctx.stroke();
    tip.style.left = `${x}px`; tip.style.top = `${y - h / 2}px`;
  }
}

function setHover(p, fromList) {
  if (p === hover) return;
  hover = p;
  rows.querySelector('.on')?.classList.remove('on');
  tip.hidden = !p;
  if (p) {
    const row = rows.children[p.n - 1];
    row.classList.add('on');
    if (!fromList) row.scrollIntoView({ block: 'nearest' });
    tip.innerHTML = `<b>Pad ${p.n}</b>X ${mm(p.x)} &nbsp;Y ${mm(p.y)} mm<span>${p.w.toFixed(2)} \u00d7 ${p.h.toFixed(2)} mm pad, ${Math.hypot(p.x, p.y).toFixed(1)} mm from centre</span>`;
  }
  draw();
}

function padAt(mx, my) {
  const { s, ox, oy } = view, x = (mx - ox) / s, y = (oy - my) / s, slack = 4 / s;
  let best = null, d = Infinity;
  for (const p of pads()) {
    const dx = Math.abs(p.x - x), dy = Math.abs(p.y - y);
    if (dx <= p.w / 2 + slack && dy <= p.h / 2 + slack && dx + dy < d) { best = p; d = dx + dy; }
  }
  return best;
}

// viewer input
stage.addEventListener('wheel', e => {
  if (!B) return;
  e.preventDefault();
  const r = stage.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  const f = Math.min(Math.max(Math.exp(-e.deltaY * 0.0015), 0.5), 2), s = Math.min(Math.max(view.s * f, 1), 400);
  view.ox = mx - (mx - view.ox) * s / view.s; view.oy = my - (my - view.oy) * s / view.s; view.s = s;
  draw();
}, { passive: false });
stage.addEventListener('pointerdown', e => {
  if (!B || e.button) return;
  drag = { x: e.clientX, y: e.clientY, ox: view.ox, oy: view.oy };
  stage.setPointerCapture(e.pointerId); stage.classList.add('dragging');
});
stage.addEventListener('pointermove', e => {
  if (!B) return;
  if (drag) { view.ox = drag.ox + e.clientX - drag.x; view.oy = drag.oy + e.clientY - drag.y; draw(); return; }
  const r = stage.getBoundingClientRect();
  setHover(padAt(e.clientX - r.left, e.clientY - r.top));
});
stage.addEventListener('pointerup', e => {
  const click = drag && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 4;
  drag = null; stage.classList.remove('dragging');
  if (click && Machine.connected) {
    const r = stage.getBoundingClientRect(), p = padAt(e.clientX - r.left, e.clientY - r.top);
    if (p) pick(p);
  }
});
stage.addEventListener('pointerleave', () => { if (!drag) setHover(null); });
stage.addEventListener('dblclick', () => B && fit());
new ResizeObserver(() => B ? draw() : null).observe(stage);

// pad list
rows.addEventListener('mouseover', e => { const tr = e.target.closest('tr'); if (tr) setHover(pads()[tr.dataset.n - 1], true); });
rows.addEventListener('mouseleave', () => setHover(null));
rows.addEventListener('click', e => {
  const tr = e.target.closest('tr'); if (!tr) return;
  const p = pads()[tr.dataset.n - 1], W = stage.clientWidth, H = stage.clientHeight;
  view.ox = W / 2 - view.s * p.x; view.oy = H / 2 + view.s * p.y;
  if (Machine.connected) pick(p);
  draw();
});

// files, side, export
$('#file').addEventListener('change', e => e.target.files.length && load(e.target.files));
addEventListener('dragover', e => { e.preventDefault(); document.body.classList.add('over'); });
addEventListener('dragleave', e => { if (!e.relatedTarget) document.body.classList.remove('over'); });
addEventListener('drop', e => { e.preventDefault(); document.body.classList.remove('over'); if (e.dataTransfer.files.length) load(e.dataTransfer.files); });
const sideBtns = document.querySelectorAll('[aria-label="Board side"] button');
sideBtns.forEach(b => b.addEventListener('click', () => {
  if (BoardTest.running) return;          // the whole-board test runs on one side
  side = b.dataset.side;
  sideBtns.forEach(o => o.setAttribute('aria-pressed', o === b));
  hover = null; tip.hidden = true; picks = []; showPicks(); list(); draw();
}));
$('#csv').addEventListener('click', () => {
  const csv = ['pad,side,x_mm,y_mm,w_mm,h_mm', ...pads().map(p => [p.n, side, p.x.toFixed(3), p.y.toFixed(3), p.w.toFixed(3), p.h.toFixed(3)].join(','))].join('\n');
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([csv + '\n'], { type: 'text/csv' }));
  a.download = `test_pads_${side}.csv`; a.click();
  URL.revokeObjectURL(a.href);
});

// machine: connect over USB, home, pick two pads, move the probes there or measure between them
const fmt = v => v.toFixed(3);
const logEl = $('#log'), result = $('#m-result');

// fine-tune by eye: per-tip nudge in mm (board coordinates, as drawn), sent with every move and measure
let nudge = [{ x: 0, y: 0 }, { x: 0, y: 0 }], which = 0, step = 0.5;
const resetNudge = () => { nudge = [{ x: 0, y: 0 }, { x: 0, y: 0 }]; showNudge(); };
function showNudge() {
  const f = v => (v >= 0 ? '+' : '') + v.toFixed(2);
  $('#tune-val').textContent = nudge.map((n, i) => `${'AB'[i]} ${f(n.x)}, ${f(n.y)} mm`).join('\n');
}

function pick(p) {
  resetNudge();
  const i = picks.indexOf(p);
  if (i >= 0) picks.splice(i, 1);
  else if (picks.length < 2) picks.push(p);
  else picks[1] = p;
  showPicks(); draw();
}

function showPicks() {
  ['a', 'b'].forEach((k, i) => {
    const p = picks[i];
    $(`#pick-${k} span`).textContent = p ? `Pad ${p.n}   ${mm(p.x)}, ${mm(p.y)} mm` : i ? 'then a second pad' : 'Click a pad on the board';
    $(`#pick-${k}`).classList.toggle('set', !!p);
  });
  const two = picks.length === 2, gap = two ? Math.hypot(picks[0].x - picks[1].x, picks[0].y - picks[1].y) : 0;
  const far = picks.find(p => Math.hypot(p.x, p.y) > REACH);
  const why = !two ? '' : gap < PROBE_GAP ? `Pads ${gap.toFixed(1)} mm apart: the probes can't come closer than ${PROBE_GAP} mm.`
    : far ? `Pad ${far.n} is out of the probes' reach.` : '';
  $('#goto').disabled = $('#measure').disabled = $('#align').disabled = !two || !!why;
  $('#tune').hidden = !two || !!why;
  $('#clear').disabled = !picks.length;
  say(why || (two ? `${gap.toFixed(1)} mm apart` : ''), !!why);
}

function say(text, bad) { result.textContent = text; result.classList.toggle('bad', !!bad); }

function log(line) {
  logEl.textContent += (logEl.textContent ? '\n' : '') + line;
  const lines = logEl.textContent.split('\n');
  if (lines.length > 200) logEl.textContent = lines.slice(-200).join('\n');
  logEl.scrollTop = logEl.scrollHeight;
}

async function run(cmd, then, timeout) { // one command at a time; the panel's buttons wait while the machine works
  document.body.classList.add('busy');
  try {
    const r = await Machine.send(cmd, timeout);
    if (r.ok === false) say(r.error || 'error', true); else if (then) then(r);
    return r;
  } catch (e) { say(e.message, true); }
  finally { document.body.classList.remove('busy'); }
}

async function status() {
  const r = await run('STATUS', null, 4000);
  if (r && r.ok) $('#m-state').textContent = `${r.fw || 'tester'}, ${r.homed ? 'homed' : 'not homed: press Home first'}`;
  else if (!r) say('The board does not answer. Is the tester firmware on it (tests\\test.cmd, choice 7)? Close any test window, then Disconnect and Connect.', true);
  return r;
}

Machine.on('line', (line, j) => log(j && j.log ? `  touch ${j.attempt + 1}: ${j.class} ${(+j.conf).toFixed(2)}` : line));
Machine.on('change', on => {
  document.body.classList.toggle('connected', on);
  $('#conn-label').textContent = on ? 'Disconnect' : 'Connect';
  if (on) { logEl.textContent = ''; say(''); status().then(r => r && r.ok && window.sendModel && sendModel()); }
  else { picks = []; showPicks(); draw(); }
  BoardTest.enable();
});

$('#connect').addEventListener('click', async () => {
  if (Machine.connected) return Machine.disconnect();
  try { await Machine.connect(); }
  catch (e) { if (e.name !== 'NotFoundError') alert(`Could not open the port: ${e.message}`); }   // NotFoundError: picker closed
});
if (!Machine.supported) { $('#connect').disabled = true; $('#connect').title = 'Needs Edge or Chrome (Web Serial)'; }

const HOME_CMD = 'HOME HERE';   // no limit switches fitted: table at its tape mark, arm at the table centre. Use 'HOME' once switches are on
$('#park').addEventListener('click', () => { say('Parking...'); run('PARK', () => { say('Parked: power off now. Next time just Home'); status(); }); });
$('#home').addEventListener('click', () => { say('Homing...'); run(HOME_CMD, () => { say('Homed'); status(); }); });
$('#clear').addEventListener('click', () => { picks = []; resetNudge(); showPicks(); draw(); });
const pairArgs = () => picks.map((p, i) => `${fmt(p.x + nudge[i].x)} ${fmt(p.y + nudge[i].y)}`).join(' ');
const pose = r => `table ${r.table.toFixed(1)}\u00b0, arm ${r.swing.toFixed(1)}\u00b0, probes ${r.r1.toFixed(1)} / ${r.r2.toFixed(1)} mm`;
const look = () => run(`NUDGE ${pairArgs()}`, r => say(`Tips just above the pads: ${pose(r)}. Nudge until each sits over its pad, then Measure.`));
function nudgeBy(dx, dy) {
  if (document.body.classList.contains('busy') || $('#tune').hidden) return;
  for (const i of which === 2 ? [0, 1] : [which]) { nudge[i].x += dx * step; nudge[i].y += dy * step; }
  showNudge(); look();
}
const segPick = (id, set) => $(id).addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  $(id).querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b)); set(b.dataset);
});
segPick('#which', d => (which = +d.t));
segPick('#tstep', d => (step = +d.s));
$('#tune').querySelector('.pad-keys').addEventListener('click', e => { const b = e.target.closest('[data-d]'); if (b) nudgeBy(...b.dataset.d.split(',').map(Number)); });
document.addEventListener('keydown', e => {
  const d = { ArrowUp: [0, 1], ArrowDown: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.key];
  if (!d || (e.target.closest && e.target.closest('input, textarea, select')) || $('#tune').hidden) return;
  e.preventDefault(); nudgeBy(...d);
});
$('#look').addEventListener('click', () => { say('Lowering to look...'); look(); });
$('#tune-reset').addEventListener('click', () => { resetNudge(); look(); });
$('#keep').addEventListener('click', async () => {   // the average nudge moves into the saved board offset
  const g = await run('GET'); if (!g || !g.settings) return;
  const ax = (nudge[0].x + nudge[1].x) / 2, ay = (nudge[0].y + nudge[1].y) / 2, s = g.settings;
  await run(`SET board_dx_mm ${(s.board_dx_mm + ax).toFixed(3)}`); await run(`SET board_dy_mm ${(s.board_dy_mm + ay).toFixed(3)}`);
  await run('SAVE');
  nudge.forEach(n => { n.x -= ax; n.y -= ay; }); showNudge();
  say(`Board offset shifted by ${ax.toFixed(2)}, ${ay.toFixed(2)} mm and saved: every pair uses it now.`);
});
$('#goto').addEventListener('click', () => {
  say('Moving...');
  run(`GOTO ${pairArgs()}`, r => say(`Moved: ${pose(r)}`));
});
$('#measure').addEventListener('click', () => {
  say('Measuring...');
  run(`PAIR 0 ${pairArgs()} ?`, r => say(`${r.class}, ${r.ohm < 1e6 ? r.ohm.toFixed(r.ohm < 100 ? 2 : 0) + ' \u03a9' : 'open'}, confidence ${(+r.conf).toFixed(2)}, ${r.touches} touch${r.touches > 1 ? 'es' : ''}`));
});
$('#align').addEventListener('click', async () => {
  if (document.body.classList.contains('aligning')) return Align.stop();
  document.body.classList.add('aligning');
  $('#align').textContent = 'Stop';
  say('Auto-align: starting...');
  try { await Align.run(); }
  finally { document.body.classList.remove('aligning'); $('#align').textContent = 'Auto-align'; }
});
$('#cmd-form').addEventListener('submit', e => {
  e.preventDefault();
  const c = $('#cmd').value.trim();
  if (!c) return;
  $('#cmd').value = '';
  run(c, r => say(r.ok ? 'OK' : '', false));
});

// ?src=path/to/gerbers.zip opens a board straight away (handy while developing)
const src = new URLSearchParams(location.search).get('src');
if (src) fetch(src).then(r => { if (!r.ok) throw Error(`${src}: ${r.status}`); return r.arrayBuffer(); })
  .then(buf => load([{ name: src.split('/').pop(), arrayBuffer: async () => buf }]))
  .catch(e => { $('#msg').textContent = e.message; $('#msg').classList.add('error'); });
