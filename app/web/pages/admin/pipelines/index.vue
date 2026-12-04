<script setup lang="ts">
import { useAdminService } from '~/features/admin/services/admin.service'
import StatusBadge from '~/components/ui/StatusBadge.vue'

definePageMeta({
  layout: 'default',
})

const { listPipelines } = useAdminService()
const { data: pipelinesData } = await useAsyncData('admin-pipelines', () => listPipelines())
const loadingMore = ref(false)

/**
 * Appends the next page of pipelines, using the current cursor.
 *
 * No-ops when there is no `next_cursor` or another page load is in flight.
 * Merges the new items into `pipelinesData` and toggles `loadingMore` as a
 * concurrency guard.
 *
 * @returns Resolves when the page is fetched and merged.
 */
const loadMore = async () => {
  const cursor = pipelinesData.value?.next_cursor
  if (!cursor || loadingMore.value) return

  loadingMore.value = true
  try {
    const nextPage = await listPipelines(cursor)
    if (pipelinesData.value) {
      pipelinesData.value = {
        ...nextPage,
        pipelines: [...pipelinesData.value.pipelines, ...nextPage.pipelines],
      }
    }
  } finally {
    loadingMore.value = false
  }
}

</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>Pipeline operations</h1>
        <p class="page-lede">Review research workflow progress across all accounts.</p>
      </div>
      <div class="heading-stamp">
        <span>Executions</span>
        <strong>{{ pipelinesData?.total_count ?? 0 }} runs</strong>
      </div>
    </header>

    <section v-if="!pipelinesData?.pipelines?.length" class="state-message">
      <p class="margin-label">Executions</p>
      <p>No pipeline runs found.</p>
    </section>

    <section
      v-else
      class="pipeline-register"
      role="region"
      aria-label="Pipeline executions"
      tabindex="0"
    >
      <div class="register-heading">
        <p class="margin-label">Recent runs</p>
        <span class="register-count">{{ pipelinesData.pipelines.length }} of {{ pipelinesData.total_count }} loaded</span>
      </div>

      <ol class="pipeline-list">
        <li v-for="(pipe, index) in pipelinesData.pipelines" :key="pipe.workspace_id" class="pipeline-row">
          <span class="row-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>

          <div class="row-main">
            <div class="row-title">
              <strong>{{ pipe.company_name }}</strong>
              <span class="row-role">{{ pipe.role_title }}</span>
              <StatusBadge :status="pipe.status" size="xs" />
            </div>
            <div class="row-meta">
              <span>Phase: {{ pipe.current_phase }}</span>
              <span aria-hidden="true">·</span>
              <span>Progress: {{ pipe.progress_percent }}%</span>
            </div>
            <div class="progress-track" aria-hidden="true">
              <span class="progress-fill" :style="{ width: `${Math.min(100, Math.max(0, pipe.progress_percent || 0))}%` }"></span>
            </div>
          </div>

          <NuxtLink
            :to="`/admin/pipelines/${encodeURIComponent(pipe.workspace_id.replace(/^workspace:/, '').replace(/`/g, ''))}`"
            class="row-action"
          >
            View details →
          </NuxtLink>
        </li>
      </ol>
    </section>

    <div v-if="pipelinesData?.total_count" class="register-footer">
      <span>{{ pipelinesData.pipelines.length }} of {{ pipelinesData.total_count }} runs</span>
      <button
        v-if="pipelinesData.next_cursor"
        type="button"
        class="load-more"
        :disabled="loadingMore"
        @click="loadMore"
      >
        {{ loadingMore ? 'Loading…' : 'Load more' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.15rem;
  color: var(--ink-primary);
  max-width: 78rem;
  margin: 0 auto;
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 { font-size: 1.5rem; line-height: 1.2; font-weight: 650; letter-spacing: -0.02em; color: var(--ink-primary); }
.page-lede { max-width: 64ch; margin-top: 0.35rem; color: var(--ink-secondary); font-size: 0.875rem; line-height: 1.5; }
.heading-stamp {
  display: grid;
  gap: 0.14rem;
  flex: none;
  padding: 0.45rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  text-align: right;
}
.heading-stamp span { color: var(--ink-muted); font: 600 0.65rem/1.2 var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.heading-stamp strong { color: var(--ink-primary); font: 650 0.8125rem/1.3 var(--font-mono); }
.margin-label { margin: 0; color: var(--ink-muted); font: 600 0.6875rem/1.2 var(--font-mono); text-transform: uppercase; letter-spacing: 0.06em; }
.state-message {
  padding: 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.84rem;
}
.state-message p:last-child { margin: 0.25rem 0 0; }
.pipeline-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.85rem 1rem;
  max-height: min(38rem, calc(100vh - 20rem));
  overflow-y: auto;
  overscroll-behavior: contain;
}
.register-heading {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 0.55rem;
  border-bottom: 1px solid var(--border-hairline);
}
.register-count { color: var(--ink-muted); font: 500 0.72rem/1.4 var(--font-mono); }
.pipeline-list { margin: 0; padding: 0; list-style: none; }
.pipeline-row {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr) auto;
  gap: 0.7rem;
  align-items: center;
  padding: 0.75rem 0.2rem;
  border-bottom: 1px solid var(--border-hairline);
}
.pipeline-row:last-child { border-bottom: 0; }
.pipeline-row:hover { background: var(--bg-elevated); }
.row-index { color: var(--ink-muted); font: 600 0.72rem/1.4 var(--font-mono); align-self: start; padding-top: 0.15rem; }
.row-main { display: grid; gap: 0.3rem; min-width: 0; }
.row-title { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; min-width: 0; }
.row-title strong { font-size: 0.9rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); overflow-wrap: anywhere; }
.row-role { color: var(--ink-secondary); font-size: 0.78rem; line-height: 1.4; }
.row-meta { display: flex; align-items: center; gap: 0.4rem; flex-wrap: wrap; color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); }
.progress-track { height: 0.25rem; max-width: 18rem; border-radius: 2px; background: var(--bg-canvas); overflow: hidden; }
.progress-fill { display: block; height: 100%; background: var(--accent-amber); }
.row-action {
  display: inline-flex;
  align-items: center;
  min-height: 2.2rem;
  padding: 0.25rem 0.55rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}
.row-action:hover { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); text-decoration: underline; text-underline-offset: 3px; }
.register-footer { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; color: var(--ink-muted); font: 500 0.72rem/1.4 var(--font-mono); }
.load-more {
  min-height: 2.2rem;
  padding: 0.3rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.load-more:hover:not(:disabled) { border-color: var(--border-strong); background: var(--bg-elevated); }
.load-more:disabled { opacity: 0.5; cursor: wait; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@media (max-width: 820px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .pipeline-register { max-height: none; overflow: visible; }
  .pipeline-row { grid-template-columns: 1.6rem minmax(0, 1fr); }
  .row-action { grid-column: 2; min-height: 2.5rem; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .row-action, .load-more { min-height: 44px; }
}
</style>
