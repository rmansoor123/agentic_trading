// Diverging: blue = up, red = down, gray midpoint. Colour-blind safe, unlike green/red;
// every value is also printed with its sign, so colour never carries meaning alone.
const UP = [42, 120, 214]       // #2a78d6
const DOWN = [227, 73, 72]      // #e34948
const MID = [240, 239, 236]     // #f0efec

export function diverging(v: number | null | undefined, scale: number): { bg: string; fg: string } {
  if (v == null || Number.isNaN(v)) return { bg: '#ffffff', fg: '#9ca3af' }
  const t = Math.min(Math.abs(v) / scale, 1) * 0.9
  const pole = v >= 0 ? UP : DOWN
  const c = MID.map((m, i) => Math.round(m + (pole[i] - m) * t))
  return { bg: `rgb(${c.join(',')})`, fg: t > 0.55 ? '#ffffff' : '#1f2937' }
}
