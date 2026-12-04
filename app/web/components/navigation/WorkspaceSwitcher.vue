<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { onClickOutside, watchDebounced } from '@vueuse/core'
import {
  Building2,
  Check,
  ChevronDown,
  Plus,
  Search,
} from 'lucide-vue-next'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { WorkspaceResponse } from '~/features/interviews/models/interview.model'
import StatusBadge from '~/components/ui/StatusBadge.vue'

interface Props {
  currentWorkspaceId?: string
  currentWorkspace?: WorkspaceResponse | null
}

const props = withDefaults(defineProps<Props>(), {
  currentWorkspaceId: '',
  currentWorkspace: null,
})

const router = useRouter()
const { listWorkspacesPage, cleanWorkspaceId } = useInterviewService()

const isOpen = ref(false)
const searchQuery = ref('')
const workspaces = ref<WorkspaceResponse[]>([])
const nextCursor = ref<string | undefined>()
const isLoading = ref(false)
const selectedIndex = ref(-1)
let workspaceLoadGeneration = 0

const containerRef = ref<HTMLElement | null>(null)
const searchInputRef = ref<HTMLInputElement | null>(null)
const triggerRef = ref<HTMLButtonElement | null>(null)

/**
 * Load a page of workspaces for the dropdown, optionally appending to the
 * current list for infinite scroll.
 *
 * A monotonically increasing generation counter discards responses from
 * superseded searches, so only the latest query updates state. On failure the
 * current workspace is used as a one-item fallback; loading state is reset for
 * the winning generation only.
 *
 * @param append When `true`, fetch the next page using the stored cursor;
 *   returns early if no cursor is available. When `false`, clear the list,
 *   cursor, and selection first.
 * @returns Promise that resolves when the request and state updates finish.
 */
const loadWorkspaces = async (append = false) => {
  const cursor = append ? nextCursor.value : undefined
  if (append && !cursor) return
  if (!append) {
    workspaces.value = []
    nextCursor.value = undefined
    selectedIndex.value = -1
  }
  const generation = ++workspaceLoadGeneration
  isLoading.value = true
  try {
    const page = await listWorkspacesPage({
      limit: 20,
      ...(searchQuery.value.trim() ? { q: searchQuery.value.trim() } : {}),
      ...(cursor ? { cursor } : {}),
    })
    if (generation !== workspaceLoadGeneration) return
    workspaces.value = append ? [...workspaces.value, ...page.items] : page.items
    nextCursor.value = page.next_cursor ?? undefined
  } catch {
    if (generation === workspaceLoadGeneration && props.currentWorkspace) {
      workspaces.value = [props.currentWorkspace]
    }
  } finally {
    if (generation === workspaceLoadGeneration) isLoading.value = false
  }
}

watchDebounced(searchQuery, () => loadWorkspaces(), { debounce: 250, maxWait: 500 })

onMounted(() => {
  loadWorkspaces()
})

/**
 * Company name shown on the switcher trigger: the explicitly provided current
 * workspace wins, then a loaded workspace matching the current ID, then the
 * literal `Select Workspace` placeholder.
 */
const currentDisplayCompany = computed(() => {
  if (props.currentWorkspace?.company_name) return props.currentWorkspace.company_name
  const match = workspaces.value.find(
    (w) => cleanWorkspaceId(w.id) === cleanWorkspaceId(props.currentWorkspaceId)
  )
  return match?.company_name || 'Select Workspace'
})

/**
 * Role title for the switcher trigger, resolved the same way as the company
 * name; empty string when no matching workspace is available.
 */
const currentDisplayRole = computed(() => {
  if (props.currentWorkspace?.role_title) return props.currentWorkspace.role_title
  const match = workspaces.value.find(
    (w) => cleanWorkspaceId(w.id) === cleanWorkspaceId(props.currentWorkspaceId)
  )
  return match?.role_title || ''
})

/**
 * Workspaces presented in the dropdown. Filtering is server-side via the
 * search query, so this is the loaded page as-is.
 */
const filteredWorkspaces = computed(() => workspaces.value)

/**
 * Open or close the dropdown. Opening clears the search and selection, reloads
 * the first page when there was no prior search, and focuses the search input
 * after a short delay so the transition can finish.
 */
const toggleOpen = () => {
  isOpen.value = !isOpen.value
  if (isOpen.value) {
    const hadSearch = searchQuery.value.length > 0
    searchQuery.value = ''
    selectedIndex.value = -1
    if (!hadSearch) loadWorkspaces()
    setTimeout(() => {
      searchInputRef.value?.focus()
    }, 50)
  }
}

/**
 * Close the dropdown if open and return focus to the trigger for keyboard
 * users.
 */
const close = () => {
  if (isOpen.value) {
    isOpen.value = false
    triggerRef.value?.focus()
  }
}

