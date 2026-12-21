import { useEffect, useState } from 'react'
import { loadData } from './api'
import { ModelTable } from './components/ModelTable'
import type { DashboardData } from './types'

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
      {error && (
        <section className="card">
          <h2>Ingen data kunde läsas in</h2>
          <p className="muted">
            {error}. Kör skraparen först: <code>python -m scraper</code>
          </p>
        </section>
      )}
      {!data && !error && <p className="muted">Laddar…</p>}
      {data && <ModelTable models={data.models} updated={data.generatedAt} />}
    </main>
  )
}
