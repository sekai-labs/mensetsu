<script setup lang="ts">
import { useApiClient } from '~/services/api.client'

definePageMeta({
  layout: 'auth',
})

const { request } = useApiClient()
const router = useRouter()

const adminName = ref('')
const adminEmail = ref('')
const adminPassword = ref('')
const platformProvider = ref('openai')
const platformApiKey = ref('')
const platformBaseUrl = ref('')

const isSubmitting = ref(false)
const errorMessage = ref('')

const {
  data: status,
  pending: statusPending,
  error: statusError,
  refresh: refreshStatus,
} = await useAsyncData('setup-status', async () => {
  return await request<{ is_initialized: boolean; has_admin: boolean }>('/api/v1/setup/status')
})

if (status.value?.is_initialized) {
  await navigateTo('/login', { replace: true })
}

/**
 * Human-readable label for the setup status panel.
 *
 * @returns Pending/error/initialized/admin-present/uninitialized label.
 */
const statusLabel = computed(() => {
  if (statusPending.value) return 'Checking system'
  if (statusError.value) return 'Status unavailable'
  if (status.value?.is_initialized) return 'Initialized'
  if (status.value?.has_admin) return 'Administrator present'
  return 'Uninitialized'
})

/**
 * Machine-readable setup state used for styling.
 *
 * @returns `pending`, `error`, `ready`, or `open`.
 */
const statusState = computed(() => {
  if (statusPending.value) return 'pending'
  if (statusError.value) return 'error'
  if (status.value?.is_initialized) return 'ready'
  return 'open'
})

/**
 * Whether optional platform LLM override fields have been filled in.
 *
 * @returns `ready` when a key or base URL is present, else `optional`.
 */
const providerState = computed(() => {
  if (platformApiKey.value.trim() || platformBaseUrl.value.trim()) return 'ready'
  return 'optional'
})

/**
 * Submits first-run setup to create the admin account and platform LLM config.
 *
 * Requires a name, email, and password of at least 8 characters; otherwise
 * sets a validation error. Toggles `isSubmitting` and redirects to `/login`
 * on success.
 *
 * @returns Resolves after the request and navigation settle.
 */
const handleInitialize = async () => {
  errorMessage.value = ''
  if (!adminName.value.trim() || !adminEmail.value.trim() || adminPassword.value.length < 8) {
    errorMessage.value = 'Please provide admin name, valid email, and at least 8 characters for password.'
    return
  }

  isSubmitting.value = true
  try {
    await request('/api/v1/setup/initialize', {
      method: 'POST',
      body: {
        admin_name: adminName.value.trim(),
        admin_email: adminEmail.value.trim(),
        admin_password: adminPassword.value,
        platform_llm_provider: platformProvider.value,
        platform_llm_api_key: platformApiKey.value.trim() ? platformApiKey.value : undefined,
        platform_llm_base_url: platformBaseUrl.value.trim() || undefined,
      },
    })
    await router.push('/login')
  } catch (err: unknown) {
    const apiError = err as { data?: { error?: { message?: string } }; message?: string }
    errorMessage.value = apiError?.data?.error?.message || apiError?.message || 'Could not finish setup.'
  } finally {
    isSubmitting.value = false
  }
}
</script>

