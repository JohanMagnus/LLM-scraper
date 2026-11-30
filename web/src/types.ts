export interface TrackedModel {
  id: string
  name: string
  provider: string
  provider_name: string
  created: string | null
  first_seen: string
  context_length: number | null
  price_in: number | null
  price_out: number | null
  modality: string | null
  hf_id: string | null
  url: string
  active: boolean
}

export interface HFModel {
  id: string
  author: string
  likes: number
  downloads: number
  trending_score: number
  created: string | null
  first_seen: string
  pipeline_tag: string | null
  url: string
}

export interface Post {
  id: string
  provider: string
  title: string
  url: string
  published: string | null
  first_seen: string
  summary: string
}

export interface PricePoint {
  date: string
  price_in: number | null
  price_out: number | null
}

export interface Alert {
  id: string
  rule: string
  type: string
  title: string
  message: string
  url: string
  triggered_at: string
  emailed: boolean
}

export interface SourceStatus {
  ok: boolean
  count: number
  error: string | null
  checked_at: string
  last_success: string | null
}

export interface DashboardData {
  generatedAt: string
  models: TrackedModel[]
  history: Record<string, PricePoint[]>
  hf: HFModel[]
  posts: Post[]
  alerts: Alert[]
  sources: Record<string, SourceStatus>
}
