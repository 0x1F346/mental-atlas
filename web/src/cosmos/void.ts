// The living background: one field of gas every life area shares, distant galaxies, and
// stars at many depths. None of it is information. The atlas is drawn over it.
import type { Camera } from './camera'
import { arrive, ease, mix, rgba, seeded, TAU, type Colour } from './maths'
import { texture } from './texture'
import type { Dawn } from './opening'

export interface SkyArea {
  x: number
  y: number
  colour: Colour
  second: Colour
  /** 0 (dark) to about 1: how much is known here. */
  glow: number
  /** 0 to 1: the pointer rests on it. */
  warm: number
  /** How many runes it holds, while the sky is still coming into being and that settles its turn. */
  weight?: number
}

export interface SkyView {
  /** The screen, in CSS pixels. */
  width: number
  height: number
  /** Where on the screen the camera's point lies. */
  ox: number
  oy: number
  camera: Camera
  /** The scale at which the whole sky fits: what "far away" means here. */
  whole: number
  /** 0 to 1: how lit everything is. Behind a page of writing it is low. */
  dim: number
  /** 0 to 1: how strong the gas is, so a chosen rune can hush it. */
  near: number
  /** 0 to 1: how deep into a constellation the camera is. */
  deep: number
  /** How far the far sky has slid sideways, for moving through time and not through space. */
  shift?: number
  areas: SkyArea[]
  /** While the sky is still coming into being (D-124): how much of it is there. */
  dawn?: Dawn
}

/** How far the gas of an area is wound up before it opens, in radians at its middle. */
const WOUND = 2.8
/** The far stars drift this share of the way outwards as they come. */
const DRIFT = 0.07

/* --- Gas: a shader, so colours meet and mix instead of lying side by side --- */
const FRAGMENT = `
precision highp float;
uniform vec2 res, org, cam; uniform float s, u, t, dim, near, rise, steps;
uniform vec2 pos[6]; uniform vec3 ca[6], cb[6]; uniform float glow[6], twist[6], open[6];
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
  vec3 col = vec3(.017,.014,.043) + far * pow(smoothstep(.34,.76,b2), 1.6) * .5 * rise;
  // Near gas: moves with the map. Each area stirs it slowly, one way and then back.
  vec2 w = f / s + cam, p = w;
  for(int i=0;i<6;i++){ vec2 d = w - pos[i]; float g = exp(-dot(d,d)/360000.), a = g * (.34 * sin(t*.043 + float(i)*1.9) + twist[i]); p += vec2(d.x*cos(a) - d.y*sin(a), d.x*sin(a) + d.y*cos(a)) - d; }
  vec2 n = p / 520.;
  vec2 q = vec2(fbm3(n + vec2(0., t*.011)), fbm3(n + vec2(5.2 - t*.009, 1.3)));
  float d1 = fbm6(n*1.25 + q*2.3 + vec2(-t*.006, t*.004)), lane = fbm3(n*2.1 - q*1.6 + 11.);
  vec3 c = vec3(0.); float W = 0., I = 0.;
  for(int i=0;i<6;i++){
    vec2 d = w - pos[i] + (q - .5) * 420.; float r2 = dot(d,d), g = exp(-r2/(235000.*open[i])), core = exp(-r2/60000.), own = pow(g, 1.7) + .0004;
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
  if(steps > 0.) col = floor(pow(max(col, 0.), vec3(.5)) * steps + hash(gl_FragCoord.xy + 17.)) / steps, col *= col; // a trial: few steps, speckle between
  gl_FragColor = vec4(col, 1.);
}`
const VERTEX = 'attribute vec2 a; void main(){ gl_Position = vec4(a, 0., 1.); }'

