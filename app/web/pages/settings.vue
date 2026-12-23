<script setup lang="ts">
import { ref, watch, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  KeyRound,
  SlidersHorizontal,
  ShieldCheck,
  Coins,
  Puzzle,
  Globe,
  Compass,
  Eye,
  EyeOff,
  RotateCcw,
} from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'
import { useApiClient } from '~/services/api.client'
import type { OAuthIdentityDto, TotpSetupResponse } from '~/features/auth/models/auth.model'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import TokenUsageView from '~/components/usage/TokenUsageView.vue'
import AppButton from '~/components/ui/AppButton.vue'

definePageMeta({
  layout: 'settings',
})

const { t, te } = useI18n()
const route = useRoute()
const router = useRouter()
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

type SettingsTab = 'providers' | 'routing' | 'security' | 'usage' | 'extension'

const tabs: Array<{ id: SettingsTab; label: string; icon: typeof KeyRound }> = [
  { id: 'providers', label: 'Provider credentials', icon: KeyRound },
  { id: 'routing', label: 'Model routing', icon: SlidersHorizontal },
  { id: 'security', label: 'Security & 2FA', icon: ShieldCheck },
  { id: 'usage', label: 'Token usage', icon: Coins },
  { id: 'extension', label: 'Browser extension', icon: Puzzle },
]

const validTabs: SettingsTab[] = ['providers', 'routing', 'security', 'usage', 'extension']
const activeTab = ref<SettingsTab>('providers')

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

const selectTab = (tab: SettingsTab) => {
  activeTab.value = tab
  router.replace({ query: { ...route.query, tab } })
}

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

const editingProviderKey = ref<string | null>(null)
const providerApiKey = ref<string>('')
const providerBaseUrl = ref<string>('')
const showProviderKey = ref<boolean>(false)
const isSavingProvider = ref<boolean>(false)
const providerFeedback = ref<string>('')
const providerFeedbackTone = ref<'ok' | 'error'>('ok')

const openProviderEditor = (p: CombinedProvider) => {
  if (editingProviderKey.value === p.provider_key) {
    editingProviderKey.value = null
    return
  }
  editingProviderKey.value = p.provider_key
  providerApiKey.value = ''
  providerBaseUrl.value = p.base_url || ''
  showProviderKey.value = false
  providerFeedback.value = ''
}

const closeProviderEditor = () => {
  editingProviderKey.value = null
  providerApiKey.value = ''
  providerBaseUrl.value = ''
  showProviderKey.value = false
}

interface ModelSlot {
  provider_key: string
  model: string
  temperature?: number
}
interface SlotConfig {
  primary: ModelSlot
  fallback?: ModelSlot
}

const ROUTING_SLOTS = [
  { id: 'extraction', label: 'CV and document reading', desc: 'Reads uploaded resumes and job descriptions' },
  { id: 'research', label: 'Company research', desc: 'Gathers public facts, sources, and architecture notes' },
  { id: 'matching', label: 'Role fit', desc: 'Compares your experience with the role' },
  { id: 'qa', label: 'Lessons and questions', desc: 'Writes lessons and interview questions' },
  { id: 'reasoning', label: 'Workflow checks', desc: 'Checks the workflow logic and results' },
] as const

const DEFAULT_MODEL_TEMPERATURE = 0.2

const createDefaultMatrix = (): Record<string, SlotConfig> => {
  const base: Record<string, SlotConfig> = {}
  for (const s of ROUTING_SLOTS) {
    base[s.id] = {
      primary: { provider_key: '', model: '', temperature: DEFAULT_MODEL_TEMPERATURE },
      fallback: { provider_key: '', model: '', temperature: DEFAULT_MODEL_TEMPERATURE },
    }
  }
  return base
}

const { data: routingMatrix, pending: pendingRouting, error: routingError, refresh: refreshRouting } = await useAsyncData('user-routing', async () => {
  const res = await request<{ slots?: Record<string, SlotConfig> } | Record<string, SlotConfig>>('/api/v1/settings/llm/routing')
  if (res && 'slots' in res && res.slots && typeof res.slots === 'object') {
    return res.slots as Record<string, SlotConfig>
  }
  return (res || {}) as Record<string, SlotConfig>
})

const matrixState = ref<Record<string, SlotConfig>>(createDefaultMatrix())
const fallbackEnabled = ref<Record<string, boolean>>({})
const discoveredModels = ref<Record<string, string[]>>({})
const customModelMode = ref<Record<string, boolean>>({})
const isSavingMatrix = ref(false)
const matrixFeedback = ref('')
const matrixFeedbackTone = ref<'ok' | 'error'>('ok')

const enabledProviders = computed(() =>
  (providers.value || []).filter((p) => p.is_enabled)
)

const getProviderMeta = (providerKey: string) =>
  (providers.value || []).find((p) => p.provider_key === providerKey)

const getModelsForProvider = (providerKey: string): string[] => {
  if (!providerKey) return []
  const meta = getProviderMeta(providerKey)
  const fromAllowed = meta?.allowed_models || []
  const fromDiscovered = discoveredModels.value[providerKey] || []
  return Array.from(new Set([...fromAllowed, ...fromDiscovered])).filter(Boolean)
}

const discoverProviderModels = async (providerKey: string) => {
  if (!providerKey || discoveredModels.value[providerKey]?.length) return
  try {
    const meta = getProviderMeta(providerKey)
    const res = await request<{ data?: Array<{ id?: string }> }>('/api/v1/settings/llm/models', {
      method: 'POST',
      body: {
        provider_key: providerKey,
        base_url: meta?.base_url || undefined,
      },
    })
    const ids = (res?.data || [])
      .map((m) => m.id)
      .filter((id): id is string => Boolean(id))
    if (ids.length) {
      discoveredModels.value = { ...discoveredModels.value, [providerKey]: ids }
    }
  } catch {
    // keep allowed_models / custom input
  }
}

