'use strict';
// Whole-board test: every net checked for continuity, every pair of neighbouring nets checked for shorts.
// Needs the board's netlist as an IPC-D-356 file (KiCad: File > Fabrication Outputs > IPC-D-356 Netlist File),
// dropped with the Gerbers, inside the Gerber zip, or added with "Add netlist".
// Same planning as firmware/tools/host.py (pairs + plan); runs with the firmware's PAIR command, no reflash needed.
// Uses app.js: B, side, pads, draw, say, Machine.
const BoardTest = (() => {
  // ------------------------------------------------------------ machine model (firmware motion.c / host.py solve)
  const S = 100, RMIN = 62, RMAX = 138, GAP = 8.6, SWING = 25;
  const SPR = 4075.77, TABLE_SPD = SPR / (360 * 18 / 78), SWING_SPD = SPR / (360 * 18 / 60), RACK_SPM = SPR / (Math.PI * 1.5 * 18);
  const STEP_RATE = 1e6 / 1200, TOUCH_S = 2.5;      // half-steps per second at full speed; seconds per touch cycle
  const deg = r => r * 180 / Math.PI;

  // pad pair -> [table_deg, swing_deg, r_far, r_near], or null if the machine can't reach it
  function solve(A, B) {
    const L = Math.hypot(B[0] - A[0], B[1] - A[1]);
    if (L < GAP) return null;
    for (const [a, b] of [[A, B], [B, A]]) {
      const ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, s = -(a[0] * uy - a[1] * ux) / S;
      if (s < -1 || s > 1) continue;
      const sw = Math.asin(s), near = S * Math.cos(sw) + a[0] * ux + a[1] * uy, far = near + L;
      const table = ((180 + deg(sw) - deg(Math.atan2(uy, ux))) % 360 + 360) % 360;
      if (Math.abs(deg(sw)) <= SWING && near >= RMIN && far <= RMAX) return [table, deg(sw), far, near];
    }
    return null;
  }
  function travel(p, q) {                           // seconds between two poses: the slowest motor sets the time
    if (!p || !q) return 0;
    let dt = Math.abs(q[0] - p[0]); dt = Math.min(dt, 360 - dt);
    return Math.max(dt * TABLE_SPD, Math.abs(q[1] - p[1]) * SWING_SPD, Math.abs(q[2] - p[2]) * RACK_SPM, Math.abs(q[3] - p[3]) * RACK_SPM) / STEP_RATE;
  }

  // ------------------------------------------------------------ netlist
  const isNetlist = f => /\.(ipc|d356|356)$/i.test(f.name) || /^(P  UNITS|P  CODE|3[12]7\S)/m.test(f.text.slice(0, 4000));

  // IPC-D-356 test points: [{net, x, y, access, via}] in mm, Gerber frame
  function readIPC(text) {
    const inch = 0.0001 * 25.4, out = [], seen = new Set();
    let scale = inch;
    for (const line of text.split(/\r?\n/)) {
      if (line.startsWith('P  UNITS')) scale = /(CUST\s+1|SI)\s*$/i.test(line.trim()) ? 0.001 : inch;
      if (!/^3[12]7/.test(line)) continue;           // 317 through-hole, 327 surface-mount
      const net = line.slice(3, 17).trim(), m = line.match(/X([+-]?\d+)Y([+-]?\d+)/), a = line.match(/A0([0-2])/);
      if (!net || !m || /^N\/C/i.test(net)) continue;
      const p = { net, x: +m[1] * scale, y: +m[2] * scale, access: a ? +a[1] : 0, via: line.slice(20, 26).trim() === 'VIA' };
      const k = `${net} ${p.x.toFixed(3)} ${p.y.toFixed(3)}`;
      if (!seen.has(k)) { seen.add(k); out.push(p); }
    }
    return out;
  }

  // give each Gerber pad on this side its net: the netlist point that sits on it (vias are covered by mask: skipped)
  function attach(board, points, onSide) {
    const skip = onSide === 'top' ? 2 : 1;           // access code: 0 both sides, 1 top only, 2 bottom only
    const list = board.pads[onSide], used = new Set();
    let matched = 0, missed = 0;
    list.forEach(p => { delete p.net; });
    for (const q of points) {
      if (q.via || q.access === skip) continue;
      let best = null, d = Infinity;
      for (const p of list) {
        const e = Math.hypot(p.gx - q.x, p.gy - q.y);
        if (e < d && e <= Math.max(0.3, Math.min(p.w, p.h) / 2)) { best = p; d = e; }
      }
      if (best && !used.has(best)) { best.net = q.net; used.add(best); matched++; }
      else if (!best) missed++;
    }
    return { matched, missed };
  }

  // ------------------------------------------------------------ test plan (host.py make_pairs + plan)
  function makePairs(list, iso, dx, dy) {
    const pose = (p, q) => solve([p.x + dx, p.y + dy], [q.x + dx, q.y + dy]);
    const nets = new Map(), pairs = [], problems = [];
    for (const p of list) if (p.net) (nets.get(p.net) || nets.set(p.net, []).get(p.net)).push(p);
    for (const [n, ps] of nets) {                    // continuity: Prim's tree over reachable pairs in the net
      if (ps.length < 2) continue;
      const inside = [ps[0]], left = ps.slice(1);
      while (left.length) {
        let best = null;
        for (const p of inside) for (const q of left) {
          const d = Math.hypot(p.x - q.x, p.y - q.y);
          if ((!best || d < best.d) && pose(p, q)) best = { d, p, q };
        }
        if (!best) break;
        pairs.push({ a: best.p, b: best.q, expect: 'C', netA: n, netB: n });
        inside.push(best.q); left.splice(left.indexOf(best.q), 1);
      }
      if (left.length) problems.push(`net ${n}: pad${left.length > 1 ? 's' : ''} ${left.map(p => p.n).join(', ')} can't be paired with the rest of the net (too close or out of reach)`);
    }
    const names = [...nets.keys()].sort();           // isolation: neighbouring nets, closest reachable pad pair
    for (let i = 0; i < names.length; i++) for (let j = i + 1; j < names.length; j++) {
      const A = nets.get(names[i]), Bn = nets.get(names[j]);
      let near = Infinity, best = null;
      for (const p of A) for (const q of Bn) {
        const d = Math.hypot(p.x - q.x, p.y - q.y);
        near = Math.min(near, d);
        if ((!best || d < best.d) && pose(p, q)) best = { d, p, q };
      }
      if (near > iso) continue;
      if (best) pairs.push({ a: best.p, b: best.q, expect: 'O', netA: names[i], netB: names[j] });
      else problems.push(`nets ${names[i]} / ${names[j]}: neighbours, but no reachable pad pair to check for a short`);
    }
    return { pairs, problems, nets: nets.size };
  }

  function order(pairs, dx, dy) {                     // nearest-next in machine time, then 2-opt for at most 1.5 s
    pairs.forEach(t => { t.pose = solve([t.a.x + dx, t.a.y + dy], [t.b.x + dx, t.b.y + dy]); });
    if (pairs.length < 3) return pairs;
    const o = [pairs[0]], left = pairs.slice(1);
    while (left.length) {
      const cur = o[o.length - 1].pose;
      let k = 0;
      left.forEach((t, i) => { if (travel(cur, t.pose) < travel(cur, left[k].pose)) k = i; });
      o.push(left.splice(k, 1)[0]);
    }
    const t0 = performance.now();
    for (let improved = true; improved && performance.now() - t0 < 1500;) {
      improved = false;
      for (let i = 1; i < o.length - 2; i++) for (let j = i + 1; j < o.length - 1; j++) {
        const [a, b, c, d] = [o[i - 1], o[i], o[j], o[j + 1]].map(t => t.pose);
        if (travel(a, c) + travel(b, d) < travel(a, b) + travel(c, d) - 1e-6) { o.splice(i, j - i + 1, ...o.slice(i, j + 1).reverse()); improved = true; }
      }
    }
    return o;
  }
  const seconds = list => list.reduce((s, t, i) => s + TOUCH_S + (i ? travel(list[i - 1].pose, t.pose) : 0), 0);

  // ------------------------------------------------------------ UI
  const card = document.getElementById('wb');
  if (!card) return { solve, readIPC, attach, makePairs, order, seconds, isNetlist };
  const $ = s => document.querySelector(s);
  let points = null, plan = [], problems = [], running = false, stop = false, current = null, offset = [0, 0], label = '';

  function rebuild() {
    if (running) return;
    card.hidden = !B;
    if (!B) return;
    points = B.netText ? readIPC(B.netText) : null;
    plan = []; problems = []; current = null;
    $('#wb-fails').innerHTML = ''; $('#wb-report').disabled = true; $('#wb-bar').style.width = '0';
    if (!points || !points.length) {
      $('#wb-state').textContent = 'Needs the netlist: add the board\'s IPC-D-356 file (.ipc)';
      $('#wb-nets').textContent = $('#wb-tests').textContent = $('#wb-time').textContent = '–';
      result(''); enable(); draw(); return;
    }
    const at = attach(B, points, side), list = pads();
    const r = makePairs(list, +$('#wb-iso').value || 3, offset[0], offset[1]);
    plan = order(r.pairs, offset[0], offset[1]); problems = r.problems;
    const c = plan.filter(t => t.expect === 'C').length;
    $('#wb-state').textContent = `Netlist: ${at.matched} pads on the ${side} matched` + (at.missed ? `, ${at.missed} netlist points not on a pad` : '');
    $('#wb-nets').textContent = `${r.nets}`;
    $('#wb-tests').textContent = `${plan.length} (${c} continuity, ${plan.length - c} short)`;
    $('#wb-time').textContent = plan.length ? `about ${Math.ceil(seconds(plan) / 60)} min` : '–';
    result(problems.length ? `${problems.length} not testable (listed in the report): ${problems.slice(0, 2).join('; ')}${problems.length > 2 ? '; ...' : ''}` : '', !!problems.length);
    enable(); draw();
  }
  function enable() {
    $('#wb-run').disabled = !running && (!plan.length || !Machine.connected);
    $('#wb-run').title = !plan.length ? 'Add the netlist first' : !Machine.connected ? 'Connect to the tester first' : '';
  }
  function result(text, bad) { const e = $('#wb-result'); e.textContent = text; e.classList.toggle('bad', !!bad); }
  const pads2 = t => `pads ${t.a.n} \u2194 ${t.b.n}`;
  function describe(t) {
    if (t.verdict === 'SKIP') return `Not reachable: ${t.netA === t.netB ? t.netA : t.netA + ' / ' + t.netB}, ${pads2(t)}`;
    if (t.verdict === 'RETEST') return `Unsure (bad contact twice): ${t.netA === t.netB ? t.netA : t.netA + ' / ' + t.netB}, ${pads2(t)}`;
    return t.expect === 'C' ? `OPEN in net ${t.netA}: ${pads2(t)} read ${t.class}${t.ohm < 1e6 ? `, ${(+t.ohm).toFixed(0)} \u03a9` : ''}`
      : `SHORT between ${t.netA} and ${t.netB}: ${pads2(t)} read ${t.class}${t.ohm < 1e6 ? `, ${(+t.ohm).toFixed(1)} \u03a9` : ''}`;
  }
  function showFails() {
    const bad = plan.filter(t => t.verdict && t.verdict !== 'PASS');
    $('#wb-fails').innerHTML = bad.map(t => `<li class="${t.verdict === 'FAIL' ? 'fail' : 'warn'}" data-i="${plan.indexOf(t)}">${describe(t)}</li>`).join('');
  }

  async function runAll() {
    if (running) { stop = true; result('Stopping after this touch...'); return; }
    const st = await Machine.send('STATUS', 4000).catch(() => null);
    if (!st || !st.homed) { result('Not homed: press Home first.', true); return; }
    const g = await Machine.send('GET').catch(() => null);
    if (g && g.settings) {                            // plan with the saved board offset, as the firmware will move
      const o = [g.settings.board_dx_mm || 0, g.settings.board_dy_mm || 0];
      if (o[0] !== offset[0] || o[1] !== offset[1]) { offset = o; rebuild(); }
    }
    if (!plan.length) return;
    running = true; stop = false; label = B.name;
    document.body.classList.add('busy', 'wb-running');
    $('#wb-run').textContent = 'Stop'; $('#wb-run').disabled = false; $('#wb-report').disabled = true;
    plan.forEach(t => { delete t.verdict; delete t.class; delete t.ohm; delete t.conf; delete t.touches; });
    showFails();
    const t0 = performance.now();
    let done = 0;
    try {
      for (const pass of [1, 2]) {                    // pass 2: retouch the pairs that came back RETEST once more
        const todo = pass === 1 ? plan : plan.filter(t => t.verdict === 'RETEST');
        for (const t of todo) {
          if (stop) throw Error('stopped');
          current = t; draw();
          const r = await Machine.send(`PAIR ${plan.indexOf(t) + 1} ${t.a.x.toFixed(3)} ${t.a.y.toFixed(3)} ${t.b.x.toFixed(3)} ${t.b.y.toFixed(3)} ${t.expect}`);
          if (r.ok === false && r.verdict !== 'SKIP') throw Error(r.error || 'error');
          Object.assign(t, { verdict: r.verdict || 'SKIP', class: r.class || '', ohm: r.ohm, conf: r.conf, touches: r.touches });
          if (pass === 1) done++;
          $('#wb-bar').style.width = `${100 * done / plan.length}%`;
          const fails = plan.filter(x => x.verdict === 'FAIL').length;
          result(`${pass === 2 ? 'Retouching unsure pairs: ' : ''}${done} / ${plan.length} tested, ${fails} fault${fails === 1 ? '' : 's'} so far`, fails > 0);
          showFails(); draw();
        }
      }
      const n = k => plan.filter(t => t.verdict === k).length, s = Math.round((performance.now() - t0) / 1000);
      const verdict = n('FAIL') ? 'BOARD FAILED' : n('RETEST') || n('SKIP') || problems.length ? 'NO FAULTS FOUND, NOT FULLY TESTED' : 'BOARD PASSED';
      result(`${verdict}: ${n('PASS')} pass, ${n('FAIL')} fail, ${n('RETEST')} unsure, ${n('SKIP')} unreachable, ${Math.floor(s / 60)} min ${s % 60} s`, !!n('FAIL'));
    } catch (e) {
      result(e.message === 'stopped' ? `Stopped after ${done} of ${plan.length} tests.` : `Stopped: ${e.message}`, true);
    } finally {
      running = false; current = null;
      document.body.classList.remove('busy', 'wb-running');
      $('#wb-run').textContent = 'Test whole board';
      $('#wb-report').disabled = !plan.some(t => t.verdict);
      enable(); draw();
    }
  }

  function report() {
    const q = v => /[",]/.test(v) ? `"${String(v).replace(/"/g, '""')}"` : v;
    const rows = [['test', 'kind', 'net_a', 'net_b', 'pad_a', 'pad_b', 'ax_mm', 'ay_mm', 'bx_mm', 'by_mm', 'expect', 'class', 'ohm', 'confidence', 'touches', 'verdict']];
    plan.forEach((t, i) => rows.push([i + 1, t.expect === 'C' ? 'continuity' : 'short', t.netA, t.netB, t.a.n, t.b.n, t.a.x.toFixed(3), t.a.y.toFixed(3),
      t.b.x.toFixed(3), t.b.y.toFixed(3), t.expect, t.class || '', t.ohm ?? '', t.conf ?? '', t.touches ?? '', t.verdict || 'NOT RUN']));
    problems.forEach(p => rows.push(['', 'not testable', '', '', '', '', '', '', '', '', '', '', '', '', '', p]));
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([rows.map(r => r.map(q).join(',')).join('\n') + '\n'], { type: 'text/csv' }));
    a.download = `${label || 'board'}_${side}_test_report.csv`; a.click();
    URL.revokeObjectURL(a.href);
  }

  function paint(ctx, view) {                         // tested pairs as lines: green pass, red fault, amber unsure
    if (!plan.length || !plan.some(t => t.verdict) && !current) return;
    const { s, ox, oy } = view, X = p => ox + s * p.x, Y = p => oy - s * p.y;
    for (const t of plan) {
      if (!t.verdict && t !== current) continue;
      ctx.strokeStyle = t === current ? '#ffffff' : t.verdict === 'PASS' ? 'rgba(110,220,170,.75)' : t.verdict === 'FAIL' ? '#ff5d47' : '#f0b44c';
      ctx.lineWidth = t === current || t.verdict === 'FAIL' ? 2.5 : 1.5;
      ctx.setLineDash(t === current ? [5, 4] : []);
      ctx.beginPath(); ctx.moveTo(X(t.a), Y(t.a)); ctx.lineTo(X(t.b), Y(t.b)); ctx.stroke();
    }
    ctx.setLineDash([]);
  }

  $('#wb-run').addEventListener('click', runAll);
  $('#wb-report').addEventListener('click', report);
  $('#wb-iso').addEventListener('change', rebuild);
  $('#wb-file').addEventListener('change', async e => {
    const f = e.target.files[0]; if (!f || !B) return;
    B.netText = await f.text(); e.target.value = ''; rebuild();
  });
  $('#wb-fails').addEventListener('click', e => {     // a fault in the list: show that pair on the board
    const li = e.target.closest('li'); if (!li) return;
    const t = plan[+li.dataset.i], W = stage.clientWidth, H = stage.clientHeight;
    view.ox = W / 2 - view.s * (t.a.x + t.b.x) / 2; view.oy = H / 2 + view.s * (t.a.y + t.b.y) / 2;
    current = running ? current : t; draw();
  });
  return { solve, readIPC, attach, makePairs, order, seconds, rebuild, enable, paint, isNetlist, get running() { return running; } };
})();
