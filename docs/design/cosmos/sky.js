{
const $ = (q) => document.querySelector(q);
const TAU = Math.PI * 2, clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), mix = (a, b, t) => a + (b - a) * t;
const ease = (t) => t * t * (3 - 2 * t);
const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
let seed = 7;
const rnd = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
const pale = (c, t = .55) => c.map((v) => Math.round(mix(v, 255, t)));

/* ---------- Glyphs: our own marks, cut as tapered strokes. None is a real futhark letter. ---------- */
const cut = (x1, y1, x2, y2, w = 1.25) => {
  const l = Math.hypot(x2 - x1, y2 - y1) || 1, dx = (x2 - x1) / l, dy = (y2 - y1) / l, nx = -dy * w, ny = dx * w, e = .5;
  const f = (a, b) => `${a.toFixed(2)} ${b.toFixed(2)}`;
  return `M${f(x1 - dx * w, y1 - dy * w)}L${f(x1 + nx, y1 + ny)}L${f(x2 + nx * e, y2 + ny * e)}L${f(x2 + dx * w * .7, y2 + dy * w * .7)}L${f(x2 - nx * e, y2 - ny * e)}L${f(x1 - nx, y1 - ny)}Z`;
};
const line = (...p) => { let d = ''; for (let i = 0; i < p.length - 2; i += 2) d += cut(p[i], p[i + 1], p[i + 2], p[i + 3]); return d; };
const ring = (x, y, r, n = 8, from = 0, to = n) => { const p = []; for (let i = from; i <= to; i++) p.push(x + r * Math.sin(i / n * TAU), y - r * Math.cos(i / n * TAU)); return line(...p); };
const dot = (x, y, r = 1.7) => `M${x} ${y - r}L${x + r} ${y}L${x} ${y + r}L${x - r} ${y}Z`;
const GLYPH = {
  person: ring(0, -5, 3.6) + line(-7.5, 9, -5.5, 3, 0, 1.4, 5.5, 3, 7.5, 9),
  group: ring(0, -6, 2.8, 6) + ring(-6.4, 5, 2.8, 6) + ring(6.4, 5, 2.8, 6) + line(-1.8, -2.6, -4.8, 2) + line(1.8, -2.6, 4.8, 2) + line(-2.8, 5.6, 2.8, 5.6),
  situation: line(-3, -8, -8, -8, -8, 8, 8, 8, 8, -8, 3, -8) + dot(0, 0, 2.4),
  event: line(-9, 4, 9, 4) + line(0, -3, 0, 9) + dot(0, -7.5, 2.4),
  feeling: line(0, -9.5, -6.2, 1, -4.4, 7, 0, 9, 4.4, 7, 6.2, 1, 0, -9.5) + line(-2.4, 3, 0, 5.2, 2.4, 3),
  sensation: dot(-7.5, 0, 2.2) + line(-4, -4.5, -1.6, 0, -4, 4.5) + line(.6, -7, 4, 0, .6, 7) + line(5, -9, 9, 0, 5, 9),
  belief: line(-9.5, 0, -4, -5.4, 4, -5.4, 9.5, 0, 4, 5.4, -4, 5.4, -9.5, 0) + line(0, -2.8, 0, 2.8),
  behaviour: line(8, 8, -8, 8, -8, -8, 8, -8, 8, 3, -3, 3, -3, -3, 3, -3),
  need: ring(0, 1.5, 7.4, 10, 2, 8) + line(0, -9, 0, 1) + dot(0, 4.6, 1.8),
  value: line(-5, -7, 5, -7, 9, -2, 0, 9, -9, -2, -5, -7) + line(-8, -2, 8, -2),
  goal: line(-9, 9, 0, -3, 9, 9) + line(-3.6, 9, 0, 4.4, 3.6, 9) + dot(0, -7.8, 2),
  trait: line(-9, -7, 9, -7) + line(-6, -1.6, 9, -1.6) + line(-9, 3.8, 4, 3.8) + line(-4, 9, 9, 9),
  role: line(-7.5, -8, 7.5, -8, 6.6, 3, 0, 9, -6.6, 3, -7.5, -8) + dot(-3, -2, 1.7) + dot(3, -2, 1.7),
};
const PATH = Object.fromEntries(Object.entries(GLYPH).map(([k, d]) => [k, new Path2D(d)]));
const svg = (type, c, size = 26) => `<svg viewBox="-12 -12 24 24" width="${size}" height="${size}" fill="${rgba(pale(c), 1)}" aria-hidden="true"><path d="${GLYPH[type]}"/></svg>`;

