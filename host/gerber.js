// Readers for PCB fabrication files: zip, Gerber (RS-274X) and Excellon drill.
// Everything is in mm, in the Gerber frame (X right, Y up, seen from the top).
'use strict';
const Fab = (() => {
  const td = new TextDecoder();
  const rect = (w, h) => [[-w / 2, -h / 2], [w / 2, -h / 2], [w / 2, h / 2], [-w / 2, h / 2]];
  const rot = (P, deg) => { const c = Math.cos(deg * Math.PI / 180), s = Math.sin(deg * Math.PI / 180); return P.map(([x, y]) => [x * c - y * s, x * s + y * c]); };
  const regular = (n, r, deg = 0) => Array.from({ length: n }, (_, k) => { const a = (deg + 360 * k / n) * Math.PI / 180; return [r * Math.cos(a), r * Math.sin(a)]; });
  // one winding direction for every polygon, so overlapping shapes in one path add up instead of cancelling
  const ccw = P => { let a = 0; P.forEach(([x0, y0], i) => { const [x1, y1] = P[(i + 1) % P.length]; a += x0 * y1 - x1 * y0; }); return a < 0 ? P.slice().reverse() : P; };

  async function unzip(buf) {
    const v = new DataView(buf), out = [];
    let e = buf.byteLength - 22;
    while (e >= 0 && v.getUint32(e, true) !== 0x06054b50) e--;
    if (e < 0) throw Error('Not a zip file');
    for (let i = 0, p = v.getUint32(e + 16, true); i < v.getUint16(e + 10, true); i++) {
      const method = v.getUint16(p + 10, true), size = v.getUint32(p + 20, true), nl = v.getUint16(p + 28, true), off = v.getUint32(p + 42, true);
      const name = td.decode(new Uint8Array(buf, p + 46, nl));
      p += 46 + nl + v.getUint16(p + 30, true) + v.getUint16(p + 32, true);
      if (name.endsWith('/') || (method !== 0 && method !== 8)) continue;
      let data = new Uint8Array(buf, off + 30 + v.getUint16(off + 26, true) + v.getUint16(off + 28, true), size);
      if (method === 8) data = new Uint8Array(await new Response(new Blob([data]).stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer());
      out.push({ name: name.split('/').pop(), text: td.decode(data) });
    }
    return out;
  }

  // which layer a file is: outline, tcu/bcu, tmask/bmask, tsilk/bsilk, pth/npth, or null
  function kind(name, text) {
    const n = name.toLowerCase(), head = text.slice(0, 3000), ff = (head.match(/FileFunction,([^*\n]*)/) || [])[1] || '';
    if (/^\s*M48/m.test(head) || /\.(drl|xln|exc)$/.test(n)) return /npth|non.?plated/i.test(n + head) ? 'npth' : 'pth';
    if (!/%FS|%MO/.test(head)) return null;
    if (/^Profile/i.test(ff) || /\.(gm\d*|gko|gml)$/.test(n) || /edge.?cuts|outline/.test(n)) return 'outline';
    if (ff) {
      const s = /Top/i.test(ff) ? 't' : /Bot/i.test(ff) ? 'b' : '';
      if (!s) return null;
      return /^Copper/i.test(ff) ? s + 'cu' : /^Soldermask/i.test(ff) ? s + 'mask' : /^Legend/i.test(ff) ? s + 'silk' : null;
    }
    return { gtl: 'tcu', gbl: 'bcu', gts: 'tmask', gbs: 'bmask', gto: 'tsilk', gbo: 'bsilk' }[n.split('.').pop()] || null;
  }

  // aperture -> Path2D parts centred on 0, its size, and the width it draws lines with
  function aperture(t, p, macros, unit) {
    const parts = [], pts = [], u = v => v * unit;
    const circ = (x, y, d) => { const q = new Path2D(); q.arc(x, y, d / 2, 0, 2 * Math.PI); parts.push(q); pts.push([x - d / 2, y - d / 2], [x + d / 2, y + d / 2]); };
    const poly = P => { P = ccw(P); const q = new Path2D(); P.forEach(([a, b], k) => k ? q.lineTo(a, b) : q.moveTo(a, b)); q.closePath(); parts.push(q); pts.push(...P); };
    if (t === 'C') circ(0, 0, u(p[0]));
    else if (t === 'R') poly(rect(u(p[0]), u(p[1])));
    else if (t === 'O') {
      const w = u(p[0]), h = u(p[1]);
      if (w > h) { poly(rect(w - h, h)); circ(-(w - h) / 2, 0, h); circ((w - h) / 2, 0, h); }
      else if (h > w) { poly(rect(w, h - w)); circ(0, -(h - w) / 2, w); circ(0, (h - w) / 2, w); }
      else circ(0, 0, w);
    } else if (t === 'P') poly(regular(p[1], u(p[0]) / 2, p[2] || 0));
    else if (macros[t]) {
      const v = {};
      p.forEach((val, k) => (v[k + 1] = val));
      const ev = e => { const s = String(e).replace(/\$(\d+)/g, (_, k) => `(${v[k] ?? 0})`).replace(/x/gi, '*'); return /^[\d.+\-*/()\s]+$/.test(s) ? Function(`return ${s}`)() : 0; };
      for (const line of macros[t]) {
        if (!line || line[0] === '0') continue;
        const set = line.match(/^\$(\d+)\s*=(.+)$/);
        if (set) { v[set[1]] = ev(set[2]); continue; }
        const a = line.split(',').map(ev), c = a[0];
        if (c !== 7 && a[1] === 0) continue;                        // exposure off (a thermal has no exposure field)
        if (c === 1) { const [[x, y]] = rot([[u(a[3]), u(a[4])]], a[5] || 0); circ(x, y, u(a[2])); }
        else if (c === 20 || c === 2) {
          const w = u(a[2]), x1 = u(a[3]), y1 = u(a[4]), x2 = u(a[5]), y2 = u(a[6]), L = Math.hypot(x2 - x1, y2 - y1) || 1;
          const nx = -(y2 - y1) / L * w / 2, ny = (x2 - x1) / L * w / 2;
          poly(rot([[x1 + nx, y1 + ny], [x2 + nx, y2 + ny], [x2 - nx, y2 - ny], [x1 - nx, y1 - ny]], a[7] || 0));
        } else if (c === 21) poly(rot(rect(u(a[2]), u(a[3])).map(([x, y]) => [x + u(a[4]), y + u(a[5])]), a[6] || 0));
        else if (c === 4) { const P = []; for (let k = 0; k <= a[2]; k++) P.push([u(a[3 + 2 * k]), u(a[4 + 2 * k])]); poly(rot(P, a[5 + 2 * a[2]] || 0)); }
        else if (c === 5) poly(rot(regular(a[2], u(a[5]) / 2).map(([x, y]) => [x + u(a[3]), y + u(a[4])]), a[6] || 0));
        else if (c === 7) { const [[x, y]] = rot([[u(a[2]), u(a[3])]], a[7] || 0); circ(x, y, u(a[4])); }
      }
    }
    const xs = pts.map(q => q[0]), ys = pts.map(q => q[1]);
    const w = xs.length ? Math.max(...xs) - Math.min(...xs) : 0, h = ys.length ? Math.max(...ys) - Math.min(...ys) : 0;
    return { parts, w, h, d: t === 'C' ? u(p[0]) : Math.min(w, h) };
  }

  // Gerber -> { batches: [{fill, w, clear, path}], lines, pads: [{x, y, w, h}], box }
  function gerber(text) {
    let ints = 4, dec = 6, tz = false, unit = 1, x = 0, y = 0, mode = 1, dcode = 2, ap = null, clear = false, region = null, cont = null;
    const aps = {}, macros = {}, ops = [], pads = [], box = [Infinity, Infinity, -Infinity, -Infinity];
    const grow = (px, py, r = 0) => { box[0] = Math.min(box[0], px - r); box[1] = Math.min(box[1], py - r); box[2] = Math.max(box[2], px + r); box[3] = Math.max(box[3], py + r); };
    const num = s => {
      const sign = s[0] === '-' ? -1 : 1;
      s = s.replace(/^[+-]/, '');
      if (s.includes('.')) return sign * parseFloat(s) * unit;
      return sign * parseInt(tz ? s.padEnd(ints + dec, '0') : s, 10) / 10 ** dec * unit;
    };
    const arc = (x0, y0, x1, y1, i, j, cw) => {
      const cx = x0 + i, cy = y0 + j, r = Math.hypot(x0 - cx, y0 - cy);
      let a0 = Math.atan2(y0 - cy, x0 - cx), a1 = Math.atan2(y1 - cy, x1 - cx);
      if (cw) { if (a1 >= a0 - 1e-9) a1 -= 2 * Math.PI; } else if (a1 <= a0 + 1e-9) a1 += 2 * Math.PI;
      const n = Math.max(2, Math.ceil(Math.abs(a1 - a0) / 0.08)), P = [];
      for (let k = 0; k <= n; k++) { const a = a0 + (a1 - a0) * k / n; P.push([cx + r * Math.cos(a), cy + r * Math.sin(a)]); }
      P[n] = [x1, y1];
      return P;
    };
    const stroke = P => {        // continue the last polyline when this segment starts where it ended
      const w = ap ? ap.d : 0, o = ops[ops.length - 1], end = o && o.pts && o.pts[o.pts.length - 1];
      if (o && o.pts && o.w === w && o.clear === clear && end[0] === P[0][0] && end[1] === P[0][1]) o.pts.push(...P.slice(1));
      else ops.push({ w, clear, pts: P });
      P.forEach(q => grow(q[0], q[1]));
    };
    const endRegion = () => {
      if (cont && cont.length > 2) region.push(cont);
      if (region && region.length) {
        const path = new Path2D(), b = [Infinity, Infinity, -Infinity, -Infinity];
        for (const C of region) {
          ccw(C).forEach(([a, c], k) => { k ? path.lineTo(a, c) : path.moveTo(a, c); b[0] = Math.min(b[0], a); b[1] = Math.min(b[1], c); b[2] = Math.max(b[2], a); b[3] = Math.max(b[3], c); grow(a, c); });
          path.closePath();
        }
        ops.push({ clear, path });
        const w = b[2] - b[0], h = b[3] - b[1];
        if (!clear && w * h < 64) pads.push({ x: (b[0] + b[2]) / 2, y: (b[1] + b[3]) / 2, w, h });
      }
      region = cont = null;
    };
    const ext = block => {
      const parts = block.split('*').map(s => s.trim()).filter(Boolean), h = parts[0] || '';
      let m;
      if ((m = h.match(/^FS([LT]?)[AI]?X(\d)(\d)Y\d\d/))) { tz = m[1] === 'T'; ints = +m[2]; dec = +m[3]; }
      else if (h.startsWith('MO')) unit = h.includes('IN') ? 25.4 : 1;
      else if (h.startsWith('LP')) clear = h[2] === 'C';
      else if (h.startsWith('AM')) macros[h.slice(2)] = parts.slice(1);
      else if ((m = h.match(/^ADD(\d+)([^,]+),?(.*)$/))) aps[m[1]] = aperture(m[2], m[3] ? m[3].split('X').map(Number) : [], macros, unit);
    };

    const re = /%([^%]*)%|([^%*]*)\*/g;
    text = text.replace(/[\r\n]+/g, '');
    for (let m; (m = re.exec(text));) {
      if (m[1] !== undefined) { ext(m[1]); continue; }
      let s = m[2].trim();
      if (!s || /^G0?4(?!\d)/.test(s)) continue;
      if (/^M0?[02]$/.test(s)) break;
      if (s === 'G36') { region = []; cont = null; continue; }
      if (s === 'G37') { endRegion(); continue; }
      if (s === 'G70' || s === 'G71') { unit = s === 'G70' ? 25.4 : 1; continue; }
      const g = s.match(/^G0?([123])(?!\d)/);
      if (g) { mode = +g[1]; s = s.slice(g[0].length); }
      s = s.replace(/^G\d+/, '');
      const c = {};
      s.replace(/([XYIJD])([+-]?[\d.]+)/g, (_, k, val) => (c[k] = val));
      if (c.D !== undefined && +c.D >= 10) { ap = aps[+c.D]; continue; }
      if (c.D !== undefined) dcode = +c.D;
      if (c.X === undefined && c.Y === undefined) continue;
      const nx = c.X !== undefined ? num(c.X) : x, ny = c.Y !== undefined ? num(c.Y) : y;
      if (dcode === 1) {
        const P = mode === 1 ? [[x, y], [nx, ny]] : arc(x, y, nx, ny, c.I ? num(c.I) : 0, c.J ? num(c.J) : 0, mode === 2);
        if (region) { if (!cont) cont = [[x, y]]; cont.push(...P.slice(1)); } else stroke(P);
      } else if (dcode === 2 && region) {
        if (cont && cont.length > 2) region.push(cont);
        cont = [[nx, ny]];
      } else if (dcode === 3 && ap && !region) {
        const path = new Path2D(), at = new DOMMatrix([1, 0, 0, 1, nx, ny]);
        ap.parts.forEach(q => path.addPath(q, at));
        ops.push({ clear, path });
        if (!clear) pads.push({ x: nx, y: ny, w: ap.w, h: ap.h });
        grow(nx, ny, Math.max(ap.w, ap.h) / 2);
      }
      x = nx; y = ny;
    }

    const batches = [];
    for (const o of ops) {          // few big paths draw much faster than thousands of small ones
      let path = o.path;
      if (o.pts) { path = new Path2D(); o.pts.forEach(([a, b], k) => k ? path.lineTo(a, b) : path.moveTo(a, b)); }
      const fill = !o.pts, w = fill ? 0 : o.w, b = batches[batches.length - 1];
      if (b && b.fill === fill && b.w === w && b.clear === o.clear) b.path.addPath(path);
      else batches.push({ fill, w, clear: o.clear, path });
    }
    return { batches, lines: ops.filter(o => o.pts).map(o => o.pts), pads, box };
  }

  function drill(text) {
    let unit = 1, tool = 0;
    const tools = {}, holes = [];
    for (let line of text.split(/\r?\n/)) {
      line = line.trim();
      if (!line || line[0] === ';') continue;
      if (/^(METRIC|M71)/.test(line)) unit = 1;
      else if (/^(INCH|M72)/.test(line)) unit = 25.4;
      let m;
      if ((m = line.match(/^T(\d+)[^C]*C([\d.]+)/))) { tools[+m[1]] = parseFloat(m[2]) * unit; tool = +m[1]; continue; }
      if ((m = line.match(/^T(\d+)$/))) { tool = +m[1]; continue; }
      if (!/^X|^Y/.test(line)) continue;
      const c = {};
      line.replace(/([XY])([+-]?[\d.]+)/g, (_, k, val) => (c[k] ??= val.includes('.') ? parseFloat(val) * unit : parseInt(val, 10) / (unit === 1 ? 1e3 : 1e4) * unit));
      if (c.X !== undefined && c.Y !== undefined) holes.push({ x: c.X, y: c.Y, d: tools[tool] || 0.8 });
    }
    return holes;
  }

  // outline segments come in any order: join them end to end into closed loops, so the board can be filled
  function chain(lines) {
    const left = lines.map(P => P.slice()), loops = [], near = (p, q) => Math.abs(p[0] - q[0]) < 1e-3 && Math.abs(p[1] - q[1]) < 1e-3;
    while (left.length) {
      const L = left.shift();
      for (let i; (i = left.findIndex(P => near(P[0], L[L.length - 1]) || near(P[P.length - 1], L[L.length - 1]))) >= 0;) {
        const P = left.splice(i, 1)[0];
        L.push(...(near(P[0], L[L.length - 1]) ? P : P.reverse()).slice(1));
      }
      loops.push(L);
    }
    return loops;
  }

  // all files -> one board, with test pads per side measured from the outline's centre
  function board(files) {
    const L = {}, pth = [], npth = [];
    for (const f of files) {
      const k = kind(f.name, f.text);
      if (k === 'pth') pth.push(...drill(f.text));
      else if (k === 'npth') npth.push(...drill(f.text));
      else if (k && !L[k]) L[k] = gerber(f.text);
    }
    const src = L.outline || L.tcu || L.bcu;
    if (!src) throw Error('No Gerber layers found in these files');
    const [x0, y0, x1, y1] = src.box, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const outline = new Path2D();
    if (L.outline) chain(L.outline.lines).forEach(P => { P.forEach(([a, b], k) => k ? outline.lineTo(a, b) : outline.moveTo(a, b)); outline.closePath(); });
    else outline.rect(x0, y0, x1 - x0, y1 - y0);
    const pads = {};
    for (const [side, s, k] of [['top', 't', 1], ['bottom', 'b', -1]]) {
      const list = (L[s + 'mask'] || L[s + 'cu'] || { pads: [] }).pads
        .filter(p => !npth.some(h => Math.hypot(h.x - p.x, h.y - p.y) < 0.15))       // mounting holes are not test pads
        .filter((p, i, a) => a.findIndex(q => Math.abs(q.x - p.x) < 0.01 && Math.abs(q.y - p.y) < 0.01) === i)
        .map(p => ({ gx: p.x, gy: p.y, w: p.w, h: p.h, x: k * (p.x - cx), y: p.y - cy }))
        .sort((a, b) => Math.round((b.y - a.y) * 10) || a.x - b.x);
      list.forEach((p, i) => (p.n = i + 1));
      pads[side] = list;
    }
    return { cx, cy, w: x1 - x0, h: y1 - y0, outline, layers: L, holes: [...pth, ...npth], pads };
  }

  return { unzip, board };
})();
