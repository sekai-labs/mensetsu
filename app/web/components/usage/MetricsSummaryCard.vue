<script setup lang="ts">
import { ref, computed } from 'vue'
import { RefreshCw, ArrowUpRight, Activity, ShieldCheck, Server, Cpu } from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useUsageService } from '~/features/usage/services/usage.service'
import type { MetricsSummary } from '~/models/metrics.model'

const { user } = useAuthService()
const { getMetricsSummary } = useUsageService()

/**
 * Whether the signed-in user may view platform-wide usage metrics.
 *
 * @returns `true` only when the current user has the `admin` role.
 */
const isAdmin = computed(() => user.value?.role === 'admin')

const summary = ref<MetricsSummary | null>(null)
const pending = ref(true)
const error = ref<string | null>(null)

const numberFormat = new Intl.NumberFormat()
/**
 * Format a metric for display with locale grouping separators.
 *
 * @param num Numeric value; `null`/`undefined` renders as `0`.
 * @returns The formatted integer string.
 */
const formatNumber = (num?: number) => numberFormat.format(num ?? 0)

/**
 * Fetch the metrics summary for the current authorization level, toggling the
 * pending flag and mapping failures to a user-facing error message.
 *
 * @returns Promise that resolves when loading completes; errors are captured
 *   in `error` rather than rethrown.
 */
const fetchSummary = async () => {
  pending.value = true
  error.value = null
  try {
    summary.value = await getMetricsSummary(isAdmin.value)
  } catch (err: unknown) {
    if (err && typeof err === 'object' && 'message' in err && typeof err.message === 'string') {
      error.value = err.message
    } else {
      error.value = 'Failed to load metrics summary from server.'
    }
  } finally {
    pending.value = false
  }
}

// Initial fetch on mount
onMounted(() => {
  fetchSummary()
})
</script>

