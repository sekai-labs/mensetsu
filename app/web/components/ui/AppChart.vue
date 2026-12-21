<script setup lang="ts">
import { ref, computed } from 'vue'
import { AlertCircle, RefreshCw, TrendingUp, BarChart3 } from 'lucide-vue-next'

export interface ChartDataPoint {
  label: string
  value: number
  meta?: string
}

export interface ChartSeries {
  id: string
  label: string
  color: string
  description?: string
  data: ChartDataPoint[]
}

interface Props {
  title?: string
  subtitle?: string
  xAxisLabel?: string
  type?: 'bar' | 'line'
  allowTypeToggle?: boolean
  series: ChartSeries[]
  loading?: boolean
  error?: string | null
  emptyText?: string
  showLegend?: boolean
  legendTitle?: string
  showThresholds?: boolean
  yAxisFormatter?: (val: number) => string
}

const props = withDefaults(defineProps<Props>(), {
  title: '',
  subtitle: '',
  xAxisLabel: '',
  type: 'line',
  allowTypeToggle: true,
  loading: false,
  error: null,
  emptyText: 'No chart data available.',
  showLegend: true,
  legendTitle: 'Definitions',
  showThresholds: true,
  yAxisFormatter: (val: number) => {
    if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`
    if (val >= 1_000) return `${(val / 1_000).toFixed(0)}k`
    return `${Math.round(val)}`
  },
})

const emit = defineEmits<{
  (e: 'retry'): void
}>()

const chartMode = ref<'line' | 'bar'>(props.type)
const activeIndex = ref<number | null>(null)
const hiddenSeries = ref<Record<string, boolean>>({})

const visibleSeries = computed(() =>
  props.series.filter((s) => !hiddenSeries.value[s.id])
)

const pointCount = computed(() => props.series[0]?.data?.length || 0)

const maxVal = computed(() => {
  let max = 0
  for (const s of visibleSeries.value) {
    for (const pt of s.data) {
      if (pt.value > max) max = pt.value
    }
  }
  return max > 0 ? max : 100
})

const svgWidth = 760
const svgHeight = 290
const padLeft = 58
const padRight = 18
const padTop = 20
const padBottom = 48
const chartW = svgWidth - padLeft - padRight
const chartH = svgHeight - padTop - padBottom

const yLevels = computed(() => {
  const m = maxVal.value
  return [
    { label: props.yAxisFormatter(m), y: padTop, isPeak: true, isZero: false },
    { label: props.yAxisFormatter(m * 0.75), y: padTop + chartH * 0.25, isPeak: false, isZero: false },
    { label: props.yAxisFormatter(m * 0.5), y: padTop + chartH * 0.5, isPeak: false, isZero: false },
    { label: props.yAxisFormatter(m * 0.25), y: padTop + chartH * 0.75, isPeak: false, isZero: false },
    { label: '0', y: padTop + chartH, isPeak: false, isZero: true },
  ]
})

const xAt = (idx: number) => {
  const count = pointCount.value
  if (count <= 1) return padLeft + chartW / 2
  const slot = chartW / Math.max(1, count - 1)
  return padLeft + idx * slot
}

const yAt = (val: number) => {
  if (maxVal.value <= 0) return padTop + chartH
  return padTop + chartH - (val / maxVal.value) * chartH
}

const buildPolyline = (data: ChartDataPoint[]) => {
  return data.map((pt, i) => `${xAt(i)},${yAt(pt.value)}`).join(' ')
}

const barWidth = computed(() => {
  const count = pointCount.value || 1
  const seriesCount = Math.max(1, visibleSeries.value.length)
  return Math.max(4, Math.min(18, (chartW / count) * 0.62 / seriesCount))
})

const barX = (idx: number, sIdx: number) => {
  const count = pointCount.value || 1
  const seriesCount = Math.max(1, visibleSeries.value.length)
  const slot = chartW / count
  const totalGroupW = barWidth.value * seriesCount + (seriesCount - 1) * 2
  const start = padLeft + idx * slot + (slot - totalGroupW) / 2
  return start + sIdx * (barWidth.value + 2)
}

const toggleSeries = (id: string) => {
  hiddenSeries.value = {
    ...hiddenSeries.value,
    [id]: !hiddenSeries.value[id],
  }
}

const activeLabel = computed(() => {
  if (activeIndex.value === null) return ''
  return props.series[0]?.data[activeIndex.value]?.label || ''
})

const getSeriesValueAtActive = (s: ChartSeries): string | null => {
  if (activeIndex.value === null) return null
  const pt = s.data[activeIndex.value]
  return pt ? props.yAxisFormatter(pt.value) : null
}
</script>

<template>
  <section class="app-chart-card" :aria-label="title || 'Chart'">
    <div v-if="title || subtitle || allowTypeToggle || $slots.header" class="chart-head">
      <div class="chart-head-copy">
        <h3 v-if="title" class="chart-title">{{ title }}</h3>
        <p v-if="subtitle" class="chart-subtitle">{{ subtitle }}</p>
      </div>

      <div class="chart-head-controls">
        <slot name="header" />
        <div v-if="allowTypeToggle" class="mode-switch" role="group" aria-label="Chart display mode">
          <button
            type="button"
            class="mode-btn"
            :class="{ 'is-active': chartMode === 'line' }"
            :aria-pressed="chartMode === 'line'"
            @click="chartMode = 'line'"
          >
            <TrendingUp class="mode-icon" aria-hidden="true" />
            <span>Line</span>
          </button>
          <button
            type="button"
            class="mode-btn"
            :class="{ 'is-active': chartMode === 'bar' }"
            :aria-pressed="chartMode === 'bar'"
            @click="chartMode = 'bar'"
          >
            <BarChart3 class="mode-icon" aria-hidden="true" />
            <span>Bar</span>
          </button>
        </div>
      </div>
    </div>

    <div v-if="loading" class="chart-loading" role="status" aria-busy="true">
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

    <div v-else class="chart-body" :class="{ 'has-legend': showLegend }">
      <div class="chart-canvas-wrap">
        <svg
          :viewBox="`0 0 ${svgWidth} ${svgHeight}`"
          class="chart-svg"
          role="img"
          :aria-label="title || 'Data visualization'"
        >
          <rect
            :x="padLeft"
            :y="padTop"
            :width="chartW"
            :height="chartH"
            fill="var(--bg-canvas)"
            stroke="var(--border-strong)"
            stroke-width="1"
          />

          <g class="grid-lines">
            <template v-for="lvl in yLevels" :key="lvl.label">
              <line
                v-if="showThresholds && lvl.isPeak"
                :x1="padLeft"
                :x2="svgWidth - padRight"
                :y1="lvl.y"
                :y2="lvl.y"
                stroke="#ef4444"
                stroke-width="1.2"
                stroke-dasharray="5 4"
              />
              <line
                v-else-if="showThresholds && lvl.isZero"
                :x1="padLeft"
                :x2="svgWidth - padRight"
                :y1="lvl.y"
                :y2="lvl.y"
                stroke="var(--ink-muted)"
                stroke-width="1"
                stroke-dasharray="4 4"
                stroke-opacity="0.7"
              />
              <line
                v-else
                :x1="padLeft"
                :x2="svgWidth - padRight"
                :y1="lvl.y"
                :y2="lvl.y"
                stroke="var(--border-hairline)"
                stroke-dasharray="2 3"
              />

              <line
                :x1="padLeft - 5"
                :x2="padLeft"
                :y1="lvl.y"
                :y2="lvl.y"
                stroke="var(--border-strong)"
                stroke-width="1"
              />

              <text
                :x="padLeft - 9"
                :y="lvl.y + 3.5"
                text-anchor="end"
                class="axis-label"
              >
                {{ lvl.label }}
              </text>
            </template>
          </g>

          <template v-if="chartMode === 'line'">
            <g v-for="s in visibleSeries" :key="s.id">
              <polyline
                fill="none"
                :stroke="s.color"
                stroke-width="2.2"
                stroke-linecap="round"
                stroke-linejoin="round"
                :points="buildPolyline(s.data)"
              />
              <circle
                v-for="(pt, idx) in s.data"
                :key="`${s.id}-${idx}`"
                :cx="xAt(idx)"
                :cy="yAt(pt.value)"
                :r="activeIndex === idx ? 4.5 : 2.6"
                :fill="s.color"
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
                rx="1.5"
                :fill="s.color"
                :opacity="activeIndex === null || activeIndex === idx ? 0.92 : 0.42"
              />
            </g>
          </template>

          <g class="x-labels">
            <template v-for="(pt, idx) in series[0].data" :key="`x-${idx}`">
              <template v-if="pointCount <= 10 || idx % Math.ceil(pointCount / 6) === 0 || idx === pointCount - 1">
                <line
                  :x1="xAt(idx)"
                  :x2="xAt(idx)"
                  :y1="padTop + chartH"
                  :y2="padTop + chartH + 5"
                  stroke="var(--border-strong)"
                  stroke-width="1"
                />
                <text
                  :x="xAt(idx)"
                  :y="padTop + chartH + 17"
                  text-anchor="middle"
                  class="axis-label"
                >
                  {{ pt.label }}
                </text>
              </template>
            </template>

            <text
              v-if="xAxisLabel"
              :x="padLeft + chartW / 2"
              :y="svgHeight - 6"
              text-anchor="middle"
              class="axis-title"
            >
              {{ xAxisLabel }}
            </text>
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

          <g class="hit-targets">
            <rect
              v-for="(_, idx) in series[0].data"
              :key="`hit-${idx}`"
              :x="Math.max(padLeft, xAt(idx) - (chartW / Math.max(1, pointCount)) / 2)"
              :y="padTop"
              :width="chartW / Math.max(1, pointCount)"
              :height="chartH"
              fill="transparent"
              class="hit-rect"
              tabindex="0"
              @mouseenter="activeIndex = idx"
              @mouseleave="activeIndex = null"
              @focus="activeIndex = idx"
              @blur="activeIndex = null"
            />
          </g>
        </svg>
      </div>

      <aside v-if="showLegend" class="chart-legend" :aria-label="legendTitle">
        <div class="legend-header">
          <span class="legend-title">{{ legendTitle }}</span>
          <span v-if="activeLabel" class="legend-date">{{ activeLabel }}</span>
        </div>

        <div class="legend-list">
          <button
            v-for="s in series"
            :key="s.id"
            type="button"
            class="legend-item"
            :class="{ 'is-hidden': hiddenSeries[s.id] }"
            :aria-pressed="!hiddenSeries[s.id]"
            @click="toggleSeries(s.id)"
          >
            <div class="legend-row-top">
              <span class="legend-marker" aria-hidden="true">
                <span class="marker-line" :style="{ background: s.color }" />
                <span class="marker-dot" :style="{ background: s.color }" />
              </span>
              <span class="legend-label">{{ s.label }}</span>
              <span v-if="getSeriesValueAtActive(s) !== null && !hiddenSeries[s.id]" class="legend-val">
                {{ getSeriesValueAtActive(s) }}
              </span>
            </div>
            <p v-if="s.description" class="legend-desc">{{ s.description }}</p>
          </button>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.app-chart-card {
  display: grid;
  gap: 0.85rem;
  padding: 1.15rem 1.25rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.chart-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.chart-head-copy {
  display: grid;
  gap: 0.15rem;
}

.chart-title {
  margin: 0;
  font-size: 1rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.chart-subtitle {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.8rem;
}

.chart-head-controls {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.mode-switch {
  display: inline-flex;
  padding: 0.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}

.mode-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.25rem 0.55rem;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.74rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 140ms ease, color 140ms ease;
}

.mode-btn.is-active {
  background: var(--bg-panel);
  color: var(--ink-primary);
  box-shadow: var(--shadow-low);
}

.mode-icon {
  width: 0.8rem;
  height: 0.8rem;
}

.chart-loading {
  padding: 0.5rem 0;
}

.chart-skeleton {
  height: 15rem;
  border-radius: var(--radius-sm);
  background: linear-gradient(90deg, var(--bg-elevated) 25%, var(--bg-canvas) 50%, var(--bg-elevated) 75%);
  background-size: 200% 100%;
  animation: chart-sweep 1.4s ease-in-out infinite;
}

@keyframes chart-sweep {
  to {
    background-position: -200% 0;
  }
}

.chart-error {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.75rem 0.9rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.82rem;
}

.err-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}

.retry-btn {
  margin-left: auto;
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  border: 0;
  background: transparent;
  color: inherit;
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: underline;
}

.chart-empty {
  padding: 2.5rem 1rem;
  text-align: center;
  color: var(--ink-muted);
  font-size: 0.84rem;
}

.chart-body {
  display: grid;
  gap: 1rem;
  align-items: start;
}

@media (min-width: 56rem) {
  .chart-body.has-legend {
    grid-template-columns: minmax(0, 1fr) 15.5rem;
  }
}

.chart-canvas-wrap {
  position: relative;
  min-width: 0;
}

.chart-svg {
  width: 100%;
  height: auto;
  display: block;
}

.axis-label {
  fill: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: 11px;
}

.axis-title {
  fill: var(--ink-primary);
  font-family: var(--font-sans);
  font-size: 12px;
  font-weight: 600;
}

.hit-rect {
  cursor: crosshair;
  outline: none;
}

.chart-legend {
  padding: 0.8rem 0.9rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.6rem;
}

.legend-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.legend-title {
  font-size: 0.68rem;
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ink-muted);
}

.legend-date {
  padding: 0.08rem 0.38rem;
  border-radius: var(--radius-xs);
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 600;
}

.legend-list {
  display: grid;
  gap: 0.4rem;
}

.legend-item {
  display: grid;
  gap: 0.18rem;
  padding: 0.38rem 0.45rem;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  text-align: left;
  cursor: pointer;
  transition: background-color 140ms ease, opacity 140ms ease;
}

.legend-item:hover {
  background: var(--bg-elevated);
}

.legend-item.is-hidden {
  opacity: 0.42;
}

.legend-row-top {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}

.legend-marker {
  position: relative;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.35rem;
  height: 0.6rem;
  flex: none;
}

.marker-line {
  width: 100%;
  height: 2.2px;
  border-radius: 9999px;
}

.marker-dot {
  position: absolute;
  width: 0.36rem;
  height: 0.36rem;
  border-radius: 9999px;
}

.legend-label {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--ink-primary);
}

.legend-val {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 0.74rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--ink-primary);
}

.legend-desc {
  margin: 0;
  padding-left: 1.85rem;
  font-size: 0.72rem;
  line-height: 1.4;
  color: var(--ink-muted);
}
</style>
