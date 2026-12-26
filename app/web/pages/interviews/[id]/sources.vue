<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { SourceCitationResponseDto } from '~/features/interviews/models/interview.model'
import EvidenceDrawer from '~/components/ui/EvidenceDrawer.vue'
import AppFilterBar from '~/components/ui/AppFilterBar.vue'
import { formatDisplayDate } from '~/utils/date'
import { ArrowRight, RefreshCw } from 'lucide-vue-next'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceSources, askWorkspaceKnowledgeQa } = useInterviewService()

const { data: sourcePage, pending, error: sourceError, refresh: refreshSourcePage } = await useAsyncData(
  `sources-index-${workspaceId.value}`,
  () => getWorkspaceSources(workspaceId.value, { limit: 25 })
)
const sources = ref<SourceCitationResponseDto[]>(sourcePage.value?.items ?? [])
const nextCursor = ref<string | null>(sourcePage.value?.next_cursor ?? null)
/** Total indexed sources reported by the API, falling back to the loaded list length. */
const totalSourceCount = computed(() => sourcePage.value?.total_count ?? sources.value.length)
const isLoadingMore = ref(false)
const loadMoreError = ref(false)

/**
 * Appends the next page of sources (25 per page) via the stored cursor.
 * No-op while loading or when the cursor is exhausted; on failure flips
 * `loadMoreError` and retains the already-loaded rows.
 */
const loadMoreSources = async () => {
  if (!nextCursor.value || isLoadingMore.value) return
  isLoadingMore.value = true
  loadMoreError.value = false
  try {
    const page = await getWorkspaceSources(workspaceId.value, {
      limit: 25,
      cursor: nextCursor.value,
    })
    sources.value = [...sources.value, ...page.items]
    nextCursor.value = page.next_cursor ?? null
  } catch {
    loadMoreError.value = true
  } finally {
    isLoadingMore.value = false
  }
}

/**
 * Refetches the first page of sources after a page-level error, resyncing the
 * local list and cursor and clearing `loadMoreError`.
 */
const retrySources = async () => {
  loadMoreError.value = false
  await refreshSourcePage()
  sources.value = sourcePage.value?.items ?? []
  nextCursor.value = sourcePage.value?.next_cursor ?? null
}

const selectedSource = ref<SourceCitationResponseDto | null>(null)
const isDrawerOpen = ref<boolean>(false)
const sourceSearch = ref('')
const sourceFilterModel = ref<Record<string, string>>({})

const filteredSources = computed(() => {
  const q = sourceSearch.value.trim().toLowerCase()
  if (!q) return sources.value
  return sources.value.filter(
    (s) =>
      s.title.toLowerCase().includes(q) ||
      (s.snippet || '').toLowerCase().includes(q) ||
      (s.source_url || '').toLowerCase().includes(q)
  )
})

const qaQuery = ref('')
const isAsking = ref(false)
const qaError = ref(false)
const qaResponse = ref<{
  query: string
  answer: string
  cited_sources: SourceCitationResponseDto[]
  cited_claims: Record<string, unknown>[]
  has_sufficient_evidence: boolean
} | null>(null)

/**
 * Submits the evidence Q&A question for the current workspace.
 * No-op for blank input or while a request is in flight; on success stores the
 * grounded answer (with cited sources/claims and evidence flag) in `qaResponse`,
 * on failure clears it and sets `qaError`. `isAsking` always resets.
 */
const handleAskQa = async () => {
  if (!qaQuery.value.trim() || isAsking.value) return
  isAsking.value = true
  qaError.value = false
  try {
    qaResponse.value = await askWorkspaceKnowledgeQa(workspaceId.value, qaQuery.value.trim())
  } catch {
    qaResponse.value = null
    qaError.value = true
  } finally {
    isAsking.value = false
  }
}

/**
 * Opens the evidence drawer for a cited source.
 * @param source Citation to show; becomes `selectedSource` while the drawer is open.
 */
const openCitation = (source: SourceCitationResponseDto) => {
  selectedSource.value = source
  isDrawerOpen.value = true
}

/**
 * Extracts a compact host label for a source URL.
 * @param url Absolute source URL; may be omitted.
 * @returns Hostname without a leading `www.`, the original string if it cannot be
 * parsed, or an empty string when no URL was provided.
 */
