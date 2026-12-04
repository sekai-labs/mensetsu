<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useEventListener } from '@vueuse/core'
import { X } from 'lucide-vue-next'
import { WORKSPACE_NAV_SECTIONS } from './types'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import StatusBadge from '~/components/ui/StatusBadge.vue'

interface Props {
  isOpen: boolean
  workspaceId: string
  workspace?: WorkspaceResponse | null
  status?: string
}

const props = withDefaults(defineProps<Props>(), {
  isOpen: false,
  workspace: null,
  status: 'ready',
})

const emit = defineEmits<{
  (e: 'close'): void
}>()

const route = useRoute()
const panelRef = ref<HTMLElement | null>(null)
const closeButtonRef = ref<HTMLButtonElement | null>(null)
let previousFocus: HTMLElement | null = null

watch(
  () => route.path,
  () => {
    if (props.isOpen) emit('close')
  }
)

watch(
  () => props.isOpen,
  (open) => {
    if (typeof document === 'undefined') return
    if (open) {
      previousFocus = document.activeElement as HTMLElement | null
      document.body.style.overflow = 'hidden'
      closeButtonRef.value?.focus()
    } else {
      document.body.style.overflow = ''
      previousFocus?.focus()
      previousFocus = null
    }
  },
  { flush: 'post' }
)

onBeforeUnmount(() => {
  if (typeof document !== 'undefined') document.body.style.overflow = ''
})

useEventListener('keydown', (e: KeyboardEvent) => {
  if (e.key === 'Escape' && props.isOpen) {
    emit('close')
    return
  }
  if (e.key !== 'Tab' || !props.isOpen || !panelRef.value) return
  const focusable = panelRef.value.querySelectorAll<HTMLElement>(
    'a[href], button:not([disabled]), input, [tabindex]:not([tabindex="-1"])'
  )
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault()
    last.focus()
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault()
    first.focus()
  }
})

const { t, te } = useI18n()

/**
 * Navigation sections with each item augmented by a zero-padded global
 * `stepNumber` (01, 02, …) continuing across section boundaries.
 */
