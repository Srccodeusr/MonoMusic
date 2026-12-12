// Dot-matrix cat for the sign-in card. The cat is drawn once into a tiny greyscale mask (one pixel per dot), then rendered as
// round dots whose size follows the mask. The left side of the picture dissolves into loose dust, and the pupils follow the pointer.
// No image files: everything is generated here, so there is nothing to download or mis-cache.

const TAU = Math.PI * 2;
const smooth = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };

export function mountCat(canvas) {
  const ctx = canvas.getContext("2d"), reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let W = 0, H = 0, cell = 6, cols = 0, rows = 0, base, noise, dust, geo, raf = 0, last = 0;
  const ptr = { x: 0, y: 0, tx: 0, ty: 0 };

  function paintMask() {
    const m = document.createElement("canvas"); m.width = cols; m.height = rows;
    const g = m.getContext("2d"), grey = v => `rgb(${v * 255 | 0},${v * 255 | 0},${v * 255 | 0})`;
    g.fillStyle = "#000"; g.fillRect(0, 0, cols, rows);
    const hw = Math.min(cols * 0.7, rows * 0.55), u = hw / 100, cx = cols * 0.55, cy = rows * 0.5 - 8 * u;       // u: one "percent of head width"
    const P = (x, y) => [cx + x * u, cy + y * u];
    const poly = (pts, fill) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(...P(x, y)) : g.moveTo(...P(x, y))); g.closePath(); g.fillStyle = fill; g.fill(); };
    const line = (pts, v, w) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(...P(x, y)) : g.moveTo(...P(x, y))); g.strokeStyle = grey(v); g.lineWidth = w; g.lineCap = "round"; g.stroke(); };
    const ell = (x, y, rx, ry, rot, fill) => { g.beginPath(); g.ellipse(...P(x, y), rx * u, ry * u, rot, 0, TAU); g.fillStyle = fill; g.fill(); };

    // chest + neck, fading towards the bottom
    const ch = g.createLinearGradient(0, P(0, 40)[1], 0, rows); ch.addColorStop(0, grey(0.5)); ch.addColorStop(1, grey(0.12));
    poly([[-38, 40], [-52, 90], [-56, 140], [56, 140], [52, 90], [38, 40]], ch);
    // ears (outer, then darker inner)
    poly([[-47, -4], [-13, -27], [-41, -66]], grey(0.62)); poly([[47, -4], [13, -27], [41, -66]], grey(0.62));
    poly([[-40, -10], [-19, -24], [-38, -46]], grey(0.22)); poly([[40, -10], [19, -24], [38, -46]], grey(0.22));
    // head + cheeks with a soft highlight
    const hg = g.createRadialGradient(...P(-14, -8), 2, ...P(0, 6), 56 * u); hg.addColorStop(0, grey(0.86)); hg.addColorStop(0.7, grey(0.6)); hg.addColorStop(1, grey(0.4));
    ell(0, 8, 50, 40, 0, hg); ell(-34, 22, 21, 18, 0, grey(0.6)); ell(34, 22, 21, 18, 0, grey(0.6));
    // eyes (bright almonds; the pupils are added every frame)
    ell(-22, 4, 12.5, 6.2, -0.2, grey(0.98)); ell(22, 4, 12.5, 6.2, 0.2, grey(0.98));
    // nose + mouth (negative space)
    poly([[-4.5, 17], [4.5, 17], [0, 22]], grey(0.97));
    line([[0, 22], [0, 27], [-9, 31]], 0.06, Math.max(1, u * 1.6)); line([[0, 27], [9, 31]], 0.06, Math.max(1, u * 1.6));
    // whiskers reach out of the face
    for (const s of [-1, 1]) for (const k of [-1, 0, 1]) line([[s * 26, 21 + k * 3], [s * 66, 15 + k * 8]], 0.78, Math.max(0.8, u * 0.9));
    const d = g.getImageData(0, 0, cols, rows).data; base = new Float32Array(cols * rows);
    for (let i = 0; i < base.length; i++) base[i] = d[i * 4] / 255;
    geo = { eyes: [P(-22, 4), P(22, 4)], pw: 1.7 * u * 1.1, ph: 6.2 * u * 1.05, travel: 5.5 * u, hw };
  }

  function resize() {
    const r = canvas.getBoundingClientRect(); if (!r.width || !r.height) return;
    const dpr = Math.min(2, devicePixelRatio || 1); W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    cell = W < 380 ? 5 : 6; cols = Math.ceil(W / cell); rows = Math.ceil(H / cell);
    noise = new Float32Array(cols * rows); dust = new Float32Array(cols * rows);
    let s = 12345; const rnd = () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296;     // deterministic: same picture every load
    for (let i = 0; i < noise.length; i++) { noise[i] = rnd(); dust[i] = rnd(); }
    paintMask(); draw(0);
  }

  const LEVELS = 7;
  function draw(t) {
    if (!base) return;
    ctx.clearRect(0, 0, W, H);
    const buckets = Array.from({ length: LEVELS }, () => []);
    const [e0, e1] = geo.eyes, ex = ptr.x * geo.travel, ey = ptr.y * geo.travel * 0.5;
    for (let j = 0; j < rows; j++) for (let i = 0; i < cols; i++) {
      const k = j * cols + i, xn = i / cols;
      let v = base[k];
      // pupils: dark slits that slide inside the eyes with the pointer
      for (const e of [e0, e1]) {
        const dx = (i - (e[0] + ex)) / geo.pw, dy = (j - (e[1] + ey)) / geo.ph;
        if (dx * dx + dy * dy < 4) v *= 1 - 0.96 * Math.exp(-(dx * dx * 1.2 + dy * dy * 0.5));
      }
      // dissolve to the left, with loose dust drifting off the cat
      const keep = smooth(0.1, 0.66, xn + (noise[k] - 0.5) * 0.34);
      v *= keep;
      if (v < 0.05 && dust[k] < 0.05 * (1 - keep) * (base[k] > 0.02 || xn < 0.45 ? 1 : 0.2)) v = 0.28 + dust[k] * 4;
      v = Math.max(v, 0.07);                                                  // faint dot grid across the whole panel
      v *= 0.94 + 0.06 * Math.sin(t * 0.0016 + i * 0.16 + j * 0.09);          // slow shimmer
      const lv = Math.min(LEVELS - 1, Math.round(v * (LEVELS - 1)));
      buckets[lv].push(i, j);
    }
    for (let lv = 0; lv < LEVELS; lv++) {
      const f = lv / (LEVELS - 1), r = cell * (0.12 + 0.4 * f); ctx.fillStyle = `rgba(236,236,236,${0.16 + 0.8 * f})`; ctx.beginPath();
      const b = buckets[lv]; for (let n = 0; n < b.length; n += 2) { const x = (b[n] + 0.5) * cell, y = (b[n + 1] + 0.5) * cell; ctx.moveTo(x + r, y); ctx.arc(x, y, r, 0, TAU); }
      ctx.fill();
    }
  }

  function frame(t) {
    raf = requestAnimationFrame(frame);
    if (t - last < 40) return; last = t;                                         // ~25 fps is plenty for dots
    ptr.x += (ptr.tx - ptr.x) * 0.12; ptr.y += (ptr.ty - ptr.y) * 0.12; draw(t);
  }
  const onMove = e => { const r = canvas.getBoundingClientRect(); ptr.tx = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width * 0.55)) / (innerWidth * 0.4))); ptr.ty = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height * 0.45)) / (innerHeight * 0.4))); };

  const ro = new ResizeObserver(resize); ro.observe(canvas); resize();
  if (!reduce) { addEventListener("pointermove", onMove, { passive: true }); raf = requestAnimationFrame(frame); }
  return () => { cancelAnimationFrame(raf); ro.disconnect(); removeEventListener("pointermove", onMove); };
}