const handleProviderChange = async (slotId: string, role: 'primary' | 'fallback', providerKey: string) => {
  const target = role === 'primary' ? matrixState.value[slotId].primary : matrixState.value[slotId].fallback!
  target.provider_key = providerKey
  target.model = ''
  customModelMode.value[`${slotId}:${role}`] = false
  await discoverProviderModels(providerKey)
  const models = getModelsForProvider(providerKey)
  if (models.length && !target.model) {
    target.model = models[0]
  }
}

const handleModelSelectChange = (slotId: string, role: 'primary' | 'fallback', val: string) => {
  const target = role === 'primary' ? matrixState.value[slotId].primary : matrixState.value[slotId].fallback!
  if (val === '__custom__') {
    customModelMode.value[`${slotId}:${role}`] = true
    target.model = ''
  } else {
    customModelMode.value[`${slotId}:${role}`] = false
    target.model = val
  }
}

const toggleFallback = (slotId: string) => {
  const next = !fallbackEnabled.value[slotId]
  fallbackEnabled.value[slotId] = next
  if (!next && matrixState.value[slotId].fallback) {
    matrixState.value[slotId].fallback = { provider_key: '', model: '', temperature: DEFAULT_MODEL_TEMPERATURE }
  }
}

const applyFirstSlotToAll = () => {
  const source = matrixState.value[ROUTING_SLOTS[0].id]
  if (!source?.primary.provider_key && !source?.primary.model) return
  for (const s of ROUTING_SLOTS.slice(1)) {
    matrixState.value[s.id].primary = { ...source.primary }
    if (fallbackEnabled.value[ROUTING_SLOTS[0].id] && source.fallback) {
      fallbackEnabled.value[s.id] = true
      matrixState.value[s.id].fallback = { ...source.fallback }
    }
  }
}

watch(
  routingMatrix,
  async (val) => {
    const next = createDefaultMatrix()
    const nextFallback: Record<string, boolean> = {}
    const providersToFetch = new Set<string>()
    if (val) {
      for (const [key, cfg] of Object.entries(val)) {
        const hasFallback = Boolean(cfg?.fallback?.provider_key || cfg?.fallback?.model)
        nextFallback[key] = hasFallback
        if (cfg?.primary?.provider_key) providersToFetch.add(cfg.primary.provider_key)
        if (cfg?.fallback?.provider_key) providersToFetch.add(cfg.fallback.provider_key)
        next[key] = {
          primary: {
            provider_key: cfg?.primary?.provider_key || '',
            model: cfg?.primary?.model || '',
            temperature: cfg?.primary?.temperature ?? DEFAULT_MODEL_TEMPERATURE,
          },
          fallback: {
            provider_key: cfg?.fallback?.provider_key || '',
            model: cfg?.fallback?.model || '',
            temperature: cfg?.fallback?.temperature ?? DEFAULT_MODEL_TEMPERATURE,
          },
        }
      }
    }
    matrixState.value = next
    fallbackEnabled.value = nextFallback
    await Promise.all([...providersToFetch].map((pk) => discoverProviderModels(pk)))
    const nextCustom: Record<string, boolean> = {}
    for (const [key, cfg] of Object.entries(next)) {
      if (
        cfg.primary.provider_key &&
        cfg.primary.model &&
        !getModelsForProvider(cfg.primary.provider_key).includes(cfg.primary.model)
      ) {
        nextCustom[`${key}:primary`] = true
      }
      if (
        cfg.fallback?.provider_key &&
        cfg.fallback?.model &&
        !getModelsForProvider(cfg.fallback.provider_key).includes(cfg.fallback.model)
      ) {
        nextCustom[`${key}:fallback`] = true
      }
    }
    customModelMode.value = nextCustom
  },
  { immediate: true }
)

const handleSaveProviderKey = async (providerKey: string) => {
  if (!providerApiKey.value.trim() && !providerBaseUrl.value.trim()) return
  isSavingProvider.value = true
  providerFeedback.value = ''
  try {
    await request('/api/v1/settings/llm/providers', {
      method: 'PUT',
      body: {
        provider_key: providerKey,
        api_key: providerApiKey.value.trim() ? providerApiKey.value : undefined,
        base_url: providerBaseUrl.value.trim() || undefined,
      },
    })
    providerApiKey.value = ''
    showProviderKey.value = false
    editingProviderKey.value = null
    providerFeedback.value = `Saved credentials for ${providerKey}.`
    providerFeedbackTone.value = 'ok'
    await refreshProviders()
  } catch (err: any) {
    providerFeedback.value = err?.data?.error?.message || err?.message || 'Failed to save configuration.'
    providerFeedbackTone.value = 'error'
  } finally {
    isSavingProvider.value = false
  }
}

const handleClearProviderKey = async (providerKey: string) => {
  try {
    await request(`/api/v1/settings/llm/providers/${encodeURIComponent(providerKey)}`, {
      method: 'DELETE',
    })
    await refreshProviders()
  } catch {
    providerFeedback.value = 'Failed to revert provider to platform default.'
    providerFeedbackTone.value = 'error'
  }
}

const resolveValidatedTemperature = (raw: unknown, label: string): number => {
  if (raw === undefined || raw === null || raw === '') {
    return DEFAULT_MODEL_TEMPERATURE
  }
  const num = typeof raw === 'number' ? raw : Number(raw)
  if (!Number.isFinite(num)) {
    return DEFAULT_MODEL_TEMPERATURE
  }
  if (num < 0 || num > 2) {
    throw new Error(`Temperature for ${label} must be between 0 and 2.`)
  }
  return num
}

