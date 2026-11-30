import { useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { COLORS, formatCompact, formatDate, formatNumber, formatPrice } from '../format'
import type { DashboardData, TrackedModel } from '../types'

const AXIS = { stroke: '#8b93a7', fontSize: 12 }
const TOOLTIP = {
  contentStyle: { background: '#1b2030', border: '1px solid #2c3349', borderRadius: 8 },
  labelStyle: { color: '#e6e9f2' },
}
const MONTHS = 12
const TOP_PROVIDERS = 6
const OTHER = 'Övriga'

function ModelsPerMonth({ models, generatedAt }: { models: TrackedModel[]; generatedAt: string }) {
  const { rows, providers } = useMemo(() => {
    const end = new Date(generatedAt)
    const months = Array.from({ length: MONTHS }, (_, i) => {
      const d = new Date(Date.UTC(end.getUTCFullYear(), end.getUTCMonth() - (MONTHS - 1 - i), 1))
      return d.toISOString().slice(0, 7)
    })
    const recent = models.filter((m) => m.created && months.includes(m.created.slice(0, 7)))
    const totals = new Map<string, number>()
    for (const m of recent) totals.set(m.provider_name, (totals.get(m.provider_name) ?? 0) + 1)
    const top = [...totals.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, TOP_PROVIDERS)
      .map(([name]) => name)
    const rows = months.map((month) => {
      const row: Record<string, string | number> = { month }
      for (const m of recent) {
        if (m.created!.slice(0, 7) !== month) continue
        const key = top.includes(m.provider_name) ? m.provider_name : OTHER
        row[key] = ((row[key] as number) ?? 0) + 1
      }
      return row
    })
    return { rows, providers: totals.size > top.length ? [...top, OTHER] : top }
  }, [models, generatedAt])

  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={rows}>
        <CartesianGrid stroke="#2c3349" vertical={false} />
        <XAxis dataKey="month" {...AXIS} />
        <YAxis allowDecimals={false} {...AXIS} />
        <Tooltip {...TOOLTIP} cursor={{ fill: '#ffffff10' }} />
        <Legend />
        {providers.map((name, i) => (
          <Bar key={name} isAnimationActive={false} dataKey={name} stackId="a" fill={COLORS[i % COLORS.length]} />
        ))}
      </BarChart>
    </ResponsiveContainer>
  )
}

function PriceHistory({ data }: { data: DashboardData }) {
  const options = useMemo(
    () =>
      data.models
        .filter((m) => data.history[m.id]?.length)
        .sort(
          (a, b) =>
            data.history[b.id].length - data.history[a.id].length || a.name.localeCompare(b.name),
        ),
    [data],
  )
  const [selected, setSelected] = useState(options[0]?.id ?? '')
  const points = useMemo(() => {
    const history = data.history[selected] ?? []
    const rows = history.map((p) => ({
      time: new Date(p.date).getTime(),
      Inpris: p.price_in,
      Utpris: p.price_out,
    }))
    const last = rows.at(-1)
    const now = new Date(data.generatedAt).getTime()
    // Förläng linjen till senaste körningen så att nuvarande pris syns
    if (last && last.time < now) rows.push({ ...last, time: now })
    return rows
  }, [data, selected])

  if (!options.length) return <p className="muted">Ingen prishistorik än.</p>
  return (
    <>
      <select value={selected} onChange={(e) => setSelected(e.target.value)} aria-label="Modell">
        {options.map((m) => (
          <option key={m.id} value={m.id}>
            {m.name}
          </option>
        ))}
      </select>
      <ResponsiveContainer width="100%" height={262}>
        <LineChart data={points}>
          <CartesianGrid stroke="#2c3349" vertical={false} />
          <XAxis
            dataKey="time"
            type="number"
            scale="time"
            domain={['dataMin', 'dataMax']}
            tickFormatter={(t: number) => formatDate(new Date(t).toISOString())}
            {...AXIS}
          />
          <YAxis tickFormatter={(v: number) => `$${v}`} {...AXIS} />
          <Tooltip
            {...TOOLTIP}
            labelFormatter={(t) => formatDate(new Date(Number(t)).toISOString())}
            formatter={(value) => `${formatPrice(Number(value))} / M tokens`}
          />
          <Legend />
          <Line type="stepAfter" isAnimationActive={false} dataKey="Inpris" stroke={COLORS[0]} strokeWidth={2} />
          <Line type="stepAfter" isAnimationActive={false} dataKey="Utpris" stroke={COLORS[1]} strokeWidth={2} />
        </LineChart>
      </ResponsiveContainer>
      <p className="muted small">
        Historiken börjar första körningen och får en ny punkt varje gång priset ändras.
      </p>
    </>
  )
}

