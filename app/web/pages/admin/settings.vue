<script setup lang="ts">
import { useApiClient } from '~/services/api.client'
import { useAuthService } from '~/features/auth/services/auth.service'
import AdminOAuthProviders from '~/components/admin/AdminOAuthProviders.vue'

definePageMeta({
  layout: 'admin',
})

const { user } = useAuthService()
const { request } = useApiClient()
const router = useRouter()

if (user.value && user.value.role !== 'admin') {
  router.push('/dashboard')
}

interface SystemConfigMap {
  MAX_CONCURRENT_AGENTS?: number
  MAX_CONCURRENT_AGENTS_PER_RUN?: number
  LLM_MAX_INFLIGHT?: number
  ACTIVE_SEARCH_PROVIDER?: string
  SEARXNG_URL?: string
  TAVILY_API_KEY?: string
  BRAVE_API_KEY?: string
}

const {
  data: configData,
  pending: configPending,
  error: configError,
  refresh: refreshConfig,
} = await useAsyncData(
  'admin-sys-config',
  async () => {
    return await request<SystemConfigMap>('/api/v1/admin/settings')
  },
  { server: false }
)

const configForm = ref<SystemConfigMap>({
  MAX_CONCURRENT_AGENTS: 5,
  MAX_CONCURRENT_AGENTS_PER_RUN: 3,
  LLM_MAX_INFLIGHT: 10,
  ACTIVE_SEARCH_PROVIDER: 'searxng',
  SEARXNG_URL: '',
  TAVILY_API_KEY: '',
  BRAVE_API_KEY: '',
})

watch(
  configData,
  (val) => {
    if (val) {
      configForm.value = { ...configForm.value, ...val }
    }
  },
  { immediate: true }
)

const isSavingConfig = ref(false)
const configFeedback = ref('')
const configFeedbackTone = ref<'ok' | 'error'>('ok')

/**
 * Persists the edited dynamic system settings and refreshes the server copy.
 *
 * Toggles `isSavingConfig`, sets feedback text/tone, and re-fetches
 * `configData` on success.
 *
 * @returns Resolves when the save attempt and refresh complete.
 */
const handleSaveConfig = async () => {
  if (configPending.value || !configData.value) return
  isSavingConfig.value = true
  configFeedback.value = ''
  try {
    await request('/api/v1/admin/settings', {
      method: 'PUT',
      body: configForm.value,
    })
    configFeedback.value = 'Dynamic system settings successfully updated.'
    configFeedbackTone.value = 'ok'
    await refreshConfig()
  } catch (err: any) {
    configFeedback.value = err?.data?.error?.message || err?.message || 'Failed to update settings.'
    configFeedbackTone.value = 'error'
  } finally {
    isSavingConfig.value = false
  }
}

interface AdminProvider {
  provider_key: string
  name: string
  base_url?: string
  is_enabled: boolean
  allowed_models: string[]
  has_key: boolean
}

const { data: adminProviders, refresh: refreshProviders } = await useAsyncData('admin-providers', async () => {
  return await request<AdminProvider[]>('/api/v1/admin/providers')
})

const showNewProviderModal = ref(false)
const newProviderKey = ref('')
const newProviderName = ref('')
const newProviderBaseUrl = ref('')
const newProviderApiKey = ref('')
const isAddingProvider = ref(false)
const providerModalError = ref('')

/**
 * Creates a new LLM provider from the modal form.
 *
 * Requires a provider key. Normalizes the key to lowercase, resets the form
 * and closes the modal on success, and refreshes the provider list.
 *
 * @returns Resolves when the create attempt and refresh finish.
 */
const handleAddProvider = async () => {
  if (!newProviderKey.value.trim()) return
  isAddingProvider.value = true
  providerModalError.value = ''
  try {
    await request('/api/v1/admin/providers', {
      method: 'POST',
      body: {
        provider_key: newProviderKey.value.trim().toLowerCase(),
        name: newProviderName.value.trim() || newProviderKey.value.trim(),
        base_url: newProviderBaseUrl.value.trim() || undefined,
        api_key: newProviderApiKey.value.trim() ? newProviderApiKey.value : undefined,
        is_enabled: true,
      },
    })
    showNewProviderModal.value = false
    newProviderKey.value = ''
    newProviderName.value = ''
    newProviderBaseUrl.value = ''
    newProviderApiKey.value = ''
    await refreshProviders()
  } catch (err: any) {
    providerModalError.value = err?.data?.error?.message || err?.message || 'Failed to add provider.'
  } finally {
    isAddingProvider.value = false
  }
}