/* ---------- The world. Positions are worked out once and never move. ---------- */
const canvas = $('#sky'), g = canvas.getContext('2d');
let w, h, ox, oy, V, phone, sharp = 2;
const R = 330;
function size() {
  const r = Math.min(devicePixelRatio || 1, sharp);
  w = innerWidth; h = innerHeight; canvas.width = w * r; canvas.height = h * r; g.setTransform(r, 0, 0, r, 0, 0);
  phone = w <= 760;
  if (phone) { ox = w / 2; oy = 96 + (h * .58 - 96) / 2; V = Math.max(60, Math.min(w, h * .58 - 96)); }
  else { ox = (w + 356) / 2; oy = 66 + (h - 156) / 2; V = Math.max(60, Math.min(w - 380, h - 130)); }
}
size();
const tall = h > w * 1.1;
for (const [id, a] of Object.entries(AREAS)) {
  const t = -Math.PI / 2 + Math.PI / 5 + TAU / 5 * a.at;
  Object.assign(a, { id, x: a.at === null ? 0 : Math.cos(t) * (tall ? 760 : 1180), y: a.at === null ? 0 : Math.sin(t) * (tall ? 1300 : 880), cons: [], glow: a.light });
}
const RUNES = [], LINKS = [], BY = {};
for (const c of CONS) { c.a = AREAS[c.area]; c.a.cons.push(c); }
for (const a of Object.values(AREAS)) {
  const off = rnd() * TAU, n = a.cons.length;
  a.cons.forEach((c, i) => {
    const t = off + i / n * TAU, d = n === 1 ? 40 : n === 2 ? 150 : 185;
    c.x = a.x + Math.cos(t) * d; c.y = a.y + Math.sin(t) * d; c.id = 'c' + CONS.indexOf(c);
    c.r = c.runes.map(([type, name, n, st, quote, fresh]) => {
      const r = { id: 'n' + RUNES.length, type, name, n, st, quote, c, a, hidden: !!fresh, fresh, x: 0, y: 0, k: 1, ph: rnd() * TAU, born: -1e9 };
      RUNES.push(r); BY[name] = r; return r;
    });
    // A small spring layout, run to rest, so linked runes sit together.
    c.r.forEach((r, j) => { const q = j / c.r.length * TAU + rnd() * .5; r.x = Math.cos(q) * 50; r.y = Math.sin(q) * 50; });
    for (let k = 0; k < 400; k++) {
      for (const p of c.r) for (const q of c.r) if (p !== q) { const dx = p.x - q.x, dy = (p.y - q.y) * 1.25, d2 = dx * dx + dy * dy + 20, f = 420 / d2; p.x += dx * f * .06; p.y += dy * f * .06; }
      for (const [i, j] of c.links) { const p = c.r[i], q = c.r[j], dx = q.x - p.x, dy = q.y - p.y, d = Math.hypot(dx, dy) || 1, f = (d - 46) / d * .03; p.x += dx * f; p.y += dy * f; q.x -= dx * f; q.y -= dy * f; }
    }
    const mx = c.r.reduce((s, r) => s + r.x, 0) / c.r.length, my = c.r.reduce((s, r) => s + r.y, 0) / c.r.length;
    const far = Math.max(...c.r.map((r) => Math.hypot(r.x - mx, r.y - my)));
    const f = Math.min(1.5, (c.r.length > 4 ? 84 : 66) / far);
    for (const r of c.r) { r.x = c.x + (r.x - mx) * f; r.y = c.y + (r.y - my) * f; }
    for (const [i, j, rel] of c.links) LINKS.push({ a: c.r[i], b: c.r[j], rel, inner: true });
  });
}
for (const [p, q, rel, guess] of CROSS) LINKS.push({ a: BY[p], b: BY[q], rel, guess });
// Quieter runes: said once or twice. "born" is the fill level at which they appear.
const DUST = [];
for (const a of Object.values(AREAS)) {
  const total = Math.round(230 * (a.light * .85 + .1));
  for (let i = 0; i < total; i++) {
    const near = rnd() < .62 ? a.cons[Math.floor(rnd() * a.cons.length)] : null;
    const t = rnd() * TAU, d = near ? 30 + Math.pow(rnd(), .7) * 85 : Math.pow(rnd(), .6) * R * .95;
    const x = (near || a).x + Math.cos(t) * d, y = (near || a).y + Math.sin(t) * d;
    if (RUNES.some((r) => Math.hypot(r.x - x, r.y - y) < 15)) continue;
    DUST.push({ id: 'd' + DUST.length, dust: true, type: rnd() < .75 ? 'event' : 'situation', name: `${QUIET[Math.floor(rnd() * 16)]}, ${MONTHS[Math.floor(rnd() * 12)]}`, a, c: near || a.cons.reduce((p, c) => Math.hypot(c.x - x, c.y - y) < Math.hypot(p.x - x, p.y - y) ? c : p), x, y, n: 1, st: 's', k: 0, ph: rnd() * TAU, lv: i < total * .05 ? 0 : i < total * .28 ? 1 : 2 });
  }
}

/* ---------- Textures ---------- */
const grid = new Float32Array(65536).map(() => rnd());
const noise = (x, y) => { const xi = Math.floor(x), yi = Math.floor(y), u = ease(x - xi), v = ease(y - yi), at = (i, j) => grid[((yi + j) & 255) * 256 + ((xi + i) & 255)]; return mix(mix(at(0, 0), at(1, 0), u), mix(at(0, 1), at(1, 1), u), v); };
const fbm = (x, y) => noise(x, y) * .5 + noise(x * 2.1, y * 2.1) * .27 + noise(x * 4.3, y * 4.3) * .15 + noise(x * 8.7, y * 8.7) * .08;
function nebula(a, i) {
  const n = 240, c = document.createElement('canvas'); c.width = c.height = n;
  const x2 = c.getContext('2d'), im = x2.createImageData(n, n), rot = i * 1.1, s = i * 31;
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const u = x / n * 2 - 1, v = y / n * 2 - 1, p = (u * Math.cos(rot) - v * Math.sin(rot)) * .92, q = (u * Math.sin(rot) + v * Math.cos(rot)) * 1.25;
    const d = Math.sqrt(p * p + q * q), fall = clamp(1 - d); if (!fall || Math.hypot(u, v) > .99) continue;
    const m = fbm(u * 2.2 + s, v * 2.2 + s), f = fbm(u * 2.6 + m * 2.6 + s, v * 2.6 - m * 2.2 + 9 + s);
    const dens = Math.pow(clamp((f - .3) * 2.1), 1.7) * ease(fall) * 1.15 + Math.pow(fall, 5) * .16, t = clamp((m - .35) * 2.4), k = (y * n + x) * 4;
    for (let j = 0; j < 3; j++) im.data[k + j] = mix(a.c[j], a.c2[j], t);
    im.data[k + 3] = clamp(dens) * 235;
  }
  x2.putImageData(im, 0, 0); return c;
}
function flare(c) {
  const n = 64, e = document.createElement('canvas'); e.width = e.height = n;
  const x = e.getContext('2d'), q = x.createRadialGradient(32, 32, 0, 32, 32, 32);
  q.addColorStop(0, '#fff'); q.addColorStop(.1, rgba(pale(c, .75), 1)); q.addColorStop(.22, rgba(c, .5)); q.addColorStop(.5, rgba(c, .13)); q.addColorStop(1, rgba(c, 0));
  x.fillStyle = q; x.fillRect(0, 0, n, n); return e;
}
Object.values(AREAS).forEach((a, i) => { a.neb = nebula(a, i + 1); a.flare = flare(a.c); });
const STARS = Array.from({ length: 900 }, () => ({ x: rnd(), y: rnd(), d: .02 + Math.pow(rnd(), 3) * .16, r: .4 + Math.pow(rnd(), 6) * 1.3, a: .25 + rnd() * .6, ph: rnd() * TAU }));

