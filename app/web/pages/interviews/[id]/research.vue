<script setup lang="ts">
import { useRoute } from 'vue-router'
import { ArrowRight, RefreshCw } from 'lucide-vue-next'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { useWorkflowService } from '~/services/workflow.service'
import { useWorkflowRunStore } from '~/composables/useWorkflowStore'
import type {
  ClaimResponseDto,
  SourceCitationResponseDto,
} from '~/features/interviews/models/interview.model'
import EvidenceDrawer from '~/components/ui/EvidenceDrawer.vue'
import StatusBadge from '~/components/ui/StatusBadge.vue'
import AgentStepFeed from '~/components/workflow/AgentStepFeed.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for data keys and requests. */
const workspaceId = computed(() => String(route.params.id))
const {
  getWorkspace,
  getWorkspaceCompany,
  getWorkspaceClaims,
  getWorkspaceSources,
  getWorkspaceSource,
} = useInterviewService()
const { listWorkflowRuns } = useWorkflowService()

const { data: ws } = await useAsyncData(`research-ws-${workspaceId.value}`, () => getWorkspace(workspaceId.value))
const { data: companyData } = await useAsyncData(`research-comp-${workspaceId.value}`, () => getWorkspaceCompany(workspaceId.value))
const { data: claimPage, error: claimError, refresh: refreshClaimPage } = await useAsyncData(
  `research-claims-${workspaceId.value}`,
  () => getWorkspaceClaims(workspaceId.value, { limit: 50 })
)
const { data: sourceCountPage } = await useAsyncData(
  `research-source-count-${workspaceId.value}`,
  () => getWorkspaceSources(workspaceId.value, { limit: 1 })
)
const { data: runsData } = await useAsyncData(`research-runs-${workspaceId.value}`, () => listWorkflowRuns({ workspace_id: workspaceId.value, limit: 1 }))

/** Id of the most recent workflow run for this workspace, or `''` when none exists. */
const activeRunId = computed(() => runsData.value?.items?.[0]?.id || '')
const { store: workflowStore } = useWorkflowRunStore(activeRunId)

onMounted(() => {
  if (workflowStore.value && activeRunId.value) {
    workflowStore.value.connectSse()
  }
})

const claims = ref<ClaimResponseDto[]>(claimPage.value?.items ?? [])
const nextClaimCursor = ref<string | null>(claimPage.value?.next_cursor ?? null)
/** Total findings reported by the API, falling back to the number loaded locally. */
const totalClaimCount = computed(() => claimPage.value?.total_count ?? claims.value.length)
const isLoadingMoreClaims = ref(false)
const loadMoreClaimsError = ref(false)

/**
 * Refetches the first page of findings and resyncs the local list, cursor and
 * error flag. Also resets the category filter to `all`.
 */
const refreshClaims = async () => {
  await refreshClaimPage()
  claims.value = claimPage.value?.items ?? []
  nextClaimCursor.value = claimPage.value?.next_cursor ?? null
  loadMoreClaimsError.value = false
  selectedCategory.value = 'all'
}

/**
 * Appends the next page of findings (50 per page) using the stored cursor.
 * No-op while loading or when the cursor is exhausted; on failure sets
 * `loadMoreClaimsError` and keeps already-loaded findings.
 */
const loadMoreClaims = async () => {
  if (!nextClaimCursor.value || isLoadingMoreClaims.value) return
  isLoadingMoreClaims.value = true
  loadMoreClaimsError.value = false
  try {
    const page = await getWorkspaceClaims(workspaceId.value, {
      limit: 50,
      cursor: nextClaimCursor.value,
    })
    claims.value = [...claims.value, ...page.items]
    nextClaimCursor.value = page.next_cursor ?? null
  } catch {
    loadMoreClaimsError.value = true
  } finally {
    isLoadingMoreClaims.value = false
  }
}

const selectedSource = ref<SourceCitationResponseDto | null>(null)
const isDrawerOpen = ref<boolean>(false)
const isLoadingSource = ref(false)
const sourceOpenError = ref(false)
const failedSourceId = ref<string | null>(null)
const selectedCategory = ref<string>('all')

/**
 * Filter options for findings: `'all'` followed by the distinct claim types
 * present in the loaded claims (insertion order, not sorted).
 */
const categories = computed(() => {
  const list = ['all']
  const cats = new Set<string>()
  for (const claim of claims.value) {
    cats.add(claim.claim_type)
  }
  cats.forEach((category) => list.push(category))
  return list
})

/** Claims limited to the selected claim type; all loaded claims when the filter is `all`. */
const filteredClaims = computed(() => {
  if (selectedCategory.value === 'all') return claims.value
  return claims.value.filter((claim) => claim.claim_type === selectedCategory.value)
})

