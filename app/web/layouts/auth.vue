<script setup lang="ts">
import LocaleSwitcher from '~/components/navigation/LocaleSwitcher.vue'
import { useWorkspaceTheme } from '~/composables/useWorkspaceTheme'

useWorkspaceTheme()
const localePath = useLocalePath()
</script>

<template>
  <div class="auth-split">
    <div class="auth-left">
      <header class="auth-topbar">
        <NuxtLink :to="localePath('/login')" class="auth-brand" aria-label="Mensetsu">
          <img src="/logo.svg" alt="" width="28" height="28" class="auth-brand-logo" />
          <span class="auth-brand-name">Mensetsu</span>
        </NuxtLink>

        <LocaleSwitcher />
      </header>

      <main id="main-content" class="auth-main">
        <div class="auth-stage">
          <slot />
        </div>
      </main>

      <footer class="auth-footer">
        <span>{{ $t('auth.workspaceFooter') }}</span>
      </footer>
    </div>

    <aside class="auth-right" aria-label="Mensetsu editorial illustration">
      <img
        src="/images/auth-editorial.webp"
        alt="Architectural paper arches and structured interview preparation folios"
        class="auth-hero-img"
        width="1200"
        height="1600"
      />
    </aside>
  </div>
</template>

<style scoped>
.auth-split {
  min-height: 100vh;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-family: var(--font-sans);
}

.auth-left {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.auth-topbar {
  width: 100%;
  padding: 1.25rem clamp(1.25rem, 3vw, 2.5rem);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}

.auth-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.6rem;
  color: var(--ink-primary);
  text-decoration: none;
  font-size: 1.05rem;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.auth-brand-logo {
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.42rem;
  display: block;
}

.auth-main {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 1.5rem clamp(1.25rem, 4vw, 2.5rem);
}

.auth-stage {
  width: 100%;
  max-width: 24.5rem;
}

.auth-footer {
  padding: 1.25rem clamp(1.25rem, 3vw, 2.5rem);
  text-align: center;
  color: var(--ink-muted);
  font-size: 0.75rem;
}

.auth-right {
  display: none;
}

@media (min-width: 64rem) {
  .auth-split {
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  }

  .auth-right {
    display: block;
    height: 100vh;
    position: sticky;
    top: 0;
    padding: 1.25rem;
  }

  .auth-hero-img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
    border-radius: 1.75rem;
  }
}
</style>
