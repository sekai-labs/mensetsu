<script setup lang="ts">
import { computed } from 'vue'
import { useAuthService } from '~/features/auth/services/auth.service'

const { isAuthenticated } = useAuthService()

/**
 * Resolves the landing redirect target from the current auth state.
 *
 * @returns `/dashboard` for an authenticated session, otherwise `/login`.
 */
const destination = computed(() => (isAuthenticated.value ? '/dashboard' : '/login'))

await navigateTo(destination.value, { replace: true })
</script>

<template>
  <main class="landing-sheet" role="status" aria-live="polite" aria-busy="true">
    <h1>{{ isAuthenticated ? 'Opening your workspace…' : 'Redirecting to sign in…' }}</h1>
    <p class="landing-lede">
      {{ isAuthenticated
        ? 'Your session is active. The workspace is loading.'
        : 'No active session was found. Sign in or create an account to continue.' }}
    </p>
    <div class="landing-actions">
      <NuxtLink to="/login">{{ $t('navigation.signIn') }}</NuxtLink>
      <NuxtLink to="/register">{{ $t('navigation.register') }}</NuxtLink>
    </div>
  </main>
</template>

<style scoped>
.landing-sheet {
  width: min(100%, 32rem);
  margin: clamp(2rem, 8vh, 6rem) auto;
  padding: 1.5rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}
.landing-sheet h1 {
  font-size: 1.35rem;
  line-height: 1.25;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary);
}
.landing-lede {
  max-width: 46ch;
  margin-top: 0.55rem;
  color: var(--ink-secondary);
  font-size: 0.875rem;
  line-height: 1.55;
}
.landing-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.6rem;
  margin-top: 1.2rem;
  padding-top: 0.95rem;
  border-top: 1px solid var(--border-hairline);
}
.landing-actions a {
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 0.5rem 0.9rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.8125rem;
  font-weight: 600;
  text-decoration: none;
}
.landing-actions a:first-child {
  border-color: var(--accent-teal);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-weight: 650;
}
.landing-actions a:hover {
  border-color: var(--border-strong);
  background: var(--bg-elevated);
}
.landing-actions a:first-child:hover {
  background: var(--accent-teal);
  border-color: var(--accent-teal);
  filter: brightness(1.06);
}
.landing-sheet :focus-visible {
  outline: 2px solid var(--accent-teal);
  outline-offset: 2px;
}
</style>