/**
 * Fetches a source by id and opens the evidence drawer.
 * Ignores empty ids and calls while a fetch is already in flight; on failure
 * sets `sourceOpenError` and remembers `failedSourceId` for the inline retry.
 * @param sourceId Source identifier; falsy values are ignored.
 */
const openSourceById = async (sourceId?: string | null) => {
  if (!sourceId || isLoadingSource.value) return
  isLoadingSource.value = true
  sourceOpenError.value = false
  failedSourceId.value = sourceId
  try {
    selectedSource.value = await getWorkspaceSource(workspaceId.value, sourceId)
    isDrawerOpen.value = true
  } catch {
    sourceOpenError.value = true
  } finally {
    isLoadingSource.value = false
  }
}
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ companyData?.company_name || ws?.company_name || 'Organization' }} research</h1>
        <p class="wb-page-lede">Company findings and the sources they come from.</p>
      </div>

      <div class="heading-meta">
        <StatusBadge :status="ws?.status === 'ready' ? 'ready' : (ws?.status === 'failed' ? 'failed' : 'processing')">
          {{ ws?.current_phase ? ws.current_phase.replace(/_/g, ' ') : 'Ready' }}
        </StatusBadge>
        <span class="fact-stamp">
          {{ sourceCountPage?.total_count ?? 0 }} sources / {{ totalClaimCount }} claims
        </span>
      </div>
    </header>

    <section class="wb-panel" aria-labelledby="run-title">
      <div class="wb-section-head">
        <h2 id="run-title">Activity</h2>
        <NuxtLink
          v-if="activeRunId"
          :to="`/workflows/runs/${encodeURIComponent(activeRunId)}`"
          class="text-link"
        >
          <span>Open workflow run</span>
          <ArrowRight class="action-icon" aria-hidden="true" />
        </NuxtLink>
      </div>

      <div class="feed-body">
        <AgentStepFeed
          :events="workflowStore?.events.value || []"
          :compact="true"
          @open-citation="openSourceById"
        />
      </div>
    </section>

    <section class="wb-panel" aria-labelledby="claims-title">
      <div class="wb-section-head">
        <div>
          <h2 id="claims-title">Research findings</h2>
          <p class="section-lede">Each finding links to a source excerpt.</p>
        </div>

        <div class="category-filter" role="group" aria-label="Filter findings by category">
          <button
            v-for="cat in categories"
            :key="cat"
            type="button"
            class="category-tab"
            :class="{ 'is-active': selectedCategory === cat }"
            :aria-pressed="selectedCategory === cat"
            @click="selectedCategory = cat"
          >
            {{ cat }}
          </button>
        </div>
      </div>

      <div class="claims-body">
        <div v-if="sourceOpenError" class="wb-state wb-state-error state-inline" role="alert">
          <span>Could not open the cited source.</span>
          <button type="button" class="text-button" @click="openSourceById(failedSourceId)">
            {{ $t('common.retry') }}
          </button>
        </div>

        <div v-if="claimError" class="wb-state wb-state-error" role="alert">
          <h3>Findings could not be loaded.</h3>
          <p>{{ claimError.message }}</p>
          <button type="button" class="wb-btn wb-btn-outline" @click="refreshClaims">
            <RefreshCw class="action-icon" aria-hidden="true" />
            {{ $t('common.retry') }}
          </button>
        </div>

        <div v-else-if="!claims.length" class="state-inline-empty">
          <p>No findings have been recorded yet.</p>
        </div>

        <div v-else-if="!filteredClaims.length" class="state-inline-empty">
          <p>No findings in this category.</p>
          <button type="button" class="text-button" @click="selectedCategory = 'all'">
            Show all findings
          </button>
        </div>

        <template v-else>
          <ol class="claim-register">
            <li v-for="(claim, idx) in filteredClaims" :key="claim.id" class="claim-row">
              <span class="claim-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>

              <div class="claim-body">
                <div class="claim-top">
                  <span class="claim-type">{{ claim.claim_type }}</span>
                  <span class="claim-confidence">{{ Math.round(claim.confidence * 100) }}% confidence</span>
                </div>
                <p class="claim-statement">{{ claim.statement }}</p>
                <blockquote v-if="claim.evidence_snippet" class="claim-snippet">
                  “{{ claim.evidence_snippet }}”
                </blockquote>
              </div>

              <div class="claim-side">
                <span class="provenance-label">Provenance</span>
                <button
                  v-if="claim.source_id"
                  type="button"
                  class="provenance-link"
                  @click="openSourceById(claim.source_id)"
                >
                  <span>{{ claim.source_url || 'View citation' }}</span>
                  <ArrowRight class="action-icon" aria-hidden="true" />
                </button>
                <span v-else class="provenance-none">Direct source</span>
              </div>
            </li>
          </ol>

          <div v-if="nextClaimCursor" class="load-more-wrap">
            <p v-if="loadMoreClaimsError" class="state-error-text" role="alert">
              Could not load more claims.
            </p>
            <button
              type="button"
              class="wb-btn wb-btn-outline"
              :disabled="isLoadingMoreClaims"
              @click="loadMoreClaims"
            >
              {{ isLoadingMoreClaims ? $t('common.loading') : 'Load more claims' }}
            </button>
          </div>
        </template>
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
.heading-meta { display: flex; align-items: center; gap: 0.55rem; flex-wrap: wrap; }