type Pair = [Colour, Colour]
const TINTS: Pair[] = [
  [[255, 226, 190], [150, 130, 255]],
  [[255, 235, 215], [110, 170, 255]],
  [[255, 210, 200], [255, 120, 170]],
  [[235, 255, 245], [90, 210, 200]],
  [[255, 240, 205], [255, 170, 100]],
  [[240, 230, 255], [210, 120, 230]],
]
const SIX = [0, 1, 2, 3, 4, 5]
const STAR_HUES = ['#ffffff', '#dfe6ff', '#c3d2ff', '#fff0dc', '#ffd9c2', '#e6d6ff']
const HALO_HUES: Colour[] = [[205, 215, 255], [255, 226, 205], [228, 208, 255]]

/** The quiet between two shooting stars, in seconds. They are meant to be a small surprise. */
export const SHOOTING = { first: 25, least: 45, most: 170, life: 1.15 }

/** How long until the next one. `chance` is a random number from 0 to 1. */
export function starfall(chance: () => number): number {
  return SHOOTING.least + chance() * (SHOOTING.most - SHOOTING.least)
}

interface Placed {
  x: number
  y: number
  /** 0 (as far as anything is) to about 0.35: how much it slides and grows. */
  depth: number
}

interface Shooting {
  born: number
  x: number
  y: number
  dx: number
  dy: number
  length: number
}

function canvasOf(size: number): [HTMLCanvasElement, CanvasRenderingContext2D | null] {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = size
  return [canvas, canvas.getContext('2d')]
}

/** A soft round light, used for stars that glow. */
export function flare(colour: Colour): HTMLCanvasElement {
  const [canvas, g] = canvasOf(64)
  if (!g) return canvas
  const pool = g.createRadialGradient(32, 32, 0, 32, 32, 32)
  pool.addColorStop(0, '#fff')
  pool.addColorStop(0.1, rgba([mix(colour[0], 255, 0.75), mix(colour[1], 255, 0.75), mix(colour[2], 255, 0.75)], 1))
  pool.addColorStop(0.22, rgba(colour, 0.5))
  pool.addColorStop(0.5, rgba(colour, 0.13))
  pool.addColorStop(1, rgba(colour, 0))
  g.fillStyle = pool
  g.fillRect(0, 0, 64, 64)
  return canvas
}

export class Void {
  private readonly random = seeded(4242)
  private readonly gasCanvas = document.createElement('canvas')
  private gl: WebGLRenderingContext | null = null
  private readonly places = new Map<string, WebGLUniformLocation | null>()
  private program: WebGLProgram | null = null
  /** How many screen pixels one pixel of gas covers. Gas is soft, so it can be coarse. */
  private coarse = 2.2
  private ready = false

  private readonly galaxies: (Placed & {
    radius: number
    alpha: number
    image: HTMLCanvasElement
    flat: number
    tilt: number
    spin: number
    /** 0 to 1: how early it opens out when the sky comes into being. */
    turn: number
  })[]
  private readonly stars: (Placed & { size: number; alpha: number; hue: string; phase: number; speed: number; sway: number })[]
  private readonly glints: (Placed & {
    radius: number
    alpha: number
    halo: number
    phase: number
    speed: number
    rays: boolean
  })[]
  private readonly halos: HTMLCanvasElement[]
  private readonly motes: {
    area: number
    radius: number
    turn: number
    size: number
    alpha: number
    phase: number
    speed: number
    drift: number
  }[]

  private shooting: Shooting | null = null
  private nextShot = SHOOTING.first

