<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useApiClient } from '~/services/api.client'
import type { OAuthIdentityDto, TotpSetupResponse } from '~/features/auth/models/auth.model'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import TokenUsageView from '~/components/usage/TokenUsageView.vue'

definePageMeta({
  layout: 'default',
})

const { t, te } = useI18n()
const route = useRoute()
const {
  user,
  setup2fa,
  verify2fa,
  disable2fa,
  fetchPublicOAuthProviders,
  fetchLinkedOAuthAccounts,
  initiateOAuthLink,
  unlinkOAuthAccount,
} = useAuthService()
const { request } = useApiClient()

type SettingsTab = 'providers' | 'routing' | 'security' | 'extension' | 'usage'
const activeTab = ref<SettingsTab>('providers')

const validTabs: SettingsTab[] = ['providers', 'routing', 'security', 'extension', 'usage']
if (route.query.tab && validTabs.includes(route.query.tab as SettingsTab)) {
  activeTab.value = route.query.tab as SettingsTab
}

watch(
  () => route.query.tab,
  (tab) => {
    if (tab && validTabs.includes(tab as SettingsTab)) {
      activeTab.value = tab as SettingsTab
    }
  }
)

interface CombinedProvider {
  provider_key: string
  name: string
  base_url?: string
  active_key_source: 'user' | 'system' | 'none'
  is_user_override: boolean
  is_enabled: boolean
  allowed_models: string[]
}

const { data: providers, refresh: refreshProviders } = await useAsyncData('user-providers', async () => {
  return await request<CombinedProvider[]>('/api/v1/settings/llm/providers')
})

const selectedProvider = ref<string>('openai')
const providerApiKey = ref<string>('')
const providerBaseUrl = ref<string>('')
const isSavingProvider = ref<boolean>(false)
const providerFeedback = ref<string>('')
const providerFeedbackTone = ref<'ok' | 'error'>('ok')

interface ModelSlot {
  provider_key: string
  model: string
  temperature?: number
}
interface SlotConfig {
  primary: ModelSlot
  fallback?: ModelSlot
}

const { data: routingMatrix, refresh: refreshRouting } = await useAsyncData('user-routing', async () => {
  return await request<Record<string, SlotConfig>>('/api/v1/settings/llm/routing')
})

const matrixState = ref<Record<string, SlotConfig>>({})
const isSavingMatrix = ref(false)
const matrixFeedback = ref('')
const matrixFeedbackTone = ref<'ok' | 'error'>('ok')

watch(
  routingMatrix,
  (val) => {
    if (val) {
      matrixState.value = JSON.parse(JSON.stringify(val))
    }
  },
  { immediate: true }
)

/**
 * Persists a provider API key and/or base URL override for the selected provider.
 *
 * Requires at least one non-empty field. Toggles `isSavingProvider`, writes
 * feedback/tone for the UI, and refreshes the provider list on success.
 *
 * @returns Resolves when the save attempt and refresh complete.
 */
const handleSaveProviderKey = async () => {
  if (!providerApiKey.value.trim() && !providerBaseUrl.value.trim()) return
  isSavingProvider.value = true
  providerFeedback.value = ''
  try {
    await request(`/api/v1/settings/llm/providers/${encodeURIComponent(selectedProvider.value)}`, {
      method: 'PUT',
      body: {
        provider_key: selectedProvider.value,
        api_key: providerApiKey.value.trim() ? providerApiKey.value : undefined,
        base_url: providerBaseUrl.value.trim() || undefined,
      },
    })
    providerApiKey.value = ''
    providerFeedback.value = 'Provider configuration saved successfully.'
    providerFeedbackTone.value = 'ok'
    await refreshProviders()
  } catch (err: any) {
    providerFeedback.value = err?.data?.error?.message || err?.message || 'Failed to save configuration.'
    providerFeedbackTone.value = 'error'
  } finally {
    isSavingProvider.value = false
  }
}

/**
 * Reverts one provider to the platform default by deleting its user override.
 *
 * Refreshes the provider list on success; failure is shown in the shared
 * provider feedback with an error tone.
 *
 * @param providerKey Provider identifier to clear.
 * @returns Resolves when the request and refresh finish.
 */
const handleClearProviderKey = async (providerKey: string) => {
  try {
    await request(`/api/v1/settings/llm/providers/${encodeURIComponent(providerKey)}`, {
      method: 'DELETE',
    })
    await refreshProviders()
  } catch (err: any) {
    providerFeedback.value = 'Failed to revert provider to platform default.'
    providerFeedbackTone.value = 'error'
  }
}

