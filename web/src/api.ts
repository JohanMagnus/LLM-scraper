import type { DashboardData } from './types'

async function load<T>(name: string): Promise<T> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/${name}.json`, { cache: 'no-cache' })
  if (!response.ok) throw new Error(`${name}.json: HTTP ${response.status}`)
  return response.json() as Promise<T>
}

export async function loadData(): Promise<DashboardData> {
  const [models, history, hf, posts, alerts, meta] = await Promise.all([
    load<{ models: DashboardData['models'] }>('models'),
    load<{ history: DashboardData['history'] }>('price_history'),
    load<{ models: DashboardData['hf'] }>('huggingface'),
    load<{ posts: DashboardData['posts'] }>('posts'),
    load<{ alerts: DashboardData['alerts'] }>('alerts'),
    load<{ generated_at: string; sources: DashboardData['sources'] }>('meta'),
  ])
  return {
    generatedAt: meta.generated_at,
    models: models.models,
    history: history.history,
    hf: hf.models,
    posts: posts.posts,
    alerts: alerts.alerts,
    sources: meta.sources,
  }
}
