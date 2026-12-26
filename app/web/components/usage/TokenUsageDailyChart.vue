<script setup lang="ts">
import { computed } from 'vue'
import type { DailyTokenUsageItem } from '~/models/metrics.model'
import type { TokenUsageTotals } from '@mensetsu/contracts'
import AppChart, { type ChartSeries } from '~/components/ui/AppChart.vue'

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
    days.push(
      map.get(dateStr) || {
        date: dateStr,
        input_tokens: 0,
        output_tokens: 0,
        total_tokens: 0,
        request_count: 0,
      }
    )
  }

  return days
})

const chartSeries = computed<ChartSeries[]>(() => [
  {
    id: 'total',
    label: 'Total tokens',
    color: 'var(--brand-blue)',
    description: 'Combined prompt + completion tokens billed per day.',
    data: filledDays.value.map((d) => ({
      label: d.date.slice(5),
      value: d.total_tokens,
    })),
  },
  {
    id: 'input',
    label: 'Input tokens',
    color: 'var(--accent-green)',
    description: 'Context, resumes, and system prompts sent to models.',
    data: filledDays.value.map((d) => ({
      label: d.date.slice(5),
      value: d.input_tokens,
    })),
  },
  {
    id: 'output',
    label: 'Output tokens',
    color: 'var(--ink-subtle)',
    description: 'Generated analysis, lessons, and interview answers.',
    data: filledDays.value.map((d) => ({
      label: d.date.slice(5),
      value: d.output_tokens,
    })),
  },
])
</script>

<template>
  <AppChart
    title="30-day token usage"
    subtitle="Daily token consumption across all configured agents and models."
    x-axis-label="Date (last 30 days)"
    type="line"
    :series="chartSeries"
    :loading="loading"
    :error="error"
    legend-title="Line definitions"
    @retry="emit('retry')"
  />
</template>