<template>
  <section
    class="overflow-hidden rounded-[var(--radius-md)] border border-[var(--border-hairline)] bg-[var(--bg-panel)]"
    aria-labelledby="metrics-summary-title"
  >
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-hairline)] bg-[var(--bg-chrome)] px-4 py-3 sm:px-5">
      <div class="flex items-center gap-2.5">
        <div class="flex h-7 w-7 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--accent-teal-border)] bg-[var(--accent-teal-dim)] text-[var(--accent-teal)]">
          <Activity class="h-4 w-4" aria-hidden="true" />
        </div>
        <div>
          <div class="flex items-center gap-2">
            <h2 id="metrics-summary-title" class="text-xs font-semibold uppercase tracking-[0.12em] text-[var(--ink-primary)]">
              {{ isAdmin ? $t('dashboard.metrics.platformTitle') : $t('dashboard.metrics.accountTitle') }}
            </h2>
            <span
              class="inline-flex items-center rounded-[var(--radius-xs)] px-1.5 py-0.5 text-[10px] font-mono font-medium border"
              :class="isAdmin
                ? 'bg-[var(--accent-blue-dim)] text-[var(--accent-blue)] border-[var(--accent-blue-border)]'
                : 'bg-[var(--bg-canvas)] text-[var(--ink-secondary)] border-[var(--border-hairline)]'"
            >
              {{ isAdmin ? $t('dashboard.metrics.scopePlatform') : $t('dashboard.metrics.scopeUser') }}
            </span>
          </div>
          <p class="text-[11px] text-[var(--ink-muted)]">
            {{ isAdmin ? $t('dashboard.metrics.platformSubtitle') : $t('dashboard.metrics.accountSubtitle') }}
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <button
          type="button"
          class="inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-panel)] px-2.5 text-xs font-medium text-[var(--ink-secondary)] hover:bg-[var(--bg-elevated)] hover:text-[var(--ink-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-teal)] disabled:opacity-50"
          :disabled="pending"
          :aria-label="$t('common.refresh')"
          @click="fetchSummary()"
        >
          <RefreshCw class="h-3.5 w-3.5" :class="pending ? 'animate-spin text-[var(--accent-teal)]' : ''" aria-hidden="true" />
          <span class="hidden sm:inline">{{ $t('common.refresh') }}</span>
        </button>

        <NuxtLink
          to="/settings?tab=usage"
          class="inline-flex h-8 items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--accent-teal-border)] bg-[var(--accent-teal-dim)] px-2.5 text-xs font-medium text-[var(--accent-teal)] hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent-teal)] transition-colors"
        >
          <span>{{ $t('dashboard.metrics.viewDetail') }}</span>
          <ArrowUpRight class="h-3.5 w-3.5" aria-hidden="true" />
        </NuxtLink>
      </div>
    </header>

    <!-- Loading State -->
    <div
      v-if="pending && !summary"
      class="grid grid-cols-2 divide-x divide-y divide-[var(--border-hairline)] sm:grid-cols-4 sm:divide-y-0"
      aria-label="Loading metrics"
    >
      <div v-for="i in 4" :key="i" class="p-4 space-y-2 animate-pulse">
        <div class="wb-skeleton h-3 w-16" />
        <div class="wb-skeleton h-6 w-24" />
      </div>
    </div>

    <!-- Error State -->
    <div
      v-else-if="error && !summary"
      class="m-4 flex items-center justify-between gap-3 rounded-[var(--radius-sm)] border border-[var(--accent-coral-border)] bg-[var(--accent-coral-dim)] p-3 text-xs text-[var(--accent-coral)]"
      role="alert"
    >
      <span>{{ error }}</span>
      <button
        type="button"
        class="font-medium underline"
        @click="fetchSummary()"
      >
        {{ $t('common.retry') }}
      </button>
    </div>

    <!-- Content -->
    <div v-else-if="summary" class="divide-y divide-[var(--border-hairline)]">
      <!-- Token Usage Metrics -->
      <dl class="grid grid-cols-2 divide-x divide-y divide-[var(--border-hairline)] sm:grid-cols-4 sm:divide-y-0">
        <div class="px-4 py-3 sm:px-5">
          <dt class="text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--ink-muted)]">
            {{ $t('dashboard.metrics.totalTokens') }}
          </dt>
          <dd class="mt-1 font-mono text-xl font-bold tabular-nums text-[var(--accent-teal)]">
            {{ formatNumber(summary.token_usage.total_tokens) }}
          </dd>
        </div>

        <div class="px-4 py-3 sm:px-5">
          <dt class="text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--ink-muted)]">
            {{ $t('dashboard.metrics.inputTokens') }}
          </dt>
          <dd class="mt-1 font-mono text-xl font-semibold tabular-nums text-[var(--ink-primary)]">
            {{ formatNumber(summary.token_usage.input_tokens) }}
          </dd>
        </div>

        <div class="px-4 py-3 sm:px-5">
          <dt class="text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--ink-muted)]">
            {{ $t('dashboard.metrics.outputTokens') }}
          </dt>
          <dd class="mt-1 font-mono text-xl font-semibold tabular-nums text-[var(--ink-primary)]">
            {{ formatNumber(summary.token_usage.output_tokens) }}
          </dd>
        </div>

        <div class="px-4 py-3 sm:px-5">
          <dt class="text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--ink-muted)]">
            {{ $t('dashboard.metrics.requestCount') }}
          </dt>
          <dd class="mt-1 font-mono text-xl font-semibold tabular-nums text-[var(--ink-primary)]">
            {{ formatNumber(summary.token_usage.request_count) }}
          </dd>
        </div>
      </dl>

      <!-- Admin Platform HTTP Service Metrics (Only rendered when scope === 'platform' and http != null) -->
      <div v-if="summary.scope === 'platform' && summary.http" class="bg-[var(--bg-canvas)] p-4 sm:px-5">
        <div class="flex items-center gap-2 mb-2.5">
          <Server class="h-3.5 w-3.5 text-[var(--accent-blue)]" aria-hidden="true" />
          <span class="text-[11px] font-semibold uppercase tracking-wider text-[var(--ink-secondary)]">
            {{ $t('dashboard.metrics.httpPlatformHealth') }}
          </span>
        </div>

        <dl class="grid grid-cols-2 gap-3 sm:grid-cols-2">
          <div class="rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-2.5">
            <dt class="text-[10px] uppercase tracking-wide text-[var(--ink-muted)]">
              {{ $t('dashboard.metrics.successRate') }}
            </dt>
            <dd class="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--accent-teal)]">
              {{ summary.http.success_rate_percent.toFixed(1) }}%
            </dd>
          </div>

          <div class="rounded-[var(--radius-sm)] border border-[var(--border-hairline)] bg-[var(--bg-panel)] p-2.5">
            <dt class="text-[10px] uppercase tracking-wide text-[var(--ink-muted)]">
              {{ $t('dashboard.metrics.rps') }}
            </dt>
            <dd class="mt-1 font-mono text-base font-semibold tabular-nums text-[var(--ink-primary)]">
              {{ summary.http.requests_per_second.toFixed(2) }}
            </dd>
          </div>
        </dl>
      </div>

      <footer class="flex flex-wrap items-center justify-end gap-3 px-4 py-2.5 text-[11px] text-[var(--ink-muted)] sm:px-5">
        <NuxtLink
          to="/settings?tab=usage"
          class="font-medium text-[var(--accent-teal)] hover:underline flex items-center gap-1"
        >
          <span>{{ isAdmin ? $t('dashboard.metrics.explorePlatformTokens') : $t('dashboard.metrics.exploreUserTokens') }}</span>
          <ArrowUpRight class="h-3 w-3" aria-hidden="true" />
        </NuxtLink>
      </footer>
    </div>
  </section>
</template>