const handleSaveRoutingMatrix = async () => {
  isSavingMatrix.value = true
  matrixFeedback.value = ''
  try {
    const payloadSlots: Record<string, SlotConfig> = {}
    for (const [key, cfg] of Object.entries(matrixState.value)) {
      if (!cfg.primary.provider_key.trim() && !cfg.primary.model.trim()) continue
      const slotLabel = ROUTING_SLOTS.find((s) => s.id === key)?.label || key
      const primaryTemp = resolveValidatedTemperature(cfg.primary.temperature, `${slotLabel} (primary)`)
      cfg.primary.temperature = primaryTemp
      const entry: SlotConfig = {
        primary: {
          provider_key: cfg.primary.provider_key.trim(),
          model: cfg.primary.model.trim(),
          temperature: primaryTemp,
        },
      }
      if (cfg.fallback && (cfg.fallback.provider_key.trim() || cfg.fallback.model.trim())) {
        const fallbackTemp = resolveValidatedTemperature(cfg.fallback.temperature, `${slotLabel} (fallback)`)
        cfg.fallback.temperature = fallbackTemp
        entry.fallback = {
          provider_key: cfg.fallback.provider_key.trim(),
          model: cfg.fallback.model.trim(),
          temperature: fallbackTemp,
        }
      }
      payloadSlots[key] = entry
    }
    await request('/api/v1/settings/llm/routing', {
      method: 'PUT',
      body: {
        slots: payloadSlots,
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

const totpSetupData = ref<TotpSetupResponse | null>(null)
const totpCodeInput = ref<string>('')
const twoFaError = ref<string>('')
const isDisabling2fa = ref(false)
const totpDisableCode = ref('')
const isSubmittingDisable = ref(false)

const handleStart2faSetup = async () => {
  twoFaError.value = ''
  try {
    totpSetupData.value = await setup2fa()
  } catch {
    twoFaError.value = 'Failed to generate 2FA setup secret.'
  }
}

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

const getLinkedIdentity = (providerKey: string): OAuthIdentityDto | undefined => {
  return (linkedOAuthAccounts.value || []).find(
    (a) => a.provider_key.toLowerCase() === providerKey.toLowerCase()
  )
}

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
  <div class="settings-page">
    <div class="settings-content">
      <div v-if="activeTab === 'providers'" class="tab-panel">
        <div class="section-head">
          <div>
            <h2>Provider credentials</h2>
            <p>Personal API keys override shared platform keys. Expand any provider to add or update credentials.</p>
          </div>
        </div>

        <p
          v-if="providerFeedback"
          class="feedback"
          :data-state="providerFeedbackTone"
          :role="providerFeedbackTone === 'error' ? 'alert' : 'status'"
        >
          {{ providerFeedback }}
        </p>

        <div class="provider-list">
          <div
            v-for="p in (providers || [])"
            :key="p.provider_key"
            class="provider-row"
            :class="{ 'is-expanded': editingProviderKey === p.provider_key }"
          >
            <div class="provider-row-main">
              <div class="provider-row-info">
                <div class="provider-row-title">
                  <span class="provider-title">{{ p.name }}</span>
                  <span class="key-stamp" :data-source="p.active_key_source">
                    {{
                      p.active_key_source === 'user'
                        ? 'Personal key'
                        : p.active_key_source === 'system'
                          ? 'Platform key'
                          : 'No key'
                    }}
                  </span>
                </div>
                <p class="provider-url">{{ p.base_url || 'Default cloud endpoint' }}</p>
              </div>

              <div class="provider-row-actions">
                <AppButton
                  v-if="p.is_user_override"
                  variant="ghost"
                  size="xs"
                  @click="handleClearProviderKey(p.provider_key)"
                >
                  <RotateCcw class="ext-btn-icon" aria-hidden="true" />
                  <span>Revert</span>
                </AppButton>

                <AppButton
                  :variant="editingProviderKey === p.provider_key ? 'outline' : 'primary'"
                  size="xs"
                  @click="openProviderEditor(p)"
                >
                  {{ editingProviderKey === p.provider_key ? 'Close' : (p.is_user_override ? 'Update key' : 'Configure') }}
                </AppButton>
              </div>
            </div>

            <div v-if="editingProviderKey === p.provider_key" class="provider-drawer">
              <div class="field-grid">
                <div class="field">
                  <label class="field-label" :for="`provider-key-${p.provider_key}`">API key</label>
                  <div class="secret-input-wrap">
                    <input
                      :id="`provider-key-${p.provider_key}`"
                      v-model="providerApiKey"
                      :type="showProviderKey ? 'text' : 'password'"
                      placeholder="Enter new key (leave blank to keep current)"
                      class="text-input is-mono"
                    />
                    <button
                      type="button"
                      class="secret-toggle"
                      :aria-label="showProviderKey ? 'Hide API key' : 'Show API key'"
                      @click="showProviderKey = !showProviderKey"
                    >
                      <EyeOff v-if="showProviderKey" class="ext-btn-icon" aria-hidden="true" />
                      <Eye v-else class="ext-btn-icon" aria-hidden="true" />
                    </button>
                  </div>
                </div>

                <div class="field">
                  <label class="field-label" :for="`provider-url-${p.provider_key}`">Base URL (optional)</label>
                  <input
                    :id="`provider-url-${p.provider_key}`"
                    v-model="providerBaseUrl"
                    type="url"
                    placeholder="https://api.openai.com/v1"
                    class="text-input is-mono"
                  />
                </div>
              </div>

              <div class="drawer-actions">
                <AppButton variant="ghost" size="sm" @click="closeProviderEditor">
                  Cancel
                </AppButton>
                <AppButton
                  variant="primary"
                  size="sm"
                  :disabled="isSavingProvider || (!providerApiKey.trim() && !providerBaseUrl.trim())"
                  :loading="isSavingProvider"
                  @click="handleSaveProviderKey(p.provider_key)"
                >
                  {{ isSavingProvider ? 'Saving…' : 'Save credentials' }}
                </AppButton>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="activeTab === 'routing'" class="tab-panel">
        <div class="section-head with-action">
          <div>
            <h2>Model routing</h2>
            <p>Select a provider and model for each intelligence task, with an optional fallback.</p>
          </div>
          <div class="routing-head-actions">
            <AppButton variant="outline" size="sm" @click="applyFirstSlotToAll">
              Apply first to all
            </AppButton>
            <AppButton
              variant="primary"
              size="sm"
              :disabled="isSavingMatrix"
              :loading="isSavingMatrix"
              @click="handleSaveRoutingMatrix"
            >
              {{ isSavingMatrix ? 'Saving…' : 'Save routing' }}
            </AppButton>
          </div>
        </div>

        <p
          v-if="matrixFeedback"
          class="feedback"
          :data-state="matrixFeedbackTone"
          :role="matrixFeedbackTone === 'error' ? 'alert' : 'status'"
        >
          {{ matrixFeedback }}
        </p>

        <p v-if="routingError" class="feedback" data-state="error" role="alert">
          Failed to load current routing configuration. You can still configure slots below.
        </p>

        <div class="routing-list">
          <div
            v-for="slot in ROUTING_SLOTS"
            :key="slot.id"
            class="routing-card"
          >
            <div class="routing-card-top">
              <div class="routing-info">
                <h3>{{ slot.label }}</h3>
                <p>{{ slot.desc }}</p>
              </div>
              <button
                type="button"
                class="fallback-toggle-btn"
                @click="toggleFallback(slot.id)"
              >
                {{ fallbackEnabled[slot.id] ? 'Remove fallback' : '+ Add fallback' }}
              </button>
            </div>

            <div class="routing-slot-grid">
              <div class="routing-tier">
                <div class="tier-head">
                  <span class="field-label">Primary model</span>
                  <span
                    v-if="matrixState[slot.id].primary.provider_key"
                    class="key-stamp"
                    :data-source="getProviderMeta(matrixState[slot.id].primary.provider_key)?.active_key_source || 'none'"
                  >
                    {{ getProviderMeta(matrixState[slot.id].primary.provider_key)?.active_key_source || 'custom' }} key
                  </span>
                </div>

                <div class="routing-pair">
                  <select
                    :value="matrixState[slot.id].primary.provider_key"
                    class="text-input"
                    aria-label="Primary provider"
                    :disabled="pendingRouting"
                    @change="handleProviderChange(slot.id, 'primary', ($event.target as HTMLSelectElement).value)"
                  >
                    <option value="">Select provider…</option>
                    <option
                      v-for="p in enabledProviders"
                      :key="p.provider_key"
                      :value="p.provider_key"
                    >
                      {{ p.name }} ({{ p.active_key_source }})
                    </option>
                  </select>

                  <select
                    v-if="!customModelMode[`${slot.id}:primary`] && getModelsForProvider(matrixState[slot.id].primary.provider_key).length > 0"
                    :value="getModelsForProvider(matrixState[slot.id].primary.provider_key).includes(matrixState[slot.id].primary.model) ? matrixState[slot.id].primary.model : (matrixState[slot.id].primary.model ? '__custom__' : '')"
                    class="text-input is-mono"
                    aria-label="Primary model ID"
                    :disabled="pendingRouting || !matrixState[slot.id].primary.provider_key"
                    @change="handleModelSelectChange(slot.id, 'primary', ($event.target as HTMLSelectElement).value)"
                  >
                    <option value="">Select model…</option>
                    <option
                      v-for="m in getModelsForProvider(matrixState[slot.id].primary.provider_key)"
                      :key="m"
                      :value="m"
                    >
                      {{ m }}
                    </option>
                    <option value="__custom__">Custom model ID…</option>
                  </select>

                  <div v-else class="custom-model-wrap">
                    <input
                      v-model="matrixState[slot.id].primary.model"
                      type="text"
                      placeholder="Enter model ID (e.g. gpt-4o)"
                      class="text-input is-mono"
                      aria-label="Primary model ID"
                      :disabled="pendingRouting"
                    />
                    <button
                      v-if="getModelsForProvider(matrixState[slot.id].primary.provider_key).length > 0"
                      type="button"
                      class="btn-link-muted"
                      title="Choose from model list"
                      @click="customModelMode[`${slot.id}:primary`] = false"
                    >
                      List
                    </button>
                  </div>

                  <input
                    v-model.number="matrixState[slot.id].primary.temperature"
                    type="number"
                    min="0"
                    max="2"
                    step="0.1"
                    placeholder="0.2"
                    class="text-input is-mono"
                    aria-label="Primary temperature"
                    title="Temperature (0.0 - 2.0, default 0.2)"
                    :disabled="pendingRouting"
                  />
                </div>
              </div>

              <div v-if="fallbackEnabled[slot.id]" class="routing-tier is-fallback">
                <div class="tier-head">
                  <span class="field-label">Fallback model</span>
                  <span
                    v-if="matrixState[slot.id].fallback?.provider_key"
                    class="key-stamp"
                    :data-source="getProviderMeta(matrixState[slot.id].fallback!.provider_key)?.active_key_source || 'none'"
                  >
                    {{ getProviderMeta(matrixState[slot.id].fallback!.provider_key)?.active_key_source || 'custom' }} key
                  </span>
                </div>

                <div class="routing-pair">
                  <select
                    :value="matrixState[slot.id].fallback!.provider_key"
                    class="text-input"
                    aria-label="Fallback provider"
                    :disabled="pendingRouting"
                    @change="handleProviderChange(slot.id, 'fallback', ($event.target as HTMLSelectElement).value)"
                  >
                    <option value="">Select provider…</option>
                    <option
                      v-for="p in enabledProviders"
                      :key="p.provider_key"
                      :value="p.provider_key"
                    >
                      {{ p.name }} ({{ p.active_key_source }})
                    </option>
                  </select>

                  <select
                    v-if="!customModelMode[`${slot.id}:fallback`] && getModelsForProvider(matrixState[slot.id].fallback!.provider_key).length > 0"
                    :value="getModelsForProvider(matrixState[slot.id].fallback!.provider_key).includes(matrixState[slot.id].fallback!.model) ? matrixState[slot.id].fallback!.model : (matrixState[slot.id].fallback!.model ? '__custom__' : '')"
                    class="text-input is-mono"
                    aria-label="Fallback model ID"
                    :disabled="pendingRouting || !matrixState[slot.id].fallback!.provider_key"
                    @change="handleModelSelectChange(slot.id, 'fallback', ($event.target as HTMLSelectElement).value)"
                  >
                    <option value="">Select model…</option>
                    <option
                      v-for="m in getModelsForProvider(matrixState[slot.id].fallback!.provider_key)"
                      :key="m"
                      :value="m"
                    >
                      {{ m }}
                    </option>
                    <option value="__custom__">Custom model ID…</option>
                  </select>

                  <div v-else class="custom-model-wrap">
                    <input
                      v-model="matrixState[slot.id].fallback!.model"
                      type="text"
                      placeholder="Fallback model ID"
                      class="text-input is-mono"
                      aria-label="Fallback model ID"
                      :disabled="pendingRouting"
                    />
                    <button
                      v-if="getModelsForProvider(matrixState[slot.id].fallback!.provider_key).length > 0"
                      type="button"
                      class="btn-link-muted"
                      title="Choose from model list"
                      @click="customModelMode[`${slot.id}:fallback`] = false"
                    >
                      List
                    </button>
                  </div>

                  <input
                    v-model.number="matrixState[slot.id].fallback!.temperature"
                    type="number"
                    min="0"
                    max="2"
                    step="0.1"
                    placeholder="0.2"
                    class="text-input is-mono"
                    aria-label="Fallback temperature"
                    title="Temperature (0.0 - 2.0, default 0.2)"
                    :disabled="pendingRouting"
                  />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div v-if="activeTab === 'security'" class="tab-panel">
        <section class="panel-card">
          <div class="panel-card-head">
            <h2>{{ $t('oauth.connectedAccounts') }}</h2>
            <p>{{ $t('oauth.connectedAccountsDesc') }}</p>
          </div>

          <p v-if="oauthFeedback" class="feedback" data-state="ok" role="status">
            {{ oauthFeedback }}
          </p>

          <p v-if="oauthError" class="feedback" data-state="error" role="alert">
            {{ oauthError }}
          </p>

          <div v-if="publicOAuthProviders && publicOAuthProviders.length > 0" class="oauth-list">
            <div
              v-for="prov in publicOAuthProviders"
              :key="prov.provider_key"
              class="oauth-row"
            >
              <div class="oauth-left">
                <div class="oauth-icon">
                  <svg v-if="prov.provider_type === 'google'" class="w-4 h-4" viewBox="0 0 24 24">
                    <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                    <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                    <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"/>
                    <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"/>
                  </svg>
                  <svg v-else-if="prov.provider_type === 'github'" class="w-4 h-4 fill-current" viewBox="0 0 24 24">
                    <path fill-rule="evenodd" clip-rule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"/>
                  </svg>
                  <svg v-else-if="prov.provider_type === 'facebook'" class="w-4 h-4 fill-[#1877F2]" viewBox="0 0 24 24">
                    <path d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
                  </svg>
                  <svg v-else class="w-4 h-4 stroke-current fill-none" viewBox="0 0 24 24" stroke-width="2">
                    <rect width="18" height="11" x="3" y="11" rx="2" ry="2"/>
                    <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
                  </svg>
                </div>

                <div>
                  <div class="oauth-title-row">
                    <span class="oauth-name">{{ prov.name }}</span>
                    <span v-if="getLinkedIdentity(prov.provider_key)" class="connected-stamp">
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
                  :disabled="isUnlinkingProvider === prov.provider_key"
                  class="danger-outline-action"
                  @click="handleUnlinkOAuth(getLinkedIdentity(prov.provider_key)!)"
                >
                  {{ isUnlinkingProvider === prov.provider_key ? 'Disconnecting…' : $t('oauth.disconnect') }}
                </button>
                <button
                  v-else
                  type="button"
                  :disabled="isLinkingProvider === prov.provider_key"
                  class="secondary-action"
                  @click="handleLinkOAuth(prov.provider_key)"
                >
                  {{ isLinkingProvider === prov.provider_key ? 'Connecting…' : $t('oauth.connect') }}
                </button>
              </div>
            </div>
          </div>
          <p v-else class="empty-inline">
            {{ $t('oauth.noProvidersConfigured') }}
          </p>
        </section>

        <section class="panel-card">
          <div class="panel-card-head">
            <h2>Two-Factor Authentication</h2>
            <p>Use an authenticator app or a hardware key to protect your account.</p>
          </div>

          <p v-if="twoFaError" class="feedback" data-state="error" role="alert">
            {{ twoFaError }}
          </p>

          <div v-if="user?.totp_enabled" class="totp-state">
            <div class="totp-status-row">
              <span class="totp-active">Two-factor authentication is on.</span>
              <button
                v-if="!isDisabling2fa"
                type="button"
                class="danger-action"
                @click="isDisabling2fa = true"
              >
                Disable 2FA
              </button>
            </div>
            <div v-if="isDisabling2fa" class="totp-disable-box">
              <p class="totp-disable-desc">{{ $t('oauth.disable2fa.description') }}</p>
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
                  :disabled="isSubmittingDisable"
                  class="danger-action"
                  @click="handleDisable2fa"
                >
                  {{ isSubmittingDisable ? 'Disabling…' : $t('oauth.disable2fa.confirmButton') }}
                </button>
                <button
                  type="button"
                  class="text-action"
                  @click="isDisabling2fa = false; totpDisableCode = ''; twoFaError = ''"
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
                class="primary-action"
                @click="handleVerify2fa"
              >
                Verify &amp; Enable
              </button>
            </div>
          </div>

          <div v-else>
            <button
              type="button"
              class="primary-action"
              @click="handleStart2faSetup"
            >
              Configure 2FA
            </button>
          </div>
        </section>
      </div>

      <div v-if="activeTab === 'usage'" class="tab-panel">
        <div class="panel-card">
          <TokenUsageView />
        </div>
      </div>

      <div v-if="activeTab === 'extension'" class="tab-panel ext-panel">
        <div class="section-head">
          <div>
            <h2>Browser extension</h2>
            <p>Discover jobs on LinkedIn &amp; TopCV, match against your profile, and queue interview prep workspaces.</p>
          </div>
          <span class="ext-compat-pill">Chrome 116+ · Firefox 128+</span>
        </div>

        <div class="ext-safety-note" role="note">
          <ShieldCheck class="ext-safety-icon" aria-hidden="true" />
          <div>
            <strong>Human-in-the-loop guarantee:</strong>
            <span> The extension never sends employer emails or clicks final submit buttons. It fills verified supported forms only after your explicit approval.</span>
          </div>
        </div>

        <section class="panel-card">
          <div class="ext-step-head">
            <Puzzle class="ext-step-icon" aria-hidden="true" />
            <div>
              <h3>1. Install the Mensetsu extension</h3>
              <p>Add the browser extension to Chrome or Firefox, or load a release bundle provided by your workspace administrator.</p>
            </div>
          </div>

          <div class="ext-browser-grid">
            <div class="ext-browser-card">
              <div class="ext-browser-title">Google Chrome</div>
              <ol class="ext-steps-list">
                <li>Install the Mensetsu extension package or unpack the Chrome release folder.</li>
                <li>Pin <strong>Mensetsu</strong> to your browser toolbar for one-click job capture.</li>
              </ol>
            </div>

            <div class="ext-browser-card">
              <div class="ext-browser-title">Mozilla Firefox</div>
              <ol class="ext-steps-list">
                <li>Install the Firefox add-on package or load the signed bundle from your admin.</li>
                <li>Grant access when prompted on LinkedIn or TopCV job pages.</li>
              </ol>
            </div>
          </div>
        </section>

        <section class="panel-card">
          <div class="ext-step-head">
            <Globe class="ext-step-icon" aria-hidden="true" />
            <div>
              <h3>2. Connect to your Mensetsu API</h3>
              <p>Point the extension popup to your backend API origin (not the web app URL).</p>
            </div>
          </div>

          <div class="ext-connect-grid">
            <div class="ext-kv">
              <span class="ext-kv-label">Origin format</span>
              <span class="ext-kv-val">Use the base origin only (omit paths like <code>/api/v1</code>). HTTPS is required outside loopback development.</span>
            </div>
            <div class="ext-kv">
              <span class="ext-kv-label">Sign-in flow</span>
              <span class="ext-kv-val">Select <strong>Test connection &amp; continue</strong>, approve the browser permission prompt, then sign in with your Mensetsu account.</span>
            </div>
          </div>
        </section>

        <section class="panel-card">
          <div class="ext-step-head">
            <Compass class="ext-step-icon" aria-hidden="true" />
            <div>
              <h3>3. Discover, apply &amp; sync</h3>
              <p>Accent-insensitive matching compares job listings against your Profile keywords and locations.</p>
            </div>
          </div>

          <div class="ext-workflow-grid">
            <div class="ext-wf-item">
              <span class="ext-wf-tag">Discover</span>
              <p>Open LinkedIn or TopCV search results and click the toolbar icon to scan visible listings. Add both English and Vietnamese variants to your profile keywords.</p>
            </div>
            <div class="ext-wf-item">
              <span class="ext-wf-tag">Apply</span>
              <p>Pick a ready PDF resume from Mensetsu. Review captured email drafts in your mail client or complete the employer form manually.</p>
            </div>
            <div class="ext-wf-item">
              <span class="ext-wf-tag">Confirm</span>
              <p>Confirm submission in the extension to record the application and queue interview preparation. Edited job facts return to <strong>Needs review</strong>.</p>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<style scoped>
.settings-page {
  display: grid;
  gap: 1.25rem;
  max-width: 64rem;
  margin: 0 auto;
  color: var(--ink-primary);
}

.page-head {
  padding-bottom: 0.25rem;
}

.page-head h1 {
  margin: 0;
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.page-subtitle {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.875rem;
}

.settings-tabs {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  border-bottom: 1px solid var(--border-hairline);
  overflow-x: auto;
  scrollbar-width: none;
}

.settings-tabs::-webkit-scrollbar {
  display: none;
}

.tab-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.45rem;
  padding: 0.65rem 0.85rem;
  border: 0;
  border-bottom: 2px solid transparent;
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.84rem;
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
  transition: color 140ms ease, border-color 140ms ease;
}

.tab-btn:hover {
  color: var(--ink-primary);
}

.tab-btn.is-active {
  color: var(--ink-primary);
  font-weight: 600;
  border-bottom-color: var(--ink-primary);
}

.tab-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
  opacity: 0.78;
}

.tab-btn.is-active .tab-icon {
  opacity: 1;
  color: var(--brand-blue);
}

.settings-content {
  min-width: 0;
}

.tab-panel {
  display: grid;
  gap: 1.25rem;
}

.section-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.section-head.with-action {
  align-items: center;
}

.section-head h2 {
  margin: 0;
  font-size: 1.02rem;
  font-weight: 650;
}

.section-head p {
  margin: 0.2rem 0 0;
  color: var(--ink-muted);
  font-size: 0.82rem;
}

.provider-list {
  display: grid;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.provider-row {
  border-bottom: 1px solid var(--border-hairline);
  transition: background-color 140ms ease;
}

.provider-row:last-child {
  border-bottom: 0;
}

.provider-row.is-expanded {
  background: var(--bg-canvas);
}

.provider-row-main {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.9rem 1.1rem;
  flex-wrap: wrap;
}

.provider-row-info {
  display: grid;
  gap: 0.2rem;
  min-width: 0;
}

.provider-row-title {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  flex-wrap: wrap;
}

.provider-row-actions {
  display: flex;
  align-items: center;
  gap: 0.45rem;
  flex: none;
}

.provider-drawer {
  display: grid;
  gap: 0.85rem;
  padding: 0.85rem 1.1rem 1.05rem;
  border-top: 1px solid var(--border-hairline);
}

.secret-input-wrap {
  position: relative;
}

.secret-input-wrap .text-input {
  padding-right: 2.3rem;
}

.secret-toggle {
  position: absolute;
  inset: 0 0 0 auto;
  width: 2.2rem;
  display: grid;
  place-items: center;
  border: 0;
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
}

.secret-toggle:hover {
  color: var(--ink-primary);
}

.drawer-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 0.5rem;
}

.provider-title {
  font-size: 0.84rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.key-stamp {
  padding: 0.1rem 0.4rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.64rem;
  font-weight: 600;
  text-transform: uppercase;
}

.key-stamp[data-source="user"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
}

.provider-url {
  margin: 0;
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.provider-meta {
  padding-top: 0.35rem;
  border-top: 1px solid var(--border-hairline);
}

.danger-link {
  border: 0;
  background: transparent;
  padding: 0;
  color: var(--accent-coral);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}

.danger-link:hover {
  text-decoration: underline;
}

.panel-card {
  display: grid;
  gap: 0.9rem;
  padding: 1.15rem 1.25rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.panel-card-head h2,
.panel-card-head h3,
.prose-card h2 {
  margin: 0;
  font-size: 0.98rem;
  font-weight: 650;
}

.panel-card-head p,
.prose-card p {
  margin: 0.25rem 0 0;
  color: var(--ink-muted);
  font-size: 0.82rem;
  line-height: 1.55;
}

.prose-card ol {
  margin: 0;
  padding-left: 1.35rem;
  display: grid;
  gap: 0.45rem;
  color: var(--ink-secondary);
  font-size: 0.83rem;
  line-height: 1.55;
}

.prose-card code {
  padding: 0.1rem 0.35rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--brand-blue);
  font-size: 0.76rem;
}

.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.9rem;
}

.field {
  display: grid;
  gap: 0.32rem;
  min-width: 0;
}

.field-label {
  color: var(--ink-secondary);
  font-size: 0.76rem;
  font-weight: 600;
}

.text-input {
  width: 100%;
  height: 2.4rem;
  padding: 0 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.84rem;
}

.text-input.is-mono {
  font-family: var(--font-mono);
  font-size: 0.78rem;
}

.text-input:focus {
  border-color: var(--brand-blue);
  box-shadow: 0 0 0 3px var(--accent-teal-dim);
  outline: none;
}

.panel-actions {
  display: flex;
  justify-content: flex-end;
}

.primary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 2.35rem;
  padding: 0 0.95rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.82rem;
  font-weight: 600;
  cursor: pointer;
}

.primary-action:hover:not(:disabled) {
  background: var(--btn-primary-hover);
}

.primary-action:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.secondary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 2.2rem;
  padding: 0 0.85rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.secondary-action:hover:not(:disabled) {
  background: var(--bg-elevated);
}

.danger-action {
  height: 2.2rem;
  padding: 0 0.8rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.danger-outline-action {
  height: 2.2rem;
  padding: 0 0.8rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--accent-coral);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.danger-outline-action:hover:not(:disabled) {
  background: var(--accent-coral-dim);
}

.text-action {
  border: 0;
  background: transparent;
  color: var(--ink-muted);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
}

.text-action:hover {
  color: var(--ink-primary);
}

.feedback {
  margin: 0;
  padding: 0.6rem 0.8rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  font-size: 0.82rem;
}

.feedback[data-state="error"] {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.feedback[data-state="ok"] {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green);
}

.routing-head-actions {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.routing-list {
  display: grid;
  gap: 0.75rem;
}

.routing-card {
  display: grid;
  gap: 0.85rem;
  padding: 1rem 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.routing-card-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 1rem;
}

.routing-info h3 {
  margin: 0;
  font-size: 0.9rem;
  font-weight: 650;
}

.routing-info p {
  margin: 0.2rem 0 0;
  color: var(--ink-muted);
  font-size: 0.8rem;
}

.fallback-toggle-btn {
  border: 0;
  background: transparent;
  padding: 0.2rem 0;
  color: var(--brand-blue);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}

.fallback-toggle-btn:hover {
  text-decoration: underline;
}

.routing-slot-grid {
  display: grid;
  gap: 0.75rem;
}

.routing-tier {
  display: grid;
  gap: 0.4rem;
  padding: 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}

.routing-tier.is-fallback {
  border-style: dashed;
}

.tier-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.routing-pair {
  display: grid;
  grid-template-columns: minmax(10rem, 13rem) minmax(0, 1fr) 6rem;
  gap: 0.5rem;
}

.custom-model-wrap {
  display: flex;
  align-items: center;
  gap: 0.35rem;
  min-width: 0;
}

.custom-model-wrap .text-input {
  flex: 1 1 auto;
  min-width: 0;
}

.btn-link-muted {
  background: transparent;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  padding: 0.35rem 0.55rem;
  font-size: 0.75rem;
  color: var(--text-muted);
  cursor: pointer;
  white-space: nowrap;
}

.btn-link-muted:hover {
  color: var(--text-primary);
  border-color: var(--border-strong);
}

.oauth-list {
  display: grid;
  gap: 0.5rem;
}

.oauth-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.65rem 0.8rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}

.oauth-left {
  display: flex;
  align-items: center;
  gap: 0.7rem;
}

.oauth-icon {
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  border: 1px solid var(--border-hairline);
  border-radius: 50%;
  background: var(--bg-panel);
}

.oauth-title-row {
  display: flex;
  align-items: center;
  gap: 0.45rem;
}

.oauth-name {
  font-size: 0.84rem;
  font-weight: 600;
}

.connected-stamp {
  padding: 0.08rem 0.35rem;
  border: 1px solid var(--accent-green-border);
  border-radius: var(--radius-xs);
  background: var(--accent-green-dim);
  color: var(--accent-green);
  font-family: var(--font-mono);
  font-size: 0.64rem;
  font-weight: 600;
  text-transform: uppercase;
}

.oauth-email {
  margin: 0.1rem 0 0;
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.7rem;
}

.totp-state {
  display: grid;
  gap: 0.75rem;
  padding: 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}

.totp-status-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  flex-wrap: wrap;
}

.totp-active {
  color: var(--accent-green);
  font-size: 0.83rem;
  font-weight: 600;
}

.totp-disable-box {
  padding-top: 0.75rem;
  border-top: 1px solid var(--border-hairline);
  display: grid;
  gap: 0.5rem;
}

.totp-disable-desc {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.78rem;
}

.totp-verify,
.disable-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.totp-verify .text-input,
.disable-row .text-input {
  max-width: 11rem;
}

.qr-code {
  width: 9.5rem;
  height: 9.5rem;
  padding: 0.45rem;
  background: #ffffff;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
}

.empty-inline {
  margin: 0;
  padding: 0.75rem;
  border: 1px dashed var(--border-hairline);
  border-radius: var(--radius-sm);
  color: var(--ink-muted);
  font-size: 0.82rem;
}

@media (max-width: 820px) {
  .routing-row {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 640px) {
  .field-grid,
  .routing-fields,
  .ext-browser-grid,
  .ext-connect-grid,
  .ext-workflow-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .oauth-row {
    flex-direction: column;
    align-items: flex-start;
  }
}

.ext-compat-pill {
  padding: 0.25rem 0.6rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
  font-weight: 600;
}

.ext-safety-note {
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
  padding: 0.75rem 0.95rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-md);
  background: var(--accent-teal-dim);
  color: var(--ink-secondary);
  font-size: 0.83rem;
  line-height: 1.5;
}

.ext-safety-icon {
  width: 1rem;
  height: 1rem;
  color: var(--brand-blue);
  flex: none;
  margin-top: 0.12rem;
}

.ext-step-head {
  display: flex;
  align-items: flex-start;
  gap: 0.65rem;
}

.ext-step-icon {
  width: 1.05rem;
  height: 1.05rem;
  color: var(--brand-blue);
  flex: none;
  margin-top: 0.15rem;
}

.ext-step-head h3 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 650;
}

.ext-step-head p {
  margin: 0.2rem 0 0;
  color: var(--ink-muted);
  font-size: 0.82rem;
}

.ext-cmd-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.55rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
}

.ext-cmd-bar code {
  font-size: 0.8rem;
  color: var(--ink-primary);
  overflow-x: auto;
}

.ext-btn-icon {
  width: 0.8rem;
  height: 0.8rem;
}

.ext-browser-grid,
.ext-connect-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.75rem;
}

.ext-browser-card,
.ext-kv {
  padding: 0.8rem 0.9rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.45rem;
}

.ext-browser-title,
.ext-kv-label {
  font-size: 0.8rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.ext-steps-list {
  margin: 0;
  padding-left: 1.15rem;
  display: grid;
  gap: 0.3rem;
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}

.ext-kv-val {
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}

.ext-workflow-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.75rem;
}

.ext-wf-item {
  padding: 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.45rem;
  align-content: start;
}

.ext-wf-tag {
  justify-self: start;
  padding: 0.14rem 0.48rem;
  border-radius: var(--radius-xs);
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 700;
  text-transform: uppercase;
}

.ext-wf-item p {
  margin: 0;
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}

.ext-panel code {
  padding: 0.08rem 0.32rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--brand-blue);
  font-size: 0.76rem;
}
</style>
