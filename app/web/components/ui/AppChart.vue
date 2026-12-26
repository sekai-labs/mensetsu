<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { AlertCircle, BarChart3, RefreshCw, TrendingUp } from 'lucide-vue-next'

export interface ChartDataPoint {
  label: string
  value: number
  meta?: string
  color?: string
}

export interface ChartSeries {
  id: string
  label: string
  color?: string
  description?: string
  data: ChartDataPoint[]
}

interface Props {
  title?: string
  subtitle?: string
  xAxisLabel?: string
  type?: 'line' | 'bar' | 'horizontal-bar'
  allowTypeToggle?: boolean
  series: ChartSeries[]
  loading?: boolean
  error?: string | null
  emptyText?: string
  showLegend?: boolean
  embedded?: boolean
  hbarMax?: number
  yAxisFormatter?: (val: number) => string
  valueFormatter?: (val: number) => string
}

const DEFAULT_PALETTE = [
  'var(--brand-blue)',
  'var(--accent-green)',
  'var(--accent-amber)',
  'var(--ink-subtle)',
  'var(--accent-coral)',
]

const props = withDefaults(defineProps<Props>(), {
  title: '',
  subtitle: '',
  xAxisLabel: '',
  type: 'line',
  allowTypeToggle: true,
  loading: false,
  error: null,
  emptyText: 'No data available for this range.',
  showLegend: true,
  embedded: false,
  hbarMax: 0,
  yAxisFormatter: (val: number) => {
    if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`
    if (val >= 1_000) return `${(val / 1_000).toFixed(0)}k`
    return `${Math.round(val)}`
  },
  valueFormatter: (val: number) => new Intl.NumberFormat().format(Math.round(val)),
})

const emit = defineEmits<{
  (e: 'retry'): void
}>()

const chartMode = ref<'line' | 'bar' | 'horizontal-bar'>(props.type)
watch(
  () => props.type,
  (next) => {
    chartMode.value = next
  }
)

const activeIndex = ref<number | null>(null)
const hiddenSeries = ref<Record<string, boolean>>({})

const resolvedSeries = computed(() =>
  props.series.map((s, idx) => ({
    ...s,
    color: s.color || DEFAULT_PALETTE[idx % DEFAULT_PALETTE.length],
  }))
)

const visibleSeries = computed(() =>
  resolvedSeries.value.filter((s) => !hiddenSeries.value[s.id])
)

const pointCount = computed(() => props.series[0]?.data?.length || 0)

const maxVal = computed(() => {
  let max = 0
  for (const s of visibleSeries.value) {
    for (const pt of s.data) {
      if (pt.value > max) max = pt.value
    }
  }
  if (max <= 0) return 10
  const magnitude = 10 ** Math.floor(Math.log10(max))
  const step = magnitude / 2
  return Math.ceil(max / step) * step
})

const svgWidth = 760
const svgHeight = 252
const padLeft = 52
const padRight = 16
const padTop = 14
const padBottom = 36
const chartW = svgWidth - padLeft - padRight
const chartH = svgHeight - padTop - padBottom

const yLevels = computed(() => {
  const m = maxVal.value
  return [1, 0.75, 0.5, 0.25, 0].map((ratio) => ({
    label: ratio === 0 ? '0' : props.yAxisFormatter(m * ratio),
    y: padTop + chartH * (1 - ratio),
    isZero: ratio === 0,
  }))
})

const xAt = (idx: number) => {
  const count = pointCount.value
  if (count <= 1) return padLeft + chartW / 2
  return padLeft + idx * (chartW / Math.max(1, count - 1))
}

const yAt = (val: number) => {
  if (maxVal.value <= 0) return padTop + chartH
  return padTop + chartH - (Math.max(0, val) / maxVal.value) * chartH
}

const buildPolyline = (data: ChartDataPoint[]) =>
  data.map((pt, i) => `${xAt(i).toFixed(1)},${yAt(pt.value).toFixed(1)}`).join(' ')

const buildAreaPath = (data: ChartDataPoint[]) => {
  if (data.length === 0) return ''
  const firstX = xAt(0).toFixed(1)
  const lastX = xAt(data.length - 1).toFixed(1)
  const baseline = (padTop + chartH).toFixed(1)
  const pts = data.map((pt, i) => `L ${xAt(i).toFixed(1)} ${yAt(pt.value).toFixed(1)}`).join(' ')
  return `M ${firstX} ${baseline} ${pts} L ${lastX} ${baseline} Z`
}

const barWidth = computed(() => {
  const count = pointCount.value || 1
  const sCount = Math.max(1, visibleSeries.value.length)
  return Math.max(4, Math.min(20, ((chartW / count) * 0.64) / sCount))
})

const barX = (idx: number, sIdx: number) => {
  const count = pointCount.value || 1
  const sCount = Math.max(1, visibleSeries.value.length)
  const slot = chartW / count
  const groupW = barWidth.value * sCount + (sCount - 1) * 3
  return padLeft + idx * slot + (slot - groupW) / 2 + sIdx * (barWidth.value + 3)
}

const toggleSeries = (id: string) => {
  const next = { ...hiddenSeries.value, [id]: !hiddenSeries.value[id] }
  const visibleRemaining = resolvedSeries.value.filter((s) => !next[s.id])
  if (visibleRemaining.length === 0) return
  hiddenSeries.value = next
}

const activeLabel = computed(() => {
  if (activeIndex.value === null) return ''
  return props.series[0]?.data[activeIndex.value]?.label || ''
})

const seriesTotal = (s: ChartSeries) =>
  s.data.reduce((sum, pt) => sum + (Number.isFinite(pt.value) ? pt.value : 0), 0)

const tooltipLeftPct = computed(() => {
  if (activeIndex.value === null || pointCount.value <= 1) return 50
  const pct = (activeIndex.value / (pointCount.value - 1)) * 100
  return Math.max(14, Math.min(82, pct))
})

const horizontalRows = computed(() => {
  const primary = visibleSeries.value[0]
  if (!primary) return []
  const localMax = props.hbarMax > 0 ? props.hbarMax : Math.max(1, ...primary.data.map((d) => d.value))
  return primary.data.map((pt) => ({
    label: pt.label,
    value: pt.value,
    meta: pt.meta,
    pct: Math.max(0, Math.min(100, (pt.value / localMax) * 100)),
    color: pt.color || primary.color,
  }))
})
</script>

<template>
  <section class="app-chart" :class="{ 'is-embedded': embedded }" :aria-label="title || 'Data chart'">
    <header v-if="title || subtitle || (allowTypeToggle && type !== 'horizontal-bar') || $slots.header" class="chart-head">
      <div class="chart-head-copy">
        <h3 v-if="title" class="chart-title">{{ title }}</h3>
        <p v-if="subtitle" class="chart-subtitle">{{ subtitle }}</p>
      </div>

      <div class="chart-head-actions">
        <slot name="header" />
        <div
          v-if="allowTypeToggle && type !== 'horizontal-bar'"
          class="mode-switch"
          role="group"
          aria-label="Chart display mode"
        >
          <button
            type="button"
            class="mode-btn"
            :class="{ 'is-active': chartMode === 'line' }"
            :aria-pressed="chartMode === 'line'"
            @click="chartMode = 'line'"
          >
            <TrendingUp class="mode-icon" aria-hidden="true" />
            <span>Trend</span>
          </button>
          <button
            type="button"
            class="mode-btn"
            :class="{ 'is-active': chartMode === 'bar' }"
            :aria-pressed="chartMode === 'bar'"
            @click="chartMode = 'bar'"
          >
            <BarChart3 class="mode-icon" aria-hidden="true" />
            <span>Bars</span>
          </button>
        </div>
      </div>
    </header>

    <div v-if="loading" class="chart-state" role="status" aria-busy="true">
      <div class="chart-skeleton" />
    </div>

    <div v-else-if="error" class="chart-error" role="alert">
      <AlertCircle class="err-icon" aria-hidden="true" />
      <span>{{ error }}</span>
      <button type="button" class="retry-btn" @click="emit('retry')">
        <RefreshCw class="err-icon" aria-hidden="true" />
        <span>Retry</span>
      </button>
    </div>

    <div v-else-if="pointCount === 0" class="chart-empty">
      {{ emptyText }}
    </div>

    <template v-else-if="chartMode === 'horizontal-bar'">
      <ul class="hbar-list">
        <li v-for="row in horizontalRows" :key="row.label" class="hbar-item">
          <div class="hbar-row-head">
            <span class="hbar-label">{{ row.label }}</span>
            <span class="hbar-val">
              {{ valueFormatter(row.value) }}
              <span v-if="row.meta" class="hbar-meta">· {{ row.meta }}</span>
            </span>
          </div>
          <div class="hbar-track" role="progressbar" :aria-valuenow="row.value" aria-valuemin="0">
            <div class="hbar-fill" :style="{ transform: `scaleX(${row.pct / 100})`, background: row.color }" />
          </div>
        </li>
      </ul>
    </template>

    <template v-else>
      <div v-if="showLegend && resolvedSeries.length > 0" class="legend-strip">
        <button
          v-for="s in resolvedSeries"
          :key="s.id"
          type="button"
          class="legend-pill"
          :class="{ 'is-muted': hiddenSeries[s.id] }"
          :title="s.description || s.label"
          :aria-pressed="!hiddenSeries[s.id]"
          @click="toggleSeries(s.id)"
        >
          <span class="legend-swatch" :style="{ background: s.color }" />
          <span class="legend-name">{{ s.label }}</span>
          <span class="legend-total">{{ valueFormatter(seriesTotal(s)) }}</span>
        </button>
      </div>

      <div class="chart-stage" @mouseleave="activeIndex = null">
        <div
          v-if="activeIndex !== null"
          class="chart-tooltip"
          :style="{ left: `${tooltipLeftPct}%` }"
          role="status"
          aria-live="polite"
        >
          <p class="tooltip-date">{{ activeLabel }}</p>
          <div
            v-for="s in visibleSeries"
            :key="`tip-${s.id}`"
            class="tooltip-row"
          >
            <span class="tooltip-label">
              <span class="legend-swatch" :style="{ background: s.color }" />
              {{ s.label }}
            </span>
            <span class="tooltip-val">
              {{ valueFormatter(s.data[activeIndex]?.value ?? 0) }}
            </span>
          </div>
        </div>

        <svg
          :viewBox="`0 0 ${svgWidth} ${svgHeight}`"
          class="chart-svg"
          role="img"
          :aria-label="title || 'Data chart'"
        >
          <g class="grid-lines">
            <template v-for="lvl in yLevels" :key="lvl.label + lvl.y">
              <line
                :x1="padLeft"
                :x2="svgWidth - padRight"
                :y1="lvl.y"
                :y2="lvl.y"
                :stroke="lvl.isZero ? 'var(--border-strong)' : 'var(--border-hairline)'"
                :stroke-width="lvl.isZero ? 1.2 : 1"
              />
              <text
                :x="padLeft - 10"
                :y="lvl.y + 3.5"
                text-anchor="end"
                class="axis-label"
              >
                {{ lvl.label }}
              </text>
            </template>
          </g>

          <line
            v-if="activeIndex !== null"
            :x1="xAt(activeIndex)"
            :x2="xAt(activeIndex)"
            :y1="padTop"
            :y2="padTop + chartH"
            stroke="var(--border-strong)"
            stroke-width="1"
            stroke-dasharray="3 3"
          />

          <template v-if="chartMode === 'line'">
            <g v-for="(s, sIdx) in visibleSeries" :key="s.id">
              <path
                v-if="sIdx === 0 && visibleSeries.length === 1"
                :d="buildAreaPath(s.data)"
                :fill="s.color"
                fill-opacity="0.08"
              />
              <polyline
                fill="none"
                :stroke="s.color"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                :points="buildPolyline(s.data)"
              />
              <circle
                v-for="(pt, idx) in s.data"
                :key="`${s.id}-${idx}`"
                :cx="xAt(idx)"
                :cy="yAt(pt.value)"
                :r="activeIndex === idx ? 4.5 : 2.2"
                :fill="activeIndex === idx ? 'var(--bg-panel)' : s.color"
                :stroke="s.color"
                :stroke-width="activeIndex === idx ? 2 : 0"
              />
            </g>
          </template>

          <template v-else>
            <g v-for="(s, sIdx) in visibleSeries" :key="s.id">
              <rect
                v-for="(pt, idx) in s.data"
                :key="`${s.id}-${idx}`"
                :x="barX(idx, sIdx)"
                :y="yAt(pt.value)"
                :width="barWidth"
                :height="Math.max(pt.value > 0 ? 2 : 0, padTop + chartH - yAt(pt.value))"
                rx="2"
                :fill="s.color"
                :opacity="activeIndex === null || activeIndex === idx ? 0.9 : 0.35"
              />
            </g>
          </template>

          <g class="x-labels">
            <template v-for="(pt, idx) in series[0].data" :key="`x-${idx}`">
              <text
                v-if="pointCount <= 10 || idx % Math.ceil(pointCount / 6) === 0 || idx === pointCount - 1"
                :x="xAt(idx)"
                :y="padTop + chartH + 18"
                text-anchor="middle"
                class="axis-label"
              >
                {{ pt.label }}
              </text>
            </template>
            <text
              v-if="xAxisLabel"
              :x="padLeft + chartW / 2"
              :y="svgHeight - 3"
              text-anchor="middle"
              class="axis-title"
            >
              {{ xAxisLabel }}
            </text>
          </g>

          <g class="hit-zones">
            <rect
              v-for="(_, idx) in series[0].data"
              :key="`hit-${idx}`"
              :x="padLeft + (idx * chartW) / Math.max(1, pointCount) - (pointCount === 1 ? 0 : 2)"
              :y="padTop"
              :width="Math.max(8, chartW / Math.max(1, pointCount))"
              :height="chartH"
              fill="transparent"
              class="hit-rect"
              @mouseenter="activeIndex = idx"
              @focus="activeIndex = idx"
            />
          </g>
        </svg>
      </div>
    </template>
  </section>
</template>

<style scoped>
.app-chart {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  padding: 1.15rem 1.25rem;
  display: grid;
  gap: 0.9rem;
}

.app-chart.is-embedded {
  border: 0;
  border-radius: 0;
  background: transparent;
  padding: 1rem 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
}

.chart-head {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: flex-start;
  gap: 0.75rem;
}

.chart-head-copy {
  display: grid;
  gap: 0.2rem;
}

.chart-title {
  margin: 0;
  font-size: 0.98rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--ink-primary);
}

.chart-subtitle {
  margin: 0;
  font-size: 0.82rem;
  color: var(--ink-muted);
}

.chart-head-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.mode-switch {
  display: inline-flex;
  padding: 0.18rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-canvas);
}

.mode-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.28rem 0.65rem;
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 0.15s, color 0.15s;
}

.mode-btn.is-active {
  background: var(--bg-panel);
  color: var(--ink-primary);
  box-shadow: var(--shadow-low);
}

.mode-icon {
  width: 0.82rem;
  height: 0.82rem;
}

.legend-strip {
  display: flex;
  flex-wrap: wrap;
  gap: 0.45rem;
}

.legend-pill {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.32rem 0.68rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.77rem;
  font-weight: 500;
  cursor: pointer;
  transition: opacity 0.15s, border-color 0.15s;
}

.legend-pill:hover {
  border-color: var(--border-strong);
}

.legend-pill.is-muted {
  opacity: 0.46;
}

.legend-swatch {
  width: 0.52rem;
  height: 0.52rem;
  border-radius: 999px;
  flex-shrink: 0;
}

.legend-total {
  font-family: var(--font-mono);
  font-size: 0.73rem;
  font-variant-numeric: tabular-nums;
  color: var(--ink-muted);
}

.chart-stage {
  position: relative;
}

.chart-svg {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}

.axis-label {
  fill: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 10.5px;
  font-variant-numeric: tabular-nums;
}

.axis-title {
  fill: var(--ink-subtle);
  font-size: 10.5px;
  font-weight: 500;
}

.hit-rect {
  cursor: crosshair;
}

.chart-tooltip {
  position: absolute;
  top: 0.25rem;
  transform: translateX(-50%);
  z-index: 10;
  min-width: 10.5rem;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  box-shadow: var(--shadow-float);
  pointer-events: none;
  display: grid;
  gap: 0.28rem;
}

.tooltip-date {
  margin: 0;
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
  color: var(--ink-muted);
}

.tooltip-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 0.75rem;
  font-size: 0.78rem;
}

.tooltip-label {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  color: var(--ink-secondary);
}

.tooltip-val {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-weight: 600;
  color: var(--ink-primary);
}

.hbar-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 0.7rem;
}

.hbar-item {
  display: grid;
  gap: 0.32rem;
}

.hbar-row-head {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 0.5rem;
  font-size: 0.82rem;
}

.hbar-label {
  font-weight: 600;
  color: var(--ink-primary);
}

.hbar-val {
  font-family: var(--font-mono);
  font-variant-numeric: tabular-nums;
  font-size: 0.78rem;
  color: var(--ink-secondary);
}

.hbar-meta {
  color: var(--ink-muted);
}

.hbar-track {
  height: 0.48rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  overflow: hidden;
}

.hbar-fill {
  width: 100%;
  height: 100%;
  border-radius: var(--radius-pill);
  transform-origin: left center;
  transition: transform 0.25s var(--ease-smooth);
}

.chart-state,
.chart-empty,
.chart-error {
  min-height: 11rem;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.6rem;
  color: var(--ink-muted);
  font-size: 0.85rem;
}

.chart-skeleton {
  width: 100%;
  height: 11rem;
  border-radius: var(--radius-md);
  background: var(--bg-elevated);
}

.chart-error {
  color: var(--accent-coral);
}

.err-icon {
  width: 0.95rem;
  height: 0.95rem;
}

.retry-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  padding: 0.35rem 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}
</style>