  constructor() {
    const random = this.random
    const pick = <T,>(list: readonly T[]): T => list[Math.floor(random() * list.length)] as T
    this.startGas()
    this.gasCanvas.addEventListener('webglcontextlost', (event) => {
      event.preventDefault()
      this.ready = false
    })
    this.gasCanvas.addEventListener('webglcontextrestored', () => this.startGas())

    const kinds = TINTS.flatMap((tint) => [
      this.galaxy('spiral', tint),
      this.galaxy(pick(['bar', 'oval'] as const), tint),
    ])
    this.galaxies = Array.from({ length: 58 }, (_, index) => {
      const big = index < 7
      return {
        x: random(),
        y: random(),
        depth: big ? 0.2 + random() * 0.1 : 0.05 + random() * 0.14,
        radius: big ? 24 + random() * 16 : 5 + Math.pow(random(), 1.7) * 14,
        alpha: big ? 0.34 + random() * 0.12 : 0.4 + random() * 0.3,
        image: kinds[index % kinds.length] as HTMLCanvasElement,
        flat: 0.28 + random() * 0.7,
        tilt: random() * TAU,
        spin: (random() < 0.5 ? -1 : 1) * (0.006 + random() * 0.012),
        // Spread evenly, and from no draw of the dice: the sky itself stays as it was.
        turn: (index * 0.618034) % 1,
      }
    })
    this.stars = Array.from({ length: 1500 }, () => {
      const depth = 0.02 + Math.pow(random(), 2.4) * 0.33
      return {
        x: random(),
        y: random(),
        depth,
        size: 0.45 + Math.pow(random(), 7) * 1.1 + depth * 1.5,
        alpha: 0.16 + Math.pow(random(), 1.6) * 0.62,
        hue: pick(STAR_HUES),
        phase: random() * TAU,
        speed: 0.35 + random() * 1.5,
        sway: random() < 0.3 ? 0.5 : 0.16,
      }
    }).sort((a, b) => (a.hue < b.hue ? -1 : 1))
    // The bright ones: few enough to count, each breathing slowly in its own time.
    this.glints = Array.from({ length: 44 }, (_, index) => ({
      x: random(),
      y: random(),
      depth: 0.08 + random() * 0.26,
      radius: index < 10 ? 10 + random() * 5 : 5 + random() * 6,
      alpha: index < 10 ? 0.62 + random() * 0.3 : 0.4 + random() * 0.38,
      halo: Math.floor(random() * HALO_HUES.length),
      phase: random() * TAU,
      speed: 0.22 + random() * 0.4,
      rays: index < 10,
    }))
    this.halos = HALO_HUES.map((hue) => {
      const [canvas, g] = canvasOf(48)
      if (!g) return canvas
      const pool = g.createRadialGradient(24, 24, 0, 24, 24, 24)
      pool.addColorStop(0, '#fff')
      pool.addColorStop(0.08, rgba(hue, 0.95))
      pool.addColorStop(0.2, rgba(hue, 0.28))
      pool.addColorStop(1, rgba(hue, 0))
      g.fillStyle = pool
      g.fillRect(0, 0, 48, 48)
      return canvas
    })
    // Dust turning slowly around each area, much smaller and dimmer than any rune.
    this.motes = Array.from({ length: 1080 }, (_, index) => {
      const radius = Math.sqrt(-Math.log(1 - random() * 0.985)) * 330
      return {
        area: index % 6,
        radius,
        turn: random() * TAU,
        size: 0.5 + Math.pow(random(), 4) * 0.9,
        alpha: 0.12 + random() * 0.4,
        phase: random() * TAU,
        speed: 0.5 + random() * 1.4,
        drift: 0.0065 / (1 + radius / 260),
      }
    })
  }

