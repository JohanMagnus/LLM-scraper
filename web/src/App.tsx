import { useEffect, useState } from 'react'
import { loadData } from './api'
import { Charts } from './components/Charts'
import { AlertPanel, Feed } from './components/Lists'
import { ModelTable } from './components/ModelTable'
import { formatDateTime } from './format'
import type { DashboardData } from './types'

const SOURCE_NAMES: Record<string, string> = {
  openrouter: 'OpenRouter',
  huggingface: 'Hugging Face',
  blogs: 'Bloggar',
}
const DAY = 24 * 60 * 60 * 1000

function Kpis({ data }: { data: DashboardData }) {
  const now = new Date(data.generatedAt).getTime()
  const within = (iso: string | null, days: number) =>
    iso != null && now - new Date(iso).getTime() <= days * DAY
  const active = data.models.filter((m) => m.active)
  const kpis = [
    { label: 'Aktiva modeller', value: active.length },
    { label: 'Nya senaste 30 dagarna', value: active.filter((m) => within(m.created, 30)).length },
    { label: 'Leverantörer', value: new Set(active.map((m) => m.provider)).size },
    {
      label: 'Larm senaste 7 dagarna',
      value: data.alerts.filter((a) => within(a.triggered_at, 7)).length,
    },
  ]
  return (
    <div className="grid kpis">
      {kpis.map((kpi) => (
        <div key={kpi.label} className="card kpi">
          <strong>{kpi.value}</strong>
          <span>{kpi.label}</span>
        </div>
      ))}
    </div>
  )
}

export default function App() {
  const [data, setData] = useState<DashboardData | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    loadData()
      .then(setData)
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)))
  }, [])

  return (
    <main>
      <header>
        <div>
          <h1>LLM-tracker</h1>
          <p className="muted">Nya modeller, priser och nyheter från LLM-leverantörerna</p>
        </div>
        {data && (
          <div className="status">
            <span className="muted">Uppdaterad {formatDateTime(data.generatedAt)}</span>
            <div>
              {Object.entries(data.sources).map(([name, source]) => (
                <span
                  key={name}
                  className={`chip ${source.ok ? 'ok' : 'fail'}`}
                  title={source.error ?? `${source.count} poster`}
                >
                  {SOURCE_NAMES[name] ?? name}
                </span>
              ))}
            </div>
          </div>
        )}
      </header>

      {error && (
        <section className="card">
          <h2>Ingen data kunde läsas in</h2>
          <p className="muted">
            {error}. Kör skraparen först: <code>python -m scraper</code>
          </p>
        </section>
      )}
      {!data && !error && <p className="muted">Laddar…</p>}
      {data && (
        <>
          <Kpis data={data} />
          <AlertPanel alerts={data.alerts} />
          <Charts data={data} />
          <div className="grid two">
            <Feed data={data} />
            <ModelTable models={data.models} />
          </div>
        </>
      )}
    </main>
  )
}