/* ---------- State ---------- */
let fill = 1, sel = null, route = null, hover = null, dim = 1, waiting = false, placed = false;
let at = { lv: 0, a: null, c: null }, flight = null, pills = [];
const cam = { x: 0, y: 0, s: 1 };
const shownC = (c) => fill > 0 || c.early;
const shown = (r) => !r.hidden && (r.dust ? r.lv <= fill : shownC(r.c));
const zoomOf = () => {
  const xs = Object.values(AREAS), bx = Math.max(...xs.map((a) => Math.abs(a.x))) + 270, y0 = Math.min(...xs.map((a) => a.y)) - 270, y1 = Math.max(...xs.map((a) => a.y)) + (phone ? 400 : 290), by = (y1 - y0) / 2;
  const U = Math.min((phone ? w : w - 370) / (bx * 2), (phone ? V : Math.max(60, h - 150)) / (by * 2)), G = V / 690, C = V / 215;
  return { U, G, C, y: (y0 + y1) / 2 };
};
let Z = zoomOf(); cam.s = Z.U; cam.y = Z.y;
const X = (x) => (x - cam.x) * cam.s + ox, Y = (y) => (y - cam.y) * cam.s + oy;
// On a route, steps that sit close together are eased apart on screen and tied back to their stars.
function spread() {
  const p = route.steps.map((n) => BY[n]), L = phone ? 60 : 450;
  for (const r of p) { r.sx = X(r.x); r.sy = Y(r.y); }
  for (let k = 0; k < 60; k++) for (let i = 0; i < p.length; i++) for (let j = i + 1; j < p.length; j++) {
    const a = p[i], b = p[j], dx = b.sx - a.sx, dy = b.sy - a.sy, d = Math.hypot(dx, dy) || 1, gap = phone ? 84 : 128;
    if (d < gap) { const f = (gap - d) / d * .25; a.sx -= dx * f; a.sy -= dy * f; b.sx += dx * f; b.sy += dy * f; }
  }
  for (const r of p) { r.sx = clamp(r.sx, L, w - 70); r.sy = clamp(r.sy, 110, h * (phone ? .5 : .84)); }
}
const PX = (r) => route && r.sx !== undefined && route.steps.includes(r.name) ? r.sx : X(r.x), PY = (r) => route && r.sy !== undefined && route.steps.includes(r.name) ? r.sy : Y(r.y);
const linksOf = (r) => LINKS.filter((l) => (l.a === r || l.b === r) && shown(l.a) && shown(l.b));

// Smooth zoom-and-pan (van Wijk and Nuij): pulls back on a long trip, then dives.
function fly(x, y, s) {
  const p = { x: cam.x, y: cam.y, w: V / cam.s }, q = { x, y, w: V / s };
  if (still) { Object.assign(cam, { x, y, s }); flight = { t: 1, d: 1, f: () => ({ x, y, w: q.w }) }; return; }
  const dx = q.x - p.x, dy = q.y - p.y, d2 = dx * dx + dy * dy, d1 = Math.sqrt(d2), rho = 1.3, r2 = rho * rho;
  let S, f;
  if (d2 < 1) { S = Math.abs(Math.log(q.w / p.w)) / rho; f = (t) => ({ x: p.x + dx * t, y: p.y + dy * t, w: p.w * Math.pow(q.w / p.w, t) }); }
  else {
    const b0 = (q.w * q.w - p.w * p.w + r2 * r2 * d2) / (2 * p.w * r2 * d1), b1 = (q.w * q.w - p.w * p.w - r2 * r2 * d2) / (2 * q.w * r2 * d1);
    const r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0), r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1); S = (r1 - r0) / rho;
    f = (t) => { const s = t * S, c0 = Math.cosh(r0), u = p.w / (r2 * d1) * (c0 * Math.tanh(rho * s + r0) - Math.sinh(r0)); return { x: p.x + u * dx, y: p.y + u * dy, w: p.w * c0 / Math.cosh(rho * s + r0) }; };
  }
  flight = { t: 0, d: clamp(S * 620, 500, 2600), f };
}
function go(id, keep) {
  hover = null; route = null; sel = null;
  if (id === 'u') { at = { lv: 0, a: null, c: null }; fly(0, Z.y, Z.U); }
  else if (AREAS[id]) { at = { lv: 1, a: AREAS[id], c: null }; fly(at.a.x, at.a.y, Z.G); }
  else if (id[0] === 'c') { const c = CONS[+id.slice(1)]; at = { lv: 2, a: c.a, c }; fly(c.x, c.y, Z.C); }
  else if (id[0] === 'r') {
    route = ROUTES.find((r) => r.id === id); at = { lv: 0, a: null, c: null };
    const p = route.steps.map((n) => BY[n]), xs = p.map((r) => r.x), ys = p.map((r) => r.y), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    fly((x0 + x1) / 2, (y0 + y1) / 2, Math.min((phone ? w - 130 : w - 640) / (x1 - x0 + 1), (V - 120) / (y1 - y0 + 1), Z.G * 1.4));
  } else { const r = (id[0] === 'd' ? DUST : RUNES)[+id.slice(1)]; sel = r; at = { lv: 2, a: r.a, c: r.c }; fly(r.x, r.y, Math.max(Z.C * 1.12, keep ? cam.s : 0)); }
  panel(); if (!phone) $('#here').scrollTop = 0; else $('#here').scrollTo(0, 0);
}
function up() { if (route || at.lv === 1) go('u'); else if (sel) go(sel.c.id); else if (at.lv === 2) go(at.a.id); }
function sense() { // Where a free pan or zoom has left you
  if (flight || route) return;
  const lv = cam.s < Math.sqrt(Z.U * Z.G) ? 0 : cam.s < Math.sqrt(Z.G * Z.C) ? 1 : 2;
  const near = (l) => l.reduce((p, c) => Math.hypot(c.x - cam.x, c.y - cam.y) < Math.hypot(p.x - cam.x, p.y - cam.y) ? c : p);
  let a = lv ? near(Object.values(AREAS)) : null; if (a && Math.hypot(a.x - cam.x, a.y - cam.y) > R * 1.5) a = null;
  let c = lv === 2 && a ? near(a.cons.filter(shownC)) : null;
  const n = { lv: a ? lv : 0, a, c };
  if (sel && lv < 2) sel = null; else if (sel) { n.a = sel.a; n.c = sel.c; }
  if (n.lv !== at.lv || n.a !== at.a || n.c !== at.c) { at = n; panel(); }
}

