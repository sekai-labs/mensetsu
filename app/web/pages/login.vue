<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { useAuthService } from '~/features/auth/services/auth.service'
import { sanitizeRedirectPath } from '~/features/auth/utils/auth.util'
import type { OAuthProviderSummaryDto } from '~/features/auth/models/auth.model'

definePageMeta({
  layout: 'auth',
})

const { t, te } = useI18n()
const route = useRoute()
const router = useRouter()
const { login, login2fa } = useAuthService()

const { data: oauthProviders } = await useAsyncData('public-oauth-providers', async () => {
  try {
    return await $fetch<OAuthProviderSummaryDto[]>('/api/auth/oauth/providers')
  } catch {
    return []
  }
})

const email = ref('')
const password = ref('')
const twoFaCode = ref('')
const tempToken = ref<string | null>(null)
const requires2fa = ref(false)
const isLoading = ref(false)
const errorMessage = ref('')

/**
 * Sanitized post-login destination taken from the `redirect` query param.
 *
 * @returns A safe internal path, falling back to the sanitizer default.
 */
const oauthRedirect = computed(() => sanitizeRedirectPath(route.query.redirect as string))

onMounted(() => {
  if (route.query.oauth_error) {
    const errCode = String(route.query.oauth_error)
    const errDesc = route.query.error_description ? String(route.query.error_description) : ''
    if (te(`oauth.errors.${errCode}`)) {
      errorMessage.value = t(`oauth.errors.${errCode}`)
    } else {
      errorMessage.value = errDesc || t('oauth.errors.oauth_failed')
    }
  } else if (route.query.error) {
    errorMessage.value = String(route.query.error_description || route.query.error)
  }

  if (route.query.requires_2fa === 'true' || route.query.requires_2fa === '1') {
    requires2fa.value = true
    if (route.query.temp_token) {
      tempToken.value = String(route.query.temp_token)
    }
  }
})

/**
 * Authenticates with the current credentials or completes a 2FA challenge.
 *
 * In 2FA mode submits `twoFaCode` with the pending temp token; otherwise calls
 * `login` and either switches to the 2FA step or redirects. Clears
 * `errorMessage` and toggles `isLoading` around the attempt.
 *
 * @returns Resolves after navigation or state update.
 */
const handleLogin = async () => {
  errorMessage.value = ''
  isLoading.value = true
  try {
    if (requires2fa.value) {
      await login2fa({
        temp_token: tempToken.value || undefined,
        code: twoFaCode.value.trim(),
      })
      const redirect = sanitizeRedirectPath(route.query.redirect as string)
      await router.push(redirect)
    } else {
      const res = await login({
        email: email.value.trim(),
        password: password.value,
      })
      if (res.requires_2fa && res.temp_token) {
        requires2fa.value = true
        tempToken.value = res.temp_token
      } else {
        const redirect = sanitizeRedirectPath(route.query.redirect as string)
        await router.push(redirect)
      }
    }
  } catch (err: unknown) {
    if (err && typeof err === 'object' && 'message' in err && typeof err.message === 'string') {
      errorMessage.value = err.message
    } else {
      errorMessage.value = t('auth.loginFailed')
    }
  } finally {
    isLoading.value = false
  }
}

/**
 * Returns from the 2FA step to the credential form.
 *
 * Ignored while a login request is in flight; clears the code, temp token,
 * and error state.
 */
const handleBackToCredentials = () => {
  if (isLoading.value) return
  requires2fa.value = false
  twoFaCode.value = ''
  tempToken.value = null
  errorMessage.value = ''
}
</script>

