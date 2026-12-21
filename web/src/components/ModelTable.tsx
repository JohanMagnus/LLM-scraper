import { useMemo, useState } from 'react'
import { formatDate, formatDateTime } from '../format'
import { blendedPrice, tierOf } from '../tier'
import type { TrackedModel } from '../types'

type Row = TrackedModel & { blended: number | null }
type SortKey = 'name' | 'provider_name' | 'rating' | 'blended' | 'created'

const COLUMNS: { key: SortKey; label: string; numeric?: boolean; title?: string }[] = [
  { key: 'name', label: 'Modell' },
  { key: 'provider_name', label: 'Leverantör' },
  {
    key: 'rating',
    label: 'Betyg',
    numeric: true,
    title: 'Elo från LMArena (text, overall). Saknas för modeller som inte finns där än.',
  },
  {
    key: 'blended',
    label: 'Tier',
    title: 'Blandat pris (3 × in + ut) / 4 per M tokens: Budget < $1, Mellan $1–5, Premium > $5',
  },
  { key: 'created', label: 'Släppt', numeric: true },
]
const PAGE = 100
const NEW_DAYS = 5

// Leverantören har en egen kolumn: "OpenAI: GPT-6" visas som "GPT-6"
const shortName = (name: string) => name.replace(/^[^:]+:\s*/, '')

export function ModelTable({ models, updated }: { models: TrackedModel[]; updated: string }) {
  const [query, setQuery] = useState('')
  const [sort, setSort] = useState<{ key: SortKey; descending: boolean }>({
    key: 'created',
    descending: true,
  })
  const [limit, setLimit] = useState(PAGE)

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase()
    const matching: Row[] = models
      .filter((m) => !needle || `${m.name} ${m.id} ${m.provider_name}`.toLowerCase().includes(needle))
      .map((m) => ({ ...m, blended: blendedPrice(m) }))
    const direction = sort.descending ? -1 : 1
    return matching.sort((a, b) => {
      const x = a[sort.key]
      const y = b[sort.key]
      // Saknade värden hamnar alltid sist
      if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1
      return (typeof x === 'number' ? x - (y as number) : x.localeCompare(y as string)) * direction
    })
  }, [models, query, sort])

  // Räknat från senaste skrapningen så att renderingen är deterministisk
  const newSince = Date.parse(updated) - NEW_DAYS * 24 * 60 * 60 * 1000

  const toggle = (key: SortKey, numeric?: boolean) =>
    setSort((s) => ({ key, descending: s.key === key ? !s.descending : Boolean(numeric) }))

  return (
    <section className="card">
      <div className="filters">
        <input
          type="search"
          placeholder="Sök modell eller leverantör…"
          value={query}
          onChange={(e) => {
            setQuery(e.target.value)
            setLimit(PAGE)
          }}
        />
        <span className="muted small">
          {rows.length} modeller · uppdaterad {formatDateTime(updated)}
        </span>
      </div>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              {COLUMNS.map((c) => (
                <th key={c.label} className={c.numeric ? 'num' : ''} title={c.title}>
                  <button className="th" onClick={() => toggle(c.key, c.numeric)}>
                    {c.label}
                    {sort.key === c.key && (sort.descending ? ' ▼' : ' ▲')}
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, limit).map((m) => {
              const tier = tierOf(m.blended)
              const isNew = m.created != null && Date.parse(m.created) >= newSince
              return (
                <tr key={m.id} className={isNew ? 'new' : undefined}>
                  <td>
                    <a href={m.url} target="_blank" rel="noreferrer">
                      {shortName(m.name)}
                    </a>
                    {isNew && (
                      <span className="badge-new" title={`Släppt senaste ${NEW_DAYS} dagarna`}>
                        NY
                      </span>
                    )}
                  </td>
                  <td>{m.provider_name}</td>
                  <td className="num">{m.rating == null ? '–' : Math.round(m.rating)}</td>
                  <td>{tier ? <span className={`tier ${tier.toLowerCase()}`}>{tier}</span> : '–'}</td>
                  <td className="num">{formatDate(m.created)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      {rows.length > limit && <button onClick={() => setLimit(limit + PAGE)}>Visa fler</button>}
    </section>
  )
}