  private startGas() {
    const gl = this.gasCanvas.getContext('webgl', {
      alpha: false,
      antialias: false,
      depth: false,
      powerPreference: 'low-power',
    })
    if (!gl) return
    const shader = (kind: number, source: string) => {
      const made = gl.createShader(kind)
      if (!made) return null
      gl.shaderSource(made, source)
      gl.compileShader(made)
      return made
    }
    const program = gl.createProgram()
    const vertex = shader(gl.VERTEX_SHADER, VERTEX)
    const fragment = shader(gl.FRAGMENT_SHADER, FRAGMENT)
    if (!program || !vertex || !fragment) return
    gl.attachShader(program, vertex)
    gl.attachShader(program, fragment)
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return
    gl.useProgram(program)
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer())
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW)
    const corner = gl.getAttribLocation(program, 'a')
    gl.enableVertexAttribArray(corner)
    gl.vertexAttribPointer(corner, 2, gl.FLOAT, false, 0, 0)
    this.places.clear()
    this.gl = gl
    this.program = program
    this.gasCanvas.width = this.gasCanvas.height = 1
    this.ready = true
  }

  private place(name: string): WebGLUniformLocation | null {
    let found = this.places.get(name)
    if (found === undefined && this.gl && this.program) {
      found = this.gl.getUniformLocation(this.program, name)
      this.places.set(name, found)
    }
    return found ?? null
  }

  private gas(g: CanvasRenderingContext2D, view: SkyView, time: number) {
    const { width, height, camera, areas, dawn } = view
    // How far each area has opened: 1 once the sky is all there.
    const opened = areas.map((_, index) => (dawn ? (dawn.areas[index] ?? 0) : 1))
    const gl = this.gl
    if (!this.ready || !gl) {
      // No WebGL here: soft pools of the same colours.
      g.fillStyle = '#05040d'
      g.fillRect(0, 0, width, height)
      g.globalCompositeOperation = 'lighter'
      for (const [index, area] of areas.entries()) {
        const here = opened[index] ?? 1
        if (here <= 0) continue
        const x = (area.x - camera.x) * camera.s + view.ox
        const y = (area.y - camera.y) * camera.s + view.oy
        const radius = 760 * camera.s * mix(0.2, 1, arrive(here))
        const share = area.glow * mix(0.3, 1, view.dim) * view.near * ease(here)
        const pool = g.createRadialGradient(x, y, 0, x, y, radius)
        pool.addColorStop(0, rgba(area.colour, 0.34 * share))
        pool.addColorStop(0.5, rgba(area.second, 0.1 * share))
        pool.addColorStop(1, rgba(area.second, 0))
        g.fillStyle = pool
        g.fillRect(0, 0, width, height)
      }
      return
    }
    // A trial: gas in blocks that can be seen.
    const blocks = texture.chunk > 1
    const k = 1 / (blocks ? texture.chunk : this.coarse)
    const w = Math.max(1, Math.round(width * k))
    const h = Math.max(1, Math.round(height * k))
    if (this.gasCanvas.width !== w || this.gasCanvas.height !== h) {
      this.gasCanvas.width = w
      this.gasCanvas.height = h
      gl.viewport(0, 0, w, h)
    }
    gl.uniform2f(this.place('res'), w, h)
    gl.uniform2f(this.place('org'), view.ox * k, view.oy * k)
    gl.uniform2f(this.place('cam'), camera.x, camera.y)
    gl.uniform1f(this.place('s'), camera.s * k)
    gl.uniform1f(this.place('u'), view.whole * k)
    gl.uniform1f(this.place('t'), time + 40)
    gl.uniform1f(this.place('dim'), view.dim)
    gl.uniform1f(this.place('near'), view.near)
    gl.uniform1f(this.place('rise'), dawn ? ease(dawn.haze) : 1)
    gl.uniform1f(this.place('steps'), texture.steps)
    const linear = (colour: Colour) => colour.map((n) => (n / 255) ** 1.9)
    gl.uniform2fv(this.place('pos[0]'), areas.flatMap((area) => [area.x, area.y]))
    gl.uniform3fv(this.place('ca[0]'), areas.flatMap((area) => linear(area.colour)))
    gl.uniform3fv(this.place('cb[0]'), areas.flatMap((area) => linear(area.second)))
    gl.uniform1fv(
      this.place('glow[0]'),
      areas.map((area, index) => (0.13 + 0.87 * area.glow) * (1 + 0.22 * area.warm) * ease(opened[index] ?? 1)),
    )
    // An area opens from its middle, and its gas unwinds as it does: that is the swirl.
    gl.uniform1fv(this.place('twist[0]'), SIX.map((_, index) => (1 - arrive(opened[index] ?? 1)) * WOUND))
    gl.uniform1fv(this.place('open[0]'), SIX.map((_, index) => mix(0.05, 1, arrive(opened[index] ?? 1))))
    gl.drawArrays(gl.TRIANGLES, 0, 3)
    g.imageSmoothingEnabled = !blocks
    g.imageSmoothingQuality = 'high'
    g.drawImage(this.gasCanvas, 0, 0, width, height)
    g.imageSmoothingEnabled = true
  }

  /** One small drawing of a galaxy, used again at many sizes and tilts. */
  private galaxy(kind: 'spiral' | 'bar' | 'oval', [hot, cool]: Pair): HTMLCanvasElement {
    const random = this.random
    const [canvas, g] = canvasOf(160)
    if (!g) return canvas
    g.globalCompositeOperation = 'lighter'
    g.translate(80, 80)
    const blend = (share: number): Colour => [
      Math.round(mix(hot[0], cool[0], share)),
      Math.round(mix(hot[1], cool[1], share)),
      Math.round(mix(hot[2], cool[2], share)),
    ]
    const pool = (radius: number, colour: Colour, alpha: number) => {
      const light = g.createRadialGradient(0, 0, 0, 0, 0, radius)
      light.addColorStop(0, rgba(colour, alpha))
      light.addColorStop(0.35, rgba(colour, alpha * 0.3))
      light.addColorStop(1, rgba(colour, 0))
      g.fillStyle = light
      g.fillRect(-80, -80, 160, 160)
    }
    pool(78, cool, 0.5)
    pool(48, blend(0.6), 0.42)
    if (kind === 'oval') {
      pool(56, hot, 0.3)
    } else {
      const arms = [2, 2, 3, 4][Math.floor(random() * 4)] ?? 2
      const wind = 3 + random() * 2
      const inner = kind === 'bar' ? 12 : 2
      g.filter = 'blur(1.6px)' // Without canvas filters the arms are only a little crisper.
      for (let i = 0; i < 1500; i++) {
        const k = Math.pow(random(), 0.7)
        const spread = (random() + random() + random() - 1.5) * (0.5 + 0.5 * k)
        const angle = (Math.floor(random() * arms) / arms) * TAU + k * wind + spread
        const radius = inner + k * 68
        g.fillStyle = rgba(blend(Math.min(1, k * 1.3)), (0.2 * (1 - k) + 0.05) * (0.5 + random()))
        const size = 1.6 + random() * 3
        g.fillRect(Math.cos(angle) * radius, Math.sin(angle) * radius, size, size)
      }
      g.filter = 'none'
    }
    pool(26, hot, 0.7)
    pool(8, [255, 255, 255], 0.7)
    return canvas
  }

  /** `time` is in seconds. Held at 0, nothing moves: that is how reduced motion is drawn. */
  draw(g: CanvasRenderingContext2D, view: SkyView, time: number, still: boolean) {
    const { width, height, camera, dawn } = view
    g.globalCompositeOperation = 'source-over'
    g.globalAlpha = 1
    this.gas(g, view, time)
    g.globalCompositeOperation = 'lighter'
    const spanX = 2 * Math.max(view.ox, width - view.ox) * 1.12
    const spanY = 2 * Math.max(view.oy, height - view.oy) * 1.12
    const far = Math.log(camera.s / view.whole)
    const shift = view.shift ?? 0
    const wrap = (at: number, span: number) => ((((at % span) + span * 1.5) % span) - span / 2)
    // The closer a thing is, the more it slides as you move and the more it grows as you dive.
    const at = (thing: Placed): [number, number, number] => {
      const grow = Math.exp(far * thing.depth * 1.15)
      return [
        wrap((thing.x - 0.5) * spanX - (camera.x + shift) * thing.depth * 0.55, spanX) * grow + view.ox,
        wrap((thing.y - 0.5) * spanY - camera.y * thing.depth * 0.55, spanY) * grow + view.oy,
        grow,
      ]
    }
    const lit = mix(0.35, 1, view.dim)
    const calm = mix(1, 0.55, view.deep)
    const small = width <= 760 ? 0.75 : 1
    // While the sky comes into being, a far star is there once the light from the middle
    // has reached it, and it drifts a little outwards as it comes.
    const corner = Math.hypot(Math.max(view.ox, width - view.ox), Math.max(view.oy, height - view.oy))
    const born = (x: number, y: number): [number, number, number] => {
      if (!dawn) return [x, y, 1]
      const share = dawn.star(Math.hypot(x - view.ox, y - view.oy) / corner)
      const out = 1 - DRIFT * (1 - arrive(share))
      return [view.ox + (x - view.ox) * out, view.oy + (y - view.oy) * out, ease(share)]
    }

    for (const galaxy of this.galaxies) {
      const [x, y, grow] = at(galaxy)
      // It opens out from nothing, turning as it does.
      const here = dawn ? dawn.far(galaxy.turn) : 1
      if (here <= 0) continue
      const r = galaxy.radius * grow * small * arrive(here)
      if (x < -r || x > width + r || y < -r || y > height + r) continue
      g.save()
      g.globalAlpha = galaxy.alpha * lit * calm * ease(here)
      g.translate(x, y)
      g.rotate(galaxy.tilt)
      g.scale(1, galaxy.flat)
      g.rotate(time * galaxy.spin - Math.sign(galaxy.spin) * (1 - arrive(here)) * 1.6)
      g.drawImage(galaxy.image, -r, -r, r * 2, r * 2)
      g.restore()
    }

    let hue = ''
    for (const star of this.stars) {
      const [fx, fy, grow] = at(star)
      if (fx < 0 || fx > width || fy < 0 || fy > height) continue
      const [x, y, here] = born(fx, fy)
      if (here <= 0) continue
      if (star.hue !== hue) g.fillStyle = hue = star.hue
      g.globalAlpha = star.alpha * lit * here * (1 - star.sway + star.sway * 1.5 * twinkle(time, star))
      const r = star.size * Math.sqrt(grow)
      g.fillRect(x, y, r, r)
    }

    for (const glint of this.glints) {
      const [fx, fy, grow] = at(glint)
      const [x, y, here] = born(fx, fy)
      if (here <= 0) continue
      const breath = pulse(time, glint)
      const r = glint.radius * grow * small * (0.82 + 0.3 * breath) * mix(0.4, 1, here)
      if (x < -r * 3 || x > width + r * 3 || y < -r * 3 || y > height + r * 3) continue
      const alpha = glint.alpha * lit * calm * here * (0.4 + 0.6 * breath)
      g.globalAlpha = alpha
      const halo = this.halos[glint.halo] as HTMLCanvasElement
      g.drawImage(halo, x - r, y - r, r * 2, r * 2)
      if (glint.rays) {
        // A fine cross of light that comes and goes with the breath.
        const long = r * (1.5 + 1.1 * breath)
        g.globalAlpha = alpha * 0.32 * breath
        g.drawImage(halo, x - long, y - r * 0.09, long * 2, r * 0.18)
        g.drawImage(halo, x - r * 0.09, y - long, r * 0.18, long * 2)
      }
    }

    view.areas.forEach((area, index) => {
      // Its dust comes out of its middle, turning the way the gas unwinds.
      const here = dawn ? (dawn.areas[index] ?? 0) : 1
      if (here <= 0) return
      const out = mix(0.12, 1, arrive(here))
      const wound = (1 - arrive(here)) * WOUND * 0.8
      g.fillStyle = `rgb(${area.colour.map((n) => Math.round(mix(n, 255, 0.45))).join(',')})`
      const share = lit * view.near * (0.3 + 0.7 * area.glow) * ease(here)
      const grow = mix(1.1, 1.7, view.deep)
      for (let j = index; j < this.motes.length; j += 6) {
        const mote = this.motes[j]
        if (!mote) break
        const angle = mote.turn + time * mote.drift - wound
        const x = (area.x + Math.cos(angle) * mote.radius * out - camera.x) * camera.s + view.ox
        const y = (area.y + Math.sin(angle) * mote.radius * out * 0.92 - camera.y) * camera.s + view.oy
        if (x < 0 || x > width || y < 0 || y > height) continue
        g.globalAlpha = mote.alpha * share * (0.45 + 0.8 * twinkle(time, mote))
        g.fillRect(x, y, mote.size * grow, mote.size * grow)
      }
    })

    if (!still) this.shoot(g, view, time, lit)
    g.globalAlpha = 1
    g.globalCompositeOperation = 'source-over'
  }

  /** Every minute or two, one shooting star, far away and gone in a second. */
  private shoot(g: CanvasRenderingContext2D, view: SkyView, time: number, lit: number) {
    if (!this.shooting) {
      if (time < this.nextShot) return
      const left = Math.random() < 0.5
      const angle = (left ? 0 : Math.PI) + (left ? 1 : -1) * (0.18 + Math.random() * 0.5)
      this.shooting = {
        born: time,
        x: view.width * (left ? 0.05 + Math.random() * 0.5 : 0.45 + Math.random() * 0.5),
        y: view.height * (0.04 + Math.random() * 0.4),
        dx: Math.cos(angle),
        dy: Math.sin(angle),
        length: 90 + Math.random() * 120,
      }
    }
    const { born, x, y, dx, dy, length } = this.shooting
    const share = (time - born) / SHOOTING.life
    if (share < 0 || share >= 1) {
      this.shooting = null
      this.nextShot = time + starfall(Math.random)
      return
    }
    // It brightens, runs, and is gone before it has crossed much of the sky.
    const run = share * (2 - share) * length * 3.4
    const hx = x + dx * run
    const hy = y + dy * run
    const tail = length * Math.sin(Math.PI * Math.min(1, share * 1.15))
    const alpha = Math.sin(Math.PI * share) * 0.8 * lit
    const trail = g.createLinearGradient(hx, hy, hx - dx * tail, hy - dy * tail)
    trail.addColorStop(0, `rgba(255,255,255,${alpha})`)
    trail.addColorStop(0.25, `rgba(214,222,255,${alpha * 0.45})`)
    trail.addColorStop(1, 'rgba(190,200,255,0)')
    g.globalAlpha = 1
    g.strokeStyle = trail
    g.lineWidth = 1.5
    g.lineCap = 'round'
    g.beginPath()
    g.moveTo(hx, hy)
    g.lineTo(hx - dx * tail, hy - dy * tail)
    g.stroke()
    g.globalAlpha = alpha
    g.drawImage(this.halos[0] as HTMLCanvasElement, hx - 5, hy - 5, 10, 10)
  }

  /** Bring the next shooting star forward, to see one without waiting. */
  wish() {
    this.nextShot = 0
  }

  /** Draw the gas more coarsely, for a machine that cannot keep up. False when it already is. */
  lighter(): boolean {
    if (this.coarse > 3.5) return false
    this.coarse = 4
    return true
  }

  get webgl(): boolean {
    return this.ready
  }
}

interface Beat {
  phase: number
  speed: number
}

/** 0 to 1, uneven enough that no two stars keep time with each other. */
export function twinkle(time: number, star: Beat): number {
  return 0.5 + 0.5 * Math.sin(time * star.speed + star.phase) * Math.sin(time * star.speed * 0.37 + star.phase * 2.3)
}

/** The bright stars' slow breath, 0 to 1: about ten to twenty-five seconds from bright to bright. */
export function pulse(time: number, star: Beat): number {
  const slow = 0.5 + 0.5 * Math.sin(time * star.speed + star.phase)
  return 0.75 * slow * slow * (3 - 2 * slow) + 0.25 * twinkle(time, star)
}
