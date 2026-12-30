<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import { Check, Copy, ExternalLink, Loader2, MessageSquare, PlayCircle, RotateCcw, Send, Sparkles, Trash2, Wrench } from 'lucide-vue-next'

interface ChatCitation {
  id: string
  title: string
  snippet: string
}

interface ChatVideo {
  video_id: string
  title: string
  url: string
  channel: string
  duration: string
}

interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
  citations?: ChatCitation[]
  videos?: ChatVideo[]
  tool_events?: string[]
  provider_used?: string
  model_used?: string
}

interface ProviderOption {
  provider_key: string
  name: string
  has_key: boolean
  default_models: string[]
  default_model?: string
}

interface ModelOption {
  id: string
  name: string
  owned_by: string
}

const props = withDefaults(
  defineProps<{
    workspaceId: string
    lessonId?: string
    lessonTitle?: string
    sessionTitle?: string
    sectionContext?: string
    pendingPrompt?: string
    initialPrompt?: string
    mode?: 'lesson_tutor' | 'study_agent'
    compact?: boolean
    drawer?: boolean
  }>(),
  {
    lessonId: '',
    lessonTitle: '',
    sessionTitle: '',
    sectionContext: '',
    pendingPrompt: '',
    initialPrompt: '',
    mode: undefined,
    compact: false,
    drawer: false,
  }
)

const emit = defineEmits<{
  (e: 'consumed-pending'): void
}>()

const { getLlmProviders, getLlmProviderModels, sendWorkspaceChat } = useInterviewService()
const activeMode = computed<'lesson_tutor' | 'study_agent'>(() =>
  props.mode || (props.lessonId ? 'lesson_tutor' : 'study_agent')
)

const providers = ref<ProviderOption[]>([])
const models = ref<ModelOption[]>([])
const selectedProvider = ref<string>('')
const selectedModel = ref<string>('')
const isLoadingModels = ref(false)
const copiedMsgIndex = ref<number | null>(null)

const pickDefaultModel = (providerKey: string, list: ModelOption[]): string => {
  if (!list.length) return ''
  if (typeof window !== 'undefined') {
    const saved = window.localStorage.getItem(`mensetsu:chat:model:${providerKey}`)
    if (saved && list.some((m) => m.id === saved)) return saved
  }
  const prov = providers.value.find((p) => p.provider_key === providerKey)
  if (prov?.default_model && list.some((m) => m.id === prov.default_model)) {
    return prov.default_model
  }
  for (const preferred of ['gpt-4o', 'gpt-4o-mini', 'claude-3.7-sonnet', 'claude-3-7-sonnet-latest', 'gemini-2.5-flash']) {
    const found = list.find((m) => m.id.toLowerCase().includes(preferred))
    if (found) return found.id
  }
  return prov?.default_model || list[0]?.id || ''
}

const loadModelsForProvider = async (providerKey: string) => {
  if (!providerKey) return
  isLoadingModels.value = true
  try {
    const res = await getLlmProviderModels(providerKey)
    models.value = res.models || []
    selectedModel.value = pickDefaultModel(providerKey, models.value)
  } catch {
    const prov = providers.value.find((p) => p.provider_key === providerKey)
    const fallback = prov?.default_models || []
    models.value = fallback.map((id) => ({ id, name: id, owned_by: providerKey }))
    selectedModel.value = pickDefaultModel(providerKey, models.value)
  } finally {
    isLoadingModels.value = false
  }
}

onMounted(async () => {
  try {
    const res = await getLlmProviders()
    providers.value = res.providers || []
    const savedProv = typeof window !== 'undefined' ? window.localStorage.getItem('mensetsu:chat:provider') : null
    const preferred =
      providers.value.find((p) => p.provider_key === savedProv && p.has_key) ||
      providers.value.find((p) => p.has_key) ||
      providers.value[0]
    if (preferred) {
      selectedProvider.value = preferred.provider_key
      await loadModelsForProvider(preferred.provider_key)
    }
  } catch {
    providers.value = [{ provider_key: 'openai', name: 'OpenAI', has_key: true, default_models: ['gpt-4o'], default_model: 'gpt-4o' }]
    selectedProvider.value = 'openai'
    selectedModel.value = 'gpt-4o'
  }
})

watch(selectedProvider, (nextProv, prevProv) => {
  if (nextProv && nextProv !== prevProv) {
    if (typeof window !== 'undefined') {
      window.localStorage.setItem('mensetsu:chat:provider', nextProv)
    }
    void loadModelsForProvider(nextProv)
  }
})

watch(selectedModel, (nextModel) => {
  if (nextModel && selectedProvider.value && typeof window !== 'undefined') {
    window.localStorage.setItem(`mensetsu:chat:model:${selectedProvider.value}`, nextModel)
  }
})

