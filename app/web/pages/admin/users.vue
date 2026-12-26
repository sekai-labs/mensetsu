<script setup lang="ts">
import { ref, computed } from 'vue'
import { watchDebounced } from '@vueuse/core'
import { Users, RefreshCw } from 'lucide-vue-next'
import { useApiClient } from '~/services/api.client'
import { useAuthService } from '~/features/auth/services/auth.service'
import AppButton from '~/components/ui/AppButton.vue'
import AppDataTable, { type DataTableColumn } from '~/components/ui/AppDataTable.vue'
import AppFilterBar from '~/components/ui/AppFilterBar.vue'

const userColumns: DataTableColumn[] = [
  { key: 'user', label: 'User', sortable: true },
  { key: 'role', label: 'Role', sortable: true },
  { key: 'status', label: 'Status', sortable: true },
  { key: 'totp_enabled', label: '2FA' },
  { key: 'created_at', label: 'Joined', sortable: true },
  { key: 'actions', label: 'Actions', align: 'right' },
]

const userFilters = ref<Record<string, string>>({})

definePageMeta({
  layout: 'admin',
})

interface AdminUserSummary {
  id: string
  email: string
  name: string
  role: 'admin' | 'member'
  status: 'active' | 'disabled'
  totp_enabled: boolean
  created_at: string
  updated_at: string
}

interface AdminUserListResponse {
  items: AdminUserSummary[]
  total: number
}

const { request } = useApiClient()
const { user: currentUser } = useAuthService()

const searchQuery = ref('')
const updatingUserId = ref<string | null>(null)
const feedback = ref('')
const feedbackTone = ref<'ok' | 'error'>('ok')

const { data, pending, error, refresh } = await useAsyncData<AdminUserListResponse>(
  'admin-users-list',
  () =>
    request<AdminUserListResponse>('/api/v1/admin/users', {
      query: searchQuery.value.trim() ? { q: searchQuery.value.trim() } : {},
    })
)

watchDebounced(
  searchQuery,
  () => {
    refresh()
  },
  { debounce: 250, maxWait: 600 }
)

const users = computed(() => data.value?.items || [])

const isSelf = (u: AdminUserSummary) => {
  return currentUser.value?.email === u.email
}

const handleUpdateUser = async (
  target: AdminUserSummary,
  patch: { role?: 'admin' | 'member'; status?: 'active' | 'disabled' }
) => {
  updatingUserId.value = target.id
  feedback.value = ''
  try {
    await request<AdminUserSummary>(`/api/v1/admin/users/${encodeURIComponent(target.id)}`, {
      method: 'PATCH',
      body: patch,
    })
    feedback.value = `Updated ${target.email}.`
    feedbackTone.value = 'ok'
    await refresh()
  } catch (err: any) {
    feedback.value = err?.data?.error?.message || err?.message || 'Failed to update user.'
    feedbackTone.value = 'error'
  } finally {
    updatingUserId.value = null
  }
}
</script>

<template>
  <div class="admin-users-page">
    <header class="page-head">
      <div>
        <h1>Users &amp; access</h1>
        <p class="page-subtitle">Manage platform member roles, account status, and two-factor posture.</p>
      </div>
      <div class="head-actions">
        <AppButton variant="outline" size="sm" :loading="pending" @click="refresh()">
          <RefreshCw class="btn-icon" aria-hidden="true" />
          <span>Refresh</span>
        </AppButton>
      </div>
    </header>

    <AppFilterBar
      v-model="userFilters"
      v-model:search="searchQuery"
      search-placeholder="Search by name or email…"
      :result-count="users.length"
      result-label="users"
    />

    <p
      v-if="feedback"
      class="feedback"
      :data-state="feedbackTone"
      :role="feedbackTone === 'error' ? 'alert' : 'status'"
    >
      {{ feedback }}
    </p>

    <AppDataTable
      :columns="userColumns"
      :rows="users"
      row-key="id"
      aria-label="Platform users"
      :loading="pending"
      :error="error ? 'Could not load platform users.' : null"
      empty-title="No matching users found."
      client-sort
      @retry="refresh()"
    >
      <template #cell-user="{ row }">
        <div class="user-cell">
          <strong>{{ row.name || 'Unnamed' }}</strong>
          <span class="user-email">{{ row.email }}</span>
        </div>
      </template>

      <template #cell-role="{ row }">
        <select
          :value="row.role"
          class="role-select"
          :aria-label="`Role for ${row.email}`"
          :disabled="updatingUserId === row.id || isSelf(row)"
          @change="handleUpdateUser(row, { role: ($event.target as HTMLSelectElement).value as 'admin' | 'member' })"
        >
          <option value="member">member</option>
          <option value="admin">admin</option>
        </select>
      </template>

      <template #cell-status="{ row }">
        <span class="status-badge" :data-status="row.status">
          {{ row.status }}
        </span>
      </template>

      <template #cell-totp_enabled="{ row }">
        <span class="tfa-badge" :data-on="row.totp_enabled ? 'yes' : 'no'">
          {{ row.totp_enabled ? 'Enabled' : 'Off' }}
        </span>
      </template>

      <template #cell-created_at="{ row }">
        <span class="is-mono">{{ row.created_at ? row.created_at.slice(0, 10) : '-' }}</span>
      </template>

      <template #cell-actions="{ row }">
        <AppButton
          v-if="row.status === 'active'"
          variant="danger"
          size="xs"
          :disabled="updatingUserId === row.id || isSelf(row)"
          @click="handleUpdateUser(row, { status: 'disabled' })"
        >
          Disable
        </AppButton>
        <AppButton
          v-else
          variant="outline"
          size="xs"
          :disabled="updatingUserId === row.id"
          @click="handleUpdateUser(row, { status: 'active' })"
        >
          Reactivate
        </AppButton>
      </template>
    </AppDataTable>
  </div>
</template>

<style scoped>
.admin-users-page {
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
  width: 0.85rem;
  height: 0.85rem;
}

.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
}

.search-wrap {
  width: min(100%, 22rem);
}

.count-label {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  color: var(--ink-muted);
}

.feedback {
  margin: 0;
  padding: 0.65rem 0.85rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  font-size: 0.83rem;
}

.feedback[data-state="ok"] {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green);
}

.feedback[data-state="error"] {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.empty-box {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  padding: 2.5rem 1rem;
  border: 1px dashed var(--border-hairline);
  border-radius: var(--radius-md);
  color: var(--ink-muted);
  font-size: 0.85rem;
  text-align: center;
}

.empty-icon {
  width: 1.4rem;
  height: 1.4rem;
}

.user-cell {
  display: grid;
  gap: 0.1rem;
}

.user-email {
  font-size: 0.76rem;
  color: var(--ink-muted);
}

.role-select {
  height: 2rem;
  padding: 0 0.5rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-family: var(--font-mono);
  font-size: 0.76rem;
}

.role-select:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.status-badge,
.tfa-badge {
  display: inline-block;
  padding: 0.12rem 0.45rem;
  border-radius: var(--radius-xs);
  border: 1px solid var(--border-hairline);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  font-weight: 600;
  text-transform: uppercase;
}

.status-badge[data-status="active"] {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green);
}

.status-badge[data-status="disabled"] {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.tfa-badge[data-on="yes"] {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
}

.is-mono {
  font-family: var(--font-mono);
  font-size: 0.76rem;
  color: var(--ink-muted);
}
</style>
