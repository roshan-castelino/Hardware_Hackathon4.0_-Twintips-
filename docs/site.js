'use strict';
// Builds the page from content.js. Hover a part: its box lights up. Rest on it: the image zooms in on it.
(() => {
  const S = window.SITE, page = document.getElementById('page'), debug = new URLSearchParams(location.search).has('boxes');
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
  const HOLD = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--hold')) || 650;

  document.title = S.title || '';
  document.getElementById('brand').textContent = S.title || '';
  document.getElementById('links').innerHTML = S.sections.map(s => `<a href="#${s.id}">${esc(s.nav || s.title)}</a>`).join('');

  S.sections.forEach((s, i) => {
    const el = document.createElement('section');
    el.id = s.id;
    const paras = (s.text || '').trim().split(/\n\s*\n/).filter(Boolean).map(p => `<p>${esc(p)}</p>`).join('');
    el.innerHTML = `<p class="eyebrow">${String(i + 1).padStart(2, '0')}</p><h2>${esc(s.title)}</h2>` +
      (s.image ? '' : `<div class="text">${paras}</div>`);
    page.append(el);
    if (s.image) figure(el, s);
  });

  function figure(el, s) {
    const items = s.items || [];
    const wrap = document.createElement('div');
    wrap.className = 'figure' + (debug ? ' debug' : '');
    wrap.innerHTML = `
      <div class="view"><div class="zoom"><img src="${esc(s.image)}" alt="${esc(s.alt || s.title)}"></div></div>
      <div class="parts">
        <p class="parts-head">Point at a part to find it. Stay on it to zoom in.</p>
        <ol>${items.map((it, k) => `<li><button class="part" data-k="${k}"><span class="n">${String(k + 1).padStart(2, '0')}</span>` +
          `<span class="name">${esc(it.name)}</span>${it.detail ? `<span class="detail">${esc(it.detail)}</span>` : ''}</button></li>`).join('')}</ol>
      </div>`;
    el.append(wrap);
    const view = wrap.querySelector('.view'), zoom = wrap.querySelector('.zoom'), img = zoom.querySelector('img');
    const parts = [...wrap.querySelectorAll('.part')];
    let boxes = [], active = -1, timer = 0;

    const place = () => {                         // boxes are in image pixels; place them in % so they scale with it
      const W = img.naturalWidth, H = img.naturalHeight;
      boxes = items.map((it, k) => {
        const [x, y, w, h] = it.box || [0, 0, 0, 0], b = document.createElement('div');
        b.className = 'box'; b.dataset.k = k; b.dataset.n = k + 1;
        Object.assign(b.style, { left: `${100 * x / W}%`, top: `${100 * y / H}%`, width: `${100 * w / W}%`, height: `${100 * h / H}%` });
        zoom.append(b);
        return b;
      });
    };
    if (img.complete && img.naturalWidth) place(); else img.addEventListener('load', place);

    function zoomTo(k) {
      if (k < 0 || !items[k].box) { zoom.style.transform = ''; zoom.style.setProperty('--z', 1); return; }
      const W = img.naturalWidth, cw = view.clientWidth, ch = view.clientHeight, f = cw / W, [x, y, w, h] = items[k].box.map(v => v * f);
      const z = Math.min(Math.max(Math.min(cw / w, ch / h) * 0.55, 1), 4);
      const tx = Math.min(0, Math.max(cw - z * cw, cw / 2 - z * (x + w / 2)));
      const ty = Math.min(0, Math.max(ch - z * ch, ch / 2 - z * (y + h / 2)));
      zoom.style.transform = `translate(${tx}px, ${ty}px) scale(${z})`;
      zoom.style.setProperty('--z', z);
    }

    function show(k, hold) {
      clearTimeout(timer);
      if (k === active && hold === undefined) return;
      parts.forEach((p, j) => p.classList.toggle('on', j === k));
      parts.forEach(p => p.classList.remove('holding', 'zoomed'));
      boxes.forEach((b, j) => b.classList.toggle('on', j === k));
      active = k;
      if (k < 0) return zoomTo(-1);
      if (hold) {
        void parts[k].offsetWidth;               // restart the hold bar
        parts[k].classList.add('holding');
        timer = setTimeout(() => { parts[k].classList.replace('holding', 'zoomed'); zoomTo(k); }, HOLD);
      }
    }

    parts.forEach((p, k) => {
      p.addEventListener('mouseenter', () => show(k, true));
      p.addEventListener('focus', () => show(k, true));
      p.addEventListener('blur', () => show(-1));
    });
    wrap.querySelector('ol').addEventListener('mouseleave', () => show(-1));
    // pointing at the image lights up the part under the pointer (smallest box wins), without zooming
    view.addEventListener('mousemove', e => {
      if (zoom.style.transform) return;
      const r = img.getBoundingClientRect(), f = img.naturalWidth / r.width, x = (e.clientX - r.left) * f, y = (e.clientY - r.top) * f;
      let best = -1, area = Infinity;
      items.forEach((it, k) => {
        const [bx, by, bw, bh] = it.box || [];
        if (x >= bx && x <= bx + bw && y >= by && y <= by + bh && bw * bh < area) { best = k; area = bw * bh; }
      });
      if (best !== active) show(best);
    });
    view.addEventListener('mouseleave', () => { if (!zoom.style.transform) show(-1); });
    addEventListener('resize', () => active >= 0 && parts[active].classList.contains('zoomed') && zoomTo(active));
  }

  // the navbar link of the section in view
  const links = [...document.querySelectorAll('#links a')];
  const io = new IntersectionObserver(es => es.forEach(e => {
    if (e.isIntersecting) links.forEach(a => a.classList.toggle('on', a.hash === '#' + e.target.id));
  }), { rootMargin: '-40% 0px -55% 0px' });
  document.querySelectorAll('main section').forEach(s => io.observe(s));
})();