/* ---------- Drawing ---------- */
let labels = [];
const FONT = "Marcellus,'Iowan Old Style',Georgia,serif";
const say = (text, x, y, px, pri, al, c = [241, 238, 251], o = {}) => { if (al > .03) labels.push({ text, x, y, px, pri, al, c, ...o }); };
function wrap(t, n = 17) { if (t.length <= n) return [t]; const ws = t.split(' '), out = ['']; for (const s of ws) { if ((out.at(-1) + ' ' + s).trim().length > n && out.at(-1)) out.push(s); else out[out.length - 1] = (out.at(-1) + ' ' + s).trim(); } return out; }
function putLabels() {
  const used = []; g.textAlign = 'center'; g.lineJoin = 'round';
  for (const l of labels.sort((a, b) => b.pri - a.pri)) {
    g.font = `${l.px}px ${l.sans ? 'Figtree,sans-serif' : FONT}`;
    const rows = l.one ? [l.text] : wrap(l.text), tw = Math.max(...rows.map((r) => g.measureText(r).width)), lh = l.px * 1.12, th = rows.length * lh;
    const tries = [[l.x, l.y + l.px], ...(l.gap ? [[l.x, l.y - l.gap * 2 - th + l.px], [l.x + l.gap + tw / 2 + 6, l.y - l.gap - th / 2 + l.px * .9], [l.x - l.gap - tw / 2 - 6, l.y - l.gap - th / 2 + l.px * .9]] : [])];
    let spot = null;
    for (const [x, y] of tries) { const b = [x - tw / 2 - 5, y - l.px, x + tw / 2 + 5, y - l.px + th + 3]; if (!used.some((u) => b[0] < u[2] && b[2] > u[0] && b[1] < u[3] && b[3] > u[1])) { spot = [x, y, b]; break; } }
    if (!spot) { if (!l.must) continue; spot = [tries[0][0], tries[0][1], [0, 0, 0, 0]]; }
    used.push(spot[2]);
    rows.forEach((r, i) => { g.lineWidth = 4; g.strokeStyle = `rgba(5,4,13,${l.al * .75})`; g.strokeText(r, spot[0], spot[1] + i * lh); g.fillStyle = rgba(l.c, l.al); g.fillText(r, spot[0], spot[1] + i * lh); });
  }
}
function bend(p, q, k = .16) { const x1 = PX(p), y1 = PY(p), x2 = PX(q), y2 = PY(q); return [x1, y1, (x1 + x2) / 2 - (y2 - y1) * k, (y1 + y2) / 2 + (x2 - x1) * k, x2, y2]; }
const on = (b, t) => [(1 - t) ** 2 * b[0] + 2 * t * (1 - t) * b[2] + t * t * b[4], (1 - t) ** 2 * b[1] + 2 * t * (1 - t) * b[3] + t * t * b[5]];
function thread(p, q, al, o = {}) {
  const b = bend(p, q, o.k), gr = g.createLinearGradient(b[0], b[1], b[4], b[5]), c = o.clash ? [255, 156, 138] : null;
  for (const [wd, a] of [[7, .13], [1.6, .9]]) {
    gr.addColorStop(0, rgba(c || pale(p.a.c, .3), 1)); gr.addColorStop(1, rgba(c || pale(q.a.c, .3), 1));
    g.globalAlpha = al * a; g.strokeStyle = gr; g.lineWidth = wd; g.setLineDash(o.dash && wd < 3 ? [3, 7] : []); g.beginPath(); g.moveTo(b[0], b[1]); g.quadraticCurveTo(b[2], b[3], b[4], b[5]); g.stroke();
  }
  g.setLineDash([]); g.globalAlpha = 1;
  if (o.arrow) { const [x, y] = on(b, .53), [x0, y0] = on(b, .47), t = Math.atan2(y - y0, x - x0); g.save(); g.translate(x, y); g.rotate(t); g.fillStyle = rgba(pale(q.a.c, .6), al); g.beginPath(); g.moveTo(8, 0); g.lineTo(-5, -5); g.lineTo(-2, 0); g.lineTo(-5, 5); g.fill(); g.restore(); }
  return b;
}
function draw(now) {
  const T = still ? 0 : now / 1000, s = cam.s, t1 = clamp(Math.log(s / Z.U) / Math.log(Z.G / Z.U)), t2 = clamp(Math.log(s / Z.G) / Math.log(Z.C / Z.G));
  labels = []; pills = []; if (route) spread();
  g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; g.fillStyle = '#05040d'; g.fillRect(0, 0, w, h);
  const vg = g.createRadialGradient(ox, oy, 0, ox, oy, Math.max(w, h) * .75); vg.addColorStop(0, 'rgba(38,26,74,.42)'); vg.addColorStop(1, 'rgba(5,4,13,0)'); g.fillStyle = vg; g.fillRect(0, 0, w, h);
  g.fillStyle = '#dcd6ff';
  for (const p of STARS) { // far stars drift less than the map does
    const z = Math.pow(s / Z.U, p.d * .6), m = (v, n) => ((v % n) + n) % n;
    g.globalAlpha = p.a * (.75 + .25 * Math.sin(T * .7 + p.ph)) * (.4 + .6 * dim); g.fillRect(m((p.x * w - cam.x * p.d * .35 - w / 2) * z + w / 2, w), m((p.y * h - cam.y * p.d * .35 - h / 2) * z + h / 2, h), p.r, p.r);
  }
  g.globalCompositeOperation = 'lighter';
  const quiet = sel || route ? .45 : 1;
  for (const a of Object.values(AREAS)) {
    const goal = clamp(a.light * [.5, .9, 1.1][fill], .1, 1); a.glow += (goal - a.glow) * (still ? 1 : .05);
    const r = R * 1.55 * s * (1 + .012 * Math.sin(T * .25 + a.x)), x = X(a.x), y = Y(a.y); if (x + r < 0 || x - r > w || y + r < 0 || y - r > h) continue;
    g.globalAlpha = clamp((.12 + .88 * a.glow) * mix(1, .5, t2) * mix(quiet, 1, .3) * (hover === a ? 1.2 : 1)) * dim; g.drawImage(a.neb, x - r, y - r, r * 2, r * 2);
  }
  const near = sel ? new Set([sel, ...linksOf(sel).flatMap((l) => [l.a, l.b])]) : route ? new Set(route.steps.map((n) => BY[n])) : null;

  // Constellation lines
  for (const l of LINKS) {
    if (!l.inner || !shown(l.a) || !shown(l.b)) continue;
    const c = l.a.c, mine = at.c === c || hover === c, al = (near ? .1 : mix(mix(.3, .55, t1), mine ? .75 : .2, t2)) * (hover === c ? 1.3 : 1) * dim;
    const x1 = X(l.a.x), y1 = Y(l.a.y), x2 = X(l.b.x), y2 = Y(l.b.y); if (Math.max(x1, x2) < 0 || Math.min(x1, x2) > w || Math.max(y1, y2) < 0 || Math.min(y1, y2) > h) continue;
    g.globalAlpha = clamp(al); g.strokeStyle = rgba(pale(l.a.a.c, .35), 1); g.lineWidth = mix(.7, 1.2, t2); g.setLineDash(c.guess && !c.kept && t1 > .5 ? [3, 6] : []); g.beginPath(); g.moveTo(x1, y1); g.lineTo(x2, y2); g.stroke();
  }
  g.setLineDash([]);

  // Threads for a chosen rune, and routes
  if (sel) for (const l of linksOf(sel)) {
    const o = l.a === sel ? l.b : l.a, b = thread(l.a, l.b, dim, { dash: l.guess, clash: l.rel === 'blocks', k: l.inner ? .08 : 0 });
    const seen = X(o.x) > (phone ? 0 : 370) && X(o.x) < w - 20 && Y(o.y) > 70 && Y(o.y) < (phone ? h * .57 : h - 80);
    if (seen) { const [x, y] = on(b, .5); say(REL[l.rel][l.a === sel ? 0 : 1], x, y - 9, 14, 5, .85 * dim, [201, 194, 226], { sans: 1, one: 1 }); }
    else pills.push({ r: o, dx: X(o.x) - X(sel.x), dy: Y(o.y) - Y(sel.y) });
  }
  if (route) for (let i = 0; i < route.steps.length - 1; i++) thread(BY[route.steps[i]], BY[route.steps[i + 1]], dim, { clash: route.clash, dash: route.clash, arrow: !route.clash, k: i ? .22 : -.2 });

  // Quiet runes, then runes
  for (const r of DUST) {
    r.k += ((shown(r) ? 1 : 0) - r.k) * (still ? 1 : .04); if (r.k < .02) continue;
    const x = X(r.x), y = Y(r.y); if (x < -20 || x > w + 20 || y < -20 || y > h + 20) continue;
    const big = r === sel || r === hover, z = mix(mix(4.4, 5.5, t1), 9, t2) * (big ? 2.2 : 1);
    g.globalAlpha = clamp((near && !big ? .22 : mix(.75, at.c === r.c ? .6 : .22, t2)) * r.k * (.8 + .2 * Math.sin(T * .9 + r.ph)) * (big ? 2 : 1)) * dim; g.drawImage(r.a.flare, x - z, y - z, z * 2, z * 2);
    if (big) say(r.name, x, y + 12, 15, 30, dim, undefined, { gap: 12 });
  }
  for (const r of RUNES) {
    if (!shown(r)) { r.k = 0; continue; }
    const age = (now - r.born) / 1000, mine = near ? near.has(r) : at.c === r.c || t2 < .3 || hover === r.c;
    const goal = mine ? 1 : near ? .2 : mix(1, .35, t2); r.k += (goal - r.k) * (still ? 1 : .12);
    let x = PX(r), y = PY(r), arrive = 1;
    if (route && mine && Math.hypot(x - X(r.x), y - Y(r.y)) > 4) { g.globalAlpha = .5 * dim; g.strokeStyle = rgba(r.a.c, 1); g.lineWidth = 1; g.beginPath(); g.moveTo(X(r.x), Y(r.y)); g.lineTo(x, y); g.stroke(); }
    if (age < 2.4 && !still) { arrive = ease(clamp(age / 1.9)); if (age < 0) continue; const a0 = 1 - arrive; x = mix(x, w * .62 + Math.sin(age * 3) * 30, a0); y = mix(y, h + 30, a0); }
    if (x < -90 || x > w + 90 || y < -90 || y > h + 90) continue;
    const mass = Math.sqrt(r.n), tw = .9 + .1 * Math.sin(T * 1.1 + r.ph), glyph = ease(clamp((t2 - .45) / .4)) * (arrive > .97 ? 1 : 0) || (route && mine && !flight ? 1 : 0);
    const flash = age > 1.8 && age < 4 && !still ? 1 - (age - 1.8) / 2.2 : r.lit ? .25 : 0;
    const z = mix(mix(6.6, 8.5, t1), 13, t2) * (.45 + mass * .36) * tw * (1 + flash * 2.2) * (hover === r || r === sel ? 1.35 : 1);
    g.globalCompositeOperation = 'lighter'; g.globalAlpha = r.k * dim * mix(1, .5, glyph); g.drawImage(r.a.flare, x - z * 1.6, y - z * 1.6, z * 3.2, z * 3.2);
    if (glyph > .02) {
      const q = (9.5 + mass * 2.5) * (phone ? .82 : 1) * (r === sel ? 1.25 : 1), col = pale(r.a.c, .5);
      g.globalCompositeOperation = 'source-over'; g.globalAlpha = glyph * r.k * dim; g.fillStyle = 'rgba(9,7,22,.86)'; g.beginPath(); g.arc(x, y, q * 1.55, 0, TAU); g.fill();
      g.strokeStyle = rgba(r.a.c, .85); g.lineWidth = r === sel ? 2 : 1.2; g.setLineDash(r.st === 'g' ? [3, 5] : []); g.stroke(); g.setLineDash([]);
      if (r.st === 'o') { g.globalAlpha *= .6; g.beginPath(); g.arc(x, y, q * 1.55 + 4, 0, TAU); g.stroke(); g.globalAlpha = glyph * r.k * dim; }
      g.save(); g.translate(x, y); g.scale(q / 10.5, q / 10.5); g.shadowColor = rgba(r.a.c, 1); g.shadowBlur = r === sel || hover === r ? 22 : 9; g.fillStyle = rgba(col, 1); g.fill(PATH[r.type]); g.restore();
      say(r.name, x, y + q * 1.55 + 5, r === sel ? 19 : phone ? 14 : 16, 10 + r.n + (mine ? 20 : 0) + (r === sel ? 50 : 0), glyph * dim * (mine ? 1 : near ? .12 : .3), undefined, { gap: q * 1.55 + 5, must: mine });
    } else if (hover === r || route && mine) say(r.name, x, y + 14, 16, 40, dim, undefined, { gap: 14, must: 1 });
    g.globalCompositeOperation = 'lighter';
  }
  g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1;
  // Names by distance
  const calm = near ? .28 : 1;
  for (const a of Object.values(AREAS)) {
    const al = (1 - ease(clamp((t1 - .45) / .4))) * dim * calm; say(a.name, X(a.x), Y(a.y + (phone ? 215 : 235)), phone ? 17 : 25, 60, al * mix(.6, 1, clamp(a.glow * 1.6)), pale(a.c, .65), { one: 1, must: 1 });
    for (const c of a.cons) if (shownC(c)) {
      const e = ease(clamp((t1 - .5) / .4)) * (1 - ease(clamp((t2 - .4) / .3)));
      const low = Math.max(...c.r.filter(shown).map((r) => r.y)); say(c.name, X(c.x), Y(low) + 14, phone ? 17 : 21, 50, Math.max(e, hover === c && t2 < .4 ? 1 : 0) * dim * (at.a === a ? 1 : .4) * calm, pale(a.c, .7), { must: 1 });
    }
  }
  putLabels();
  // Signs at the edge for linked runes that are out of view
  if (phone) pills = [];
  const L = phone ? 10 : 372, Rt = w - 12, Tp = phone ? 104 : 70, Bt = phone ? h * .56 : h - 84; const boxes = []; g.font = '15px Figtree,sans-serif'; g.textAlign = 'left';
  for (const p of pills) {
    const text = `${p.r.name}  ·  ${p.r.a.name}`, tw = Math.min(g.measureText(text).width + 40, Rt - L), px = X(sel.x), py = Y(sel.y);
    const k = Math.min(p.dx > 0 ? (Rt - px) / p.dx : (L - px) / p.dx, p.dy > 0 ? (Bt - py) / p.dy : (Tp - py) / p.dy);
    let x = clamp(px + p.dx * k - tw / 2, L, Rt - tw), y = clamp(py + p.dy * k - 17, Tp, Bt - 34), dir = y > h / 2 ? -1 : 1;
    for (let i = 0; i < 8 && boxes.some((b) => x < b.x + b.w + 6 && x + tw + 6 > b.x && y < b.y + 40 && y + 40 > b.y); i++) y += dir * 40;
    p.box = { x, y, w: tw }; boxes.push(p.box); if (flight) continue;
    g.globalAlpha = dim; g.fillStyle = hover === p.r ? 'rgba(52,43,92,.96)' : 'rgba(17,14,36,.92)'; g.strokeStyle = rgba(p.r.a.c, .7); g.lineWidth = 1; g.beginPath(); g.roundRect(x, y, tw, 34, 17); g.fill(); g.stroke();
    g.save(); g.translate(x + 17, y + 17); g.rotate(Math.atan2(p.dy, p.dx)); g.fillStyle = rgba(p.r.a.c, 1); g.beginPath(); g.moveTo(6, 0); g.lineTo(-4, -5); g.lineTo(-4, 5); g.fill(); g.restore();
    g.fillStyle = '#f1eefb'; g.fillText(text, x + 29, y + 22, tw - 38);
  }
  g.globalAlpha = 1;
}
let last = 0, slow = 0;
function frame(now) {
  requestAnimationFrame(frame);
  if (innerWidth < 40 || innerHeight < 40) return;
  const gap = now - last, dt = clamp(gap, 0, 50); last = now;
  if (gap < 400) slow = slow * .95 + gap * .05;
  if (slow > 38 && sharp > 1) { sharp = 1; slow = 0; size(); }
  if (![cam.x, cam.y, cam.s].every(Number.isFinite) || cam.s <= 0) { flight = null; Object.assign(cam, { x: 0, y: Z.y, s: Z.U }); }
  if (flight) { flight.t = Math.min(1, flight.t + dt / flight.d); const p = flight.f(ease(flight.t)); cam.x = p.x; cam.y = p.y; cam.s = V / p.w; if (flight.t >= 1) flight = null; }
  const goal = document.body.classList.contains('tool') ? .22 : 1; dim += (goal - dim) * (still ? 1 : .06);
  sense(); draw(now);
}