const hostLabel = (url?: string) => {
  if (!url) return ''
  try {
    return new URL(url).hostname.replace(/^www\./, '')
  } catch {
    return url
  }
}
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('sources.title') }}</h1>
        <p class="wb-page-lede">{{ $t('sources.indexedCount', { count: totalSourceCount }) }}</p>
      </div>
    </header>

    <section class="wb-panel" aria-labelledby="qa-title">
      <div class="wb-section-head">
        <h2 id="qa-title">{{ $t('sources.qaTitle') }}</h2>
        <span class="register-count">{{ $t('sources.qaBadge') }}</span>
      </div>

      <form class="qa-body" @submit.prevent="handleAskQa">
        <label class="sr-only" for="evidence-question">Ask about the sources</label>
        <div class="qa-row">
          <AppSearchInput
            id="evidence-question"
            v-model="qaQuery"
            type="text"
            :placeholder="$t('sources.qaPlaceholder')"
            aria-label="Ask about the sources"
          />
          <button
            type="submit"
            class="wb-btn wb-btn-primary"
            :disabled="isAsking || !qaQuery.trim()"
          >
            {{ isAsking ? $t('sources.askingButton') : $t('sources.askButton') }}
          </button>
        </div>

        <p v-if="qaError" class="state-error-text" role="alert">{{ $t('sources.qaError') }}</p>

        <div v-if="qaResponse" class="qa-answer">
          <div class="qa-meta">
            <span class="qa-question">Question: {{ qaResponse.query }}</span>
            <span class="evidence-mark" :data-verified="qaResponse.has_sufficient_evidence">
              {{ qaResponse.has_sufficient_evidence ? $t('sources.evidenceVerified') : $t('sources.noEvidence') }}
            </span>
          </div>
          <p class="qa-text">{{ qaResponse.answer }}</p>
        </div>
      </form>
    </section>

    <section v-if="sourceError" class="wb-state wb-state-error" role="alert">
      <h2>{{ sourceError.message }}</h2>
      <button type="button" class="wb-btn wb-btn-outline" @click="retrySources">
        <RefreshCw class="action-icon" aria-hidden="true" />
        {{ $t('common.retry') }}
      </button>
    </section>

    <section v-else-if="pending" class="wb-panel loading-register" role="status" aria-busy="true">
      <span class="sr-only">{{ $t('common.loading') }}</span>
      <div v-for="n in 4" :key="n" class="loading-row">
        <span class="wb-skeleton loading-line loading-index" />
        <span class="wb-skeleton loading-line loading-main" />
        <span class="wb-skeleton loading-line loading-side" />
      </div>
    </section>

    <section v-else-if="!sources.length" class="wb-state">
      <p>{{ $t('sources.empty') }}</p>
    </section>

    <section v-else class="wb-panel" aria-labelledby="register-title">
      <div class="wb-section-head">
        <h2 id="register-title">Sources</h2>
        <span class="register-count">{{ $t('sources.indexedCount', { count: totalSourceCount }) }}</span>
      </div>

      <AppFilterBar
        v-model="sourceFilterModel"
        v-model:search="sourceSearch"
        search-placeholder="Filter cited sources by title, snippet, or domain…"
        :result-count="filteredSources.length"
        result-label="sources"
        embedded
      />

      <div class="source-scroll" role="region" aria-label="Sources" tabindex="0">
        <ol class="source-register">
          <li v-for="(src, idx) in filteredSources" :key="src.id" class="source-row">
            <span class="source-index" aria-hidden="true">[{{ String(idx + 1).padStart(2, '0') }}]</span>

            <div class="source-body">
              <button type="button" class="source-title" @click="openCitation(src)">
                {{ src.title }}
              </button>
              <blockquote class="source-snippet">“{{ src.snippet }}”</blockquote>
              <div class="source-meta">
                <span class="source-domain">{{ hostLabel(src.source_url) }}</span>
                <span class="meta-sep" aria-hidden="true">·</span>
                <time :datetime="src.retrieved_at || undefined">
                  {{ src.retrieved_at ? formatDisplayDate(src.retrieved_at) : 'Recent' }}
                </time>
              </div>
            </div>

            <div class="source-side">
              <span class="confidence" :aria-label="`${Math.round(src.confidence * 100)}% source confidence`">
                {{ Math.round(src.confidence * 100) }}%
              </span>
              <button type="button" class="wb-btn wb-btn-outline inspect-button" @click="openCitation(src)">
                <span>{{ $t('sources.inspect') }}</span>
                <ArrowRight class="action-icon" aria-hidden="true" />
              </button>
            </div>
          </li>
        </ol>

        <div v-if="nextCursor" class="load-more-wrap">
          <p v-if="loadMoreError" class="state-error-text" role="alert">{{ $t('sources.loadMoreError') }}</p>
          <button
            type="button"
            class="wb-btn wb-btn-outline"
            :disabled="isLoadingMore"
            @click="loadMoreSources"
          >
            {{ isLoadingMore ? $t('common.loading') : $t('sources.loadMore') }}
          </button>
        </div>
      </div>
    </section>

    <EvidenceDrawer
      :is-open="isDrawerOpen"
      :citation="selectedSource"
      @close="isDrawerOpen = false"
    />
  </div>