interface ScatterPoint {
  name: string
  context: number
  price: number
}

function PriceVsContext({ models }: { models: TrackedModel[] }) {
  const points = useMemo<ScatterPoint[]>(
    () =>
      models
        .filter((m) => m.active && m.context_length && m.price_out)
        .map((m) => ({ name: m.name, context: m.context_length!, price: m.price_out! })),
    [models],
  )
  return (
    <ResponsiveContainer width="100%" height={300}>
      <ScatterChart margin={{ bottom: 16, left: 8 }}>
        <CartesianGrid stroke="#2c3349" />
        <XAxis
          dataKey="context"
          type="number"
          scale="log"
          domain={['auto', 'auto']}
          tickFormatter={formatCompact}
          label={{ value: 'Kontext (tokens)', position: 'insideBottom', offset: -8, fill: '#8b93a7' }}
          {...AXIS}
        />
        <YAxis
          dataKey="price"
          type="number"
          scale="log"
          domain={['auto', 'auto']}
          tickFormatter={(v: number) => `$${v}`}
          {...AXIS}
        />
        <Tooltip
          cursor={{ strokeDasharray: '3 3' }}
          content={({ active, payload }) => {
            const point = payload?.[0]?.payload as ScatterPoint | undefined
            if (!active || !point) return null
            return (
              <div className="tip">
                <strong>{point.name}</strong>
                <div>{formatNumber(point.context)} tokens kontext</div>
                <div>{formatPrice(point.price)} utpris / M tokens</div>
              </div>
            )
          }}
        />
        <Scatter data={points} isAnimationActive={false} fill={COLORS[2]} fillOpacity={0.7} />
      </ScatterChart>
    </ResponsiveContainer>
  )
}

function HuggingFaceTrending({ data }: { data: DashboardData }) {
  const rows = useMemo(
    () => [...data.hf].sort((a, b) => b.trending_score - a.trending_score).slice(0, 12),
    [data],
  )
  return (
    <ResponsiveContainer width="100%" height={300}>
      <BarChart data={rows} layout="vertical" margin={{ left: 8 }}>
        <CartesianGrid stroke="#2c3349" horizontal={false} />
        <XAxis type="number" tickFormatter={formatCompact} {...AXIS} />
        <YAxis
          type="category"
          dataKey="id"
          width={210}
          tickFormatter={(id: string) => (id.length > 30 ? `${id.slice(0, 29)}…` : id)}
          {...AXIS}
        />
        <Tooltip {...TOOLTIP} cursor={{ fill: '#ffffff10' }} />
        <Bar dataKey="likes" isAnimationActive={false} name="Likes" fill={COLORS[4]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function Charts({ data }: { data: DashboardData }) {
  return (
    <div className="grid charts">
      <section className="card">
        <h2>Nya modeller per månad</h2>
        <ModelsPerMonth models={data.models} generatedAt={data.generatedAt} />
      </section>
      <section className="card">
        <h2>Prisutveckling per modell</h2>
        <PriceHistory data={data} />
      </section>
      <section className="card">
        <h2>Utpris mot kontextlängd</h2>
        <PriceVsContext models={data.models} />
      </section>
      <section className="card">
        <h2>Trendar på Hugging Face</h2>
        <HuggingFaceTrending data={data} />
      </section>
    </div>
  )
}
