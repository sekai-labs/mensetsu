<script setup lang="ts">
import { ref, watch } from 'vue'
import { ExternalLink, X } from 'lucide-vue-next'
import type { SourceCitationResponseDto } from '~/features/interviews/models/interview.model'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import { formatDisplayDate } from '~/utils/date'

interface Props {
  isOpen: boolean
  citation: SourceCitationResponseDto | null
}

const props = defineProps<Props>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const panelRef = ref<HTMLElement | null>(null)
const closeButtonRef = ref<HTMLButtonElement | null>(null)
let previousFocus: HTMLElement | null = null

/**
 * Emit `close` to ask the parent to dismiss the drawer.
 */
const close = () => emit('close')

/**
 * Document-level keyboard handling while the drawer is open: Escape closes it,
 * and Tab is trapped between the first and last focusable element.
 *
 * @param e Keydown event from the document listener registered on mount.
 */
const handleKeydown = (e: KeyboardEvent) => {
  if (!props.isOpen) return
  if (e.key === 'Escape') {
    emit('close')
    return
  }
  if (e.key !== 'Tab' || !panelRef.value) return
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
}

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

onMounted(() => {
  window.addEventListener('keydown', handleKeydown)
})

onUnmounted(() => {
  window.removeEventListener('keydown', handleKeydown)
  if (typeof document !== 'undefined') document.body.style.overflow = ''
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="isOpen"
      class="drawer-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="drawer-title"
      @click.self="close"
    >
      <div ref="panelRef" class="drawer-panel">
        <div class="drawer-head">
          <div class="drawer-heading">
            <span class="drawer-mark" aria-hidden="true"></span>
            <h2 id="drawer-title">Source details</h2>
          </div>
          <button
            ref="closeButtonRef"
            type="button"
            class="drawer-close"
            aria-label="Close panel"
            @click="close"
          >
            <X class="drawer-icon" aria-hidden="true" />
          </button>
        </div>

        <div v-if="citation" class="drawer-body">
          <div class="drawer-field">
            <span class="field-label">Source title</span>
            <h3 class="drawer-title">{{ citation.title }}</h3>
          </div>

          <div class="drawer-facts">
            <div>
              <span class="field-label">Confidence</span>
              <span class="fact-value confidence">{{ Math.round(citation.confidence * 100) }}%</span>
            </div>
            <div>
              <span class="field-label">Retrieved</span>
              <span class="fact-value">{{ formatDisplayDate(citation.retrieved_at) }}</span>
            </div>
          </div>

          <div class="drawer-field">
            <span class="field-label">Quoted passage</span>
            <blockquote class="drawer-snippet">“{{ citation.snippet }}”</blockquote>
          </div>

          <div class="drawer-field">
            <span class="field-label">Original source</span>
            <a
              v-if="safeExternalHttpUrl(citation.source_url)"
              :href="safeExternalHttpUrl(citation.source_url)"
              target="_blank"
              rel="noopener noreferrer"
              class="drawer-link"
            >
              <span>{{ citation.source_url }}</span>
              <ExternalLink class="drawer-icon" aria-hidden="true" />
            </a>
          </div>
        </div>

        <div class="drawer-foot">
          <button type="button" class="drawer-dismiss" @click="close">Close</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.drawer-overlay {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: flex;
  justify-content: flex-end;
  overflow: hidden;
  background: rgba(7, 9, 12, 0.72);
  color: var(--ink-primary, #e6edf3);
  font-family: "IBM Plex Sans", ui-sans-serif, system-ui, sans-serif;
}

.drawer-panel {
  display: flex;
  flex-direction: column;
  width: min(100%, 30rem);
  height: 100%;
  background: var(--bg-panel, #14171c);
  border-left: 1px solid var(--border-strong, #363e4d);
  box-shadow: -12px 0 36px rgb(15 23 42 / 0.16);
}

.drawer-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.85rem 1.1rem;
  background: var(--bg-chrome, #191c23);
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.drawer-heading {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
}

.drawer-mark {
  width: 0.45rem;
  height: 0.45rem;
  border-radius: 50%;
  background: var(--accent-teal, #2dd4bf);
  flex: none;
}

.drawer-heading h2 {
  margin: 0;
  font: 600 0.72rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--ink-primary, #e6edf3);
}

.drawer-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2.25rem;
  height: 2.25rem;
  border: 1px solid var(--border-hairline, #252a34);
  border-radius: 3px;
  background: transparent;
  color: var(--ink-muted, #8b949e);
  cursor: pointer;
}

.drawer-close:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.drawer-icon {
  width: 1rem;
  height: 1rem;
  flex: none;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 1.1rem;
  display: grid;
  gap: 1.1rem;
  align-content: start;
}

.drawer-field {
  display: grid;
  gap: 0.35rem;
}

.field-label {
  color: var(--ink-muted, #8b949e);
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.06em;
  text-transform: uppercase;
}

.drawer-title {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 650;
  line-height: 1.4;
  color: var(--ink-primary, #e6edf3);
}

.drawer-facts {
  display: flex;
  align-items: flex-start;
  gap: 2rem;
  flex-wrap: wrap;
  padding-block: 0.75rem;
  border-block: 1px solid var(--border-hairline, #252a34);
}

.drawer-facts > div {
  display: grid;
  gap: 0.25rem;
}

.fact-value {
  font: 500 0.78rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  font-variant-numeric: tabular-nums;
  color: var(--ink-secondary, #b1bac4);
}

.confidence {
  color: var(--accent-teal, #2dd4bf);
  font-weight: 650;
}

.drawer-snippet {
  margin: 0;
  padding: 0.75rem 0.85rem;
  border-left: 1px solid var(--accent-teal, #2dd4bf);
  background: var(--bg-canvas, #111217);
  color: var(--ink-secondary, #b1bac4);
  font-size: 0.82rem;
  line-height: 1.55;
  overflow-wrap: anywhere;
}

.drawer-link {
  display: inline-flex;
  align-items: flex-start;
  gap: 0.4rem;
  color: var(--accent-teal, #2dd4bf);
  font: 500 0.75rem/1.5 "JetBrains Mono", ui-monospace, monospace;
  text-decoration: none;
  overflow-wrap: anywhere;
}

.drawer-link:hover {
  text-decoration: underline;
  text-underline-offset: 3px;
}

.drawer-foot {
  padding: 0.8rem 1.1rem;
  border-top: 1px solid var(--border-hairline, #252a34);
  background: var(--bg-chrome, #191c23);
  display: flex;
  justify-content: flex-end;
}

.drawer-dismiss {
  min-height: 2.25rem;
  padding: 0.35rem 0.85rem;
  border: 1px solid var(--border-strong, #363e4d);
  border-radius: 3px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.drawer-dismiss:hover {
  background: var(--bg-active, #202731);
}

.drawer-overlay :focus-visible {
  outline: 2px solid var(--accent-teal, #2dd4bf);
  outline-offset: 2px;
}

@media (max-width: 560px) {
  .drawer-close,
  .drawer-dismiss {
    min-height: 44px;
  }
  .drawer-close {
    min-width: 44px;
  }
}
</style>