<template>
  <section class="auth-sheet" aria-labelledby="sign-in-title">
    <header class="sheet-masthead">
      <h1 id="sign-in-title">{{ $t('auth.signInTitle') }}</h1>
      <p class="sheet-lede">{{ $t('auth.signInSubtitle') }}</p>
    </header>

    <p v-if="errorMessage" class="sheet-alert" role="alert">
      <span class="notice-mark" aria-hidden="true">!</span>
      <span>{{ errorMessage }}</span>
    </p>

    <ol class="flow-steps" :aria-label="$t('auth.signInTitle')">
      <li
        :data-state="requires2fa ? 'done' : 'current'"
        :aria-current="requires2fa ? undefined : 'step'"
      >
        <span class="step-no" aria-hidden="true">{{ requires2fa ? '✓' : '01' }}</span>
        <span>{{ $t('auth.email') }}</span>
      </li>
      <li
        :data-state="requires2fa ? 'current' : 'pending'"
        :aria-current="requires2fa ? 'step' : undefined"
      >
        <span class="step-no" aria-hidden="true">02</span>
        <span>{{ $t('auth.twoFaCode') }}</span>
      </li>
    </ol>

    <form class="auth-form" :aria-busy="isLoading" @submit.prevent="handleLogin">
      <template v-if="!requires2fa">
        <div class="field">
          <label for="email">{{ $t('auth.email') }}</label>
          <input
            id="email"
            v-model="email"
            name="email"
            type="email"
            autocomplete="username"
            placeholder="engineer@company.com"
            :disabled="isLoading"
            required
          />
        </div>

        <div class="field">
          <label for="password">{{ $t('auth.password') }}</label>
          <input
            id="password"
            v-model="password"
            name="password"
            type="password"
            autocomplete="current-password"
            :placeholder="$t('auth.passwordPlaceholder')"
            :disabled="isLoading"
            required
          />
        </div>
      </template>

      <template v-else>
        <p id="two-fa-prompt" class="verification-note" role="status">
          <span class="notice-mark" aria-hidden="true">02</span>
          <span>{{ $t('auth.twoFaPrompt') }}</span>
        </p>

        <div class="field">
          <label for="2fa-code">{{ $t('auth.twoFaCode') }}</label>
          <input
            id="2fa-code"
            v-model="twoFaCode"
            name="two-factor-code"
            type="text"
            inputmode="numeric"
            autocomplete="one-time-code"
            placeholder="123456"
            aria-describedby="two-fa-prompt"
            :disabled="isLoading"
            required
          />
        </div>
      </template>

      <button type="submit" class="primary-action" :disabled="isLoading">
        <span v-if="isLoading" class="spinner" aria-hidden="true"></span>
        <span>
          {{ isLoading ? $t('common.loading') : (requires2fa ? $t('auth.verifyAndSignIn') : $t('auth.signInButton')) }}
        </span>
      </button>

      <button
        v-if="requires2fa"
        type="button"
        class="text-action"
        :disabled="isLoading"
        @click="handleBackToCredentials"
      >
        {{ $t('common.back') }}
      </button>
    </form>

    <div v-if="!requires2fa && oauthProviders && oauthProviders.length > 0" class="oauth-block">
      <p class="oauth-divider">{{ $t('oauth.orContinueWith') }}</p>

      <div class="oauth-list">
        <a
          v-for="prov in oauthProviders"
          :key="prov.provider_key"
          :href="`/api/auth/oauth/${encodeURIComponent(prov.provider_key)}?redirect=${encodeURIComponent(oauthRedirect)}`"
          class="oauth-button"
        >
          <!-- Google icon -->
          <svg v-if="prov.provider_type === 'google'" class="provider-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
            <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
            <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"/>
            <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"/>
          </svg>
          <!-- GitHub icon -->
          <svg v-else-if="prov.provider_type === 'github'" class="provider-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="currentColor" fill-rule="evenodd" clip-rule="evenodd" d="M12 2C6.477 2 2 6.484 2 12.017c0 4.425 2.865 8.18 6.839 9.504.5.092.682-.217.682-.483 0-.237-.008-.868-.013-1.703-2.782.605-3.369-1.343-3.369-1.343-.454-1.158-1.11-1.466-1.11-1.466-.908-.62.069-.608.069-.608 1.003.07 1.53 1.032 1.53 1.032.892 1.53 2.341 1.088 2.91.832.092-.647.35-1.088.636-1.338-2.22-.253-4.555-1.113-4.555-4.951 0-1.093.39-1.988 1.029-2.688-.103-.253-.446-1.272.098-2.65 0 0 .84-.27 2.75 1.026A9.564 9.564 0 0112 6.844c.85.004 1.705.115 2.504.337 1.909-1.296 2.747-1.027 2.747-1.027.546 1.379.202 2.398.1 2.651.64.7 1.028 1.595 1.028 2.688 0 3.848-2.339 4.695-4.566 4.943.359.309.678.92.678 1.855 0 1.338-.012 2.419-.012 2.747 0 .268.18.58.688.482A10.019 10.019 0 0022 12.017C22 6.484 17.522 2 12 2z"/>
          </svg>
          <!-- Facebook icon -->
          <svg v-else-if="prov.provider_type === 'facebook'" class="provider-icon" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="#1877F2" d="M24 12.073c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.99 4.388 10.954 10.125 11.854v-8.385H7.078v-3.47h3.047V9.43c0-3.007 1.792-4.669 4.533-4.669 1.312 0 2.686.235 2.686.235v2.953H15.83c-1.491 0-1.956.925-1.956 1.874v2.25h3.328l-.532 3.47h-2.796v8.385C19.612 23.027 24 18.062 24 12.073z"/>
          </svg>
          <!-- Custom / OIDC shield icon -->
          <svg v-else class="provider-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <rect width="18" height="11" x="3" y="11" rx="2" ry="2"/>
            <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
          </svg>
          <span>{{ $t('oauth.signInWith', { name: prov.name }) }}</span>
        </a>
      </div>
    </div>

    <footer class="sheet-footer">
      {{ $t('auth.noAccount') }}
      <NuxtLink to="/register">{{ $t('auth.registerHere') }}</NuxtLink>
    </footer>
  </section>
</template>

<style scoped>
.auth-sheet {
  position: relative;
  padding: 1.5rem 1.5rem 1.35rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}