<template>
  <div class="setup-page">
    <header class="page-heading">
      <div>
        <h1>Set up Mensetsu</h1>
        <p class="page-lede">
          Create the administrator account and, optionally, add a shared model provider.
          This runs once on a new installation.
        </p>
      </div>

      <div class="status-stamp" :data-state="statusState">
        <span class="status-mark" aria-hidden="true"></span>
        <span>System status</span>
        <strong>{{ statusLabel }}</strong>
      </div>
    </header>

    <div v-if="statusError" class="state-error" role="alert">
      <p class="margin-label">Setup status</p>
      <p>Could not read the setup status. You can still try; check that the server is reachable before submitting.</p>
      <button type="button" class="text-action" :disabled="statusPending" @click="refreshStatus()">
        {{ statusPending ? 'Checking…' : 'Retry' }}
      </button>
    </div>

    <ol class="setup-steps" aria-label="Setup steps">
      <li data-state="current" aria-current="step">
        <span class="step-index" aria-hidden="true">01</span>
        <span class="step-copy">
          <strong>Administrator account</strong>
          <span>Required · administrator credentials</span>
        </span>
        <span class="step-state">{{ status?.has_admin ? 'Present' : 'Required' }}</span>
      </li>
      <li :data-state="providerState">
        <span class="step-index" aria-hidden="true">02</span>
        <span class="step-copy">
          <strong>Platform model provider</strong>
          <span>Optional · shared by all accounts</span>
        </span>
        <span class="step-state">{{ providerState === 'ready' ? 'Configured' : 'Optional' }}</span>
      </li>
    </ol>

    <div class="setup-sheet">
      <form class="setup-form" :aria-busy="isSubmitting" @submit.prevent="handleInitialize">
        <p v-if="errorMessage" class="state-error" role="alert">
          <span class="error-mark" aria-hidden="true">!</span>
          <span>{{ errorMessage }}</span>
        </p>

        <fieldset class="form-section">
          <legend>
            <span class="legend-index" aria-hidden="true">01</span>
            Administrator account
            <span class="legend-tag">Required</span>
          </legend>

          <div class="field">
            <label for="admin-name">Administrator full name</label>
            <input
              id="admin-name"
              v-model="adminName"
              name="admin-name"
              type="text"
              autocomplete="name"
              placeholder="e.g. Platform Administrator"
              :disabled="isSubmitting"
              required
            />
          </div>

          <div class="field">
            <label for="admin-email">Administrator email</label>
            <input
              id="admin-email"
              v-model="adminEmail"
              name="admin-email"
              type="email"
              autocomplete="email"
              placeholder="admin@mensetsu.internal"
              :disabled="isSubmitting"
              required
            />
          </div>

          <div class="field">
            <label for="admin-password">Root password</label>
            <input
              id="admin-password"
              v-model="adminPassword"
              name="admin-password"
              type="password"
              autocomplete="new-password"
              placeholder="At least 8 characters"
              minlength="8"
              aria-describedby="admin-password-hint"
              :disabled="isSubmitting"
              required
            />
            <p id="admin-password-hint" class="field-hint">Minimum 8 characters. Stored as a password hash.</p>
          </div>
        </fieldset>

        <fieldset class="form-section">
          <legend>
            <span class="legend-index" aria-hidden="true">02</span>
            Platform shared model provider
            <span class="legend-tag">Optional</span>
          </legend>

          <div class="field">
            <label for="platform-provider">Default provider</label>
            <select
              id="platform-provider"
              v-model="platformProvider"
              name="platform-provider"
              :disabled="isSubmitting"
            >
              <option value="openai">OpenAI</option>
              <option value="anthropic">Anthropic</option>
              <option value="openrouter">OpenRouter</option>
              <option value="gemini">Google Gemini</option>
            </select>
          </div>

          <div class="field">
            <label for="platform-api-key">Platform API key</label>
            <input
              id="platform-api-key"
              v-model="platformApiKey"
              name="platform-api-key"
              type="password"
              autocomplete="off"
              placeholder="sk-..."
              aria-describedby="platform-api-key-hint"
              :disabled="isSubmitting"
            />
            <p id="platform-api-key-hint" class="field-hint">Leave empty to skip the shared provider. API keys are not displayed after setup.</p>
          </div>

          <div class="field">
            <label for="platform-base-url">Custom base URL</label>
            <input
              id="platform-base-url"
              v-model="platformBaseUrl"
              name="platform-base-url"
              type="url"
              autocomplete="url"
              placeholder="https://..."
              aria-describedby="platform-base-url-hint"
              :disabled="isSubmitting"
            />
            <p id="platform-base-url-hint" class="field-hint">Optional. Use for a self-hosted or gateway-compatible endpoint.</p>
          </div>
        </fieldset>

        <div class="form-actions">
          <button type="submit" class="primary-action" :disabled="isSubmitting">
            <span v-if="isSubmitting" class="spinner" aria-hidden="true"></span>
            <span>{{ isSubmitting ? 'Setting up…' : 'Finish setup' }}</span>
          </button>
          <p class="action-note">
            This creates the administrator account and finishes setup.
          </p>
        </div>
      </form>
    </div>
  </div>
</template>

<style scoped>
.setup-page {
  display: grid;
  gap: 1.15rem;
  color: var(--ink-primary);
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-hairline);
}
.page-heading h1 { font-size: 1.55rem; line-height: 1.2; font-weight: 650; letter-spacing: -0.02em; color: var(--ink-primary); }
.page-lede { max-width: 66ch; margin-top: 0.4rem; color: var(--ink-secondary); font-size: 0.875rem; line-height: 1.55; }
.status-stamp {
  display: grid;
  grid-template-columns: auto auto;
  grid-template-areas: "mark label" "mark value";
  align-items: center;
  gap: 0.1rem 0.5rem;
  min-width: 12rem;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  font: 600 0.65rem/1.2 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.status-stamp .status-mark { grid-area: mark; width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--accent-amber); }