/* ---------- Pointer ---------- */
const ptr = new Map(); let moved = 0, pinch = 0;
function hitAt(x, y) {
  for (const p of pills) if (p.box && x > p.box.x && x < p.box.x + p.box.w && y > p.box.y && y < p.box.y + 34) return p.r;
  const best = (l, lim) => { let b = null, d = lim; for (const r of l) if (shown(r)) { const e = Math.hypot(PX(r) - x, PY(r) - y); if (e < d) { d = e; b = r; } } return b; };
  if (route) return best(route.steps.map((n) => BY[n]), 34);
  if (!at.lv) { return Object.values(AREAS).find((a) => Math.hypot(X(a.x) - x, Y(a.y + 30) - y) < Math.max(48, R * .85 * cam.s)) || null; }
  if (at.lv === 2) { const r = best(RUNES, 32) || best(DUST, 14); if (r) return r; }
  if (at.lv === 1) { const r = CONS.filter(shownC).find((c) => Math.hypot(X(c.x) - x, Y(c.y) - y) < 100 * cam.s); if (r) return r; return Object.values(AREAS).find((a) => a !== at.a && Math.hypot(X(a.x) - x, Y(a.y) - y) < R * cam.s) || null; }
  return CONS.filter(shownC).find((c) => c !== at.c && Math.hypot(X(c.x) - x, Y(c.y) - y) < 80 * cam.s) || null;
}
function zoomAt(k, x = ox, y = oy) { flight = null; const s = clamp(cam.s * k, Z.U * .7, Z.C * 2.6), wx = (x - ox) / cam.s + cam.x, wy = (y - oy) / cam.s + cam.y; cam.s = s; cam.x = clamp(wx - (x - ox) / s, -1700, 1700); cam.y = clamp(wy - (y - oy) / s, -1700, 1700); if (route) { route = null; panel(); } }
canvas.addEventListener('pointerdown', (e) => { canvas.setPointerCapture(e.pointerId); ptr.set(e.pointerId, e); moved = ptr.size > 1 ? 99 : 0; pinch = 0; $('#hits').innerHTML = ''; });
canvas.addEventListener('pointermove', (e) => {
  const o = ptr.get(e.pointerId);
  if (!o) { hover = hitAt(e.clientX, e.clientY); canvas.className = hover ? 'hit' : ''; return; }
  if (ptr.size === 2) { ptr.set(e.pointerId, e); const [a, b] = [...ptr.values()], d = Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY); if (pinch) zoomAt(d / pinch, (a.clientX + b.clientX) / 2, (a.clientY + b.clientY) / 2); pinch = d; return; }
  const dx = e.clientX - o.clientX, dy = e.clientY - o.clientY; moved += Math.abs(dx) + Math.abs(dy); ptr.set(e.pointerId, e);
  if (moved > 6) { flight = null; cam.x = clamp(cam.x - dx / cam.s, -1700, 1700); cam.y = clamp(cam.y - dy / cam.s, -1700, 1700); }
});
const lift = (e) => { const had = ptr.delete(e.pointerId); if (had && e.type === 'pointerup' && moved <= 6) { const t = hitAt(e.clientX, e.clientY); if (t) go(t.id); else if (sel || route) up(); } if (e.pointerType !== 'mouse') hover = null; };
canvas.addEventListener('pointerup', lift); canvas.addEventListener('pointercancel', lift); canvas.addEventListener('pointerleave', () => { hover = null; });
canvas.addEventListener('wheel', (e) => { e.preventDefault(); zoomAt(Math.exp(-e.deltaY * (e.ctrlKey ? .01 : .0016) * (e.deltaMode ? 20 : 1)), e.clientX, e.clientY); }, { passive: false });