/**
 * Persists the edited per-slot model routing matrix.
 *
 * Sends the `matrixState` copy, sets feedback/tone, and refreshes routing
 * from the server on success.
 *
 * @returns Resolves when the save attempt and refresh complete.
 */
const handleSaveRoutingMatrix = async () => {
  isSavingMatrix.value = true
  matrixFeedback.value = ''
  try {
    await request('/api/v1/settings/llm/routing', {
      method: 'PUT',
      body: {
        slots: matrixState.value,
      },
    })
    matrixFeedback.value = 'Model routing matrix updated.'
    matrixFeedbackTone.value = 'ok'
    await refreshRouting()
  } catch (err: any) {
    matrixFeedback.value = err?.data?.error?.message || err?.message || 'Failed to update routing matrix.'
    matrixFeedbackTone.value = 'error'
  } finally {
    isSavingMatrix.value = false
  }
}

// 2FA state & handling
const totpSetupData = ref<TotpSetupResponse | null>(null)
const totpCodeInput = ref<string>('')
const twoFaError = ref<string>('')
const isDisabling2fa = ref(false)
const totpDisableCode = ref('')
const isSubmittingDisable = ref(false)

/**
 * Requests a new TOTP secret and QR payload for 2FA enrollment.
 *
 * Stores the response in `totpSetupData`; clears and sets `twoFaError`.
 *
 * @returns Resolves when the setup request settles.
 */
const handleStart2faSetup = async () => {
  twoFaError.value = ''
  try {
    totpSetupData.value = await setup2fa()
  } catch {
    twoFaError.value = 'Failed to generate 2FA setup secret.'
  }
}

/**
 * Confirms the entered TOTP code to finish 2FA enrollment.
 *
 * On success clears the setup payload and code input; sets `twoFaError` on
 * failure.
 *
 * @returns Resolves when verification settles.
 */
const handleVerify2fa = async () => {
  twoFaError.value = ''
  try {
    await verify2fa({ code: totpCodeInput.value.trim() })
    totpSetupData.value = null
    totpCodeInput.value = ''
  } catch {
    twoFaError.value = 'Invalid verification code.'
  }
}

/**
 * Disables 2FA after confirming the current 6-digit code.
 *
 * Requires a non-empty code, toggles `isSubmittingDisable`, and clears the
 * disable flow on success; surfaces the API message or a fallback error.
 *
 * @returns Resolves when the disable request settles.
 */
const handleDisable2fa = async () => {
  twoFaError.value = ''
  if (!totpDisableCode.value.trim()) {
    twoFaError.value = 'Please enter your 6-digit verification code.'
    return
  }
  isSubmittingDisable.value = true
  try {
    await disable2fa({ code: totpDisableCode.value.trim() })
    totpDisableCode.value = ''
    isDisabling2fa.value = false
  } catch (err: unknown) {
    if (err && typeof err === 'object' && 'message' in err && typeof err.message === 'string') {
      twoFaError.value = err.message
    } else {
      twoFaError.value = 'Failed to disable 2FA. Verify your 6-digit code is correct.'
    }
  } finally {
    isSubmittingDisable.value = false
  }
}

// OAuth linked identities state & handling
const { data: publicOAuthProviders } = await useAsyncData('user-public-oauth', async () => {
  return await fetchPublicOAuthProviders()
})

const { data: linkedOAuthAccounts, refresh: refreshLinkedAccounts } = await useAsyncData(
  'user-linked-oauth',
  async () => {
    return await fetchLinkedOAuthAccounts()
  }
)

const oauthFeedback = ref('')
const oauthError = ref('')
const isLinkingProvider = ref<string | null>(null)
const isUnlinkingProvider = ref<string | null>(null)

onMounted(() => {
  if (route.query.oauth_linked === 'true') {
    oauthFeedback.value = t('oauth.linkedSuccess')
  }
  if (route.query.oauth_error) {
    const code = String(route.query.oauth_error)
    if (te(`oauth.errors.${code}`)) {
      oauthError.value = t(`oauth.errors.${code}`)
    } else {
      oauthError.value = t('oauth.errors.oauth_failed')
    }
  }
})

/**
 * Finds the linked OAuth identity matching a provider key, case-insensitively.
 *
 * @param providerKey Provider identifier to look up.
 * @returns The matching identity, or `undefined` when not linked.
 */
const getLinkedIdentity = (providerKey: string): OAuthIdentityDto | undefined => {
  return (linkedOAuthAccounts.value || []).find(
    (a) => a.provider_key.toLowerCase() === providerKey.toLowerCase()
  )
}