onClickOutside(containerRef, () => close())

/**
 * Close the dropdown and navigate to the selected workspace's overview.
 *
 * @param ws Workspace to open; its ID is cleaned of any legacy prefix before
 *   being encoded into the route.
 */
const selectWorkspace = (ws: WorkspaceResponse) => {
  const cleanId = cleanWorkspaceId(ws.id)
  isOpen.value = false
  router.push(`/interviews/${encodeURIComponent(cleanId)}/overview`)
}

/**
 * Keyboard navigation for the open dropdown: Escape closes, arrows move the
 * highlighted index within the loaded list, and Enter opens the highlighted
 * workspace. Ignored while closed.
 *
 * @param e Keydown event from the trigger/container.
 */
const handleKeydown = (e: KeyboardEvent) => {
  if (!isOpen.value) return
  if (e.key === 'Escape') {
    e.preventDefault()
    close()
    return
  }
  if (e.key === 'ArrowDown') {
    e.preventDefault()
    if (selectedIndex.value < filteredWorkspaces.value.length - 1) selectedIndex.value++
    return
  }
  if (e.key === 'ArrowUp') {
    e.preventDefault()
    if (selectedIndex.value > 0) selectedIndex.value--
    return
  }
  if (e.key === 'Enter') {
    e.preventDefault()
    if (selectedIndex.value >= 0 && selectedIndex.value < filteredWorkspaces.value.length) {
      selectWorkspace(filteredWorkspaces.value[selectedIndex.value])
    }
  }
}
</script>

<template>
  <div ref="containerRef" class="switcher" @keydown="handleKeydown">
    <button
      ref="triggerRef"
      type="button"
      class="switch-trigger"
      :class="{ 'is-open': isOpen }"
      :aria-expanded="isOpen"
      aria-haspopup="listbox"
      aria-label="Switch interview workspace"
      @click="toggleOpen"
    >
      <span class="switch-icon" aria-hidden="true"><Building2 /></span>

      <span class="switch-copy">
        <span class="switch-company" :title="currentDisplayCompany">{{ currentDisplayCompany }}</span>
        <span v-if="currentDisplayRole" class="switch-role" :title="currentDisplayRole">{{ currentDisplayRole }}</span>
      </span>

      <ChevronDown class="switch-chevron" :class="{ 'is-open': isOpen }" aria-hidden="true" />
    </button>

    <div
      v-if="isOpen"
      class="switch-popover"
      role="listbox"
      aria-label="Workspaces"
    >
      <div class="switch-search">
        <Search class="switch-search-icon" aria-hidden="true" />
        <input
          ref="searchInputRef"
          v-model="searchQuery"
          type="text"
          placeholder="Search target company or role..."
          aria-label="Search workspaces"
          class="switch-input"
        >
      </div>

      <div class="switch-list">
        <div v-if="isLoading && workspaces.length === 0" class="switch-note">
          Loading workspaces...
        </div>

        <div v-else-if="filteredWorkspaces.length === 0" class="switch-note">
          No workspaces match "{{ searchQuery }}"
        </div>

        <button
          v-for="(ws, idx) in filteredWorkspaces"
          :key="ws.id"
          type="button"
          class="switch-option"
          :class="{
            'is-current': cleanWorkspaceId(ws.id) === cleanWorkspaceId(currentWorkspaceId),
            'is-selected': selectedIndex === idx,
          }"
          role="option"
          :aria-selected="cleanWorkspaceId(ws.id) === cleanWorkspaceId(currentWorkspaceId)"
          @click="selectWorkspace(ws)"
          @mouseenter="selectedIndex = idx"
        >
          <span class="switch-option-copy">
            <span class="switch-option-title">
              <span class="switch-option-company">{{ ws.company_name }}</span>
              <span v-if="ws.seniority" class="switch-option-level">{{ ws.seniority }}</span>
            </span>
            <span class="switch-option-role">{{ ws.role_title }}</span>
          </span>

          <span class="switch-option-side">
            <StatusBadge :status="ws.status" size="xs" :show-dot="true" />
            <Check
              v-if="cleanWorkspaceId(ws.id) === cleanWorkspaceId(currentWorkspaceId)"
              class="switch-check"
              aria-hidden="true"
            />
          </span>
        </button>
      </div>

      <button
        v-if="nextCursor"
        type="button"
        class="switch-more"
        :disabled="isLoading"
        @click="loadWorkspaces(true)"
      >
        {{ isLoading ? 'Loading…' : 'Load more workspaces' }}
      </button>

      <div class="switch-footer">
        <NuxtLink to="/interviews/new" class="switch-new" @click="isOpen = false">
          <Plus class="switch-new-icon" aria-hidden="true" />
          <span>New Target Workspace</span>
        </NuxtLink>
      </div>
    </div>
  </div>
