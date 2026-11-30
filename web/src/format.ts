const dateFormat = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'medium' })
const dateTimeFormat = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'medium', timeStyle: 'short' })
const numberFormat = new Intl.NumberFormat('sv-SE')
const compactFormat = new Intl.NumberFormat('sv-SE', { notation: 'compact', maximumFractionDigits: 1 })

export const formatDate = (iso: string | null) => (iso ? dateFormat.format(new Date(iso)) : '–')
export const formatDateTime = (iso: string | null) =>
  iso ? dateTimeFormat.format(new Date(iso)) : '–'
export const formatNumber = (value: number | null) =>
  value == null ? '–' : numberFormat.format(value)
export const formatCompact = (value: number) => compactFormat.format(value)

export function formatPrice(value: number | null): string {
  if (value == null) return '–'
  if (value === 0) return 'Gratis'
  return `$${value.toLocaleString('sv-SE', { maximumFractionDigits: value < 1 ? 3 : 2 })}`
}

export const COLORS = ['#6ea8fe', '#f7b955', '#63d5a5', '#f2788f', '#b79cff', '#5fd0e0', '#8b93a7']
