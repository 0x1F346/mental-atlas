// The living background: one field of gas that every region shares, distant galaxies, and stars at many depths.
// None of it is information. Runes and their constellations are drawn over it by sky.js.
const Void = (() => {
  const TAU = Math.PI * 2, mix = (a, b, t) => a + (b - a) * t;
  let seed = 4242; const rnd = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
  const pick = (l) => l[Math.floor(rnd() * l.length)];

  /* ---------- Gas: a shader, so colours meet and mix instead of being pasted side by side ---------- */
  const FRAG = `
precision highp float;
uniform vec2 res, org, cam; uniform float s, u, t, dim, near;
uniform vec2 pos[6]; uniform vec3 ca[6], cb[6]; uniform float glow[6];
float hash(vec2 p){ vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2 way(vec2 p){ float a = hash(p) * 6.2832; return vec2(cos(a), sin(a)); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p), k = f*f*f*(f*(f*6.-15.)+10.);
  return .5 + .72*mix(mix(dot(way(i), f), dot(way(i+vec2(1,0)), f-vec2(1,0)), k.x), mix(dot(way(i+vec2(0,1)), f-vec2(0,1)), dot(way(i+vec2(1,1)), f-vec2(1,1)), k.x), k.y); }
const mat2 M = mat2(1.6, 1.2, -1.2, 1.6);
float fbm3(vec2 p){ float v = .54*noise(p); p = M*p; v += .29*noise(p); p = M*p; return v + .17*noise(p); }
float fbm6(vec2 p){ float v = 0., a = .5; for(int i=0;i<6;i++){ v += a*noise(p); p = M*p + 3.1; a *= .5; } return v * 1.016; }
void main(){
  vec2 f = vec2(gl_FragCoord.x, res.y - gl_FragCoord.y) - org;
  // Far gas: always there, faint, and slower than the map, so the dark has depth.
  vec2 b = f / (u * pow(s/u, .3)) + cam * .45;
  float b1 = fbm3(b/1150. + vec2(t*.0035, 7.)), b2 = fbm3(b/760. + b1*1.7 + vec2(3., -t*.005)), hue = noise(b/1500. + 20.);
  vec3 far = mix(vec3(.10,.075,.26), vec3(.055,.15,.24), smoothstep(.3,.7,hue)); far = mix(far, vec3(.25,.07,.17), smoothstep(.5,.78,b1)*.75);
  vec3 col = vec3(.017,.014,.043) + far * pow(smoothstep(.34,.76,b2), 1.6) * .5;
  // Near gas: moves with the map. Each region stirs it slowly, one way and then back.
  vec2 w = f / s + cam, p = w;
  for(int i=0;i<6;i++){ vec2 d = w - pos[i]; float g = exp(-dot(d,d)/360000.), a = g * .34 * sin(t*.043 + float(i)*1.9); p += vec2(d.x*cos(a) - d.y*sin(a), d.x*sin(a) + d.y*cos(a)) - d; }
  vec2 n = p / 520.;
  vec2 q = vec2(fbm3(n + vec2(0., t*.011)), fbm3(n + vec2(5.2 - t*.009, 1.3)));
  float d1 = fbm6(n*1.25 + q*2.3 + vec2(-t*.006, t*.004)), lane = fbm3(n*2.1 - q*1.6 + 11.);
  vec3 c = vec3(0.); float W = 0., I = 0.;
  for(int i=0;i<6;i++){
    vec2 d = w - pos[i] + (q - .5) * 420.; float r2 = dot(d,d), g = exp(-r2/235000.), core = exp(-r2/60000.), own = pow(g, 1.7) + .0004;
    float tint = smoothstep(.42,.72, q.y) * .62;
    c += mix(ca[i], cb[i], tint) * own; W += own; I += (g + core*.3) * glow[i];
  }
  c /= W;
  float dens = pow(smoothstep(.3,.78,d1), 1.7) * (1. - .62*smoothstep(.5,.74,lane));
  float light = I * (dens*.8 + .1);
  col += c * light * near; col += mix(c, vec3(1.,.95,1.), .3) * pow(dens,3.) * I * .2 * near;
  col = 1. - exp(-col*1.35);
  col *= mix(.3, 1., dim) * (1. - .28*smoothstep(.45,1.15,length(f/res)));
  col += (hash(gl_FragCoord.xy + fract(t)*61.) - .5) / 210.; // breaks up banding in the dark
  gl_FragColor = vec4(col, 1.);
}`;
  const cv = document.createElement('canvas'); let gl, U, coarse = 2.2, ok = false;
  function start() {
    gl = cv.getContext('webgl', { alpha: false, antialias: false, depth: false, powerPreference: 'low-power' }); if (!gl) return;
    const sh = (k, src) => { const o = gl.createShader(k); gl.shaderSource(o, src); gl.compileShader(o); if (!gl.getShaderParameter(o, gl.COMPILE_STATUS)) console.warn(gl.getShaderInfoLog(o)); return o; };
    const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}')); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(pr);
    if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) return;
    gl.useProgram(pr); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const a = gl.getAttribLocation(pr, 'a'); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    U = new Proxy({}, { get: (o, k) => o[k] ??= gl.getUniformLocation(pr, k) }); ok = true;
  }
  cv.addEventListener('webglcontextlost', (e) => { e.preventDefault(); ok = false; }); cv.addEventListener('webglcontextrestored', start);
  start();
  function gas(g, v) {
    if (!ok) { // no WebGL: soft pools of the same colours
      g.fillStyle = '#05040d'; g.fillRect(0, 0, v.w, v.h); g.globalCompositeOperation = 'lighter';
      for (const a of v.areas) { const x = (a.x - v.cam.x) * v.cam.s + v.ox, y = (a.y - v.cam.y) * v.cam.s + v.oy, r = 760 * v.cam.s, q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, `rgba(${a.c},${.34 * a.glow * v.dim * v.near})`); q.addColorStop(.5, `rgba(${a.c2},${.1 * a.glow * v.dim * v.near})`); q.addColorStop(1, `rgba(${a.c2},0)`); g.fillStyle = q; g.fillRect(0, 0, v.w, v.h); }
      return;
    }
    const k = 1 / coarse, W = Math.max(1, Math.round(v.w * k)), H = Math.max(1, Math.round(v.h * k));
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; gl.viewport(0, 0, W, H); }
    gl.uniform2f(U.res, W, H); gl.uniform2f(U.org, v.ox * k, v.oy * k); gl.uniform2f(U.cam, v.cam.x, v.cam.y);
    gl.uniform1f(U.s, v.cam.s * k); gl.uniform1f(U.u, v.U * k); gl.uniform1f(U.t, v.T + 40); gl.uniform1f(U.dim, v.dim); gl.uniform1f(U.near, v.near);
    gl.uniform2fv(U['pos[0]'], v.areas.flatMap((a) => [a.x, a.y]));
    gl.uniform3fv(U['ca[0]'], v.areas.flatMap((a) => a.c.map((n) => (n / 255) ** 1.9))); gl.uniform3fv(U['cb[0]'], v.areas.flatMap((a) => a.c2.map((n) => (n / 255) ** 1.9)));
    gl.uniform1fv(U['glow[0]'], v.areas.map((a) => (.13 + .87 * a.glow) * (1 + .22 * (a.warm || 0))));
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    g.imageSmoothingEnabled = true; g.imageSmoothingQuality = 'high'; g.drawImage(cv, 0, 0, v.w, v.h);
  }

  /* ---------- Distant galaxies: a few small drawings, reused at many sizes ---------- */
  const TINTS = [[[255, 226, 190], [150, 130, 255]], [[255, 235, 215], [110, 170, 255]], [[255, 210, 200], [255, 120, 170]], [[235, 255, 245], [90, 210, 200]], [[255, 240, 205], [255, 170, 100]], [[240, 230, 255], [210, 120, 230]]];
  function galaxy(kind, [hot, cool]) {
    const n = 160, c = document.createElement('canvas'); c.width = c.height = n; const x = c.getContext('2d'); x.globalCompositeOperation = 'lighter'; x.translate(80, 80);
    const pool = (r, col, a) => { const q = x.createRadialGradient(0, 0, 0, 0, 0, r); q.addColorStop(0, `rgba(${col},${a})`); q.addColorStop(.35, `rgba(${col},${a * .3})`); q.addColorStop(1, `rgba(${col},0)`); x.fillStyle = q; x.fillRect(-80, -80, n, n); };
    pool(78, cool, .5); pool(48, cool.map((v, j) => Math.round(mix(v, hot[j], .4))), .42);
    if (kind !== 'oval') {
      const arms = pick([2, 2, 3, 4]), wind = 3 + rnd() * 2, bar = kind === 'bar' ? 12 : 2;
      x.filter = 'blur(1.6px)'; // where a browser has no canvas filter the arms are only a little crisper
      for (let i = 0; i < 1500; i++) {
        const k = Math.pow(rnd(), .7), a = Math.floor(rnd() * arms) / arms * TAU + k * wind + (rnd() + rnd() + rnd() - 1.5) * (.5 + .5 * k), r = bar + k * 68, m = Math.min(1, k * 1.3);
        x.fillStyle = `rgba(${hot.map((v, j) => Math.round(mix(v, cool[j], m)))},${(.2 * (1 - k) + .05) * (.5 + rnd())})`; const z = 1.6 + rnd() * 3; x.fillRect(Math.cos(a) * r, Math.sin(a) * r, z, z);
      }
      x.filter = 'none';
    } else pool(56, hot, .3);
    pool(26, hot, .7); pool(8, [255, 255, 255], .7); return c;
  }
  const KINDS = TINTS.flatMap((t) => [galaxy('spiral', t), galaxy(pick(['bar', 'oval']), t)]);
  const GALAXIES = Array.from({ length: 58 }, (_, i) => { const big = i < 7; return { x: rnd(), y: rnd(), d: big ? .2 + rnd() * .1 : .05 + rnd() * .14, r: big ? 24 + rnd() * 16 : 5 + Math.pow(rnd(), 1.7) * 14, a: big ? .34 + rnd() * .12 : .4 + rnd() * .3, k: KINDS[i % KINDS.length], flat: .28 + rnd() * .7, tilt: rnd() * TAU, spin: (rnd() < .5 ? -1 : 1) * (.006 + rnd() * .012) }; });

  /* ---------- Stars at many depths ---------- */
  const HUES = ['#ffffff', '#dfe6ff', '#c3d2ff', '#fff0dc', '#ffd9c2', '#e6d6ff'];
  const STARS = Array.from({ length: 1500 }, () => { const d = .02 + Math.pow(rnd(), 2.4) * .33; return { x: rnd(), y: rnd(), d, r: .45 + Math.pow(rnd(), 7) * 1.1 + d * 1.5, a: .16 + Math.pow(rnd(), 1.6) * .62, c: pick(HUES), ph: rnd() * TAU, sp: .35 + rnd() * 1.5, tw: rnd() < .3 ? .5 : .16 }; });
  STARS.sort((a, b) => a.c < b.c ? -1 : 1);
  const GLINTS = Array.from({ length: 34 }, () => ({ x: rnd(), y: rnd(), d: .08 + rnd() * .26, r: 5 + rnd() * 7, a: .4 + rnd() * .4, c: Math.floor(rnd() * 3), ph: rnd() * TAU, sp: .22 + rnd() * .4 }));
  const HALO = [[205, 215, 255], [255, 226, 205], [228, 208, 255]].map((c) => { const e = document.createElement('canvas'); e.width = e.height = 48; const x = e.getContext('2d'), q = x.createRadialGradient(24, 24, 0, 24, 24, 24); q.addColorStop(0, '#fff'); q.addColorStop(.08, `rgba(${c},.95)`); q.addColorStop(.2, `rgba(${c},.28)`); q.addColorStop(1, `rgba(${c},0)`); x.fillStyle = q; x.fillRect(0, 0, 48, 48); return e; });
  // Star dust turns slowly around each region, much smaller and dimmer than any rune.
  const DUSTY = Array.from({ length: 1080 }, (_, i) => { const r = Math.sqrt(-Math.log(1 - rnd() * .985)) * 330; return { i: i % 6, r, t: rnd() * TAU, z: .5 + Math.pow(rnd(), 4) * .9, a: .12 + rnd() * .4, ph: rnd() * TAU, sp: .5 + rnd() * 1.4, v: .0065 / (1 + r / 260) }; });
  const twinkle = (T, p) => .5 + .5 * Math.sin(T * p.sp + p.ph) * Math.sin(T * p.sp * .37 + p.ph * 2.3);

  function draw(g, v) {
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; gas(g, v);
    g.globalCompositeOperation = 'lighter';
    const { w, h, cam, T } = v, spanX = 2 * Math.max(v.ox, w - v.ox) * 1.12, spanY = 2 * Math.max(v.oy, h - v.oy) * 1.12, far = Math.log(cam.s / v.U);
    // The closer a thing is, the more it slides as you move and the more it grows as you dive.
    const place = (p) => { const z = Math.exp(far * p.d * 1.15), m = (q, n) => ((q % n) + n * 1.5) % n - n / 2; return [m((p.x - .5) * spanX - cam.x * p.d * .55, spanX) * z + v.ox, m((p.y - .5) * spanY - cam.y * p.d * .55, spanY) * z + v.oy, z]; };
    const lit = mix(.35, 1, v.dim), calm = mix(1, .55, v.deep);
    for (const p of GALAXIES) {
      const [x, y, z] = place(p), r = p.r * z * (v.phone ? .75 : 1); if (x < -r || x > w + r || y < -r || y > h + r) continue;
      g.save(); g.globalAlpha = p.a * lit * calm; g.translate(x, y); g.rotate(p.tilt); g.scale(1, p.flat); g.rotate(T * p.spin); g.drawImage(p.k, -r, -r, r * 2, r * 2); g.restore();
    }
    let c; for (const p of STARS) {
      const [x, y, z] = place(p); if (x < 0 || x > w || y < 0 || y > h) continue; if (p.c !== c) g.fillStyle = c = p.c;
      g.globalAlpha = p.a * lit * (1 - p.tw + p.tw * 2 * twinkle(T, p) * .75); const r = p.r * Math.sqrt(z); g.fillRect(x, y, r, r);
    }
    for (const p of GLINTS) { const [x, y, z] = place(p), k = twinkle(T, p), r = p.r * z * (.8 + .35 * k); g.globalAlpha = p.a * lit * calm * (.35 + .65 * k); g.drawImage(HALO[p.c], x - r, y - r, r * 2, r * 2); }
    v.areas.forEach((a, i) => {
      g.fillStyle = `rgb(${a.c.map((n) => Math.round(mix(n, 255, .45)))})`; const s = cam.s, k = lit * v.near * (.3 + .7 * a.glow);
      for (let j = i; j < DUSTY.length; j += 6) { const p = DUSTY[j], t = p.t + T * p.v, x = (a.x + Math.cos(t) * p.r - cam.x) * s + v.ox, y = (a.y + Math.sin(t) * p.r * .92 - cam.y) * s + v.oy; if (x < 0 || x > w || y < 0 || y > h) continue; g.globalAlpha = p.a * k * (.45 + .8 * twinkle(T, p)); const z = p.z * mix(1.1, 1.7, v.deep); g.fillRect(x, y, z, z); }
    });
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
  }
  return { draw, lighter: () => { if (coarse > 3.5) return false; coarse = 4; return true; }, get webgl() { return ok; } };
})();