/* ---------- The panel: one place that says where you are and what is here ---------- */
const row = (id, mark, name, sub) => `<button class="row" data-go="${id}">${mark}<span>${name}${sub ? `<small>${sub}</small>` : ''}</span></button>`;
const dotOf = (a) => `<i class="dot" style="background:${rgba(a.c, .25 + .75 * a.light)};box-shadow:0 0 ${Math.round(16 * a.light)}px ${rgba(a.c, .8)}"></i>`;
const times = (n) => n === 1 ? 'Mentioned once' : `Mentioned ${n} times`;
function panel() {
  const { lv, a, c } = at; let t;
  $('#crumbs').innerHTML = [['u', 'Universe'], a && [a.id, a.name], c && [c.id, c.name]].filter(Boolean).map(([id, n], i, l) => `<button data-go="${id}"${i === l.length - 1 && !sel ? ' aria-current="page"' : ''}>${n}</button>`).join('<span aria-hidden="true">/</span>');
  if (route) t = `<div><span class="sub">${route.kind}</span><h1>${route.name}</h1></div><p>${route.say}</p><div class="guess">A guess. Nobody has said this directly.</div><div class="list">${route.steps.map((n) => row(BY[n].id, svg(BY[n].type, BY[n].a.c), n, BY[n].a.name)).join('')}</div><button class="pill" data-go="u">Back to the universe</button>`;
  else if (sel) {
    const st = { s: 'You said this yourself.', o: 'Your therapist noticed this. You have not said it yourself.' }[sel.st], ls = linksOf(sel);
    t = `<div style="display:flex;gap:14px;align-items:center">${svg(sel.type, sel.a.c, 52).replace('<svg', '<svg class="big"')}<div><span class="sub">${TYPES[sel.type]} in ${sel.a.name}</span><h1>${sel.name}</h1></div></div>`
      + (sel.dust ? `<p>A quieter rune. It has come up once, near ${sel.c.name}. If it comes up again it will grow brighter.</p>`
        : (sel.st === 'g' ? '<div class="guess">A guess. Nobody has said this directly.</div>' : `<p>${st} ${times(sel.n)}.</p>`)
        + `<blockquote>“${sel.quote}”<small>${sel.st === 'o' ? 'Your therapist, in a session' : sel.st === 'g' ? 'You, in a session. This is what the guess rests on' : 'You'}</small></blockquote>`)
      + (ls.length ? `<h2>Connected to</h2><div class="list">${ls.map((l) => { const out = l.a === sel, o = out ? l.b : l.a; return row(o.id, svg(o.type, o.a.c), o.name, `${REL[l.rel][out ? 0 : 1]}${o.a !== sel.a ? `, in ${o.a.name}` : ''}${l.guess ? ' (a guess)' : ''}`); }).join('')}</div>` : '')
      + `<button class="pill" data-go="${sel.c.id}">Back to ${sel.c.name}</button>`;
  } else if (lv === 2 && c) {
    const q = DUST.filter((d) => d.c === c && shown(d)).length;
    t = `<div><span class="sub">Constellation in ${a.name}</span><h1>${c.name}</h1></div><p>${c.say}</p>`
      + (c.guess ? `<div class="guess">${c.kept ? 'You kept this one. Its lines are solid now.' : 'A guess: these keep turning up together. Is it a real thing for you?'}<button class="pill" data-keep="${c.id}">${c.kept ? 'Make it a guess again' : 'Keep this constellation'}</button></div>` : '')
      + `<div class="list">${c.r.filter(shown).sort((p, r) => r.n - p.n).map((r) => row(r.id, svg(r.type, a.c), r.name, TYPES[r.type] + (r.st === 'g' ? ' (a guess)' : ''))).join('')}</div>` + (q ? `<p class="sub">And ${q} quieter ${q === 1 ? 'rune' : 'runes'} around it.</p>` : '');
  } else if (lv && a) {
    const cs = a.cons.filter(shownC);
    t = `<div><span class="sub">Life area</span><h1>${a.name}</h1></div><p>${a.say}</p><div class="list">${cs.map((c) => row(c.id, dotOf(a), c.name, c.guess && !c.kept ? 'A guess' : '')).join('')}</div>`;
  } else {
    const n = RUNES.filter(shown).length + DUST.filter(shown).length;
    t = `<h1>Your universe</h1><p>Work and Self shine brightest. Friendships is still mostly dark.</p><div class="list">${Object.values(AREAS).map((x) => row(x.id, dotOf(x), x.name)).join('')}</div>
    <h2>Worth a look</h2><div class="list">${ROUTES.map((r) => row(r.id, `<svg width="26" height="26" viewBox="0 0 26 26" fill="none" stroke="${r.clash ? '#ff9c8a' : '#cfc4ff'}" stroke-width="1.5" aria-hidden="true"><path d="${r.clash ? 'M4 13h18' : 'M4 20Q8 6 14 13T22 6'}"${r.clash ? ' stroke-dasharray="3 3"' : ''}/><circle cx="4" cy="${r.clash ? 13 : 20}" r="2.4" fill="#fff"/><circle cx="22" cy="${r.clash ? 13 : 6}" r="2.4" fill="#fff"/></svg>`, r.name, r.kind + ', a guess')).join('')}</div>
    <h2>Try it at other sizes</h2><div class="seg" role="group" aria-label="How full the sky is">${['First weeks', 'A year', 'Years on'].map((x, i) => `<button data-fill="${i}" aria-pressed="${fill === i}">${x}</button>`).join('')}</div><p class="sub">${n} runes. Everything in this prototype is invented.</p>`;
  }
  $('#here').innerHTML = t;
}

