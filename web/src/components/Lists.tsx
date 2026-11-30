import { useMemo, useState } from 'react'
import { formatDate, formatDateTime } from '../format'
import type { Alert, DashboardData } from '../types'

const PAGE = 30

export function AlertPanel({ alerts }: { alerts: Alert[] }) {
  const [showAll, setShowAll] = useState(false)
  const visible = showAll ? alerts : alerts.slice(0, 6)
  return (
    <section className="card">
      <h2>
        Larm <span className="badge">{alerts.length}</span>
      </h2>
      {alerts.length === 0 && <p className="muted">Inga larm har utlösts än.</p>}
      <ul className="list">
        {visible.map((alert) => (
          <li key={alert.id} className="alert">
            <div>
              <a href={alert.url} target="_blank" rel="noreferrer">
                {alert.title}
              </a>
              <p>{alert.message}</p>
            </div>
            <div className="meta">
              <span className="tag">{alert.rule}</span>
              <span>{formatDateTime(alert.triggered_at)}</span>
            </div>
          </li>
        ))}
      </ul>
      {alerts.length > 6 && (
        <button onClick={() => setShowAll(!showAll)}>
          {showAll ? 'Visa färre' : `Visa alla ${alerts.length}`}
        </button>
      )}
    </section>
  )
}

interface FeedItem {
  key: string
  kind: 'Blogg' | 'Modell'
  provider: string
  title: string
  url: string
  date: string
  summary: string
}

export function Feed({ data }: { data: DashboardData }) {
  const [kind, setKind] = useState('')
  const [provider, setProvider] = useState('')
  const [limit, setLimit] = useState(PAGE)

  const items = useMemo<FeedItem[]>(() => {
    const posts = data.posts.map<FeedItem>((p) => ({
      key: `p:${p.id}`,
      kind: 'Blogg',
      provider: p.provider,
      title: p.title,
      url: p.url,
      date: p.published ?? p.first_seen,
      summary: p.summary,
    }))
    const models = data.models.map<FeedItem>((m) => ({
      key: `m:${m.id}`,
      kind: 'Modell',
      provider: m.provider_name,
      title: m.name,
      url: m.url,
      date: m.created ?? m.first_seen,
      summary: '',
    }))
    return [...posts, ...models].sort((a, b) => b.date.localeCompare(a.date))
  }, [data])

  const providers = useMemo(
    () => [...new Set(items.map((i) => i.provider))].sort((a, b) => a.localeCompare(b)),
    [items],
  )
  const filtered = items.filter(
    (i) => (!kind || i.kind === kind) && (!provider || i.provider === provider),
  )

  return (
    <section className="card">
      <h2>Senaste släpp och nyheter</h2>
      <div className="filters">
        <select value={kind} onChange={(e) => setKind(e.target.value)} aria-label="Typ">
          <option value="">Alla typer</option>
          <option>Blogg</option>
          <option>Modell</option>
        </select>
        <select
          value={provider}
          onChange={(e) => setProvider(e.target.value)}
          aria-label="Leverantör"
        >
          <option value="">Alla leverantörer</option>
          {providers.map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
      </div>
      <ul className="list">
        {filtered.slice(0, limit).map((item) => (
          <li key={item.key}>
            <div>
              <a href={item.url} target="_blank" rel="noreferrer">
                {item.title}
              </a>
              {item.summary && <p>{item.summary}</p>}
            </div>
            <div className="meta">
              <span className={`tag ${item.kind === 'Modell' ? 'model' : ''}`}>{item.kind}</span>
              <span>{item.provider}</span>
              <span>{formatDate(item.date)}</span>
            </div>
          </li>
        ))}
      </ul>
      {filtered.length === 0 && <p className="muted">Inget matchar filtret.</p>}
      {filtered.length > limit && (
        <button onClick={() => setLimit(limit + PAGE)}>Visa fler</button>
      )}
    </section>
  )
}
