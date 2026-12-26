<script setup lang="ts">
import { ref } from 'vue'
import { Plus } from 'lucide-vue-next'
import { useApiClient } from '~/services/api.client'
import AppButton from '~/components/ui/AppButton.vue'
import AppDataTable, { type DataTableColumn } from '~/components/ui/AppDataTable.vue'

const providerColumns: DataTableColumn[] = [
  { key: 'name', label: 'Provider', sortable: true },
  { key: 'provider_key', label: 'Key ID', sortable: true },
  { key: 'base_url', label: 'Base URL' },
  { key: 'has_key', label: 'API key' },
  { key: 'is_enabled', label: 'Status', sortable: true },
  { key: 'action', label: 'Action', align: 'right' },
]

definePageMeta({
  layout: 'admin',
})

const { request } = useApiClient()

interface AdminProvider {
  provider_key: string
  name: string
  base_url?: string
  is_enabled: boolean
  allowed_models: string[]
  has_key: boolean
}

const { data: adminProviders, refresh: refreshProviders } = await useAsyncData('admin-models-providers', async () => {
  return await request<AdminProvider[]>('/api/v1/admin/providers')
})

const showNewProviderModal = ref(false)
const newProviderKey = ref('')
const newProviderName = ref('')
const newProviderBaseUrl = ref('')
const newProviderApiKey = ref('')
const isAddingProvider = ref(false)
const providerModalError = ref('')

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

const toggleProvider = async (p: AdminProvider) => {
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
}
</script>

<template>
  <div class="admin-models-page">
    <header class="page-head">
      <div>
        <h1>Models &amp; providers</h1>
        <p class="page-subtitle">Manage system-wide LLM providers, API keys, endpoints, and availability.</p>
      </div>
      <AppButton variant="primary" size="md" @click="showNewProviderModal = true">
        <Plus class="btn-icon" aria-hidden="true" />
        <span>Add provider</span>
      </AppButton>
    </header>

    <AppDataTable
      :columns="providerColumns"
      :rows="adminProviders || []"
      row-key="provider_key"
      aria-label="Configured LLM providers"
      empty-title="No LLM providers configured"
      client-sort
    >
      <template #cell-name="{ row }">
        <span class="font-semibold">{{ row.name }}</span>
      </template>
      <template #cell-provider_key="{ row }">
        <span class="is-mono">{{ row.provider_key }}</span>
      </template>
      <template #cell-base_url="{ row }">
        <span class="is-mono">{{ row.base_url || 'Default endpoint' }}</span>
      </template>
      <template #cell-has_key="{ row }">
        <span class="badge" :data-tone="row.has_key ? 'ok' : 'muted'">
          {{ row.has_key ? 'Configured' : 'Missing' }}
        </span>
      </template>
      <template #cell-is_enabled="{ row }">
        <span class="badge" :data-tone="row.is_enabled ? 'ok' : 'muted'">
          {{ row.is_enabled ? 'Enabled' : 'Disabled' }}
        </span>
      </template>
      <template #cell-action="{ row }">
        <AppButton
          :variant="row.is_enabled ? 'outline' : 'primary'"
          size="xs"
          @click="toggleProvider(row)"
        >
          {{ row.is_enabled ? 'Disable' : 'Enable' }}
        </AppButton>
      </template>
    </AppDataTable>

    <div v-if="showNewProviderModal" class="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="add-provider-title">
      <div class="modal-card">
        <header class="modal-head">
          <h2 id="add-provider-title">Add LLM provider</h2>
          <button type="button" class="modal-close" aria-label="Close" @click="showNewProviderModal = false">✕</button>
        </header>

        <p v-if="providerModalError" class="error-banner" role="alert">{{ providerModalError }}</p>

        <div class="modal-fields">
          <div class="field">
            <label class="field-label" for="new-prov-key">Provider key</label>
            <input id="new-prov-key" v-model="newProviderKey" type="text" placeholder="openai, anthropic, openrouter" class="text-input is-mono" />
          </div>
          <div class="field">
            <label class="field-label" for="new-prov-name">Display name</label>
            <input id="new-prov-name" v-model="newProviderName" type="text" placeholder="OpenAI" class="text-input" />
          </div>
          <div class="field">
            <label class="field-label" for="new-prov-url">Base URL (optional)</label>
            <input id="new-prov-url" v-model="newProviderBaseUrl" type="url" placeholder="https://api.openai.com/v1" class="text-input" />
          </div>
          <div class="field">
            <label class="field-label" for="new-prov-api-key">API key</label>
            <input id="new-prov-api-key" v-model="newProviderApiKey" type="password" placeholder="sk-..." class="text-input" />
          </div>
        </div>

        <footer class="modal-actions">
          <AppButton variant="outline" size="sm" @click="showNewProviderModal = false">Cancel</AppButton>
          <AppButton variant="primary" size="sm" :disabled="isAddingProvider" :loading="isAddingProvider" @click="handleAddProvider">
            {{ isAddingProvider ? 'Adding…' : 'Create provider' }}
          </AppButton>
        </footer>
      </div>
    </div>
  </div>
</template>

<style scoped>
.admin-models-page {
  display: grid;
  gap: 1.25rem;
}

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.page-head h1 {
  margin: 0;
  font-size: 1.5rem;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.page-subtitle {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.875rem;
}

.btn-icon {
  width: 0.9rem;
  height: 0.9rem;
}

.is-mono {
  font-family: var(--font-mono);
  font-size: 0.78rem;
}

.badge {
  display: inline-block;
  padding: 0.14rem 0.48rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 600;
  text-transform: uppercase;
}

.badge[data-tone="ok"] {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green);
}

.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 70;
  display: grid;
  place-items: center;
  padding: 1rem;
  background: rgba(15, 23, 42, 0.45);
}

.modal-card {
  width: min(100%, 28rem);
  padding: 1.25rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  box-shadow: var(--shadow-float);
  display: grid;
  gap: 1rem;
}

.modal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.modal-head h2 {
  margin: 0;
  font-size: 1.05rem;
  font-weight: 650;
}

.modal-close {
  border: 0;
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
  font-size: 1rem;
}

.error-banner {
  margin: 0;
  padding: 0.6rem 0.8rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.82rem;
}

.modal-fields {
  display: grid;
  gap: 0.75rem;
}

.field {
  display: grid;
  gap: 0.3rem;
}

.field-label {
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink-secondary);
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

.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: 0.5rem;
}
</style>