/**
 * Flips a provider's enabled flag and refreshes the list.
 *
 * Errors are logged to the console and otherwise ignored.
 *
 * @param p Provider to toggle.
 * @returns Resolves when the update and refresh finish.
 */
const toggleProvider = async (p: AdminProvider) => {
  try {
    await request(`/api/v1/admin/providers/${encodeURIComponent(p.provider_key)}`, {
      method: 'PUT',
      body: {
        provider_key: p.provider_key,
        name: p.name,
        base_url: p.base_url,
        is_enabled: !p.is_enabled,
      },
    })
    await refreshProviders()
  } catch (err: any) {
    console.error(err)
  }
}
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>Platform settings</h1>
        <p class="page-lede">Worker limits, search settings, model providers, and sign-in providers.</p>
      </div>
      <span class="heading-stamp">Admin</span>
    </header>

    <section class="settings-sheet" aria-labelledby="worker-settings-title">
      <div class="sheet-heading with-action">
        <div>
          <h2 id="worker-settings-title">Worker limits</h2>
          <p>Limits that apply to all research workers.</p>
        </div>
        <button
          type="button"
          class="primary-action"
          :disabled="isSavingConfig || configPending || !configData"
          @click="handleSaveConfig"
        >
          {{ isSavingConfig ? 'Saving…' : 'Save settings' }}
        </button>
      </div>

      <p v-if="configPending" role="status">Loading platform settings…</p>
      <div v-else-if="configError" role="alert" class="feedback" data-state="error">
        <p>Could not load platform settings. Saving is disabled until they load.</p>
        <button type="button" class="secondary-action" @click="refreshConfig()">Retry</button>
      </div>

      <p
        v-if="configFeedback"
        class="feedback"
        :data-state="configFeedbackTone"
        :role="configFeedbackTone === 'error' ? 'alert' : 'status'"
      >
        {{ configFeedback }}
      </p>

      <div class="field-grid three">
        <div class="field">
          <label class="field-label" for="max-concurrent-agents">Max concurrent workers (global)</label>
          <input
            id="max-concurrent-agents"
            v-model.number="configForm.MAX_CONCURRENT_AGENTS"
            type="number"
            min="1"
            max="50"
            class="text-input"
          >
        </div>

        <div class="field">
          <label class="field-label" for="max-agents-per-run">Max workers per run</label>
          <input
            id="max-agents-per-run"
            v-model.number="configForm.MAX_CONCURRENT_AGENTS_PER_RUN"
            type="number"
            min="1"
            max="20"
            class="text-input"
          >
        </div>

        <div class="field">
          <label class="field-label" for="llm-max-inflight">Max in-flight model calls</label>
          <input
            id="llm-max-inflight"
            v-model.number="configForm.LLM_MAX_INFLIGHT"
            type="number"
            min="1"
            max="100"
            class="text-input"
          >
        </div>
      </div>

      <div class="search-config">
        <h3>Search provider</h3>
        <div class="field-grid three">
          <div class="field">
            <label class="field-label" for="active-search-provider">Active search provider</label>
            <select
              id="active-search-provider"
              v-model="configForm.ACTIVE_SEARCH_PROVIDER"
              class="text-input"
            >
              <option value="searxng">SearXNG (self-hosted)</option>
              <option value="tavily">Tavily API</option>
              <option value="brave">Brave Search API</option>
            </select>
          </div>

          <div v-if="configForm.ACTIVE_SEARCH_PROVIDER === 'searxng'" class="field">
            <label class="field-label" for="searxng-url">SearXNG base URL</label>
            <input
              id="searxng-url"
              v-model="configForm.SEARXNG_URL"
              type="url"
              placeholder="http://mensetsu-searxng:8080"
              class="text-input"
            >
          </div>

          <div v-if="configForm.ACTIVE_SEARCH_PROVIDER === 'tavily'" class="field">
            <label class="field-label" for="tavily-key">Tavily API key</label>
            <input
              id="tavily-key"
              v-model="configForm.TAVILY_API_KEY"
              type="password"
              placeholder="tvly-..."
              class="text-input is-mono"
            >
          </div>

          <div v-if="configForm.ACTIVE_SEARCH_PROVIDER === 'brave'" class="field">
            <label class="field-label" for="brave-key">Brave Search API key</label>
            <input
              id="brave-key"
              v-model="configForm.BRAVE_API_KEY"
              type="password"
              placeholder="BSA..."
              class="text-input is-mono"
            >
          </div>
        </div>
      </div>
    </section>

    <section class="settings-sheet shared-oauth" aria-label="Sign-in providers">
      <AdminOAuthProviders />
    </section>

    <section class="settings-sheet" aria-labelledby="gateways-title">
      <div class="sheet-heading with-action">
        <div>
          <h2 id="gateways-title">Shared credentials</h2>
          <p>Model providers shared by users who do not add their own keys.</p>
        </div>
        <button type="button" class="primary-action" @click="showNewProviderModal = true">+ Add provider</button>
      </div>

      <div class="gateway-grid">
        <article
          v-for="p in (adminProviders || [])"
          :key="p.provider_key"
          class="gateway-card"
          :data-enabled="p.is_enabled ? 'true' : 'false'"
        >
          <div class="gateway-top">
            <h3>{{ p.name }}</h3>
            <span class="enabled-stamp">{{ p.is_enabled ? 'Enabled' : 'Disabled' }}</span>
          </div>
          <p class="gateway-url">{{ p.base_url || 'Default cloud endpoint' }}</p>
          <div class="gateway-footer">
            <span class="key-status" :data-has-key="p.has_key ? 'true' : 'false'">
              {{ p.has_key ? '● Key configured' : '○ No key' }}
            </span>
            <button type="button" class="inline-action" :data-danger="p.is_enabled ? 'true' : 'false'" @click="toggleProvider(p)">
              {{ p.is_enabled ? 'Disable' : 'Enable' }}
            </button>
          </div>
        </article>
      </div>
    </section>

    <div
      v-if="showNewProviderModal"
      class="modal-overlay"
      role="dialog"
      aria-modal="true"
      aria-labelledby="gateway-dialog-title"
      @click.self="showNewProviderModal = false"
      @keydown.esc="showNewProviderModal = false"
    >
      <div class="modal-sheet">
        <div class="modal-heading">
          <div>
            <h2 id="gateway-dialog-title">Add model provider</h2>
          </div>
          <button type="button" class="modal-close" aria-label="Close dialog" @click="showNewProviderModal = false">✕</button>
        </div>

        <p v-if="providerModalError" class="feedback" data-state="error" role="alert">{{ providerModalError }}</p>

        <div class="modal-fields">
          <div class="field">
            <label class="field-label" for="new-provider-key">Provider key (e.g. vllm, openrouter)</label>
            <input id="new-provider-key" v-model="newProviderKey" type="text" placeholder="slug-key" class="text-input is-mono">
          </div>
          <div class="field">
            <label class="field-label" for="new-provider-name">Display name</label>
            <input id="new-provider-name" v-model="newProviderName" type="text" placeholder="e.g. Local vLLM Cluster" class="text-input">
          </div>
          <div class="field">
            <label class="field-label" for="new-provider-base-url">Base URL</label>
            <input id="new-provider-base-url" v-model="newProviderBaseUrl" type="url" placeholder="http://vllm-service:8000/v1" class="text-input">
          </div>
          <div class="field">
            <label class="field-label" for="new-provider-api-key">Shared API key</label>
            <input id="new-provider-api-key" v-model="newProviderApiKey" type="password" placeholder="sk-..." class="text-input is-mono">
          </div>
        </div>

        <div class="modal-actions">
          <button type="button" class="text-action" @click="showNewProviderModal = false">Cancel</button>
          <button
            type="button"
            class="primary-action"
            :disabled="!newProviderKey.trim() || isAddingProvider"
            @click="handleAddProvider"
          >
            {{ isAddingProvider ? 'Adding…' : 'Save provider' }}
          </button>
        </div>
      </div>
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
.page-lede { max-width: 68ch; margin-top: 0.35rem; color: var(--ink-secondary); font-size: 0.875rem; line-height: 1.5; }
.heading-stamp {
  flex: none;
  padding: 0.42rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-muted);
  font: 600 0.65rem/1.3 var(--font-mono);
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.settings-sheet {
  display: grid;
  gap: 0.85rem;
  padding: 1rem 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.sheet-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 0.6rem;
  border-bottom: 1px solid var(--border-hairline);
}
.sheet-heading.with-action { align-items: center; }
.sheet-heading h2 { font-size: 1.02rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); }
.sheet-heading p { margin-top: 0.2rem; color: var(--ink-muted); font-size: 0.8125rem; line-height: 1.5; }
.primary-action {
  min-height: 2.35rem;
  padding: 0.45rem 0.95rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
}
.primary-action:hover:not(:disabled) { background: var(--btn-primary-hover); }
.primary-action:disabled { opacity: 0.45; cursor: not-allowed; }
.feedback {
  margin: 0;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}
