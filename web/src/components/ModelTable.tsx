import { useMemo, useState } from 'react'
import { formatDate, formatNumber, formatPrice } from '../format'
import type { TrackedModel } from '../types'

type SortKey = 'name' | 'provider_name' | 'price_in' | 'price_out' | 'context_length' | 'created'

const COLUMNS: { key: SortKey; label: string; numeric?: boolean }[] = [
  { key: 'name', label: 'Modell' },
  { key: 'provider_name', label: 'Leverantör' },
  { key: 'price_in', label: 'Inpris / M', numeric: true },
  { key: 'price_out', label: 'Utpris / M', numeric: true },
  { key: 'context_length', label: 'Kontext', numeric: true },
  { key: 'created', label: 'Släppt', numeric: true },
]
const PAGE = 50

export function ModelTable({ models }: { models: TrackedModel[] }) {
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; descending: boolean }>({
    key: 'created',
    descending: true,
  })
  const [limit, setLimit] = useState(PAGE)

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const matching = models.filter(
      (m) => m.active && (!needle || `${m.name} ${m.id}`.toLowerCase().includes(needle)),
    )
    const direction = sort.descending ? -1 : 1
    return matching.sort((a, b) => {
      const x = a[sort.key]
      const y = b[sort.key]
      // Saknade värden hamnar alltid sist
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1
      return (typeof x === 'number' ? x - (y as number) : x.localeCompare(y as string)) * direction
    })
  }, [models, query, sort])

  const toggle = (key: SortKey, numeric?: boolean) =>
    setSort((s) => ({ key, descending: s.key === key ? !s.descending : Boolean(numeric) }))

  return (
    <section className="card">
      <h2>
        Modeller <span className="badge">{rows.length}</span>
      </h2>
      <div className="filters">
        <input
          type="search"
          placeholder="Sök modell…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setLimit(PAGE)
          }}
        />
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {COLUMNS.map((c) => (
                <th key={c.key} className={c.numeric ? 'num' : ''}>
                  <button className="th" onClick={() => toggle(c.key, c.numeric)}>
                    {c.label}
                    {sort.key === c.key && (sort.descending ? ' ▼' : ' ▲')}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((m) => (
              <tr key={m.id}>
                <td>
                  <a href={m.url} target="_blank" rel="noreferrer">
                    {m.name}
                  </a>
                </td>
                <td>{m.provider_name}</td>
                <td className="num">{formatPrice(m.price_in)}</td>
                <td className="num">{formatPrice(m.price_out)}</td>
                <td className="num">{formatNumber(m.context_length)}</td>
                <td className="num">{formatDate(m.created)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length > limit && <button onClick={() => setLimit(limit + PAGE)}>Visa fler</button>}
    </section>
  )
}
