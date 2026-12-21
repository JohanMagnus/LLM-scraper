import type { TrackedModel } from './types'

export type Tier = 'Gratis' | 'Budget' | 'Mellan' | 'Premium'

/** Blandat pris per miljon tokens, viktat 3:1 mellan in- och utdata. */
export function blendedPrice(m: Pick<TrackedModel, 'price_in' | 'price_out'>): number | null {
  if (m.price_in == null || m.price_out == null) return null
  return (3 * m.price_in + m.price_out) / 4
}

export function tierOf(blended: number | null): Tier | null {
  if (blended == null) return null
  if (blended === 0) return 'Gratis'
  if (blended < 1) return 'Budget'
  if (blended <= 5) return 'Mellan'
  return 'Premium'
}
