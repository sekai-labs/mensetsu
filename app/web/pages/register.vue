<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthService } from '~/features/auth/services/auth.service'

definePageMeta({
  layout: 'auth',
})

const router = useRouter()
const { register } = useAuthService()

const name = ref('')
const email = ref('')
const password = ref('')
const isLoading = ref(false)
const errorMessage = ref('')

/**
 * Creates an account with the trimmed form values, then navigates to the dashboard.
 *
 * Clears prior errors, toggles the shared loading flag, and surfaces the API
 * error message (or a generic fallback) in `errorMessage` on failure.
 *
 * @returns Resolves once registration and navigation finish.
 */
const handleRegister = async () => {
  errorMessage.value = ''
  isLoading.value = true
  try {
    await register({
      name: name.value.trim(),
      email: email.value.trim(),
      password: password.value,
    })
    await router.push('/dashboard')
  } catch (err: unknown) {
    if (err && typeof err === 'object' && 'message' in err && typeof err.message === 'string') {
      errorMessage.value = err.message
    } else {
      errorMessage.value = 'Failed to register account. Please check your information.'
    }
  } finally {
    isLoading.value = false
  }
}
</script>

<template>
  <section class="auth-sheet" aria-labelledby="create-account-title">
    <header class="sheet-masthead">
      <h1 id="create-account-title">{{ $t('auth.createAccountTitle') }}</h1>
      <p class="sheet-lede">{{ $t('auth.createAccountSubtitle') }}</p>
    </header>

    <p v-if="errorMessage" class="sheet-alert" role="alert">
      <span class="notice-mark" aria-hidden="true">!</span>
      <span>{{ errorMessage }}</span>
    </p>

    <form class="auth-form" :aria-busy="isLoading" @submit.prevent="handleRegister">
      <div class="field">
        <label for="name">{{ $t('auth.fullName') }}</label>
        <input
          id="name"
          v-model="name"
          name="name"
          type="text"
          autocomplete="name"
          placeholder="Ada Lovelace"
          :disabled="isLoading"
          required
        />
      </div>

      <div class="field">
        <label for="email">{{ $t('auth.emailWorkOrPersonal') }}</label>
        <input
          id="email"
          v-model="email"
          name="email"
          type="email"
          autocomplete="email"
          placeholder="engineer@company.com"
          :disabled="isLoading"
          required
        />
      </div>

      <div class="field">
        <label for="password">{{ $t('auth.passwordHint') }}</label>
        <input
          id="password"
          v-model="password"
          name="password"
          type="password"
          autocomplete="new-password"
          :placeholder="$t('auth.passwordPlaceholder')"
          :disabled="isLoading"
          required
        />
      </div>

      <button type="submit" class="primary-action" :disabled="isLoading">
        <span v-if="isLoading" class="spinner" aria-hidden="true"></span>
        <span>{{ isLoading ? $t('common.loading') : $t('auth.createAccountButton') }}</span>
      </button>
    </form>

    <footer class="sheet-footer">
      {{ $t('auth.alreadyHaveAccount') }}
      <NuxtLink to="/login">{{ $t('auth.signInHere') }}</NuxtLink>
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
.sheet-masthead { display: grid; gap: 0.35rem; padding-bottom: 1rem; border-bottom: 1px solid var(--border-hairline); }
.sheet-masthead h1 { font-size: 1.45rem; line-height: 1.2; font-weight: 650; letter-spacing: -0.02em; color: var(--ink-primary); }
.sheet-lede { max-width: 44ch; color: var(--ink-secondary); font-size: 0.84rem; line-height: 1.55; }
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
.primary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  width: 100%;
  min-height: 44px;
  margin-top: 0.25rem;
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
.spinner { width: 0.85rem; height: 0.85rem; border: 2px solid currentColor; border-top-color: transparent; border-radius: 50%; animation: spin 0.7s linear infinite; }
.sheet-footer { margin-top: 1rem; padding-top: 0.9rem; border-top: 1px solid var(--border-hairline); color: var(--ink-muted); font-size: 0.8rem; text-align: center; }
.sheet-footer a { margin-left: 0.25rem; color: var(--accent-teal); font-weight: 600; text-decoration: underline; text-underline-offset: 3px; }
.auth-sheet :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 480px) {
  .auth-sheet { padding: 1.15rem 1rem 1rem; }
  .sheet-masthead h1 { font-size: 1.3rem; }
}
@media (prefers-reduced-motion: reduce) {
  .spinner { animation: none; }
  .primary-action, .field input { transition: none; }
}
</style>
