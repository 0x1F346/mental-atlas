// The instruments of the drone, made of nothing but oscillators and noise: no recording is
// downloaded and nothing is sent anywhere. They work on any audio context, so the music can
// be rendered to a file to be measured as well as played.
import { ROOT, type Note } from './score'

export interface Room {
  /** Where notes go in. */
  dry: AudioNode
  /** Where notes go in to be heard from far away. */
  far: AudioNode
}

/** The sound of a very large soft place: noise that dies away. */
function echo(ctx: BaseAudioContext, seconds: number, random: () => number): AudioBuffer {
  const length = Math.floor(ctx.sampleRate * seconds)
  const buffer = ctx.createBuffer(2, length, ctx.sampleRate)
  for (let channel = 0; channel < 2; channel++) {
    const samples = buffer.getChannelData(channel)
    let soft = 0
    for (let i = 0; i < length; i++) {
      const t = i / length
      // The highs go first, as they do in a real hall.
      const dull = 0.12 + 0.75 * t
      soft = soft * dull + (random() * 2 - 1) * (1 - dull)
      samples[i] = soft * Math.pow(1 - t, 2.6) * Math.min(1, i / (ctx.sampleRate * 0.03))
    }
  }
  return buffer
}

/** Something that slowly swells and sinks for ever. */
function sway(ctx: BaseAudioContext, target: AudioParam, hz: number, depth: number, begin: number) {
  const slow = ctx.createOscillator()
  slow.frequency.value = hz
  const amount = ctx.createGain()
  amount.gain.value = depth
  slow.connect(amount).connect(target)
  slow.start(begin)
}

/** Builds the room and the note that is held under everything. Ends with the context. */
export function furnish(ctx: BaseAudioContext, out: AudioNode, random: () => number): Room {
  const begin = ctx.currentTime
  const dry = ctx.createGain()
  dry.gain.value = 0.5
  dry.connect(out)

  const far = ctx.createGain()
  const hall = ctx.createConvolver()
  hall.buffer = echo(ctx, 6.5, random)
  const wet = ctx.createGain()
  wet.gain.value = 0.95
  far.connect(hall).connect(wet).connect(out)

  // The held note: its body, its fifth and its octave, each breathing at a pace of its own.
  for (const [times, loud, pace] of [
    // Kept low: the deepest note is felt more than heard, and booms when it is loud.
    [1, 0.038, 0.031],
    [1.5, 0.022, 0.047],
    [2, 0.034, 0.023],
  ] as const) {
    const tone = ctx.createOscillator()
    tone.frequency.value = ROOT * times
    const level = ctx.createGain()
    level.gain.value = loud
    sway(ctx, level.gain, pace, loud * 0.45, begin)
    tone.connect(level)
    level.connect(dry)
    // The deep ones are left out of the hall, where they would only turn to mud.
    if (times > 1.5) level.connect(far)
    tone.start(begin)
  }
  // Something warmer in it, that opens and closes. It is what small speakers can carry.
  const warm = ctx.createBiquadFilter()
  warm.type = 'lowpass'
  warm.frequency.value = 330
  warm.Q.value = 0.4
  sway(ctx, warm.frequency, 0.019, 150, begin)
  const warmth = ctx.createGain()
  warmth.gain.value = 0.034
  for (const cents of [-5, 4]) {
    const reed = ctx.createOscillator()
    reed.type = 'sawtooth'
    reed.frequency.value = ROOT * 2
    reed.detune.value = cents
    reed.connect(warm)
    reed.start(begin)
  }
  warm.connect(warmth)
  warmth.connect(dry)
  warmth.connect(far)

  // And air: the quietest thing here, like wind a long way off.
  const wind = ctx.createBufferSource()
  const breath = ctx.createBuffer(1, ctx.sampleRate * 7, ctx.sampleRate)
  const samples = breath.getChannelData(0)
  for (let i = 0; i < samples.length; i++) samples[i] = random() * 2 - 1
  wind.buffer = breath
  wind.loop = true
  const band = ctx.createBiquadFilter()
  band.type = 'bandpass'
  band.frequency.value = 620
  band.Q.value = 0.7
  sway(ctx, band.frequency, 0.041, 260, begin)
  const hush = ctx.createGain()
  hush.gain.value = 0.007
  sway(ctx, hush.gain, 0.057, 0.004, begin)
  wind.connect(band).connect(hush).connect(far)
  wind.start(begin)
  return { dry, far }
}

/** Plays one note. It cleans up after itself once it has gone. */
export function sound(ctx: BaseAudioContext, room: Room, note: Note, origin: number) {
  const at = Math.max(ctx.currentTime, origin + note.at)
  const end = at + note.lasts
  const level = ctx.createGain()
  const place = ctx.createStereoPanner()
  place.pan.value = note.side
  level.connect(place)
  place.connect(room.far)
  const voices: OscillatorNode[] = []
  const voice = (type: OscillatorType, hz: number, cents: number, into: AudioNode) => {
    const tone = ctx.createOscillator()
    tone.type = type
    tone.frequency.value = hz
    tone.detune.value = cents
    tone.connect(into)
    tone.start(at)
    tone.stop(end + 0.1)
    voices.push(tone)
  }

  level.gain.setValueAtTime(0, at)
  if (note.kind === 'bell') {
    level.gain.linearRampToValueAtTime(note.loud * 0.026, at + 0.05)
    level.gain.setTargetAtTime(0, at + 0.05, note.lasts / 5)
    voice('sine', note.hz, 0, level)
    voice('sine', note.hz * 2.003, 0, attenuate(ctx, level, 0.25))
  } else {
    const soften = ctx.createBiquadFilter()
    soften.type = 'lowpass'
    soften.frequency.setValueAtTime(280, at)
    soften.frequency.linearRampToValueAtTime(1250, at + note.lasts * 0.45)
    soften.frequency.linearRampToValueAtTime(300, end)
    soften.connect(level)
    place.connect(room.dry)
    const swell = Math.min(8, note.lasts * 0.36)
    // Rounded at the top, so that nothing is heard to arrive or to leave.
    level.gain.setTargetAtTime(note.loud * 0.075, at, swell / 2.2)
    level.gain.setTargetAtTime(0, at + note.lasts * 0.55, note.lasts * 0.09)
    voice('triangle', note.hz, -4, soften)
    voice('triangle', note.hz, 5, soften)
    voice('sine', note.hz * 2, 1, attenuate(ctx, soften, 0.18))
  }
  level.gain.setValueAtTime(0, end + 0.05)
  const last = voices.at(-1)
  if (last) last.onended = () => place.disconnect()
}

function attenuate(ctx: BaseAudioContext, into: AudioNode, by: number): GainNode {
  const less = ctx.createGain()
  less.gain.value = by
  less.connect(into)
  return less
}

/** The last thing before the speakers: how loud it all is, and a soft ceiling. */
export function master(ctx: BaseAudioContext): GainNode {
  const level = ctx.createGain()
  const ceiling = ctx.createDynamicsCompressor()
  ceiling.threshold.value = -14
  ceiling.knee.value = 12
  ceiling.ratio.value = 4
  ceiling.attack.value = 0.05
  ceiling.release.value = 0.6
  level.connect(ceiling).connect(ctx.destination)
  return level
}