.fact-stamp {
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  padding: 0.3rem 0.55rem;
  color: var(--ink-muted);
  font: 500 0.68rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.feed-body { padding: 0.85rem 1rem; }
.section-lede { margin: 0.25rem 0 0; color: var(--ink-muted); font-size: 0.78rem; }

.text-link {
  display: inline-flex;
  align-items: center;
  gap: 0.35rem;
  color: var(--accent-teal);
  font-size: 0.76rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}

.text-link:hover { text-decoration: underline; }
.action-icon { width: 0.85rem; height: 0.85rem; flex: none; }

.category-filter {
  display: flex;
  flex-wrap: wrap;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  overflow: hidden;
}

.category-tab {
  min-height: 2rem;
  padding: 0.25rem 0.55rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.65rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: capitalize;
  cursor: pointer;
}

.category-tab:last-child { border-right: 0; }
.category-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.category-tab.is-active { background: var(--bg-active); color: var(--accent-teal); }

.claims-body { padding: 0; }
.claim-register { margin: 0; padding: 0; list-style: none; }

.claim-row {
  display: grid;
  grid-template-columns: 2.2rem minmax(0, 1fr) minmax(9rem, 0.55fr);
  gap: 0.75rem;
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.claim-row:last-child { border-bottom: 0; }
.claim-row:hover { background: var(--bg-elevated); }

.claim-index { color: var(--accent-teal); font: 600 0.7rem/1.45 "JetBrains Mono", ui-monospace, monospace; }
.claim-body { min-width: 0; display: grid; gap: 0.4rem; }
.claim-top { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; flex-wrap: wrap; }

.claim-type {
  padding: 0.1rem 0.35rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.6rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.claim-confidence { color: var(--accent-teal); font: 600 0.66rem/1.3 "JetBrains Mono", ui-monospace, monospace; }
.claim-statement { margin: 0; font-size: 0.875rem; line-height: 1.5; font-weight: 500; color: var(--ink-primary); }

.claim-snippet {
  margin: 0;
  padding: 0.5rem 0.7rem;
  border-left: 1px solid var(--border-strong);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.78rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.claim-side { display: grid; align-content: start; gap: 0.25rem; min-width: 0; }
.provenance-label { color: var(--ink-muted); font: 600 0.6rem/1.3 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }

.provenance-link {
  display: inline-flex;
  align-items: flex-start;
  gap: 0.3rem;
  max-width: 100%;
  border: 0;
  background: none;
  padding: 0;
  color: var(--accent-teal);
  font: 500 0.68rem/1.45 "JetBrains Mono", ui-monospace, monospace;
  text-align: left;
  text-decoration: underline;
  overflow-wrap: anywhere;
  cursor: pointer;
}

.provenance-none { color: var(--ink-muted); font: 500 0.68rem/1.45 "JetBrains Mono", ui-monospace, monospace; }
.load-more-wrap { display: flex; align-items: center; justify-content: center; gap: 0.75rem; flex-wrap: wrap; padding: 0.85rem; border-top: 1px solid var(--border-hairline); }
.state-error-text { margin: 0; color: var(--accent-coral); font-size: 0.78rem; }
.state-inline { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin: 0.85rem; }
.state-inline-empty { padding: 1rem; color: var(--ink-muted); font-size: 0.8125rem; }
.text-button { border: 0; background: none; padding: 0; color: var(--accent-teal); font-size: 0.78rem; font-weight: 600; text-decoration: underline; cursor: pointer; }

@media (max-width: 800px) {
  .claim-row { grid-template-columns: 1.8rem minmax(0, 1fr); gap: 0.55rem; }
  .claim-side { grid-column: 2; }
}

@media (max-width: 560px) {
  .category-tab { min-height: 44px; }
  .provenance-link { min-height: 44px; align-items: center; }
}
</style>
