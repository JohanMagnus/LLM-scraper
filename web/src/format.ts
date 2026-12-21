const dateFormat = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'medium' })
const dateTimeFormat = new Intl.DateTimeFormat('sv-SE', { dateStyle: 'medium', timeStyle: 'short' })
const numberFormat = new Intl.NumberFormat('sv-SE')

export const formatDate = (iso: string | null) => (iso ? dateFormat.format(new Date(iso)) : '–')
export const formatDateTime = (iso: string | null) =>
  iso ? dateTimeFormat.format(new Date(iso)) : '–'
export const formatNumber = (value: number | null) =>
  value == null ? '–' : numberFormat.format(value)

export function formatPrice(value: number | null): string {
  if (value == null) return '–'
  if (value === 0) return 'Gratis'
  return `$${value.toLocaleString('sv-SE', { maximumFractionDigits: value < 1 ? 3 : 2 })}`
}