.status-stamp > span:not(.status-mark) { grid-area: label; color: var(--ink-muted); }
.status-stamp strong { grid-area: value; font-size: 0.75rem; text-transform: none; letter-spacing: 0; color: var(--ink-primary); }
.status-stamp[data-state="ready"] .status-mark { background: var(--accent-teal); }
.status-stamp[data-state="error"] .status-mark { background: var(--accent-coral); }
.status-stamp[data-state="pending"] .status-mark { background: var(--accent-amber); }
.setup-steps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  margin: 0;
  padding: 0;
  list-style: none;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--bg-panel);
}
.setup-steps li {
  display: grid;
  grid-template-columns: 1.6rem minmax(0, 1fr) auto;
  align-items: center;
  gap: 0.6rem;
  padding: 0.75rem 0.85rem;
  border-right: 1px solid var(--border-hairline);
}
.setup-steps li:last-child { border-right: 0; }
.setup-steps li[data-state="current"],
.setup-steps li[aria-current="step"] { box-shadow: inset 0 -2px 0 var(--accent-teal); background: var(--bg-elevated); }
.setup-steps li[data-state="ready"] .step-state { color: var(--accent-teal); }
.step-index { color: var(--accent-teal); font: 700 0.75rem var(--font-mono); }
.step-copy { display: grid; gap: 0.15rem; min-width: 0; }
.step-copy strong { font-size: 0.84rem; font-weight: 600; color: var(--ink-primary); }
.step-copy > span { color: var(--ink-muted); font-size: 0.75rem; line-height: 1.4; }
.step-state { color: var(--ink-muted); font: 600 0.65rem/1.3 var(--font-mono); text-transform: uppercase; letter-spacing: 0.04em; white-space: nowrap; }
.setup-sheet {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.setup-form { display: grid; gap: 1.15rem; padding: 1.25rem; }
.state-error {
  display: grid;
  grid-template-columns: 1.1rem minmax(0, 1fr);
  gap: 0.6rem;
  padding: 0.75rem 0.85rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.8125rem;
  line-height: 1.5;
}
.state-error .margin-label {
  grid-column: 1 / -1;
  margin: 0 0 0.15rem;
  color: var(--accent-coral);
  font: 600 0.65rem/1.2 var(--font-mono);
  letter-spacing: 0.06em;
  text-transform: uppercase;
}
.state-error p { grid-column: 1 / -1; margin: 0; }
.error-mark { font: 700 0.75rem/1.5 var(--font-mono); }
.form-section { display: grid; gap: 0.9rem; min-width: 0; margin: 0; padding: 0 0 1.15rem; border: 0; border-bottom: 1px solid var(--border-hairline); }
.form-section:last-of-type { padding-bottom: 0; border-bottom: 0; }
.form-section legend { display: flex; align-items: center; gap: 0.5rem; margin-bottom: 0.9rem; padding: 0; color: var(--ink-primary); font-size: 0.9375rem; font-weight: 600; width: 100%; }
.legend-index { color: var(--accent-teal); font: 700 0.75rem var(--font-mono); }
.legend-tag {
  margin-left: auto;
  padding: 0.15rem 0.4rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.625rem/1.2 var(--font-mono);
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.field { display: grid; gap: 0.35rem; }
.field label { color: var(--ink-secondary); font-size: 0.78rem; font-weight: 600; }
.field input,
.field select {
  width: 100%;
  min-height: 44px;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.875rem;
  line-height: 1.4;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.field input::placeholder { color: var(--ink-muted); }
.field input:focus,
.field select:focus { border-color: var(--accent-teal); outline: none; box-shadow: 0 0 0 2px var(--accent-teal-dim); }
.field input:disabled,
.field select:disabled { background: var(--bg-chrome); color: var(--ink-muted); cursor: not-allowed; }
.field-hint { color: var(--ink-muted); font-size: 0.75rem; line-height: 1.45; }
.form-actions { display: grid; gap: 0.55rem; }
.primary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 44px;
  padding: 0.6rem 0.9rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.88rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 140ms ease;
}
.primary-action:hover:not(:disabled) { background: var(--btn-primary-hover); }
.primary-action:disabled { opacity: 0.55; cursor: not-allowed; }
.action-note { color: var(--ink-muted); font-size: 0.75rem; line-height: 1.45; text-align: center; }
.spinner { width: 0.85rem; height: 0.85rem; border: 2px solid currentColor; border-top-color: transparent; border-radius: 50%; animation: spin 0.7s linear infinite; }
.text-action { justify-self: start; padding: 0.2rem 0; border: 0; background: none; color: var(--accent-coral); font-size: 0.78rem; font-weight: 600; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.setup-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 640px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .status-stamp { width: 100%; }
  .setup-steps { grid-template-columns: minmax(0, 1fr); }
  .setup-steps li { border-right: 0; border-bottom: 1px solid var(--border-hairline); }
  .setup-steps li:last-child { border-bottom: 0; }
  .setup-form { padding: 1rem; }
}
@media (prefers-reduced-motion: reduce) {
  .spinner { animation: none; }
  .primary-action, .field input, .field select { transition: none; }
}
</style>