const flatSections = computed(() => {
  let idx = 0
  return WORKSPACE_NAV_SECTIONS.map((section) => ({
    ...section,
    items: section.items.map((item) => {
      idx += 1
      return { ...item, stepNumber: String(idx).padStart(2, '0') }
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
  <Teleport to="body">
    <div v-if="isOpen" class="drawer-root" role="dialog" aria-modal="true" aria-label="Workspace Navigation Drawer">
      <div class="drawer-scrim" aria-hidden="true" @click="emit('close')" />

      <div ref="panelRef" class="drawer-panel">
        <div class="drawer-head">
          <NuxtLink to="/dashboard" class="drawer-brand" @click="emit('close')">
            <span class="drawer-brand-mark" aria-hidden="true">面</span>
            <span>Mensetsu</span>
          </NuxtLink>

          <button
            ref="closeButtonRef"
            type="button"
            class="drawer-close"
            aria-label="Close navigation drawer"
            @click="emit('close')"
          >
            <X class="drawer-icon" aria-hidden="true" />
          </button>
        </div>

        <div v-if="workspace" class="drawer-workspace">
          <div class="drawer-workspace-top">
            <span class="drawer-label">{{ $t('navigation.targetRole') }}</span>
            <StatusBadge :status="status" size="xs" :show-dot="true" />
          </div>
          <div class="drawer-company">{{ workspace.company_name }}</div>
          <div class="drawer-role">{{ workspace.role_title }}</div>
        </div>

        <div class="drawer-body">
          <div v-for="section in flatSections" :key="section.title" class="drawer-section">
            <div class="drawer-heading">{{ itemKeyOrFallback(section.titleKey, section.title) }}</div>

            <nav class="drawer-items" :aria-label="itemKeyOrFallback(section.titleKey, section.title)">
              <NuxtLink
                v-for="item in section.items"
                :key="item.id"
                :to="`/interviews/${encodeURIComponent(workspaceId)}/${item.path}`"
                class="drawer-item"
                :class="{ 'is-active': isRouteActive(item.path) }"
                :aria-current="isRouteActive(item.path) ? 'page' : undefined"
              >
                <span class="drawer-step" aria-hidden="true">{{ item.stepNumber }}</span>
                <span class="drawer-item-label">{{ itemKeyOrFallback(item.nameKey, item.name) }}</span>
              </NuxtLink>
            </nav>
          </div>
        </div>

        <div class="drawer-footer">
          <NuxtLink to="/workflows" class="drawer-footer-link" @click="emit('close')">
            {{ $t('navigation.workflowRuns') }}
          </NuxtLink>
          <NuxtLink to="/dashboard" class="drawer-footer-link" @click="emit('close')">
            {{ $t('navigation.items.overview') }}
          </NuxtLink>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.drawer-root {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: flex;
  color: var(--ink-primary, #e6edf3);
  font-family: "IBM Plex Sans", ui-sans-serif, system-ui, sans-serif;
}

.drawer-scrim {
  position: fixed;
  inset: 0;
  background: rgba(7, 9, 12, 0.72);
}

.drawer-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  width: min(100%, 19rem);
  background: var(--bg-panel, #14171c);
  border-right: 1px solid var(--border-strong, #363e4d);
  box-shadow: 12px 0 36px rgb(15 23 42 / 0.16);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
  background: var(--bg-chrome, #191c23);
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.drawer-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  color: inherit;
  text-decoration: none;
  font-size: 0.875rem;
  font-weight: 650;
}

.drawer-brand-mark {
  display: grid;
  place-items: center;
  width: 1.6rem;
  height: 1.6rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-elevated, #1b1f26);
  color: var(--accent-teal, #2dd4bf);
  font-size: 0.75rem;
  font-weight: 700;
}

.drawer-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--ink-muted, #8b949e);
  cursor: pointer;
}

.drawer-close:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.drawer-icon {
  width: 1.05rem;
  height: 1.05rem;
}

.drawer-workspace {
  padding: 0.85rem 1rem;
  border-bottom: 1px solid var(--border-hairline, #252a34);
  background: var(--bg-canvas, #111217);
}

.drawer-workspace-top {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.4rem;
  margin-bottom: 0.35rem;
}

.drawer-label {
  color: var(--ink-muted, #8b949e);
  font: 600 0.62rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.drawer-company {
  font-size: 0.84rem;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drawer-role {
  color: var(--ink-muted, #8b949e);
  font-size: 0.74rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 0.85rem 0;
  display: grid;
  gap: 0.9rem;
  align-content: start;
}

.drawer-section {
  display: grid;
  gap: 0.25rem;
}

.drawer-heading {
  padding: 0 1rem;
  color: var(--ink-muted, #8b949e);
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.drawer-items {
  display: grid;
}

.drawer-item {
  display: flex;
  align-items: center;
  gap: 0.65rem;
  padding: 0.6rem 1rem;
  border-left: 2px solid transparent;
  color: var(--ink-secondary, #b1bac4);
  text-decoration: none;
  font-size: 0.84rem;
  font-weight: 500;
  min-height: 2.75rem;
}

.drawer-item:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.drawer-item.is-active {
  border-left-color: var(--accent-teal, #2dd4bf);
  background: var(--bg-active, #202731);
  color: var(--ink-primary, #e6edf3);
  font-weight: 600;
}

.drawer-step {
  font: 600 0.68rem/1 "JetBrains Mono", ui-monospace, monospace;
  color: var(--ink-muted, #8b949e);
  flex: none;
}

.drawer-item.is-active .drawer-step {
  color: var(--accent-teal, #2dd4bf);
}

.drawer-item-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.drawer-footer {
  display: flex;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.8rem 1rem;
  border-top: 1px solid var(--border-hairline, #252a34);
  background: var(--bg-chrome, #191c23);
}

.drawer-footer-link {
  color: var(--accent-teal, #2dd4bf);
  font-size: 0.74rem;
  font-weight: 500;
  text-decoration: underline;
  text-underline-offset: 3px;
}
</style>
