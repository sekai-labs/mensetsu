<script setup lang="ts">
import { ref, computed } from 'vue'
import { BarChart3, AlertCircle, RefreshCw } from 'lucide-vue-next'
import type { DailyTokenUsageItem } from '~/models/metrics.model'
import type { TokenUsageTotals } from '@mensetsu/contracts'
import { formatDisplayDate } from '~/utils/date'

interface Props {
  items?: DailyTokenUsageItem[]
  totals?: TokenUsageTotals | null
  loading?: boolean
  error?: string | null
}

const props = withDefaults(defineProps<Props>(), {
  items: () => [],
  totals: null,
  loading: false,
  error: null,
})

const emit = defineEmits<{
  (e: 'retry'): void
}>()

const activeDayIndex = ref<number | null>(null)
const numberFormat = new Intl.NumberFormat()
/**
 * Format a token count for display with locale grouping separators.
 *
 * @param num Numeric value; `null`/`undefined` renders as `0`.
 * @returns The formatted integer string.
 */
const formatNumber = (num?: number) => numberFormat.format(num ?? 0)

// Format compact number for Y axis (e.g. 1.2k, 50k, 2.5M)
/**
 * Format a token count in compact notation for axis labels.
 *
 * @param num Token count.
 * @returns One-decimal millions (`2.5M`), whole thousands (`50k`), or the raw
 *   number for values below 1000.
 */