/**
 * Starts OAuth account linking and redirects to the provider.
 *
 * Rejects non-http(s) authorization URLs; on error shows the API message and
 * clears the linking indicator.
 *
 * @param providerKey Provider to link.
 * @returns Resolves once the redirect is initiated or an error is recorded.
 */
const handleLinkOAuth = async (providerKey: string) => {
  oauthFeedback.value = ''
  oauthError.value = ''
  isLinkingProvider.value = providerKey
  try {
    const res = await initiateOAuthLink(providerKey)
    const authorizationUrl = safeExternalHttpUrl(res.authorization_url)
    if (!authorizationUrl) throw new Error('OAuth provider returned an invalid authorization URL.')
    window.location.href = authorizationUrl
  } catch (err: any) {
    oauthError.value = err?.data?.error?.message || err?.message || 'Failed to initiate linking'
    isLinkingProvider.value = null
  }
}

/**
 * Unlinks an OAuth account after confirmation.
 *
 * Refreshes linked accounts on success. A last-sign-in-method rejection
 * (400/409 or an "only/sole/last" message) is surfaced as a translated error.
 *
 * @param account Linked identity to remove.
 * @returns Resolves when the request and refresh finish.
 */
const handleUnlinkOAuth = async (account: OAuthIdentityDto) => {
  oauthFeedback.value = ''
  oauthError.value = ''
  const confirmMsg = t('oauth.confirmDisconnect')
  if (!confirm(confirmMsg)) return

  isUnlinkingProvider.value = account.provider_key
  try {
    await unlinkOAuthAccount(account.id)
    oauthFeedback.value = t('oauth.unlinkSuccess')
    await refreshLinkedAccounts()
  } catch (err: any) {
    const msg = err?.data?.error?.message || err?.message || ''
    if (
      err?.statusCode === 400 ||
      err?.statusCode === 409 ||
      msg.includes('only') ||
      msg.includes('sole') ||
      msg.includes('last')
    ) {
      oauthError.value = t('oauth.errors.last_sign_in_method')
    } else {
      oauthError.value = msg || 'Failed to unlink account'
    }
  } finally {
    isUnlinkingProvider.value = null
  }
}
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>Settings</h1>
        <p class="page-lede">Set up model providers, routing, and account security.</p>
      </div>
      <span class="heading-stamp">Account &amp; workspace</span>
    </header>

    <div class="settings-layout">
      <nav aria-label="Settings sections" class="settings-index">
        <p class="index-label">Sections</p>
        <div class="index-list">
          <button type="button" class="index-tab" :class="{ 'is-active': activeTab === 'providers' }" @click="activeTab = 'providers'" :aria-current="activeTab === 'providers' ? 'page' : undefined">
            <span class="index-number" aria-hidden="true">01</span>
            <span>Provider credentials</span>
          </button>
          <button type="button" class="index-tab" :class="{ 'is-active': activeTab === 'routing' }" @click="activeTab = 'routing'" :aria-current="activeTab === 'routing' ? 'page' : undefined">
            <span class="index-number" aria-hidden="true">02</span>
            <span>Model routing</span>
          </button>
          <button type="button" class="index-tab" :class="{ 'is-active': activeTab === 'security' }" @click="activeTab = 'security'" :aria-current="activeTab === 'security' ? 'page' : undefined">
            <span class="index-number" aria-hidden="true">03</span>
            <span>Security &amp; 2FA</span>
          </button>
          <button type="button" class="index-tab" :class="{ 'is-active': activeTab === 'usage' }" @click="activeTab = 'usage'" :aria-current="activeTab === 'usage' ? 'page' : undefined">
            <span class="index-number" aria-hidden="true">04</span>
            <span>Token usage</span>
          </button>
          <button type="button" class="index-tab" :class="{ 'is-active': activeTab === 'extension' }" @click="activeTab = 'extension'" :aria-current="activeTab === 'extension' ? 'page' : undefined">
            <span class="index-number" aria-hidden="true">05</span>
            <span>Browser extension</span>
          </button>
        </div>
      </nav>
      <div class="settings-main">
    <div v-if="activeTab === 'extension'" class="settings-panel">
      <section class="settings-sheet">
        <h2>Install the browser extension</h2>
        <p>
          Build both browser variants from the repository with <code>cd app/extension &amp;&amp; npm run build</code>.
        </p>
        <p>Supported browsers: Chrome 116+ and Firefox 128+.</p>
        <ol class="mt-2 list-decimal space-y-2 pl-5">
          <li>
            <strong>Chrome:</strong> open <code>chrome://extensions</code>, enable Developer mode, choose Load unpacked, and select <code>app/extension/dist/chrome</code>.
          </li>
          <li>
            <strong>Firefox:</strong> open <code>about:debugging#/runtime/this-firefox</code>, choose Load Temporary Add-on, and select <code>app/extension/dist/firefox/manifest.json</code>. Temporary add-ons must be loaded again after Firefox restarts.
          </li>
        </ol>
        <p>
          Firefox temporary installation is for local testing. Persistent distribution requires a signed Firefox package.
        </p>
      </section>

      <section class="settings-sheet">
        <h2>Connect the extension to your account</h2>
        <ol class="mt-2 list-decimal space-y-2 pl-5">
          <li>Open the extension popup. On first use, enter your Mensetsu API base origin and select Test connection &amp; continue.</li>
          <li>Use the API origin, not the web app address; enter only the origin, without a path such as <code>/api/v1</code>. HTTPS is required except for explicitly enabled loopback development.</li>
          <li>Approve the browser prompt to let the extension contact that API. After its health check succeeds, the popup shows the sign-in form.</li>
          <li>Sign in with your Mensetsu account. Changing the saved API origin signs the extension out.</li>
        </ol>
        <p>
          The extension never sends email or clicks a final application submit button. It fills forms only on verified supported pages after your approval; all other website applications stay manual.
        </p>
      </section>
      <section class="settings-sheet">
        <h2>Discover and apply to jobs</h2>
        <ol class="mt-2 list-decimal space-y-2 pl-5">
          <li>Sign in to LinkedIn or TopCV in your browser and open a job-search results page. Browser policy prevents the extension from reliably opening its toolbar popup automatically, so click its icon to open Discover and scan visible jobs. Use the site’s normal scrolling or pagination and scan again for more; no background crawl runs. Enable LinkedIn page detection in extension settings before scanning LinkedIn.</li>
          <li>Matching compares your Mensetsu target role, required and excluded keywords, and target locations using accent-insensitive text matching. Add Vietnamese and English variants to your profile when both appear in job listings. Review the captured fields; open the job detail and scan again if the description is incomplete. Save jobs one at a time; missing details are never invented.</li>
          <li>Open a saved job in Apply mode and select a completed PDF resume from Mensetsu. If a visible employer email was captured, review the draft, attach the resume in your mail client, and send it yourself. The extension does not send email or attach files to email.</li>
          <li>Without a usable employer email, open the job’s application page and complete it yourself unless the extension identifies a verified supported form. Unsupported or login-gated forms are not automated.</li>
          <li>After sending the email or submitting the website form, confirm the outcome in the extension. The extension records the confirmed application and queues interview preparation; queued means preparation is waiting to start, not that the employer has received anything else.</li>
          <li>If you scan the same job again with changed details before its application is final, a prepared, approved, or needs-review application returns to Needs review. Approve the revised facts before preparing again. Submitting, submitted, and unknown applications keep their original facts.</li>
        </ol>
        <p>
          Submitted/queued means you confirmed that you submitted the employer application. Processing, Ready, and Failed describe the interview-preparation workspace, not the employer's response. No state sends employer email or clicks the employer's final submit action.
        </p>
      </section>
    </div>

    <div v-if="activeTab === 'providers'" class="settings-panel">
      <div class="settings-stack">
        <div class="panel-heading">
          <div>
            <h2>Provider credentials</h2>
            <p>Personal keys take precedence over shared platform keys when configured.</p>
          </div>
        </div>

        <div class="provider-grid">
          <article
            v-for="p in (providers || [])"
            :key="p.provider_key"
            class="provider-card"
            :class="{ 'is-selected': selectedProvider === p.provider_key }"
          >
            <div class="provider-top">
              <h3>{{ p.name }}</h3>
              <span class="key-stamp" :data-source="p.active_key_source">{{ p.active_key_source }}</span>
            </div>
            <p class="provider-url">{{ p.base_url || 'Default cloud endpoint' }}</p>
            <div class="provider-actions">
              <button type="button" class="inline-action" @click="selectedProvider = p.provider_key">Configure</button>
              <button v-if="p.is_user_override" type="button" class="danger-action" @click="handleClearProviderKey(p.provider_key)">Revert to default</button>
            </div>
          </article>
        </div>

        <section class="settings-sheet">
          <div class="sheet-heading">
            <div>
              <h3>Configure {{ selectedProvider }}</h3>
            </div>
          </div>
          <p v-if="providerFeedback" class="feedback" :data-state="providerFeedbackTone" :role="providerFeedbackTone === 'error' ? 'alert' : 'status'">
            {{ providerFeedback }}
          </p>
          <div class="field-grid">
            <div class="field">
              <label class="field-label" for="provider-api-key">API key</label>
              <input id="provider-api-key" v-model="providerApiKey" type="password" placeholder="Enter key (leave blank to keep current)" class="text-input">
            </div>
            <div class="field">
              <label class="field-label" for="provider-base-url">Base URL (optional)</label>
              <input id="provider-base-url" v-model="providerBaseUrl" type="url" placeholder="https://api.openai.com/v1" class="text-input">
            </div>
          </div>
          <div class="sheet-actions">
            <button type="button" class="primary-action" :disabled="isSavingProvider" @click="handleSaveProviderKey">
              {{ isSavingProvider ? 'Saving…' : 'Save credentials' }}
            </button>
          </div>
        </section>
      </div>
    </div>

    <div v-if="activeTab === 'routing'" class="settings-panel">
      <div class="settings-stack">
        <div class="panel-heading with-action">
          <div>
            <h2>Model routing</h2>
            <p>Choose which model handles each kind of task.</p>
          </div>
          <button type="button" class="primary-action" :disabled="isSavingMatrix" @click="handleSaveRoutingMatrix">
            {{ isSavingMatrix ? 'Saving…' : 'Save routing' }}
          </button>
        </div>

        <p v-if="matrixFeedback" class="feedback" :data-state="matrixFeedbackTone" :role="matrixFeedbackTone === 'error' ? 'alert' : 'status'">
          {{ matrixFeedback }}
        </p>

        <div class="routing-list">
          <div v-for="(slot, index) in [
            { id: 'extraction', label: 'CV and document reading', desc: 'Reads uploaded resumes and job descriptions' },
            { id: 'research', label: 'Company research', desc: 'Gathers public facts, sources, and architecture notes' },
            { id: 'matching', label: 'Role fit', desc: 'Compares your experience with the role' },
            { id: 'qa', label: 'Lessons and questions', desc: 'Writes lessons and interview questions' },
            { id: 'reasoning', label: 'Workflow checks', desc: 'Checks the workflow logic and results' },
          ]" :key="slot.id" class="routing-sheet">
            <div class="routing-head">
              <span class="routing-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
              <div>
                <h3>{{ slot.label }}</h3>
                <p>{{ slot.desc }}</p>
              </div>
            </div>
            <div v-if="matrixState[slot.id]" class="routing-fields">
              <div class="field-group">
                <span class="field-label">Primary model</span>
                <div class="routing-pair">
                  <input
                    v-model="matrixState[slot.id].primary.provider_key"
                    type="text"
                    placeholder="Provider"
                    class="text-input is-mono"
                    aria-label="Primary provider"
                  >
                  <input
                    v-model="matrixState[slot.id].primary.model"
                    type="text"
                    placeholder="Model ID"
                    class="text-input is-mono"
                    aria-label="Primary model ID"
                  >
                </div>
              </div>
              <div class="field-group">
                <span class="field-label">Fallback model (optional)</span>
                <div v-if="matrixState[slot.id].fallback" class="routing-pair">
                  <input
                    v-model="matrixState[slot.id].fallback!.provider_key"
                    type="text"
                    placeholder="Provider"
                    class="text-input is-mono"
                    aria-label="Fallback provider"
                  >
                  <input
                    v-model="matrixState[slot.id].fallback!.model"
                    type="text"
                    placeholder="Fallback model ID"
                    class="text-input is-mono"
                    aria-label="Fallback model ID"
                  >
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Security & 2FA Tab -->
    <div v-if="activeTab === 'security'" class="settings-panel">
      <!-- Connected Accounts (OAuth / OIDC) -->
      <div class="settings-sheet">
        <div class="sheet-heading">
          <h2>{{ $t('oauth.connectedAccounts') }}</h2>
          <p>{{ $t('oauth.connectedAccountsDesc') }}</p>
        </div>

        <p v-if="oauthFeedback" class="feedback" data-state="ok" role="status">
          {{ oauthFeedback }}
        </p>

        <p v-if="oauthError" class="feedback" data-state="error" role="alert">
          {{ oauthError }}
        </p>

        <div v-if="publicOAuthProviders && publicOAuthProviders.length > 0" class="space-y-3">
          <div
            v-for="prov in publicOAuthProviders"
            :key="prov.provider_key"
            class="oauth-row"
          >
            <div class="flex items-center gap-3">
              <div class="oauth-icon">
                <svg v-if="prov.provider_type === 'google'" class="w-4 h-4" viewBox="0 0 24 24">
                  <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                  <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                  <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"/>
                  <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"/>
                </svg>
                <svg v-else-if="prov.provider_type === 'github'" class="w-4 h-4 fill-current text-text-primary" viewBox="0 0 24 24">
                  <path fill-rule="evenodd" clip-rule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"/>
                </svg>
                <svg v-else-if="prov.provider_type === 'facebook'" class="w-4 h-4 fill-[#1877F2]" viewBox="0 0 24 24">
                  <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
                </svg>
                <svg v-else class="w-4 h-4 text-text-muted stroke-current fill-none" viewBox="0 0 24 24" stroke-width="2">
                  <rect width="18" height="11" x="3" y="11" rx="2" ry="2"/>
                  <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                </svg>
              </div>

              <div>
                <div class="flex items-center gap-2">
                  <span class="oauth-name">{{ prov.name }}</span>
                  <span
                    v-if="getLinkedIdentity(prov.provider_key)"
                    class="connected-stamp"
                  >
                    {{ $t('oauth.connected') }}
                  </span>
                </div>
                <p v-if="getLinkedIdentity(prov.provider_key)?.email" class="oauth-email">
                  {{ getLinkedIdentity(prov.provider_key)?.email }}
                </p>
              </div>
            </div>

            <div>
              <button
                v-if="getLinkedIdentity(prov.provider_key)"
                type="button"
                @click="handleUnlinkOAuth(getLinkedIdentity(prov.provider_key)!)"
                :disabled="isUnlinkingProvider === prov.provider_key"
                class="danger-outline-action"
              >
                {{ isUnlinkingProvider === prov.provider_key ? 'Disconnecting...' : $t('oauth.disconnect') }}
              </button>
              <button
                v-else
                type="button"
                @click="handleLinkOAuth(prov.provider_key)"
                :disabled="isLinkingProvider === prov.provider_key"
                class="primary-action"
              >
                {{ isLinkingProvider === prov.provider_key ? 'Connecting...' : $t('oauth.connect') }}
              </button>
            </div>
          </div>
        </div>
        <p v-else class="empty-inline">
          {{ $t('oauth.noProvidersConfigured') }}
        </p>
      </div>

      <!-- Two-Factor Authentication (TOTP) -->
      <div class="settings-sheet">
        <h2>Two-Factor Authentication (TOTP)</h2>
        <p>
          Use an authenticator app or a hardware key to protect your account.
        </p>

        <p v-if="twoFaError" class="feedback" data-state="error" role="alert">
          {{ twoFaError }}
        </p>

        <div v-if="user?.totp_enabled" class="totp-state">
          <div class="flex items-center justify-between">
            <span class="totp-active">Two-factor authentication is on.</span>
            <button
              v-if="!isDisabling2fa"
              type="button"
              @click="isDisabling2fa = true"
              class="danger-action"
            >
              Disable 2FA
            </button>
          </div>
          <div v-if="isDisabling2fa" class="pt-3 border-t border-[var(--border-hairline)] space-y-2">
            <p class="text-xs text-[var(--ink-muted)]">{{ $t('oauth.disable2fa.description') }}</p>
            <div class="disable-row">
              <input
                v-model="totpDisableCode"
                type="text"
                maxlength="8"
                :placeholder="$t('oauth.disable2fa.codePlaceholder')"
                class="text-input is-mono"
              />
              <button
                type="button"
                @click="handleDisable2fa"
                :disabled="isSubmittingDisable"
                class="danger-action"
              >
                {{ isSubmittingDisable ? 'Disabling...' : $t('oauth.disable2fa.confirmButton') }}
              </button>
              <button
                type="button"
                @click="isDisabling2fa = false; totpDisableCode = ''; twoFaError = ''"
                class="text-action"
              >
                {{ $t('oauth.disable2fa.cancelButton') }}
              </button>
            </div>
          </div>
        </div>

        <div v-else-if="totpSetupData" class="totp-state">
          <div class="field-label">Scan QR code with your authenticator app</div>
          <img
            :src="totpSetupData.qr_code_data_url"
            alt="Authenticator app QR code"
            class="qr-code"
          />
          <div class="totp-verify">
            <input
              v-model="totpCodeInput"
              type="text"
              placeholder="6-digit code"
              class="text-input is-mono"
              aria-label="6-digit verification code"
            />
            <button
              type="button"
              @click="handleVerify2fa"
              class="primary-action"
            >
              Verify &amp; Enable
            </button>
          </div>
        </div>

        <div v-else>
          <button
            type="button"
            @click="handleStart2faSetup"
            class="primary-action"
          >
            Configure 2FA
          </button>
        </div>
      </div>
    </div>

    <div v-if="activeTab === 'usage'" class="settings-panel">
      <div class="settings-sheet usage-sheet">
        <TokenUsageView />
      </div>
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
.settings-layout { display: grid; grid-template-columns: 14rem minmax(0, 1fr); gap: 1.25rem; align-items: start; }
.settings-index {
  position: sticky;
  top: 1.25rem;
  display: grid;
  gap: 0.5rem;
  padding: 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.index-label { margin: 0; color: var(--ink-muted); font: 600 0.65rem/1.3 var(--font-mono); letter-spacing: 0.05em; text-transform: uppercase; }
.index-list { display: grid; gap: 0.15rem; border-top: 1px solid var(--border-hairline); padding-top: 0.35rem; }
.index-tab {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  min-height: 2.55rem;
  padding: 0.45rem 0.55rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  text-align: left;
  font-size: 0.8125rem;
  line-height: 1.35;
  cursor: pointer;
}
.index-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.index-tab.is-active { background: var(--bg-active); color: var(--accent-teal); font-weight: 600; }
.index-number { color: var(--ink-muted); font: 600 0.6875rem/1.3 var(--font-mono); }
.index-tab.is-active .index-number { color: var(--accent-teal); }
.settings-main { min-width: 0; }
.settings-panel { display: grid; gap: 1rem; }
.settings-stack { display: grid; gap: 1rem; }
.panel-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 0.75rem;
}
.panel-heading.with-action { align-items: center; }
.panel-heading h2 { font-size: 1.05rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); }
.panel-heading p { margin-top: 0.2rem; color: var(--ink-muted); font-size: 0.8125rem; line-height: 1.5; }
.settings-sheet {
  display: grid;
  gap: 0.8rem;
  padding: 1rem 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.sheet-heading { display: grid; gap: 0.2rem; padding-bottom: 0.55rem; border-bottom: 1px solid var(--border-hairline); }
.sheet-heading h2,
.settings-sheet > h2 { font-size: 1rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); }
.sheet-heading h3 { font-size: 0.9375rem; line-height: 1.3; font-weight: 600; color: var(--ink-primary); }
.settings-sheet > p,
.sheet-heading p { margin: 0; color: var(--ink-secondary); font-size: 0.8125rem; line-height: 1.55; }
.settings-sheet ol { margin: 0; padding-left: 1.35rem; display: grid; gap: 0.45rem; color: var(--ink-secondary); font-size: 0.8125rem; line-height: 1.55; }
.settings-sheet li { padding-left: 0.15rem; }
.settings-sheet strong,
.settings-sheet .font-medium { color: var(--ink-primary); font-weight: 600; }
.settings-sheet code {
  padding: 0.1rem 0.35rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--accent-teal);
  font: 500 0.75rem/1.4 var(--font-mono);
  overflow-wrap: anywhere;
}
.provider-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(13.5rem, 1fr)); gap: 0.65rem; }
.provider-card {
  display: grid;
  gap: 0.5rem;
  padding: 0.75rem 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  transition: border-color 0.15s ease, background 0.15s ease;
}
.provider-card:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.provider-card.is-selected { border-color: var(--accent-teal); background: var(--accent-teal-dim); }
.provider-top { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; }
.provider-top h3 { font: 650 0.75rem/1.3 var(--font-mono); letter-spacing: 0.03em; text-transform: uppercase; color: var(--ink-primary); overflow-wrap: anywhere; }
.key-stamp {
  flex: none;
  padding: 0.1rem 0.35rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.625rem/1.4 var(--font-mono);
  text-transform: uppercase;
}
.key-stamp[data-source="user"] { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.provider-url { margin: 0; color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.provider-actions { display: flex; align-items: center; justify-content: space-between; gap: 0.5rem; padding-top: 0.45rem; border-top: 1px solid var(--border-hairline); flex-wrap: wrap; }
.inline-action {
  min-height: 1.9rem;
  padding: 0.1rem 0;
  border: 0;
  background: transparent;
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.danger-action {
  min-height: 2.2rem;
  padding: 0.3rem 0.65rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.danger-action:hover:not(:disabled) { filter: brightness(1.08); }
.danger-action:disabled { opacity: 0.5; cursor: not-allowed; }
.danger-outline-action {
  min-height: 2.2rem;
  padding: 0.3rem 0.65rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--accent-coral);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.danger-outline-action:hover:not(:disabled) { background: var(--accent-coral-dim); }
.danger-outline-action:disabled { opacity: 0.5; cursor: not-allowed; }
.text-action {
  min-height: 2.1rem;
  padding: 0.2rem 0.1rem;
  border: 0;
  background: transparent;
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.primary-action {
  min-height: 2.4rem;
  padding: 0.45rem 0.85rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.78rem;
  font-weight: 650;
  cursor: pointer;
  justify-self: start;
}
.primary-action:hover:not(:disabled) { filter: brightness(1.06); }
.primary-action:disabled { opacity: 0.45; cursor: not-allowed; }
.sheet-actions { display: flex; justify-content: flex-end; }
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.8rem; }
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
.routing-list { display: grid; gap: 0.65rem; }
.routing-sheet {
  display: grid;
  gap: 0.65rem;
  padding: 0.8rem 0.9rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.routing-head { display: grid; grid-template-columns: 2rem minmax(0, 1fr); gap: 0.5rem; align-items: start; }
.routing-index { color: var(--accent-teal); font: 600 0.72rem/1.5 var(--font-mono); }
.routing-head h3 { font-size: 0.8125rem; line-height: 1.35; font-weight: 600; text-transform: uppercase; letter-spacing: 0.02em; color: var(--ink-primary); }
.routing-head p { margin: 0; color: var(--ink-muted); font-size: 0.78rem; line-height: 1.45; }
.routing-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.7rem; padding-top: 0.6rem; border-top: 1px solid var(--border-hairline); }
.field-group { display: grid; gap: 0.28rem; min-width: 0; }
.routing-pair { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.45rem; }
.oauth-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}
.oauth-row:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.oauth-icon {
  display: grid;
  place-items: center;
  flex: none;
  width: 2.1rem;
  height: 2.1rem;
  border: 1px solid var(--border-hairline);
  border-radius: 50%;
  background: var(--bg-panel);
  color: var(--ink-primary);
}
.oauth-icon svg { width: 1rem; height: 1rem; }
.oauth-name { font-size: 0.8125rem; font-weight: 600; color: var(--ink-primary); }
.connected-stamp {
  padding: 0.1rem 0.35rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-xs);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  font: 600 0.625rem/1.4 var(--font-mono);
  text-transform: uppercase;
}
.oauth-email { margin: 0.1rem 0 0; color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); overflow-wrap: anywhere; }
.totp-state {
  display: grid;
  gap: 0.65rem;
  padding: 0.75rem 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}
.totp-active { color: var(--accent-teal); font-size: 0.8rem; font-weight: 600; }
.totp-verify { display: flex; align-items: center; gap: 0.55rem; flex-wrap: wrap; }
.totp-verify .text-input { max-width: 10.5rem; }
.disable-row { display: flex; align-items: center; gap: 0.55rem; flex-wrap: wrap; }
.disable-row .text-input { max-width: 10.5rem; }
.qr-code { width: 10rem; height: 10rem; padding: 0.45rem; background: #fff; border: 1px solid var(--border-hairline); border-radius: var(--radius-sm); }
.usage-sheet { padding: 1.05rem; }
.empty-inline {
  margin: 0;
  padding: 0.6rem 0.75rem;
  border: 1px dashed var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font-size: 0.8rem;
}
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@media (max-width: 900px) {
  .settings-layout { grid-template-columns: minmax(0, 1fr); }
  .settings-index { position: static; }
  .index-list { display: flex; overflow-x: auto; border-top: 0; border-bottom: 1px solid var(--border-hairline); padding-top: 0; padding-bottom: 0.25rem; }
  .index-tab { flex: none; min-height: 2.6rem; white-space: nowrap; }
  .index-number { display: none; }
}
@media (max-width: 620px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .field-grid, .routing-fields { grid-template-columns: minmax(0, 1fr); }
  .index-tab { min-height: 44px; }
  .primary-action, .danger-action, .danger-outline-action, .text-input, .text-action { min-height: 44px; }
  .oauth-row { align-items: flex-start; flex-direction: column; }
  .oauth-row > div:last-child { width: 100%; }
  .danger-outline-action, .primary-action { width: 100%; }
  .sheet-actions { justify-content: stretch; }
  .sheet-actions .primary-action { width: 100%; }
}
</style>