.feedback[data-state="error"] { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.feedback[data-state="ok"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem; }
.field-grid.three { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.field { display: grid; gap: 0.3rem; min-width: 0; }
.field-label { color: var(--ink-secondary); font: 600 0.6875rem/1.3 var(--font-mono); letter-spacing: 0.04em; text-transform: uppercase; }
.text-input {
  width: 100%;
  min-height: 2.45rem;
  padding: 0.45rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.84rem;
}
.text-input.is-mono { font-family: var(--font-mono); font-size: 0.78rem; }
.text-input::placeholder { color: var(--ink-muted); }
select.text-input { appearance: auto; }
.search-config { display: grid; gap: 0.6rem; padding-top: 0.7rem; border-top: 1px solid var(--border-hairline); }
.search-config h3 { font: 600 0.72rem/1.3 var(--font-mono); letter-spacing: 0.04em; text-transform: uppercase; color: var(--ink-muted); }
.shared-oauth { padding: 0.9rem; }
.gateway-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(13.5rem, 1fr)); gap: 0.65rem; }
.gateway-card {
  display: grid;
  gap: 0.5rem;
  padding: 0.75rem 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
}
.gateway-card[data-enabled="false"] { opacity: 0.72; }
.gateway-top { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.gateway-top h3 { font: 650 0.75rem/1.3 var(--font-mono); text-transform: uppercase; letter-spacing: 0.03em; color: var(--ink-primary); overflow-wrap: anywhere; }
.enabled-stamp {
  flex: none;
  padding: 0.1rem 0.35rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-xs);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  font: 600 0.625rem/1.4 var(--font-mono);
  text-transform: uppercase;
}
.gateway-card[data-enabled="false"] .enabled-stamp { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.gateway-url { margin: 0; color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.gateway-footer { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding-top: 0.45rem; border-top: 1px solid var(--border-hairline); flex-wrap: wrap; }
.key-status { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); }
.key-status[data-has-key="true"] { color: var(--accent-teal); }
.inline-action {
  min-height: 1.9rem;
  border: 0;
  background: transparent;
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.inline-action[data-danger="true"] { color: var(--accent-coral); }
.modal-overlay { position: fixed; z-index: 60; inset: 0; display: grid; place-items: center; padding: 1rem; background: rgb(15 23 42 / 0.32); }
.modal-sheet {
  width: min(100%, 30rem);
  display: grid;
  gap: 0.85rem;
  padding: 1.1rem 1.2rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  box-shadow: 0 18px 48px rgb(15 23 42 / 0.18);
  max-height: calc(100vh - 2rem);
  overflow-y: auto;
}
.modal-heading { display: flex; align-items: flex-start; justify-content: space-between; gap: 0.8rem; padding-bottom: 0.55rem; border-bottom: 1px solid var(--border-hairline); }
.modal-heading h2 { font-size: 1rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); }
.modal-close {
  min-width: 2rem;
  min-height: 2rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font-size: 0.8rem;
  cursor: pointer;
}
.modal-close:hover { color: var(--ink-primary); border-color: var(--border-strong); }
.modal-fields { display: grid; gap: 0.65rem; }
.modal-actions { display: flex; align-items: center; justify-content: flex-end; gap: 0.65rem; padding-top: 0.65rem; border-top: 1px solid var(--border-hairline); }
.text-action { min-height: 2.2rem; padding: 0.2rem 0.1rem; border: 0; background: transparent; color: var(--accent-teal); font-size: 0.78rem; font-weight: 600; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@media (max-width: 820px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .field-grid, .field-grid.three { grid-template-columns: minmax(0, 1fr); }
  .sheet-heading.with-action { align-items: flex-start; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .primary-action, .text-input, .inline-action, .text-action, .modal-close { min-height: 44px; }
  .modal-actions { flex-direction: column-reverse; align-items: stretch; }
  .modal-actions .primary-action { width: 100%; }
}
</style>