const copyMessage = async (idx: number, text: string) => {
  if (typeof navigator === 'undefined' || !navigator.clipboard) return
  try {
    await navigator.clipboard.writeText(text)
    copiedMsgIndex.value = idx
    setTimeout(() => {
      if (copiedMsgIndex.value === idx) copiedMsgIndex.value = null
    }, 1500)
  } catch {
  }
}

const regenerateLast = () => {
  if (isSending.value || !messages.value.length) return
  const lastUserIdx = [...messages.value].reverse().findIndex((m) => m.role === 'user')
  if (lastUserIdx === -1) return
  const actualIdx = messages.value.length - 1 - lastUserIdx
  const lastPrompt = messages.value[actualIdx].content
  messages.value = messages.value.slice(0, actualIdx)
  saveHistory()
  void sendMessage(lastPrompt)
}

const handleComposerKeydown = (e: KeyboardEvent) => {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    void sendMessage()
  }
}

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

loadHistory()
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
      provider_key: selectedProvider.value || undefined,
      model: selectedModel.value || undefined,
      mode: activeMode.value,
    })
    messages.value.push({
      role: 'assistant',
      content: res.reply,
      citations: res.citations,
      videos: res.videos,
      tool_events: res.tool_events,
      provider_used: res.provider_used,
      model_used: res.model_used,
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
  () => props.pendingPrompt || props.initialPrompt,
  (prompt) => {
    if (prompt && prompt.trim()) {
      void sendMessage(prompt)
      emit('consumed-pending')
    }
  },
  { immediate: true }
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
        <Sparkles v-if="activeMode === 'study_agent'" class="head-icon" aria-hidden="true" />
        <MessageSquare v-else class="head-icon" aria-hidden="true" />
        <div class="chat-head-copy">
          <strong class="chat-title">{{ activeMode === 'study_agent' ? 'Study Agent' : 'Lesson Tutor' }}</strong>
          <p v-if="lessonTitle || sessionTitle" class="chat-sub">
            {{ [lessonTitle, sessionTitle].filter(Boolean).join(' · ') }}
          </p>
          <p v-else class="chat-sub">CV, JD, Role-Fit, Hybrid RAG, Quizzes &amp; YouTube tools</p>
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
        <span class="bubble-role">
          {{ msg.role === 'user' ? 'You' : (activeMode === 'study_agent' ? 'Study Agent' : 'Tutor') }}
          <template v-if="msg.role === 'assistant' && msg.model_used">
            · {{ msg.model_used }}
          </template>
        </span>
        <div v-if="msg.tool_events?.length" class="tool-pills">
          <span v-for="(ev, eIdx) in msg.tool_events" :key="eIdx" class="tool-pill">
            <Wrench class="tool-icon" aria-hidden="true" />
            {{ ev.replace(/_/g, ' ') }}
          </span>
        </div>
        <div v-if="msg.role === 'assistant'" class="bubble-prose">
          <MarkdownRenderer :content="msg.content" dense />
        </div>
        <p v-else class="bubble-text">{{ msg.content }}</p>

        <div v-if="msg.videos?.length" class="bubble-videos">
          <template v-for="(vid, vIdx) in msg.videos" :key="vid.video_id || vIdx">
            <a
              v-if="safeExternalHttpUrl(vid.url)"
              :href="safeExternalHttpUrl(vid.url)"
              target="_blank"
              rel="noopener noreferrer"
              class="chat-video-card"
            >
              <PlayCircle class="tool-icon" aria-hidden="true" />
              <span>{{ vid.title }} ({{ vid.duration }})</span>
              <ExternalLink class="tool-icon" aria-hidden="true" />
            </a>
          </template>
        </div>

        <details v-if="msg.citations?.length" class="bubble-citations">
          <summary>{{ msg.citations.length }} evidence source{{ msg.citations.length > 1 ? 's' : '' }}</summary>
          <ul>
            <li v-for="(c, cIdx) in msg.citations" :key="cIdx">
              <strong>{{ c.title }}</strong>: {{ c.snippet }}
            </li>
          </ul>
        </details>

        <div v-if="msg.role === 'assistant'" class="bubble-actions">
          <button type="button" class="msg-action-btn" @click="copyMessage(idx, msg.content)">
            <Check v-if="copiedMsgIndex === idx" class="tool-icon" aria-hidden="true" />
            <Copy v-else class="tool-icon" aria-hidden="true" />
            <span>{{ copiedMsgIndex === idx ? 'Copied' : 'Copy' }}</span>
          </button>
          <button
            v-if="idx === messages.length - 1"
            type="button"
            class="msg-action-btn"
            :disabled="isSending"
            @click="regenerateLast"
          >
            <RotateCcw class="tool-icon" aria-hidden="true" />
            <span>Regenerate</span>
          </button>
        </div>
      </div>

      <div v-if="isSending" class="chat-thinking">
        <Loader2 class="btn-icon is-spinning" aria-hidden="true" />
        <span>Thinking with workspace context…</span>
      </div>
    </div>

    <div v-if="chatError" class="chat-error" role="alert">
      {{ chatError }}
    </div>

    <form class="chat-composer-shell" @submit.prevent="sendMessage()">
      <textarea
        v-model="draft"
        rows="2"
        class="chat-textarea"
        :placeholder="lessonTitle ? `Ask about ${lessonTitle}… (Enter to send, Shift+Enter for new line)` : 'Ask about your CV, study plan, or company architecture… (Enter to send)'"
        :disabled="isSending"
        @keydown="handleComposerKeydown"
      />
      <div class="composer-footer">
        <div class="composer-selectors">
          <select
            v-model="selectedProvider"
            class="composer-pill-select"
            aria-label="Select LLM provider"
          >
            <option v-for="p in providers" :key="p.provider_key" :value="p.provider_key">
              {{ p.name }}
            </option>
          </select>

          <select
            v-model="selectedModel"
            class="composer-pill-select is-model"
            :disabled="isLoadingModels || !models.length"
            aria-label="Select LLM model"
          >
            <option v-if="isLoadingModels" value="">Loading models…</option>
            <option v-for="m in models" :key="m.id" :value="m.id">
              {{ m.name }}
            </option>
          </select>
        </div>

        <button type="submit" class="wb-btn wb-btn-primary send-btn" :disabled="isSending || !draft.trim()">
          <Send class="btn-icon" aria-hidden="true" />
          <span>Send</span>
        </button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.chat-controls { display: flex; flex-wrap: wrap; align-items: center; gap: 0.4rem; }
.model-select { max-width: 9rem; padding: 0.3rem 0.5rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); font-family: var(--font-mono); font-size: 0.7rem; }
.model-select.is-model { max-width: 13rem; }
.tool-pills { display: flex; flex-wrap: wrap; gap: 0.35rem; margin-bottom: 0.35rem; }
.tool-pill { display: inline-flex; align-items: center; gap: 0.25rem; padding: 0.15rem 0.45rem; border-radius: var(--radius-pill); background: var(--bg-active); color: var(--brand-blue); font-family: var(--font-mono); font-size: 0.65rem; }
.tool-icon { width: 0.75rem; height: 0.75rem; flex: none; }
.bubble-videos { display: grid; gap: 0.35rem; margin-top: 0.5rem; }
.chat-video-card { display: inline-flex; align-items: center; gap: 0.4rem; padding: 0.35rem 0.6rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-primary); font-size: 0.76rem; text-decoration: none; }
.chat-video-card:hover { border-color: var(--brand-blue); }
.chat-shell {
  display: flex;
  flex-direction: column;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  height: calc(100dvh - 13rem);
  min-height: 30rem;
  overflow: hidden;
}
.chat-shell.is-compact { height: 28rem; min-height: 22rem; }
.chat-shell.is-drawer {
  height: 100%;
  min-height: 0;
  border: 0;
  border-radius: 0;
}
.chat-head-copy { min-width: 0; }
.bubble-actions { display: flex; gap: 0.45rem; margin-top: 0.35rem; }
.msg-action-btn { display: inline-flex; align-items: center; gap: 0.25rem; padding: 0.2rem 0.5rem; border-radius: var(--radius-md); border: 1px solid var(--border-hairline); background: var(--bg-elevated); color: var(--ink-muted); font-size: 0.7rem; cursor: pointer; }
.msg-action-btn:hover { color: var(--ink-primary); border-color: var(--border-strong); }
.chat-composer-shell {
  margin: 0.65rem 0.85rem 0.85rem;
  padding: 0.6rem 0.75rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  display: grid;
  gap: 0.5rem;
}
.chat-composer-shell:focus-within { border-color: var(--brand-blue); }
.chat-textarea {
  width: 100%;
  border: 0;
  background: transparent;
  color: var(--ink-primary);
  font: inherit;
  font-size: 0.88rem;
  line-height: 1.5;
  resize: none;
  outline: none;
}
.composer-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}
.composer-selectors {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.4rem;
  min-width: 0;
}
.composer-pill-select {
  max-width: 9rem;
  padding: 0.28rem 0.55rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: 0.7rem;
  cursor: pointer;
}
.composer-pill-select.is-model { max-width: 14rem; }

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
