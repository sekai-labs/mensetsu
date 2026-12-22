<script setup lang="ts">
import { ref, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { safeExternalHttpUrl } from '~/utils/safe-external-url'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { JobApplicationResponseDto } from '~/features/interviews/models/interview.model'
import {
  Briefcase,
  ExternalLink,
  CheckCircle2,
  AlertTriangle,
  Clock,
  HelpCircle,
  XCircle,
  ArrowRight,
  RefreshCw,
  Sparkles,
  Loader2,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'default',
})

const { t } = useI18n()
const {
  listApplications,
  reconcileApplication,
  cleanWorkspaceId,
} = useInterviewService()

const applications = ref<JobApplicationResponseDto[]>([])
const isLoading = ref<boolean>(true)
const fetchError = ref<string>('')
const reconcilingIds = ref<Record<string, boolean>>({})
const reconcileError = ref<Record<string, string>>({})

/**
 * Loads all job applications for the current user.
 *
 * Toggles `isLoading`, clears `fetchError`, and maps 401 responses to a
 * session-expired message; any failure leaves `applications` unchanged.
 *
 * @returns Resolves when the request settles.
 */
const loadApplications = async () => {
  isLoading.value = true
  fetchError.value = ''
  try {
    applications.value = await listApplications()
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { statusCode?: number; data?: { error?: { message?: string } }; message?: string }
      if (apiErr.statusCode === 401) {
        fetchError.value = t('applications.unauthorized') || 'Session expired. Please sign in.'
      } else {
        fetchError.value = apiErr.data?.error?.message || apiErr.message || t('applications.fetchError')
      }
    } else {
      fetchError.value = t('applications.fetchError')
    }
  } finally {
    isLoading.value = false
  }
}

/**
 * Submits a reconcile result for one application and updates local state.
 *
 * Marks the row busy in `reconcilingIds`, clears its prior error, replaces the
 * matching entry with the server response (or reloads the list if it is
 * missing), and records a per-application error on failure.
 *
 * @param appId Application id to reconcile.
 * @param submitted Whether the user reports the application as submitted.
 * @returns Resolves when the update or reload completes.
 */
const handleReconcile = async (appId: string, submitted: boolean) => {
  reconcilingIds.value[appId] = true
  delete reconcileError.value[appId]
  try {
    const updated = await reconcileApplication(appId, submitted)
    const idx = applications.value.findIndex((a) => a.id === appId)
    if (idx !== -1) {
      applications.value[idx] = updated
    } else {
      await loadApplications()
    }
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
      reconcileError.value[appId] =
        apiErr.data?.error?.message || apiErr.message || t('applications.reconcileFailed')
    } else {
      reconcileError.value[appId] = t('applications.reconcileFailed')
    }
  } finally {
    reconcilingIds.value[appId] = false
  }
}

/**
 * Formats an ISO date string as a localized date/time for display.
 *
 * @param dateStr Raw date string from the API.
 * @returns Localized date/time text, or the input on parse failure.
 */
const formatDate = (dateStr: string): string => {
  try {
    return new Date(dateStr).toLocaleDateString(undefined, {
      year: 'numeric',
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    })
  } catch {
    return dateStr
  }
}

onMounted(() => {
  loadApplications()
})
</script>