const formatCompact = (num: number): string => {
  if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(1)}M`
  if (num >= 1_000) return `${(num / 1_000).toFixed(0)}k`
  return `${num}`
}

// Build a contiguous 30-day array leading up to today
/**
 * A contiguous 30-day series ending today, filled with zeroed entries for days
 * missing from the `items` prop so bars and grid lines remain evenly spaced.
 * Dates are ISO `YYYY-MM-DD` UTC strings.
 */
const filledDays = computed(() => {
  const map = new Map<string, DailyTokenUsageItem>()
  for (const item of props.items) {
    map.set(item.date, item)
  }

  const days: DailyTokenUsageItem[] = []
  const today = new Date()

  for (let i = 29; i >= 0; i--) {
    const d = new Date(today)
    d.setDate(today.getDate() - i)
    const dateStr = d.toISOString().slice(0, 10)
    const found = map.get(dateStr)
    if (found) {
      days.push(found)
    } else {
      days.push({
        date: dateStr,
        input_tokens: 0,
        output_tokens: 0,
        total_tokens: 0,
        request_count: 0,
      })
    }
  }

  return days
})

/**
 * Scale maximum for the chart: the largest daily total token count, or 1000
 * when all values are zero so the axis never divides by zero.
 */
const maxTotalTokens = computed(() => {
  let max = 0
  for (const day of filledDays.value) {
    if (day.total_tokens > max) {
      max = day.total_tokens
    }
  }
  return max > 0 ? max : 1000
})

/**
 * Day currently highlighted for tooltip/keyboard inspection, or `null` when no
 * bar is active or the index is stale.
 */
const activeDay = computed(() => {
  if (activeDayIndex.value === null) return null
  return filledDays.value[activeDayIndex.value] ?? null
})

// SVG dimensions & scales
const svgWidth = 800
const svgHeight = 220
const padLeft = 50
const padRight = 20
const padTop = 20
const padBottom = 35
const chartWidth = svgWidth - padLeft - padRight
const chartHeight = svgHeight - padTop - padBottom

/**
 * Bar width in SVG pixels: 70% of each day's slot, clamped to a minimum of
 * 8px so bars stay visible in the 30-day layout.
 */
const barWidth = computed(() => {
  const count = filledDays.value.length || 30
  return Math.max(8, (chartWidth / count) * 0.7)
})

/**
 * Left x-coordinate of the bar for a day index, centered within its slot.
 *
 * @param index Zero-based day index in `filledDays`.
 * @returns Horizontal SVG coordinate in pixels.
 */
const barX = (index: number) => {
  const count = filledDays.value.length || 30
  const slotWidth = chartWidth / count
  return padLeft + index * slotWidth + (slotWidth - barWidth.value) / 2
}

/**
 * Scaled bar height for a token total.
 *
 * @param value Daily total tokens.
 * @returns Height in SVG pixels; non-zero values get at least 2px, and zero
 *   renders as 0.
 */
const barHeight = (value: number) => {
  if (maxTotalTokens.value <= 0) return 0
  return Math.max(value > 0 ? 2 : 0, (value / maxTotalTokens.value) * chartHeight)
}

/**
 * Y-axis grid lines at 0%, 25%, 50%, 75%, and 100% of the scale maximum, each
 * with a compact token label and its SVG y coordinate.
 */
const yGridLevels = computed(() => {
  const max = maxTotalTokens.value
  return [
    { label: formatCompact(max), y: padTop },
    { label: formatCompact(max * 0.75), y: padTop + chartHeight * 0.25 },
    { label: formatCompact(max * 0.5), y: padTop + chartHeight * 0.5 },
    { label: formatCompact(max * 0.25), y: padTop + chartHeight * 0.75 },
    { label: '0', y: padTop + chartHeight },
  ]
})

/**
 * Keyboard navigation across the chart: left/right arrows move the active day
 * within bounds, and Escape clears the selection.
 *
 * @param e Keydown event from a bar element.
 * @param index Index of the day the event originated from.
 */
const handleKeydown = (e: KeyboardEvent, index: number) => {
  if (e.key === 'ArrowRight') {
    e.preventDefault()
    if (index < filledDays.value.length - 1) {
      activeDayIndex.value = index + 1
    }
  } else if (e.key === 'ArrowLeft') {
    e.preventDefault()
    if (index > 0) {
      activeDayIndex.value = index - 1
    }
  } else if (e.key === 'Escape') {
    activeDayIndex.value = null
  }
}
</script>

<template>
  <div
    class="rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-4"
    role="region"
    aria-label="30-Day Token Usage Chart"
  >
    <header class="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[var(--border-hairline)]">
      <div class="flex items-center gap-2">
        <BarChart3 class="h-4 w-4 text-[var(--accent-teal)]" aria-hidden="true" />
        <div>
          <h3 class="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-primary)]">
            {{ $t('usage.chart.title') }}
          </h3>
          <p class="text-[11px] text-[var(--ink-muted)]">
            {{ $t('usage.chart.subtitle') }}
          </p>
        </div>
      </div>

      <!-- Quick 30-Day Totals Pill -->
      <div v-if="totals" class="flex items-center gap-3 text-xs">
        <div class="hidden sm:flex items-center gap-1.5 font-mono">
          <span class="text-[var(--ink-muted)] text-[11px]">{{ $t('usage.chart.windowTotal') }}:</span>
          <span class="font-semibold text-[var(--accent-teal)]">{{ formatNumber(totals.total_tokens) }}</span>
        </div>
        <div class="hidden md:flex items-center gap-1.5 font-mono">
          <span class="text-[var(--ink-muted)] text-[11px]">{{ $t('usage.chart.windowRequests') }}:</span>
          <span class="font-semibold text-[var(--ink-secondary)]">{{ formatNumber(totals.request_count) }}</span>
        </div>
      </div>
    </header>

    <!-- Loading Skeleton -->
    <div v-if="loading" class="py-10 text-center space-y-3" aria-live="polite">
      <div class="wb-skeleton h-40 w-full" />
      <p class="text-xs text-[var(--ink-muted)]">{{ $t('usage.chart.loading') }}</p>
    </div>

    <!-- Error State -->
    <div
      v-else-if="error"
      class="my-6 flex items-center justify-between rounded-[var(--radius-sm)] border border-[var(--accent-coral-border)] bg-[var(--accent-coral-dim)] p-3 text-xs text-[var(--accent-coral)]"
      role="alert"
    >
      <div class="flex items-center gap-2">
        <AlertCircle class="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>{{ error }}</span>
      </div>
      <button
        type="button"
        class="inline-flex items-center gap-1 rounded-[var(--radius-xs)] border border-[var(--accent-coral-border)] bg-[var(--bg-panel)] px-2 py-1 text-xs font-medium text-[var(--accent-coral)] hover:bg-[var(--bg-elevated)]"
        @click="emit('retry')"
      >
        <RefreshCw class="h-3 w-3" aria-hidden="true" />
        <span>{{ $t('common.retry') }}</span>
      </button>
    </div>

    <!-- Active Day Tooltip Display Banner -->
    <div
      v-else
      class="mt-3 flex min-h-8 flex-wrap items-center justify-between gap-2 rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-canvas)] px-3 py-1.5 text-xs text-[var(--ink-secondary)]"
    >
      <template v-if="activeDay">
        <div class="flex items-center gap-2">
          <span class="font-semibold text-[var(--ink-primary)] font-mono text-[11px]">{{ formatDisplayDate(activeDay.date) }}</span>
          <span class="text-[var(--border-strong)]">•</span>
          <span class="font-mono text-[var(--accent-teal)] font-semibold">{{ formatNumber(activeDay.total_tokens) }} tokens</span>
          <span class="text-[var(--ink-muted)]">({{ formatNumber(activeDay.request_count) }} reqs)</span>
        </div>
        <div class="flex items-center gap-3 text-[11px] font-mono text-[var(--ink-muted)]">
          <span>In: {{ formatNumber(activeDay.input_tokens) }}</span>
          <span>Out: {{ formatNumber(activeDay.output_tokens) }}</span>
        </div>
      </template>
      <template v-else>
        <span class="text-[11px] text-[var(--ink-muted)]">
          {{ $t('usage.chart.hoverHint') }}
        </span>
        <div class="flex items-center gap-3 text-[11px]">
          <div class="flex items-center gap-1.5">
            <span class="inline-block h-2.5 w-2.5 rounded-sm bg-[var(--accent-teal)]"></span>
            <span class="text-[var(--ink-muted)]">{{ $t('usage.chart.totalTokens') }}</span>
          </div>
        </div>
      </template>
    </div>

    <!-- SVG Chart Container -->
    <div v-if="!loading && !error" class="mt-2 w-full overflow-x-auto">
      <svg
        :viewBox="`0 0 ${svgWidth} ${svgHeight}`"
        class="w-full h-auto min-w-[500px] select-none"
        role="img"
        aria-label="Daily token usage over the last 30 days"
      >
        <!-- Horizontal Grid Lines and Y-Axis Labels -->
        <g class="grid-lines" stroke-dasharray="3,3">
          <g v-for="lvl in yGridLevels" :key="lvl.label">
            <line
              :x1="padLeft"
              :y1="lvl.y"
              :x2="svgWidth - padRight"
              :y2="lvl.y"
              stroke="currentColor"
              class="text-[var(--border-hairline)]"
              stroke-width="1"
            />
            <text
              :x="padLeft - 8"
              :y="lvl.y + 3"
              text-anchor="end"
              class="fill-[var(--ink-muted)] text-[10px] font-mono"
            >
              {{ lvl.label }}
            </text>
          </g>
        </g>

        <!-- Baseline -->
        <line
          :x1="padLeft"
          :y1="padTop + chartHeight"
          :x2="svgWidth - padRight"
          :y2="padTop + chartHeight"
          stroke="currentColor"
          class="text-[var(--border-strong)]"
          stroke-width="1"
        />

        <!-- Bars -->
        <g class="bars">
          <g
            v-for="(day, idx) in filledDays"
            :key="day.date"
            class="bar-group cursor-pointer focus:outline-none"
            tabindex="0"
            role="graphics-symbol"
            :aria-label="`${day.date}: ${day.total_tokens} tokens across ${day.request_count} requests`"
            @mouseenter="activeDayIndex = idx"
            @focus="activeDayIndex = idx"
            @mouseleave="activeDayIndex = null"
            @blur="activeDayIndex = null"
            @keydown="handleKeydown($event, idx)"
          >
            <!-- Background Hit Area -->
            <rect
              :x="barX(idx) - 2"
              :y="padTop"
              :width="barWidth + 4"
              :height="chartHeight"
              fill="transparent"
            />

            <!-- Daily Token Bar -->
            <rect
              :x="barX(idx)"
              :y="padTop + chartHeight - barHeight(day.total_tokens)"
              :width="barWidth"
              :height="barHeight(day.total_tokens)"
              rx="2"
              class="transition-colors duration-150"
              :class="activeDayIndex === idx
                ? 'fill-[var(--accent-teal)]'
                : (day.total_tokens > 0 ? 'fill-[var(--accent-teal)] opacity-70 hover:opacity-100' : 'fill-[var(--bg-elevated)]')"
            />
          </g>
        </g>

        <!-- X-Axis Date Labels (shown every 5 days + last day) -->
        <g class="x-labels">
          <template v-for="(day, idx) in filledDays" :key="`lbl-${day.date}`">
            <text
              v-if="idx % 5 === 0 || idx === filledDays.length - 1"
              :x="barX(idx) + barWidth / 2"
              :y="svgHeight - 10"
              text-anchor="middle"
              class="fill-[var(--ink-muted)] text-[10px] font-mono"
            >
              {{ day.date.slice(5) }}
            </text>
          </template>
        </g>
      </svg>
    </div>

    <!-- Screen-Reader Summary Table -->
    <div class="sr-only">
      <table>
        <caption>30-Day Token Usage Data</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Total Tokens</th>
            <th scope="col">Input Tokens</th>
            <th scope="col">Output Tokens</th>
            <th scope="col">Requests</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="day in filledDays" :key="`sr-${day.date}`">
            <td>{{ day.date }}</td>
            <td>{{ day.total_tokens }}</td>
            <td>{{ day.input_tokens }}</td>
            <td>{{ day.output_tokens }}</td>
            <td>{{ day.request_count }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
