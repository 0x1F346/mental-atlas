// The runes' carved marks: one for each kind of thing, cut as tapered strokes.
// They are our own. None of them is a letter of a real futhark.
import type { NodeType } from '../api/generated/vocabulary'
import { TAU } from './maths'

function cut(x1: number, y1: number, x2: number, y2: number, width = 1.25): string {
  const length = Math.hypot(x2 - x1, y2 - y1) || 1
  const dx = (x2 - x1) / length
  const dy = (y2 - y1) / length
  const nx = -dy * width
  const ny = dx * width
  const at = (x: number, y: number) => `${x.toFixed(2)} ${y.toFixed(2)}`
  return (
    `M${at(x1 - dx * width, y1 - dy * width)}L${at(x1 + nx, y1 + ny)}` +
    `L${at(x2 + nx * 0.5, y2 + ny * 0.5)}L${at(x2 + dx * width * 0.7, y2 + dy * width * 0.7)}` +
    `L${at(x2 - nx * 0.5, y2 - ny * 0.5)}L${at(x1 - nx, y1 - ny)}Z`
  )
}

function line(...points: number[]): string {
  let path = ''
  for (let i = 0; i + 3 < points.length; i += 2) {
    path += cut(points[i] ?? 0, points[i + 1] ?? 0, points[i + 2] ?? 0, points[i + 3] ?? 0)
  }
  return path
}

function ring(x: number, y: number, radius: number, sides = 8, from = 0, to = sides): string {
  const points: number[] = []
  for (let i = from; i <= to; i++) {
    points.push(x + radius * Math.sin((i / sides) * TAU), y - radius * Math.cos((i / sides) * TAU))
  }
  return line(...points)
}

function dot(x: number, y: number, radius = 1.7): string {
  return `M${x} ${y - radius}L${x + radius} ${y}L${x} ${y + radius}L${x - radius} ${y}Z`
}

/** Each path sits in a box from -12 to 12 on both sides and is filled, not stroked. */
export const GLYPHS: Record<NodeType, string> = {
  person: ring(0, -5, 3.6) + line(-7.5, 9, -5.5, 3, 0, 1.4, 5.5, 3, 7.5, 9),
  group:
    ring(0, -6, 2.8, 6) +
    ring(-6.4, 5, 2.8, 6) +
    ring(6.4, 5, 2.8, 6) +
    line(-1.8, -2.6, -4.8, 2) +
    line(1.8, -2.6, 4.8, 2) +
    line(-2.8, 5.6, 2.8, 5.6),
  situation: line(-3, -8, -8, -8, -8, 8, 8, 8, 8, -8, 3, -8) + dot(0, 0, 2.4),
  event: line(-9, 4, 9, 4) + line(0, -3, 0, 9) + dot(0, -7.5, 2.4),
  feeling: line(0, -9.5, -6.2, 1, -4.4, 7, 0, 9, 4.4, 7, 6.2, 1, 0, -9.5) + line(-2.4, 3, 0, 5.2, 2.4, 3),
  sensation: dot(-7.5, 0, 2.2) + line(-4, -4.5, -1.6, 0, -4, 4.5) + line(0.6, -7, 4, 0, 0.6, 7) + line(5, -9, 9, 0, 5, 9),
  belief: line(-9.5, 0, -4, -5.4, 4, -5.4, 9.5, 0, 4, 5.4, -4, 5.4, -9.5, 0) + line(0, -2.8, 0, 2.8),
  behaviour: line(8, 8, -8, 8, -8, -8, 8, -8, 8, 3, -3, 3, -3, -3, 3, -3),
  need: ring(0, 1.5, 7.4, 10, 2, 8) + line(0, -9, 0, 1) + dot(0, 4.6, 1.8),
  value: line(-5, -7, 5, -7, 9, -2, 0, 9, -9, -2, -5, -7) + line(-8, -2, 8, -2),
  goal: line(-9, 9, 0, -3, 9, 9) + line(-3.6, 9, 0, 4.4, 3.6, 9) + dot(0, -7.8, 2),
  trait: line(-9, -7, 9, -7) + line(-6, -1.6, 9, -1.6) + line(-9, 3.8, 4, 3.8) + line(-4, 9, 9, 9),
  role: line(-7.5, -8, 7.5, -8, 6.6, 3, 0, 9, -6.6, 3, -7.5, -8) + dot(-3, -2, 1.7) + dot(3, -2, 1.7),
  // What the analysis jobs find: a path that comes round again, two pulls apart, a place unseen.
  pattern: line(-9, 6, -4.5, -5, 0, 6, 4.5, -5, 9, 6) + dot(-9, 6, 2) + dot(9, 6, 2),
  tension: line(-1.6, 0, -9, -6) + line(-1.6, 0, -9, 6) + line(1.6, 0, 9, -6) + line(1.6, 0, 9, 6) + line(0, -8, 0, 8),
  blind_spot: ring(0, 0, 8, 10, 1, 9) + line(-4, 4, 4, -4),
  unsorted: ring(0, 0, 8, 10, 0, 7) + dot(0, 0, 2) + dot(-5.6, -7.2, 1.6),
}