<template>
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('applications.title') }}</h1>
        <p class="page-lede">{{ $t('applications.description') }}</p>
      </div>
      <button
        type="button"
        class="icon-button"
        :disabled="isLoading"
        :aria-label="$t('common.refresh')"
        @click="loadApplications"
      >
        <RefreshCw class="action-icon" :class="{ 'is-spinning': isLoading }" aria-hidden="true" />
      </button>
    </header>

    <section class="application-register" aria-labelledby="applications-title">
      <div class="section-heading">
        <div>
          <h2 id="applications-title">{{ $t('applications.title') }}</h2>
        </div>
        <span v-if="!isLoading" class="register-count">{{ applications.length }}</span>
      </div>

      <div v-if="isLoading" class="loading-register" role="status" aria-busy="true">
        <span class="sr-only">{{ $t('applications.loading') }}</span>
        <div v-for="n in 3" :key="n" class="loading-row">
          <span class="loading-line loading-index"></span>
          <span class="loading-line loading-main"></span>
          <span class="loading-line loading-side"></span>
        </div>
      </div>

      <div v-else-if="fetchError" class="state-message state-error" role="alert">
        <p>{{ fetchError }}</p>
        <button type="button" class="text-button" @click="loadApplications">
          {{ $t('common.retry') }}
        </button>
      </div>

      <div v-else-if="applications.length === 0" class="state-message state-empty">
        <Briefcase class="empty-icon" aria-hidden="true" />
        <p class="empty-title">{{ $t('applications.noApplications') }}</p>
        <p class="empty-hint">{{ $t('applications.noApplicationsHint') }}</p>
      </div>

      <ol v-else class="application-rows">
        <li v-for="(app, index) in applications" :key="app.id" class="application-row">
          <span class="row-index">{{ String(index + 1).padStart(2, '0') }}</span>
          <div class="row-main">
            <div class="app-top">
              <div class="app-identity">
                <div class="app-stamps">
                  <span class="site-stamp">{{ app.site }}</span>
                  <span class="status-stamp" :data-status="app.status">
                    <span class="status-mark" aria-hidden="true"></span>
                    {{ $t(`applications.status.${app.status}`) }}
                  </span>
                </div>
                <h3 class="app-role">{{ app.role_title }}</h3>
                <p class="app-company">{{ app.company_name }}</p>
              </div>

              <a
                v-if="app.source_url && safeExternalHttpUrl(app.source_url)"
                :href="safeExternalHttpUrl(app.source_url)"
                target="_blank"
                rel="noopener noreferrer"
                class="source-link"
                :aria-label="`${$t('applications.viewPosting')} on ${app.site}`"
              >
                <span>{{ $t('applications.viewPosting') }}</span>
                <ExternalLink class="action-icon" aria-hidden="true" />
              </a>
            </div>

            <div class="app-meta">
              <span v-if="app.resume_filename" class="meta-cell">
                <span>{{ $t('applications.resume') }}:</span>
                <b>{{ app.resume_filename }}</b>
              </span>
              <span class="meta-cell">
                <Clock class="meta-icon" aria-hidden="true" />
                <span>{{ $t('applications.recorded') }}:</span>
                <time :datetime="app.created_at">{{ formatDate(app.created_at) }}</time>
              </span>
            </div>

            <div v-if="app.status === 'needs_review'" class="notice notice-rust" role="alert">
              <div class="notice-head">
                <AlertTriangle class="notice-icon" aria-hidden="true" />
                <strong>{{ $t('applications.needsReviewTitle') }}</strong>
              </div>
              <p>{{ $t('applications.needsReviewDesc') }}</p>
            </div>

            <div v-if="app.status === 'unknown'" class="notice notice-amber">
              <div class="notice-head">
                <HelpCircle class="notice-icon" aria-hidden="true" />
                <strong>{{ $t('applications.reconcileTitle') }}</strong>
              </div>
              <p>{{ $t('applications.reconcileDesc') }}</p>

              <p v-if="reconcileError[app.id]" class="notice-error" role="alert">
                {{ reconcileError[app.id] }}
              </p>

              <div class="reconcile-actions">
                <button
                  type="button"
                  class="reconcile-button is-primary"
                  :disabled="reconcilingIds[app.id]"
                  :aria-busy="reconcilingIds[app.id]"
                  @click="handleReconcile(app.id, true)"
                >
                  <Loader2 v-if="reconcilingIds[app.id]" class="action-icon is-spinning" aria-hidden="true" />
                  <CheckCircle2 v-else class="action-icon" aria-hidden="true" />
                  <span>{{ $t('applications.reconcileConfirmed') }}</span>
                </button>
                <button
                  type="button"
                  class="reconcile-button"
                  :disabled="reconcilingIds[app.id]"
                  :aria-busy="reconcilingIds[app.id]"
                  @click="handleReconcile(app.id, false)"
                >
                  <Loader2 v-if="reconcilingIds[app.id]" class="action-icon is-spinning" aria-hidden="true" />
                  <XCircle v-else class="action-icon" aria-hidden="true" />
                  <span>{{ $t('applications.reconcileNotSubmitted') }}</span>
                </button>
              </div>
            </div>

            <div
              v-if="app.status === 'submitted' && app.workspace_id"
              class="workspace-ready"
            >
              <span class="ready-label">
                <Sparkles class="notice-icon" aria-hidden="true" />
                {{ $t('applications.workspaceReady') }}
              </span>
              <NuxtLink
                :to="`/interviews/${encodeURIComponent(cleanWorkspaceId(app.workspace_id))}/overview`"
                class="start-link"
              >
                <span>{{ $t('applications.startPrep') }}</span>
                <ArrowRight class="action-icon" aria-hidden="true" />
              </NuxtLink>
            </div>
          </div>
        </li>
      </ol>
    </section>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.25rem;
  color: var(--ink-primary);
  width: 100%;
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 {
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--ink-primary);
}
.page-lede {
  max-width: 62ch;
  margin-top: 0.35rem;
  color: var(--ink-secondary);
  font-size: 0.875rem;
}
.action-icon { width: 0.9rem; height: 0.9rem; flex: none; }
.icon-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  min-width: 2.35rem;
  min-height: 2.35rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-muted);
  cursor: pointer;
  transition: border-color 140ms ease, color 140ms ease, background-color 140ms ease;
}
.icon-button:hover:not(:disabled) { border-color: var(--border-strong); color: var(--ink-primary); background: var(--bg-elevated); }
.icon-button:disabled { opacity: 0.45; cursor: not-allowed; }
.is-spinning { animation: spin 1s linear infinite; }
.application-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  box-shadow: var(--shadow-low);
  padding: 1rem 1.25rem 1.25rem;
}
.section-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 0.7rem;
  border-bottom: 1px solid var(--border-hairline);
}
.section-heading h2 { font-size: 1rem; line-height: 1.25; font-weight: 600; letter-spacing: -0.01em; color: var(--ink-primary); }
.register-count { color: var(--ink-muted); font: 500 0.75rem/1.4 var(--font-mono); }
.application-rows { margin: 0; padding: 0; list-style: none; }
.application-row {
  display: grid;
  grid-template-columns: 2.25rem minmax(0, 1fr);
  gap: 0.75rem;
  align-items: start;
  padding: 0.95rem 0.25rem;
  border-bottom: 1px solid var(--border-hairline);
}
.application-row:last-child { border-bottom: 0; }
.application-row:hover { background: var(--bg-elevated); }
.row-index {
  color: var(--ink-muted);
  font: 600 0.72rem/1.4 var(--font-mono);
  align-self: start;
  padding-top: 0.15rem;
  font-variant-numeric: tabular-nums;
}
.row-main { display: grid; gap: 0.65rem; min-width: 0; }
.app-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 1rem; }
.app-identity { display: grid; gap: 0.25rem; min-width: 0; }
.app-stamps { display: flex; align-items: center; gap: 0.45rem; flex-wrap: wrap; }
.site-stamp {
  display: inline-flex;
  align-items: center;
  padding: 0.12rem 0.4rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font: 600 0.65rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.status-stamp {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  padding: 0.12rem 0.4rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.65rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}
.status-mark { width: 0.4rem; height: 0.4rem; border-radius: 50%; background: currentColor; }
.status-stamp[data-status="submitted"],
.status-stamp[data-status="approved"] { border-color: var(--accent-teal-border); color: var(--accent-teal); background: var(--accent-teal-dim); }
.status-stamp[data-status="submitting"],
.status-stamp[data-status="unknown"] { border-color: var(--accent-amber-border); color: var(--accent-amber); background: var(--accent-amber-dim); }
.status-stamp[data-status="needs_review"] { border-color: var(--accent-coral-border); color: var(--accent-coral); background: var(--accent-coral-dim); }
.app-role { font-size: 1rem; line-height: 1.3; font-weight: 600; letter-spacing: -0.01em; color: var(--ink-primary); overflow-wrap: anywhere; }
.app-company { color: var(--ink-secondary); font-size: 0.84rem; }
.source-link {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  flex: none;
  min-height: 2rem;
  padding: 0.25rem 0.5rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  color: var(--accent-teal);
  font-size: 0.75rem;
  font-weight: 600;
  text-decoration: none;
  white-space: nowrap;
}
.source-link:hover { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); text-decoration: underline; text-underline-offset: 3px; }
.app-meta { display: flex; align-items: center; gap: 0.5rem 1.1rem; flex-wrap: wrap; color: var(--ink-muted); font-size: 0.75rem; border-top: 1px solid var(--border-hairline); padding-top: 0.55rem; }
.meta-cell { display: inline-flex; align-items: center; gap: 0.35rem; min-width: 0; max-width: 100%; }
.meta-cell b { font-weight: 600; color: var(--ink-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 22rem; }
.meta-cell time { font-family: var(--font-mono); font-size: 0.6875rem; font-variant-numeric: tabular-nums; }
.meta-icon { width: 0.85rem; height: 0.85rem; flex: none; }
.notice { display: grid; gap: 0.45rem; padding: 0.75rem 0.85rem; border: 1px solid var(--border-hairline); border-radius: var(--radius-sm); font-size: 0.8125rem; line-height: 1.5; }
.notice-rust { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.notice-amber { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--ink-primary); }
.notice-head { display: flex; align-items: center; gap: 0.4rem; font-size: 0.8125rem; color: var(--ink-primary); }
.notice-rust .notice-head { color: var(--accent-coral); }
.notice-icon { width: 0.9rem; height: 0.9rem; flex: none; color: currentColor; }
.notice-error { color: var(--accent-coral); font-weight: 600; }
.reconcile-actions { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; padding-top: 0.2rem; }
.reconcile-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  min-height: 2.3rem;
  padding: 0.35rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.reconcile-button:hover:not(:disabled) { border-color: var(--border-strong); background: var(--bg-elevated); }
.reconcile-button.is-primary { border-color: transparent; background: var(--btn-primary-bg); color: var(--btn-primary-fg); font-weight: 600; }
.reconcile-button.is-primary:hover:not(:disabled) { background: var(--btn-primary-hover); }
.reconcile-button:disabled { opacity: 0.55; cursor: not-allowed; }
.workspace-ready {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.8rem;
  flex-wrap: wrap;
  padding: 0.6rem 0.8rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: var(--radius-sm);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  font-size: 0.8rem;
}
.ready-label { display: inline-flex; align-items: center; gap: 0.4rem; font-weight: 600; }
.start-link { display: inline-flex; align-items: center; gap: 0.3rem; color: var(--accent-teal); font-weight: 650; text-decoration: none; white-space: nowrap; }
.start-link:hover { text-decoration: underline; text-underline-offset: 3px; }
.loading-register { padding-top: 0.1rem; }
.loading-row { display: grid; grid-template-columns: 2.25rem minmax(0, 1fr) 6rem; gap: 0.85rem; align-items: center; padding: 0.95rem 0.1rem; border-bottom: 1px solid var(--border-hairline); }
.loading-line { height: 0.75rem; border-radius: var(--radius-sm); background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%); background-size: 200% 100%; animation: loading-sweep 1.4s ease-in-out infinite; }
.loading-index { width: 1.4rem; }
.loading-main { width: min(100%, 26rem); }
.loading-side { width: 5rem; justify-self: end; }
.state-message {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.8rem;
  flex-wrap: wrap;
  margin-top: 1rem;
  padding: 1rem 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.84rem;
  line-height: 1.5;
}
.state-error { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.state-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  width: 100%;
  min-height: 14rem;
  padding: 2.5rem 1.25rem;
  gap: 0.45rem;
}
.empty-icon { width: 1.4rem; height: 1.4rem; color: var(--ink-muted); }
.empty-title { margin: 0; color: var(--ink-primary); font-weight: 600; font-size: 0.875rem; }
.empty-hint { margin: 0; max-width: 34rem; font-size: 0.78rem; color: var(--ink-muted); }
.text-button { border: 0; background: none; padding: 0; color: var(--accent-teal); font-size: 0.78rem; font-weight: 600; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes loading-sweep { to { background-position: -200% 0; } }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 700px) {
  .application-row { grid-template-columns: 2rem minmax(0, 1fr); gap: 0.55rem; }
  .app-top { flex-direction: column; gap: 0.5rem; }
  .source-link { padding-left: 0; }
}
@media (max-width: 560px) {
  .page-heading { align-items: flex-start; flex-direction: column; }
  .page-heading h1 { font-size: 1.35rem; }
  .icon-button { min-width: 44px; min-height: 44px; }
  .reconcile-button, .start-link { min-height: 44px; }
  .reconcile-button { width: 100%; }
  .meta-cell b { max-width: 100%; }
}
@media (prefers-reduced-motion: reduce) { .loading-line, .is-spinning { animation: none; } }
</style>
