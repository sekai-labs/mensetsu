<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { Loader2, MessageSquare, Send, Trash2 } from 'lucide-vue-next'

interface ChatCitation {
  id: string
  title: string
  snippet: string
}

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: ChatCitation[]
}

const props = withDefaults(
  defineProps<{
    workspaceId: string
    lessonId?: string
    lessonTitle?: string
    sessionTitle?: string
    sectionContext?: string
    pendingPrompt?: string
    compact?: boolean
    drawer?: boolean
  }>(),
  {
    lessonId: '',
    lessonTitle: '',
    sessionTitle: '',
    sectionContext: '',
    pendingPrompt: '',
    compact: false,
    drawer: false,
  }
)

const emit = defineEmits<{
  (e: 'consumed-pending'): void
}>()

const { sendWorkspaceChat } = useInterviewService()

const storageKey = computed(
  () => `mensetsu:chat:${props.workspaceId}:${props.lessonId || 'general'}`
)

const messages = ref<ChatMessage[]>([])
const draft = ref('')
const isSending = ref(false)
const chatError = ref<string | null>(null)
const listRef = ref<HTMLElement | null>(null)

const quickPrompts = computed(() => {
  if (props.lessonId) {
    return [
      'Explain this part simply with an example',
      'What production failure modes should I watch for?',
      'Quiz me on this section with 1 hard question',
    ]
  }
  return [
    'What are my biggest CV gaps for this role?',
    'Which study module should I prioritize first and why?',
    'Summarize the target company architecture and stack',
  ]
})

const loadHistory = () => {
  if (typeof window === 'undefined') return
  try {
    const raw = window.localStorage.getItem(storageKey.value)
    if (raw) {
      const parsed = JSON.parse(raw)
      if (Array.isArray(parsed)) {
        messages.value = parsed
        return
      }
    }
  } catch {
  }
  messages.value = []
}

const saveHistory = () => {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(storageKey.value, JSON.stringify(messages.value.slice(-30)))
  } catch {
  }
}

onMounted(loadHistory)
watch(storageKey, loadHistory)

const scrollToBottom = async () => {
  await nextTick()
  if (listRef.value) {
    listRef.value.scrollTop = listRef.value.scrollHeight
  }
}

const sendMessage = async (textOverride?: string) => {
  const text = (textOverride ?? draft.value).trim()
  if (!text || isSending.value) return
  if (!textOverride) draft.value = ''
  chatError.value = null

  const historySnapshot = messages.value.map((m) => ({
    role: m.role,
    content: m.content,
  }))
  messages.value.push({ role: 'user', content: text })
  saveHistory()
  await scrollToBottom()

  isSending.value = true
  try {
    const res = await sendWorkspaceChat(props.workspaceId, {
      message: text,
      history: historySnapshot,
      lesson_id: props.lessonId || undefined,
      session_title: props.sessionTitle || undefined,
      section_context: props.sectionContext || undefined,
    })
    messages.value.push({
      role: 'assistant',
      content: res.reply,
      citations: res.citations,
    })
    saveHistory()
  } catch (err: unknown) {
    const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
    chatError.value = apiErr?.data?.error?.message || apiErr?.message || 'Could not reach tutor.'
  } finally {
    isSending.value = false
    await scrollToBottom()
  }
}

watch(
  () => props.pendingPrompt,
  (prompt) => {
    if (prompt && prompt.trim()) {
      void sendMessage(prompt)
      emit('consumed-pending')
    }
  }
)

const clearChat = () => {
  messages.value = []
  chatError.value = null
  if (typeof window !== 'undefined') {
    window.localStorage.removeItem(storageKey.value)
  }
}
</script>