.sheet-masthead {
  display: grid;
  gap: 0.35rem;
  padding-bottom: 1rem;
  border-bottom: 1px solid var(--border-hairline);
}
.sheet-masthead h1 {
  font-size: 1.45rem;
  line-height: 1.2;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}
.sheet-lede { max-width: 42ch; color: var(--ink-secondary); font-size: 0.84rem; line-height: 1.55; }
.sheet-alert {
  display: grid;
  grid-template-columns: 1.1rem minmax(0, 1fr);
  gap: 0.55rem;
  margin-top: 0.9rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.8125rem;
  line-height: 1.5;
}
.notice-mark { font: 700 0.75rem/1.5 var(--font-mono); }
.flow-steps {
  display: flex;
  margin: 1rem 0 0;
  padding: 0;
  list-style: none;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  overflow: hidden;
  background: var(--bg-canvas);
}
.flow-steps li {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 0.45rem;
  min-width: 0;
  padding: 0.55rem 0.65rem;
  border-right: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font: 600 0.65rem/1.3 var(--font-mono);
  letter-spacing: 0.04em;
  text-transform: uppercase;
}
.flow-steps li:last-child { border-right: 0; }
.flow-steps li[data-state="current"] { color: var(--ink-primary); box-shadow: inset 0 -2px 0 var(--accent-teal); background: var(--bg-panel); }
.flow-steps li[data-state="done"] { color: var(--accent-teal); }
.step-no { flex: none; font-weight: 700; }
.auth-form { display: grid; gap: 0.95rem; margin-top: 1rem; }
.field { display: grid; gap: 0.35rem; }
.field label { color: var(--ink-secondary); font-size: 0.78rem; font-weight: 600; }
.field input {
  width: 100%;
  min-height: 44px;
  padding: 0.6rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.88rem;
  line-height: 1.4;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}
.field input::placeholder { color: var(--ink-muted); }
.field input:focus { border-color: var(--accent-teal); outline: none; box-shadow: 0 0 0 2px var(--accent-teal-dim); }
.field input:disabled { background: var(--bg-chrome); color: var(--ink-muted); cursor: not-allowed; }
.verification-note {
  display: grid;
  grid-template-columns: 1.1rem minmax(0, 1fr);
  gap: 0.55rem;
  padding: 0.65rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font-size: 0.8rem;
  line-height: 1.5;
}
.verification-note .notice-mark { color: var(--accent-amber); }
.primary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 44px;
  padding: 0.6rem 0.9rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.88rem;
  font-weight: 650;
  cursor: pointer;
  transition: filter 0.15s ease;
}
.primary-action:hover:not(:disabled) { filter: brightness(1.06); }
.primary-action:disabled { opacity: 0.55; cursor: not-allowed; }
.text-action {
  justify-self: start;
  padding: 0.3rem 0;
  border: 0;
  background: none;
  color: var(--accent-teal);
  font-size: 0.78rem;
  font-weight: 600;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}
.text-action:disabled { opacity: 0.6; cursor: not-allowed; }
.spinner { width: 0.85rem; height: 0.85rem; border: 2px solid currentColor; border-top-color: transparent; border-radius: 50%; animation: spin 0.7s linear infinite; }
.oauth-block { display: grid; gap: 0.7rem; margin-top: 1.1rem; padding-top: 1rem; border-top: 1px solid var(--border-hairline); }
.oauth-divider { display: flex; align-items: center; gap: 0.6rem; color: var(--ink-muted); font: 600 0.65rem/1.2 var(--font-mono); letter-spacing: 0.06em; text-transform: uppercase; }
.oauth-divider::before,
.oauth-divider::after { content: ""; flex: 1; height: 1px; background: var(--border-hairline); }
.oauth-list { display: grid; gap: 0.5rem; }
.oauth-button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.55rem;
  min-height: 44px;
  padding: 0.5rem 0.75rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.8125rem;
  font-weight: 600;
  text-decoration: none;
  transition: background 0.15s ease, border-color 0.15s ease;
}
.oauth-button:hover { border-color: var(--border-strong); background: var(--bg-elevated); }
.provider-icon { flex: none; width: 1rem; height: 1rem; }
.sheet-footer { margin-top: 1.1rem; padding-top: 0.9rem; border-top: 1px solid var(--border-hairline); color: var(--ink-muted); font-size: 0.8rem; text-align: center; }
.sheet-footer a { margin-left: 0.25rem; color: var(--accent-teal); font-weight: 600; text-decoration: underline; text-underline-offset: 3px; }
.auth-sheet :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 480px) {
  .auth-sheet { padding: 1.15rem 1rem 1rem; }
  .sheet-masthead h1 { font-size: 1.3rem; }
  .flow-steps li { padding: 0.5rem 0.45rem; font-size: 0.6rem; }
}
@media (prefers-reduced-motion: reduce) {
  .spinner { animation: none; }
  .primary-action, .oauth-button, .field input { transition: none; }
}
</style>
