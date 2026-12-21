export interface TrackedModel {
  id: string
  name: string
  provider: string
  provider_name: string
  created: string | null
  context_length: number | null
  price_in: number | null
  price_out: number | null
  rating: number | null
  url: string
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
  sources: Record<string, SourceStatus>
}
