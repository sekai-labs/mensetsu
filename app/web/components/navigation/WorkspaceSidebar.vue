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

const isRouteActive = (subPath: string) => {
  const current = route.path
  const target = `/interviews/${encodeURIComponent(props.workspaceId)}/${subPath}`
  return current === target || current.startsWith(`${target}/`)
}

const itemKeyOrFallback = (key?: string, fallback?: string) => {
  if (!key) return fallback || ''
  return te(key) ? t(key) : (fallback || key)
}
</script>

<template>
  <aside class="ws-rail" aria-label="Workspace Navigation">
    <div class="rail-inner">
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
        <div v-for="section in WORKSPACE_NAV_SECTIONS" :key="section.title" class="rail-section">
          <p class="rail-section-title">
            {{ itemKeyOrFallback(section.titleKey, section.title) }}
          </p>
          <div class="rail-items">
            <NuxtLink
              v-for="item in section.items"
              :key="item.id"
              :to="`/interviews/${encodeURIComponent(workspaceId)}/${item.path}`"
              class="rail-item"
              :class="{ 'is-active': isRouteActive(item.path) }"
              :aria-current="isRouteActive(item.path) ? 'page' : undefined"
            >
              <component :is="item.icon" class="rail-icon" aria-hidden="true" />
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
  width: 16.5rem;
  flex: none;
  color: var(--ink-primary);
}

.rail-inner {
  display: flex;
  flex-direction: column;
  gap: 1.15rem;
  padding: 1rem 0.75rem;
}

.rail-card {
  padding: 0.95rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-lg);
  background: var(--bg-canvas);
}

.rail-card-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
}

.rail-label {
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.65rem;
  font-weight: 700;
  letter-spacing: 0.08em;
  text-transform: uppercase;
}

.rail-identity {
  display: grid;
  gap: 0.15rem;
  min-width: 0;
}

.rail-identity strong {
  font-size: 0.95rem;
  font-weight: 700;
  letter-spacing: -0.015em;
  color: var(--ink-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-identity span {
  color: var(--ink-muted);
  font-size: 0.8rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-level {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 0.6rem;
  padding-top: 0.5rem;
  border-top: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font-size: 0.75rem;
}

.rail-level strong {
  color: var(--ink-secondary);
  font-weight: 650;
  text-transform: capitalize;
}

.rail-nav {
  display: grid;
  gap: 1rem;
}

.rail-section {
  display: grid;
  gap: 0.3rem;
}

.rail-section-title {
  margin: 0;
  padding: 0 0.75rem;
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.64rem;
  font-weight: 700;
  letter-spacing: 0.09em;
  text-transform: uppercase;
}

.rail-items {
  display: grid;
  gap: 0.15rem;
}

.rail-item {
  display: flex;
  align-items: center;
  gap: 0.7rem;
  min-height: 2.5rem;
  padding: 0.45rem 0.75rem;
  border-radius: var(--radius-md);
  color: var(--ink-muted);
  text-decoration: none;
  font-size: 0.875rem;
  font-weight: 500;
  transition: background-color 150ms ease, color 150ms ease;
}

.rail-item:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.rail-item.is-active {
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-weight: 650;
}

.rail-icon {
  width: 1rem;
  height: 1rem;
  flex: none;
  color: var(--ink-muted);
  transition: color 150ms ease;
}

.rail-item:hover .rail-icon {
  color: var(--ink-primary);
}

.rail-item.is-active .rail-icon {
  color: var(--brand-blue);
}

.rail-item-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.rail-badge {
  margin-left: auto;
  padding: 0.1rem 0.45rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-muted);
  font-size: 0.68rem;
  font-weight: 600;
}

.rail-workflows {
  padding-top: 0.75rem;
  border-top: 1px solid var(--border-hairline);
}
</style>