</template>

<style scoped>
.register-count {
  color: var(--ink-muted);
  font: 500 0.68rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
}

.qa-body {
  padding: 0.95rem 1rem;
  display: grid;
  gap: 0.75rem;
}

.qa-row { display: flex; align-items: stretch; gap: 0.55rem; flex-wrap: wrap; }
.qa-input-wrap { position: relative; flex: 1; min-width: 14rem; }
.qa-icon { position: absolute; left: 0.65rem; top: 50%; transform: translateY(-50%); width: 0.85rem; height: 0.85rem; color: var(--ink-muted); pointer-events: none; }
.qa-input { padding-left: 2rem; }

.qa-answer {
  padding: 0.9rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
}

.qa-meta { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; flex-wrap: wrap; margin-bottom: 0.45rem; }
.qa-question { color: var(--ink-muted); font: 500 0.72rem/1.3 var(--font-mono); overflow-wrap: anywhere; }

.evidence-mark {
  border: 1px solid var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  border-radius: var(--radius-pill);
  padding: 0.2rem 0.6rem;
  font: 600 0.68rem/1.2 var(--font-mono);
  white-space: nowrap;
}

.evidence-mark[data-verified="true"] {
  color: var(--accent-teal);
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
}

.qa-text { margin: 0; font-size: 0.84rem; line-height: 1.55; color: var(--ink-secondary); white-space: pre-wrap; overflow-wrap: anywhere; }

.source-scroll { max-height: min(44rem, calc(100vh - 20rem)); overflow: auto; overscroll-behavior: contain; }
.source-register { margin: 0; padding: 0; list-style: none; }

.source-row {
  display: grid;
  grid-template-columns: 2.5rem minmax(0, 1fr) auto;
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.source-row:last-child { border-bottom: 0; }
.source-row:hover { background: var(--bg-elevated); }

.source-index { color: var(--accent-teal); font: 600 0.72rem/1.45 "JetBrains Mono", ui-monospace, monospace; }
.source-body { min-width: 0; display: grid; gap: 0.35rem; }

.source-title {
  justify-self: start;
  border: 0;
  background: none;
  padding: 0;
  color: var(--ink-primary);
  text-align: left;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.35;
  cursor: pointer;
}

.source-title:hover { color: var(--accent-teal); text-decoration: underline; }

.source-snippet {
  margin: 0;
  border-left: 1px solid var(--accent-teal);
  padding: 0.2rem 0 0.2rem 0.65rem;
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}

.source-meta {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  flex-wrap: wrap;
  color: var(--ink-muted);
  font: 400 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace;
}

.source-domain { overflow-wrap: anywhere; }
.meta-sep { color: var(--border-strong); }

.source-side { display: grid; justify-items: end; align-content: start; gap: 0.4rem; flex: none; }
.confidence { color: var(--accent-teal); font: 600 0.7rem/1.2 "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }
.inspect-button { min-height: 2rem; font-size: 0.74rem; }
.action-icon { width: 0.85rem; height: 0.85rem; flex: none; }

.load-more-wrap { display: flex; align-items: center; justify-content: center; gap: 0.75rem; flex-wrap: wrap; padding: 0.85rem; border-top: 1px solid var(--border-hairline); }
.state-error-text { margin: 0; color: var(--accent-coral); font-size: 0.8rem; }

.loading-register { padding: 0; }
.loading-row { display: grid; grid-template-columns: 2.5rem minmax(0, 1fr) 5rem; gap: 0.85rem; align-items: center; padding: 0.9rem 1rem; border-bottom: 1px solid var(--border-hairline); }
.loading-line { height: 0.75rem; }
.loading-index { width: 1.5rem; }
.loading-main { width: min(100%, 28rem); }
.loading-side { width: 4rem; justify-self: end; }

@media (max-width: 700px) {
  .source-row { grid-template-columns: 2rem minmax(0, 1fr); gap: 0.55rem; }
  .source-side { grid-column: 2; justify-items: start; grid-auto-flow: column; align-items: center; }
}

@media (max-width: 560px) {
  .qa-row { flex-direction: column; }
  .source-scroll { max-height: none; }
}
</style>
