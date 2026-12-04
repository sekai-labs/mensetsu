<script setup lang="ts">
import { useRoute } from 'vue-router'
import { Workflow } from 'lucide-vue-next'
import { WORKSPACE_NAV_SECTIONS } from './types'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import StatusBadge from '~/components/ui/StatusBadge.vue'

interface Props {
  workspaceId: string
  workspace?: WorkspaceResponse | null
  status?: string
}

const props = withDefaults(defineProps<Props>(), {
  workspace: null,
  status: 'ready',
})

const route = useRoute()
const { t, te } = useI18n()

/**
 * Navigation sections with each item augmented by a zero-padded global
 * `stepNumber` (01, 02, …) continuing across section boundaries.
 */
const flatItems = computed(() => {
  let idx = 0
  return WORKSPACE_NAV_SECTIONS.map((section) => ({
    ...section,
    items: section.items.map((item) => {
      idx += 1
      return {
        ...item,
        stepNumber: String(idx).padStart(2, '0'),
      }
    }),
  }))
})

/**
 * Whether the current route is the given workspace sub-path or a descendant.
 *
 * @param subPath Path segment relative to `/interviews/<workspaceId>/`.
 * @returns `true` on an exact or prefix (`<target>/…`) match.
 */
const isRouteActive = (subPath: string) => {
  const current = route.path
  const target = `/interviews/${encodeURIComponent(props.workspaceId)}/${subPath}`
  return current === target || current.startsWith(`${target}/`)
}

/**
 * Resolve a translated label for a nav item, tolerating missing keys.
 *
 * @param key Optional i18n message key.
 * @param fallback Optional untranslated label.
 * @returns The translated key when it exists, else the fallback (or the raw
 *   key when no fallback is supplied).
 */
const itemKeyOrFallback = (key?: string, fallback?: string) => {
  if (!key) return fallback || ''
  return te(key) ? t(key) : (fallback || key)
}
</script>

<template>
  <aside class="ws-rail" aria-label="Workspace Navigation">
    <div class="rail-sticky">
      <section v-if="workspace" class="rail-card" aria-label="Target role">
        <div class="rail-card-top">
          <span class="rail-label">{{ $t('navigation.targetRole') }}</span>
          <StatusBadge :status="status" size="xs" :show-dot="true" />
        </div>

        <div class="rail-identity">
          <strong :title="workspace.company_name">{{ workspace.company_name }}</strong>
          <span :title="workspace.role_title">{{ workspace.role_title }}</span>
        </div>

        <div v-if="workspace.seniority" class="rail-level">
          <span>Level</span>
          <strong>{{ workspace.seniority }}</strong>
        </div>
      </section>

      <nav class="rail-nav" aria-label="Workspace sections">
        <div v-for="section in flatItems" :key="section.title" class="rail-section">
          <div class="rail-items">
            <NuxtLink
              v-for="item in section.items"
              :key="item.id"
              :to="`/interviews/${encodeURIComponent(workspaceId)}/${item.path}`"
              class="rail-item"
              :class="{ 'is-active': isRouteActive(item.path) }"
              :aria-current="isRouteActive(item.path) ? 'page' : undefined"
            >
              <span class="rail-step" aria-hidden="true">{{ item.stepNumber }}</span>
              <span class="rail-item-label">{{ itemKeyOrFallback(item.nameKey, item.name) }}</span>
              <span v-if="item.badge" class="rail-badge">{{ item.badge }}</span>
            </NuxtLink>
          </div>
        </div>

        <div class="rail-section rail-workflows">
          <NuxtLink to="/workflows" class="rail-item">
            <Workflow class="rail-icon" aria-hidden="true" />
            <span class="rail-item-label">{{ $t('navigation.workflowRuns') }}</span>
          </NuxtLink>
        </div>
      </nav>
    </div>
  </aside>
</template>

<style scoped>
.ws-rail {
  width: 13.75rem;
  flex: none;
  color: var(--ink-primary, #e6edf3);
}

.rail-sticky {
  position: sticky;
  top: 3rem;
  display: grid;
  gap: 0.75rem;
  padding: 0.85rem 0;
}

.rail-card {
  margin: 0 0.75rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--border-hairline, #252a34);
  border-radius: 3px;
  background: var(--bg-canvas, #111217);
}

.rail-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  margin-bottom: 0.4rem;
}

.rail-label {
  color: var(--ink-muted, #8b949e);
  font: 600 0.6rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.rail-identity {
  display: grid;
  gap: 0.12rem;
  min-width: 0;
}

.rail-identity strong {
  font-size: 0.8125rem;
  font-weight: 600;
  color: var(--ink-primary, #e6edf3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-identity span {
  color: var(--ink-muted, #8b949e);
  font-size: 0.72rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-level {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 0.45rem;
  padding-top: 0.4rem;
  border-top: 1px solid var(--border-hairline, #252a34);
  color: var(--ink-muted, #8b949e);
  font: 500 0.64rem/1.2 "JetBrains Mono", ui-monospace, monospace;
}

.rail-level strong {
  color: var(--ink-secondary, #b1bac4);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.rail-nav {
  display: grid;
  gap: 0.35rem;
}

.rail-section {
  display: grid;
}

.rail-items {
  display: grid;
}

.rail-item {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  padding: 0.48rem 0.9rem;
  color: var(--ink-muted, #8b949e);
  text-decoration: none;
  font-size: 0.8125rem;
  font-weight: 500;
  border-left: 2px solid transparent;
  min-height: 2.15rem;
  transition: background-color 140ms ease, color 140ms ease;
}

.rail-item:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.rail-item.is-active {
  border-left-color: var(--accent-teal, #2dd4bf);
  background: var(--bg-active, #202731);
  color: var(--ink-primary, #e6edf3);
  font-weight: 600;
}

.rail-step {
  font: 600 0.68rem/1 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
  color: var(--ink-muted, #8b949e);
  flex: none;
}

.rail-item.is-active .rail-step {
  color: var(--accent-teal, #2dd4bf);
}

.rail-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
  color: var(--ink-muted, #8b949e);
}

.rail-item-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-badge {
  margin-left: auto;
  padding: 0.05rem 0.3rem;
  border-radius: 2px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-muted, #8b949e);
  font: 600 0.6rem/1.4 "JetBrains Mono", ui-monospace, monospace;
}

.rail-workflows {
  margin-top: 0.4rem;
  padding-top: 0.45rem;
  border-top: 1px solid var(--border-hairline, #252a34);
}

@media (max-width: 560px) {
  .rail-item {
    min-height: 44px;
  }
}
</style>
