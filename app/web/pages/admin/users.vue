<script setup lang="ts">
import { ref, computed } from 'vue'
import { watchDebounced } from '@vueuse/core'
import { Users, RefreshCw } from 'lucide-vue-next'
import { useApiClient } from '~/services/api.client'
import { useAuthService } from '~/features/auth/services/auth.service'
import AppButton from '~/components/ui/AppButton.vue'
import AppTable from '~/components/ui/AppTable.vue'
import AppSearchInput from '~/components/ui/AppSearchInput.vue'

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

    <div class="toolbar">
      <div class="search-wrap">
        <AppSearchInput v-model="searchQuery" placeholder="Search by name or email…" />
      </div>
      <span class="count-label">{{ users.length }} users</span>
    </div>

    <p
      v-if="feedback"
      class="feedback"
      :data-state="feedbackTone"
      :role="feedbackTone === 'error' ? 'alert' : 'status'"
    >
      {{ feedback }}
    </p>

    <p v-if="error" class="feedback" data-state="error" role="alert">
      Could not load platform users.
    </p>

    <div v-else-if="!pending && users.length === 0" class="empty-box">
      <Users class="empty-icon" aria-hidden="true" />
      <p>No matching users found.</p>
    </div>

    <AppTable v-else aria-label="Platform users">
      <table>
        <thead>
          <tr>
            <th scope="col">User</th>
            <th scope="col">Role</th>
            <th scope="col">Status</th>
            <th scope="col">2FA</th>
            <th scope="col">Joined</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="u in users" :key="u.id">
            <td>
              <div class="user-cell">
                <strong>{{ u.name || 'Unnamed' }}</strong>
                <span class="user-email">{{ u.email }}</span>
              </div>
            </td>
            <td>
              <select
                :value="u.role"
                class="role-select"
                :aria-label="`Role for ${u.email}`"
                :disabled="updatingUserId === u.id || isSelf(u)"
                @change="handleUpdateUser(u, { role: ($event.target as HTMLSelectElement).value as 'admin' | 'member' })"
              >
                <option value="member">member</option>
                <option value="admin">admin</option>
              </select>
            </td>
            <td>
              <span class="status-badge" :data-status="u.status">
                {{ u.status }}
              </span>
            </td>
            <td>
              <span class="tfa-badge" :data-on="u.totp_enabled ? 'yes' : 'no'">
                {{ u.totp_enabled ? 'Enabled' : 'Off' }}
              </span>
            </td>
            <td class="is-mono">
              {{ u.created_at ? u.created_at.slice(0, 10) : '-' }}
            </td>
            <td>
              <AppButton
                v-if="u.status === 'active'"
                variant="danger"
                size="xs"
                :disabled="updatingUserId === u.id || isSelf(u)"
                @click="handleUpdateUser(u, { status: 'disabled' })"
              >
                Disable
              </AppButton>
              <AppButton
                v-else
                variant="outline"
                size="xs"
                :disabled="updatingUserId === u.id"
                @click="handleUpdateUser(u, { status: 'active' })"
              >
                Reactivate
              </AppButton>
            </td>
          </tr>
        </tbody>
      </table>
    </AppTable>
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