<template>
  <div class="chat-shell" :class="{ 'is-compact': compact, 'is-drawer': drawer }">
    <div class="chat-head">
      <div class="chat-context">
        <MessageSquare class="head-icon" aria-hidden="true" />
        <div>
          <strong class="chat-title">{{ lessonId ? 'Lesson Tutor' : 'Workspace Study Chat' }}</strong>
          <p v-if="lessonTitle || sessionTitle" class="chat-sub">
            {{ [lessonTitle, sessionTitle].filter(Boolean).join(' · ') }}
          </p>
          <p v-else class="chat-sub">Grounded in your CV, study plan, and workspace evidence</p>
        </div>
      </div>

      <button
        v-if="messages.length"
        type="button"
        class="wb-btn wb-btn-ghost clear-btn"
        title="Clear conversation"
        @click="clearChat"
      >
        <Trash2 class="btn-icon" aria-hidden="true" />
        <span>Clear</span>
      </button>
    </div>

    <div ref="listRef" class="chat-messages">
      <div v-if="!messages.length" class="chat-empty">
        <p>Ask anything about {{ lessonTitle || 'your study plan' }}.</p>
        <div class="quick-chips">
          <button
            v-for="q in quickPrompts"
            :key="q"
            type="button"
            class="quick-chip"
            @click="sendMessage(q)"
          >
            {{ q }}
          </button>
        </div>
      </div>

      <div
        v-for="(msg, idx) in messages"
        :key="idx"
        class="chat-bubble"
        :data-role="msg.role"
      >
        <span class="bubble-role">{{ msg.role === 'user' ? 'You' : 'Tutor' }}</span>
        <div v-if="msg.role === 'assistant'" class="bubble-prose">
          <MarkdownRenderer :content="msg.content" dense />
        </div>
        <p v-else class="bubble-text">{{ msg.content }}</p>

        <details v-if="msg.citations?.length" class="bubble-citations">
          <summary>{{ msg.citations.length }} evidence source{{ msg.citations.length > 1 ? 's' : '' }}</summary>
          <ul>
            <li v-for="(c, cIdx) in msg.citations" :key="cIdx">
              <strong>{{ c.title }}</strong>: {{ c.snippet }}
            </li>
          </ul>
        </details>
      </div>

      <div v-if="isSending" class="chat-thinking">
        <Loader2 class="btn-icon is-spinning" aria-hidden="true" />
        <span>Thinking with workspace context…</span>
      </div>
    </div>

    <div v-if="chatError" class="chat-error" role="alert">
      {{ chatError }}
    </div>

    <form class="chat-composer" @submit.prevent="sendMessage()">
      <input
        v-model="draft"
        type="text"
        class="chat-input"
        :placeholder="lessonTitle ? `Ask about ${lessonTitle}…` : 'Ask about your study plan, CV gaps, or company stack…'"
        :disabled="isSending"
      />
      <button type="submit" class="wb-btn wb-btn-primary send-btn" :disabled="isSending || !draft.trim()">
        <Send class="btn-icon" aria-hidden="true" />
        <span>Send</span>
      </button>
    </form>
  </div>
</template>

<style scoped>
.chat-shell {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  height: 36rem;
  min-height: 24rem;
}
.chat-shell.is-compact { height: 28rem; }
.chat-shell.is-drawer {
  height: 100%;
  min-height: 0;
  border: 0;
  border-radius: 0;
}

.chat-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.75rem 1rem;
  border-bottom: 1px solid var(--border-hairline);
}
.chat-context { display: flex; align-items: center; gap: 0.55rem; min-width: 0; }
.head-icon { width: 1rem; height: 1rem; color: var(--brand-blue); flex: none; }
.chat-title { font-size: 0.88rem; font-weight: 700; color: var(--ink-primary); display: block; }
.chat-sub { margin: 0; font-size: 0.74rem; color: var(--ink-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.clear-btn { font-size: 0.75rem; }

.chat-messages {
  flex: 1 1 auto;
  overflow-y: auto;
  padding: 0.9rem 1rem;
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}
.chat-empty { margin: auto 0; text-align: center; display: grid; gap: 0.75rem; color: var(--ink-muted); font-size: 0.86rem; }
.quick-chips { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.4rem; }
.quick-chip {
  padding: 0.35rem 0.7rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.76rem;
  cursor: pointer;
}
.quick-chip:hover { border-color: var(--brand-blue); color: var(--brand-blue); }

.chat-bubble {
  padding: 0.7rem 0.85rem;
  border-radius: var(--radius-md);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.3rem;
}
.chat-bubble[data-role="user"] {
  align-self: flex-end;
  max-width: 85%;
  background: var(--accent-teal-dim);
  border-color: var(--accent-teal-border);
}
.bubble-role { font-family: var(--font-mono); font-size: 0.68rem; font-weight: 700; text-transform: uppercase; color: var(--ink-muted); }
.bubble-text { margin: 0; font-size: 0.86rem; color: var(--ink-primary); white-space: pre-wrap; }
.bubble-citations { margin-top: 0.35rem; font-size: 0.75rem; color: var(--ink-muted); }
.bubble-citations ul { margin: 0.3rem 0 0; padding-left: 1rem; display: grid; gap: 0.2rem; }
.chat-thinking { display: flex; align-items: center; gap: 0.45rem; font-size: 0.8rem; color: var(--ink-muted); }
.chat-error { padding: 0.5rem 1rem; font-size: 0.78rem; color: var(--accent-coral); background: var(--accent-coral-dim); }

.chat-composer {
  display: flex;
  gap: 0.5rem;
  padding: 0.7rem 0.85rem;
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}
.chat-input {
  flex: 1 1 auto;
  min-width: 0;
  padding: 0.48rem 0.75rem;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.85rem;
}
.btn-icon { width: 0.85rem; height: 0.85rem; }
.is-spinning { animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
</style>