/* ---------- Tools: calm panels over the same sky ---------- */
const dlg = $('#dlg');
const NEW = CONS[1].r.filter((r) => r.fresh), PRIDE = BY.Pride;
const TOOLS = {
  journal: () => ['Journal', `<p class="paper">First one-to-one with Ana today. I was nervous the whole morning, and then she said it helped. I walked home proud.</p><p class="sub">A sample entry. In the real thing you would write here.</p>`, waiting || placed ? ['', 'Close'] : ['save', 'Keep this entry']],
  checkin: () => ['How are you today?', `<div class="mood">${['Very low', 'Low', 'In between', 'Good', 'Very good'].map((m, i) => `<label><input type="radio" name="mood" id="m${i}">${m}</label>`).join('')}</div><p class="sub">Check-ins show up on the timeline. They do not become runes.</p>`, ['', 'Done']],
  review: () => waiting ? ['From your journal', `<p>One entry is waiting. Nothing joins your sky until you say so.</p><div class="list">${[...NEW, PRIDE].map((r) => `<div class="row">${svg(r.type, r.a.c)}<span>${r.name}<small>${r === PRIDE ? 'Feeling, already in your sky. It will grow brighter' : 'New ' + TYPES[r.type].toLowerCase()}</small></span></div>`).join('')}</div>`, ['place', 'Place them in the sky']]
    : ['Review', `<p>Nothing is waiting. ${placed ? 'The sample entry is already in your sky, in The move to lead.' : 'Keep the sample entry in the journal first, then come back here.'}</p>`, ['', 'Close']],
  plan: () => ['Bad-day plan', '<p class="paper">Your own words for a hard day, and the people to call.</p><p class="sub">In the app this opens from anywhere, over a sky that is almost dark. It is a placeholder here.</p>', ['', 'Close']],
};
function tool(k) { const [t, body, [act, label]] = TOOLS[k](); dlg.innerHTML = `<div class="tool-body"><h1 id="dt">${t}</h1>${body}<div class="acts">${act ? '<button type="button" class="pill" data-close="">Not now</button>' : ''}<button type="button" class="pill go" data-close="${act}">${label}</button></div></div>`; document.body.classList.add('tool'); if (!dlg.open) { dlg.returnValue = ''; dlg.showModal(); } }
dlg.addEventListener('click', (e) => { if (e.target === dlg) { const b = dlg.getBoundingClientRect(); if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) dlg.close(''); } });
dlg.addEventListener('close', () => {
  document.body.classList.remove('tool'); const v = dlg.returnValue; dlg.returnValue = '';
  if (v === 'save') { waiting = true; $('#rev').classList.add('new'); $('#rev').focus(); }
  if (v === 'place') {
    waiting = false; placed = true; $('#rev').classList.remove('new'); go(CONS[1].id);
    NEW.forEach((r, i) => { r.hidden = false; r.born = performance.now() + (still ? -1e6 : 1500 + i * 500); }); PRIDE.n += 1; PRIDE.lit = true; panel();
  }
});