</template>

<style scoped>
.switcher {
  position: relative;
  display: inline-block;
  text-align: left;
  min-width: 0;
}

.switch-trigger {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  max-width: 15rem;
  padding: 0.25rem 0.5rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline, #252a34);
  background: var(--bg-panel, #14171c);
  color: var(--ink-primary, #e6edf3);
  text-align: left;
  cursor: pointer;
}

.switch-trigger:hover {
  background: var(--bg-elevated, #1b1f26);
  border-color: var(--border-strong, #363e4d);
}

.switch-trigger.is-open {
  border-color: var(--accent-teal, #2dd4bf);
}

.switch-icon {
  display: grid;
  place-items: center;
  width: 1.35rem;
  height: 1.35rem;
  flex: none;
  border-radius: 2px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-muted, #8b949e);
}

.switch-icon :deep(svg) {
  width: 0.8rem;
  height: 0.8rem;
}

.switch-copy {
  display: grid;
  gap: 0.04rem;
  min-width: 0;
  flex: 1;
}

.switch-company {
  font-size: 0.76rem;
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.switch-role {
  color: var(--ink-muted, #8b949e);
  font-size: 0.65rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.switch-chevron {
  width: 0.8rem;
  height: 0.8rem;
  flex: none;
  color: var(--ink-muted, #8b949e);
  transition: transform 150ms ease;
}

.switch-chevron.is-open {
  transform: rotate(180deg);
}

.switch-popover {
  position: absolute;
  left: 0;
  top: calc(100% + 0.4rem);
  z-index: 50;
  width: 21rem;
  max-width: calc(100vw - 2rem);
  border-radius: 3px;
  background: var(--bg-panel, #14171c);
  border: 1px solid var(--border-strong, #363e4d);
  box-shadow: 0 16px 36px rgb(15 23 42 / 0.14);
  text-align: left;
}

.switch-search {
  position: relative;
  padding: 0.5rem;
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.switch-search-icon {
  position: absolute;
  left: 0.95rem;
  top: 50%;
  transform: translateY(-50%);
  width: 0.8rem;
  height: 0.8rem;
  color: var(--ink-muted, #8b949e);
}

.switch-input {
  width: 100%;
  padding: 0.4rem 0.55rem 0.4rem 1.85rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-canvas, #111217);
  color: var(--ink-primary, #e6edf3);
  font-size: 0.76rem;
}

.switch-input::placeholder {
  color: var(--ink-muted, #8b949e);
}

.switch-list {
  max-height: 15rem;
  overflow-y: auto;
}

.switch-note {
  padding: 0.9rem 0.75rem;
  text-align: center;
  color: var(--ink-muted, #8b949e);
  font-size: 0.74rem;
}

.switch-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  width: 100%;
  padding: 0.5rem 0.65rem;
  border: 0;
  border-bottom: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--ink-primary, #e6edf3);
  text-align: left;
  cursor: pointer;
  font-size: 0.76rem;
}

.switch-option:hover,
.switch-option.is-selected {
  background: var(--bg-elevated, #1b1f26);
}

.switch-option.is-current {
  background: var(--bg-active, #202731);
  box-shadow: inset 2px 0 0 var(--accent-teal, #2dd4bf);
}

.switch-option-copy {
  display: grid;
  gap: 0.1rem;
  min-width: 0;
  flex: 1;
}

.switch-option-title {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
}

.switch-option-company {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.switch-option-level {
  padding: 0.02rem 0.28rem;
  border-radius: 2px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-muted, #8b949e);
  font: 600 0.58rem/1.5 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.switch-option-role {
  color: var(--ink-muted, #8b949e);
  font-size: 0.68rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.switch-option-side {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  flex: none;
}

.switch-check {
  width: 0.85rem;
  height: 0.85rem;
  color: var(--accent-teal, #2dd4bf);
}

.switch-more {
  width: 100%;
  padding: 0.45rem;
  border: 0;
  border-top: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--accent-teal, #2dd4bf);
  font-size: 0.7rem;
  font-weight: 600;
  cursor: pointer;
}

.switch-more:hover {
  background: var(--bg-elevated, #1b1f26);
}

.switch-more:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.switch-footer {
  padding: 0.4rem;
  border-top: 1px solid var(--border-hairline, #252a34);
}

.switch-new {
  display: flex;
  align-items: center;
  gap: 0.4rem;
  padding: 0.4rem 0.5rem;
  color: var(--accent-teal, #2dd4bf);
  text-decoration: none;
  font-size: 0.74rem;
  font-weight: 600;
}

.switch-new:hover {
  background: var(--bg-elevated, #1b1f26);
}

.switch-new-icon {
  width: 0.8rem;
  height: 0.8rem;
}
</style>
