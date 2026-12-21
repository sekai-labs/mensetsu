<script setup lang="ts">
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { Eye, EyeOff, AlertCircle } from 'lucide-vue-next'
import { useAuthService } from '~/features/auth/services/auth.service'

definePageMeta({
  layout: 'auth',
})

const router = useRouter()
const localePath = useLocalePath()
const { register } = useAuthService()

const name = ref('')
const email = ref('')
const password = ref('')
const showPassword = ref(false)
const isLoading = ref(false)
const errorMessage = ref('')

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
  <section class="auth-card" aria-labelledby="create-account-title">
    <header class="card-head">
      <h1 id="create-account-title">{{ $t('auth.createAccountTitle') }}</h1>
      <p class="card-subtitle">{{ $t('auth.createAccountSubtitle') }}</p>
    </header>

    <div v-if="errorMessage" class="alert-banner" role="alert">
      <AlertCircle class="alert-icon" aria-hidden="true" />
      <span>{{ errorMessage }}</span>
    </div>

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
        <div class="password-wrap">
          <input
            id="password"
            v-model="password"
            name="password"
            :type="showPassword ? 'text' : 'password'"
            autocomplete="new-password"
            :placeholder="$t('auth.passwordPlaceholder')"
            :disabled="isLoading"
            required
          />
          <button
            type="button"
            class="password-toggle"
            :aria-label="showPassword ? 'Hide password' : 'Show password'"
            :aria-pressed="showPassword"
            @click="showPassword = !showPassword"
          >
            <EyeOff v-if="showPassword" class="toggle-icon" aria-hidden="true" />
            <Eye v-else class="toggle-icon" aria-hidden="true" />
          </button>
        </div>
      </div>

      <button type="submit" class="primary-action" :disabled="isLoading">
        <span v-if="isLoading" class="spinner" aria-hidden="true"></span>
        <span>{{ isLoading ? $t('common.loading') : $t('auth.createAccountButton') }}</span>
      </button>
    </form>

    <footer class="card-footer">
      <span>{{ $t('auth.alreadyHaveAccount') }}</span>
      <NuxtLink :to="localePath('/login')">{{ $t('auth.signInHere') }}</NuxtLink>
    </footer>
  </section>
</template>

<style scoped>
.auth-card {
  padding: 1.75rem 1.65rem 1.5rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  background: var(--bg-panel);
  box-shadow: var(--shadow-low);
  color: var(--ink-primary);
}

.card-head {
  display: grid;
  gap: 0.3rem;
}

.card-head h1 {
  margin: 0;
  font-size: 1.375rem;
  line-height: 1.25;
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--ink-primary);
}

.card-subtitle {
  margin: 0;
  color: var(--ink-muted);
  font-size: 0.85rem;
  line-height: 1.5;
}

.alert-banner {
  display: flex;
  align-items: flex-start;
  gap: 0.55rem;
  margin-top: 1.1rem;
  padding: 0.65rem 0.8rem;
  border: 1px solid var(--accent-coral-border);
  border-radius: var(--radius-sm);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  font-size: 0.8125rem;
  line-height: 1.45;
}

.alert-icon {
  width: 0.95rem;
  height: 0.95rem;
  margin-top: 0.12rem;
  flex: none;
}

.auth-form {
  display: grid;
  gap: 0.95rem;
  margin-top: 1.25rem;
}

.field {
  display: grid;
  gap: 0.35rem;
}

.field label {
  color: var(--ink-secondary);
  font-size: 0.8rem;
  font-weight: 600;
}

.field input {
  width: 100%;
  height: 2.5rem;
  padding: 0 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.875rem;
  line-height: 1.4;
  transition: border-color 140ms ease, box-shadow 140ms ease;
}

.field input::placeholder {
  color: var(--ink-muted);
}

.field input:focus {
  border-color: var(--brand-blue);
  outline: none;
  box-shadow: 0 0 0 3px var(--accent-teal-dim);
}

.field input:disabled {
  background: var(--bg-elevated);
  color: var(--ink-muted);
  cursor: not-allowed;
}

.password-wrap {
  position: relative;
}

.password-wrap input {
  padding-right: 2.5rem;
}

.password-toggle {
  position: absolute;
  inset: 0 0 0 auto;
  width: 2.4rem;
  display: grid;
  place-items: center;
  border: 0;
  background: transparent;
  color: var(--ink-muted);
  cursor: pointer;
}

.password-toggle:hover {
  color: var(--ink-primary);
}

.toggle-icon {
  width: 0.95rem;
  height: 0.95rem;
}

.primary-action {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  width: 100%;
  height: 2.55rem;
  margin-top: 0.25rem;
  padding: 0 1rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 140ms ease;
}

.primary-action:hover:not(:disabled) {
  background: var(--btn-primary-hover);
}

.primary-action:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}

.spinner {
  width: 0.85rem;
  height: 0.85rem;
  border: 2px solid currentColor;
  border-top-color: transparent;
  border-radius: 50%;
  animation: spin 0.7s linear infinite;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.35rem;
  margin-top: 1.35rem;
  padding-top: 1.05rem;
  border-top: 1px solid var(--border-hairline);
  color: var(--ink-muted);
  font-size: 0.8125rem;
}

.card-footer a {
  color: var(--ink-primary);
  font-weight: 600;
  text-decoration: none;
}

.card-footer a:hover {
  text-decoration: underline;
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 480px) {
  .auth-card {
    padding: 1.35rem 1.15rem 1.2rem;
  }
}
</style>
