'use strict';
// Auto-align: find the board offset (board_dx_mm, board_dy_mm) by touching.
// Pads A and B must be on the same net (two GND pads, say). Both tips on copper reads CONNECTED; a tip off its pad
// reads OPEN. So shift the offset in small steps, find the span of offsets that reads CONNECTED along x, then y,
// then x again: the middle of that span is where both tips sit centred on their pads.
// Uses app.js: picks, pairArgs, say, Machine. Firmware commands only (SET, GET, PAIR, SAVE): no reflash needed.
const Align = (() => {
  const STEP = 0.2, REACH = 3;          // mm: scan step, and how far from the saved offset it may look
  let stop = false, touches = 0;

  async function cmd(c) {
    const r = await Machine.send(c);
    if (r.ok === false) throw Error(r.error || c);
    return r;
  }
  async function on(dx, dy) {           // touch both pads with this offset: true if both tips are on copper
    if (stop) throw Error('Stopped');
    await cmd(`SET board_dx_mm ${dx.toFixed(3)}`);
    await cmd(`SET board_dy_mm ${dy.toFixed(3)}`);
    const r = await cmd(`PAIR 0 ${pairArgs()} ?`);
    touches++;
    say(`Auto-align: touch ${touches}, offset ${dx.toFixed(2)}, ${dy.toFixed(2)} mm: ${r.class}`);
    return r.class === 'CONNECTED' || r.class === 'RESISTIVE';
  }
  async function span(axis, x, y) {     // walk out both ways from (x, y) along one axis while it reads CONNECTED
    const at = d => axis === 'x' ? on(x + d, y) : on(x, y + d);
    let hi = 0, lo = 0;
    while (hi + STEP <= REACH && await at(hi + STEP)) hi += STEP;
    while (lo - STEP >= -REACH && await at(lo - STEP)) lo -= STEP;
    return (hi + lo) / 2;               // middle of the CONNECTED span, relative to where it started
  }
  async function first(x0, y0, size) { // nearest offset that reads CONNECTED, searching outward in rings
    const g = Math.max(0.3, Math.min(0.8, size * 0.5)), pts = [];
    for (let i = -Math.floor(REACH / g); i <= REACH / g; i++)
      for (let j = -Math.floor(REACH / g); j <= REACH / g; j++) if (Math.hypot(i * g, j * g) <= REACH) pts.push([i * g, j * g]);
    pts.sort((a, b) => Math.hypot(...a) - Math.hypot(...b));
    for (const [i, j] of pts) if (await on(x0 + i, y0 + j)) return [x0 + i, y0 + j];
    return null;
  }

  async function run() {
    stop = false; touches = 0;
    const s = (await cmd('GET')).settings, x0 = s.board_dx_mm, y0 = s.board_dy_mm;
    const size = Math.min(...picks.map(p => Math.min(p.w, p.h)));
    const t0 = performance.now();
    try {
      const hit = await first(x0, y0, size);
      if (!hit) throw Error('never read CONNECTED. Pick two pads on the same net (two GND pads), check the lift height, and centre the board by hand first');
      let [x, y] = hit;
      x += await span('x', x, y);
      y += await span('y', x, y);
      x += await span('x', x, y);       // once more: the y move can shift the x span a little
      await cmd(`SET board_dx_mm ${x.toFixed(3)}`);
      await cmd(`SET board_dy_mm ${y.toFixed(3)}`);
      await cmd('SAVE');
      say(`Aligned: board offset ${x.toFixed(2)}, ${y.toFixed(2)} mm (moved ${(x - x0).toFixed(2)}, ${(y - y0).toFixed(2)}), ` +
          `${touches} touches in ${Math.round((performance.now() - t0) / 1000)} s. Saved.`);
    } catch (e) {
      await cmd(`SET board_dx_mm ${x0}`).catch(() => {});      // put the old offset back
      await cmd(`SET board_dy_mm ${y0}`).catch(() => {});
      say(`${stop ? 'Auto-align stopped' : 'Auto-align failed: ' + e.message}. Offset left at ${x0.toFixed(2)}, ${y0.toFixed(2)} mm.`, true);
    }
  }
  return { run, stop: () => { stop = true; } };
})();
