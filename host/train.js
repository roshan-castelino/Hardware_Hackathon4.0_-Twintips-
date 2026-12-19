'use strict';
// Model: when the page is served by host/server.py, every board you open is put into the simulator, the MLP is
// trained and tested for it, and Connect stays off until that is done. On Connect the new model goes to the board.
const T = { server: false, model: null, sent: null, timer: 0 };
const card = $('.model'), bar = $('#t-bar'), steps = [...document.querySelectorAll('#t-steps li')];
const ORDER = ['cad', 'simulate', 'train', 'test', 'done'];
const pct = v => `${(100 * v).toFixed(1)} %`;

function training(on) {
  document.body.classList.toggle('training', on);
  const c = $('#connect');
  c.disabled = on || !Machine.supported;
  c.title = on ? 'Training the model for this board first' : Machine.supported ? 'Connect to the tester over USB' : 'Needs Edge or Chrome (Web Serial)';
  if (!Machine.connected) $('#conn-label').textContent = on ? 'Training\u2026' : 'Connect';
}

function show(st) {
  const at = ORDER.indexOf(st.phase);
  steps.forEach((li, i) => { li.className = i < at || st.phase === 'done' ? 'done' : i === at ? 'now' : ''; });
  const part = { cad: 0, simulate: 0.05, train: 0.75, test: 0.97 }[st.phase];
  const width = st.phase === 'done' ? 1 : part === undefined ? 0 : part + (({ cad: 0.05, simulate: 0.7, train: 0.22, test: 0.03 })[st.phase] * st.progress);
  bar.style.width = `${100 * width}%`;
  $('#t-state').textContent = st.phase === 'error' ? `Training failed: ${st.text}` : st.text;
  $('#t-state').classList.toggle('bad', st.phase === 'error');
  if (at >= 1 && $('#t-preview').hidden) { $('#t-preview').src = `/api/preview?${st.job}`; $('#t-preview').hidden = false; }
  if (st.result) {
    const r = st.result;
    $('#t-acc').textContent = pct(r.accuracy);
    $('#t-sure').textContent = pct(r.sure_accuracy);
    $('#t-miss').textContent = r.missed_shorts;
    $('#t-result').hidden = false;
  }
}

async function poll() {
  const st = await (await fetch('/api/train')).json();
  show(st);
  if (st.phase === 'done') {
    T.model = await (await fetch('/api/model')).json();
    $('#t-time').textContent = `${T.model.seconds} s`;
    $('#t-badge').hidden = false;
    training(false);
    if (Machine.connected) sendModel();
  } else if (st.phase === 'error') training(false);
  else T.timer = setTimeout(poll, 250);
}

addEventListener('board', async e => {
  if (!T.server) return;
  const b = e.detail, side = b.pads.top.length ? 'top' : 'bottom';
  clearTimeout(T.timer);
  T.model = null; T.sent = null;
  $('#t-badge').hidden = $('#t-result').hidden = $('#t-preview').hidden = true;
  show({ phase: 'cad', progress: 0, text: 'Starting' });
  training(true);
  const r = await fetch('/api/train', { method: 'POST', body: JSON.stringify({
    name: b.name || 'board', w: +b.w.toFixed(3), h: +b.h.toFixed(3),
    pads: b.pads[side].map(p => [+p.x.toFixed(3), +p.y.toFixed(3), +p.w.toFixed(3), +p.h.toFixed(3)]) }) });
  if (!r.ok) { show({ phase: 'error', text: (await r.json()).error }); training(false); return; }
  poll();
});

// Send the trained model to the tester: 8 numbers per line (the firmware's MLP command), then switch to it.
async function sendModel() {
  if (!T.model || T.sent === T.model.id) return;
  const p = T.model.params;
  say('Sending the new model to the board\u2026');
  for (let i = 0; i < p.length; i += 8) {
    const r = await run(`MLP ${i} ${p.slice(i, i + 8).map(v => v.toPrecision(7)).join(' ')}`, null, 4000);
    if (!r || r.ok === false) return;
  }
  const r = await run(`MLP USE ${+T.model.id}`);
  if (r && r.ok) { T.sent = T.model.id; say('Model updated on the board'); }
}

// Only when served by host/server.py: a page opened from the folder works as before, with the built-in model.
if (location.protocol.startsWith('http')) fetch('/api/train').then(r => r.ok && r.json()).then(st => {
  if (!st || !('phase' in st)) return;
  T.server = true; card.hidden = false;
  if (B) dispatchEvent(new CustomEvent('board', { detail: B }));   // a board opened before we knew
}).catch(() => {});