document.addEventListener('click', (e) => {
  const b = e.target.closest('button'); if (!b) return; const d = b.dataset;
  if (d.go) { const inside = b.closest('#here'); go(d.go); $('#hits').innerHTML = ''; if (inside) $('#here').focus({ preventScroll: true }); }
  else if (d.close !== undefined) dlg.close(d.close);
  else if (d.tool) tool(d.tool);
  else if (d.z) zoomAt(+d.z);
  else if (d.fill) { fill = +d.fill; panel(); $(`[data-fill="${fill}"]`).focus(); }
  else if (d.keep) { const c = CONS[+d.keep.slice(1)]; c.kept = !c.kept; panel(); $('[data-keep]').focus(); }
});
$('#q').addEventListener('input', (e) => {
  const v = e.target.value.trim().toLowerCase(); if (!v) { $('#hits').innerHTML = ''; return; }
  const l = [...CONS.filter(shownC), ...RUNES.filter(shown)].filter((r) => r.name.toLowerCase().includes(v)).slice(0, 6);
  $('#hits').innerHTML = l.map((r) => row(r.id, r.type ? svg(r.type, r.a.c) : dotOf(r.a), r.name, r.type ? TYPES[r.type] : 'Constellation')).join('') || '<p class="row sub">Nothing by that name</p>';
});
$('#q').addEventListener('keydown', (e) => { if (e.key === 'Enter') { const b = $('#hits button'); if (b) { b.click(); e.target.value = ''; e.target.blur(); } } });
addEventListener('keydown', (e) => { if (e.key === 'Escape' && !dlg.open) { if ($('#hits').innerHTML) { $('#hits').innerHTML = ''; $('#q').value = ''; } else up(); } });
addEventListener('resize', () => { if (innerWidth < 40 || innerHeight < 40) return; const k = cam.s / Z.G, u = cam.s <= Z.U * 1.02; size(); Z = zoomOf(); cam.s = u ? Z.U : Z.G * k; });

window.atlas = { go, cam, RUNES, CONS, BY };
panel();
Promise.race([document.fonts.load('20px Marcellus'), new Promise((r) => setTimeout(r, 1500))]).catch(() => 0).then(() => requestAnimationFrame(frame));
}
