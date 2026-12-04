<script setup lang="ts">
import LocaleSwitcher from '~/components/navigation/LocaleSwitcher.vue'

const route = useRoute()
const localePath = useLocalePath()
</script>

<template>
  <div class="wb-shell auth-shell">
    <header class="auth-header">
      <div class="auth-header-inner">
        <NuxtLink :to="localePath('/login')" class="auth-brand" aria-label="Mensetsu sign in">
          <span class="auth-brand-mark" aria-hidden="true">面</span>
          <span>Mensetsu</span>
        </NuxtLink>

        <nav class="auth-nav" aria-label="Account navigation">
          <NuxtLink
            :to="localePath('/login')"
            :aria-current="route.path === localePath('/login') ? 'page' : undefined"
            class="auth-nav-link"
            active-class="is-active"
          >
            {{ $t('navigation.signIn') }}
          </NuxtLink>
          <NuxtLink
            :to="localePath('/register')"
            :aria-current="route.path === localePath('/register') ? 'page' : undefined"
            class="auth-nav-cta"
          >
            {{ $t('navigation.register') }}
          </NuxtLink>
          <LocaleSwitcher />
        </nav>
      </div>
    </header>

    <main id="main-content" class="auth-main">
      <aside class="auth-brief">
        <h1 class="auth-headline">{{ $t('auth.prepareHeadline') }}</h1>
        <p class="auth-intro">{{ $t('auth.prepareIntro') }}</p>

        <ol class="auth-steps">
          <li class="auth-step">
            <span class="auth-step-num">01</span>
            <div>
              <p class="auth-step-title">{{ $t('auth.prepareStepTarget') }}</p>
              <p class="auth-step-desc">{{ $t('auth.prepareStepTargetDescription') }}</p>
            </div>
          </li>
          <li class="auth-step">
            <span class="auth-step-num">02</span>
            <div>
              <p class="auth-step-title">{{ $t('auth.prepareStepEvidence') }}</p>
              <p class="auth-step-desc">{{ $t('auth.prepareStepEvidenceDescription') }}</p>
            </div>
          </li>
          <li class="auth-step">
            <span class="auth-step-num">03</span>
            <div>
              <p class="auth-step-title">{{ $t('auth.prepareStepStudy') }}</p>
              <p class="auth-step-desc">{{ $t('auth.prepareStepStudyDescription') }}</p>
            </div>
          </li>
        </ol>

        <p class="auth-disclaimer">{{ $t('auth.prepareDisclaimer') }}</p>
      </aside>

      <section class="auth-form-col">
        <slot />
      </section>
    </main>

    <footer class="auth-footer">
      {{ $t('auth.workspaceFooter') }}
    </footer>
  </div>
</template>

<style scoped>
.auth-header {
  background: var(--bg-chrome);
  border-bottom: 1px solid var(--border-hairline);
}

.auth-header-inner {
  max-width: 78rem;
  margin: 0 auto;
  height: 3rem;
  padding: 0 1.25rem;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
}

.auth-brand {
  display: inline-flex;
  align-items: center;
  gap: 0.55rem;
  color: var(--ink-primary);
  text-decoration: none;
  font-size: 0.9rem;
  font-weight: 650;
}

.auth-brand-mark {
  display: grid;
  place-items: center;
  width: 1.65rem;
  height: 1.65rem;
  border-radius: 3px;
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--accent-teal);
  font-size: 0.78rem;
  font-weight: 700;
}

.auth-nav {
  display: flex;
  align-items: center;
  gap: 0.65rem;
}

.auth-nav-link {
  padding: 0.35rem 0.6rem;
  color: var(--ink-muted);
  text-decoration: none;
  font-size: 0.8125rem;
  font-weight: 500;
}

.auth-nav-link:hover,
.auth-nav-link.is-active {
  color: var(--ink-primary);
}

.auth-nav-cta {
  display: inline-flex;
  align-items: center;
  padding: 0.4rem 0.75rem;
  border-radius: 3px;
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  text-decoration: none;
  font-size: 0.8rem;
  font-weight: 650;
}

.auth-nav-cta:hover {
  background: var(--accent-teal-hover);
}

.auth-main {
  flex: 1;
  width: 100%;
  max-width: 72rem;
  margin: 0 auto;
  padding: 2.5rem 1.25rem;
  display: grid;
  gap: 2.5rem;
  align-items: center;
}

.auth-brief {
  display: none;
  max-width: 34rem;
}

.auth-headline {
  margin: 0;
  font-size: 2rem;
  line-height: 1.15;
  font-weight: 650;
  letter-spacing: -0.025em;
  color: var(--ink-primary);
}

.auth-intro {
  margin: 1rem 0 0;
  color: var(--ink-secondary);
  font-size: 0.9375rem;
  line-height: 1.6;
}

.auth-steps {
  margin: 1.75rem 0 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid var(--border-hairline);
}

.auth-step {
  display: flex;
  gap: 0.9rem;
  padding: 0.95rem 0;
  border-bottom: 1px solid var(--border-hairline);
}

.auth-step-num {
  width: 1.6rem;
  flex: none;
  font: 600 0.75rem/1.5 "JetBrains Mono", ui-monospace, monospace;
  color: var(--accent-teal);
}

.auth-step-title {
  margin: 0;
  font-size: 0.875rem;
  font-weight: 600;
  color: var(--ink-primary);
}

.auth-step-desc {
  margin: 0.25rem 0 0;
  font-size: 0.8125rem;
  line-height: 1.5;
  color: var(--ink-muted);
}

.auth-disclaimer {
  margin: 1rem 0 0;
  font-size: 0.75rem;
  line-height: 1.5;
  color: var(--ink-muted);
}

.auth-form-col {
  width: 100%;
  max-width: 28rem;
  margin: 0 auto;
}

.auth-footer {
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  padding: 0.9rem 1.25rem;
  text-align: center;
  color: var(--ink-muted);
  font: 500 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace;
}

@media (min-width: 1024px) {
  .auth-main {
    grid-template-columns: minmax(0, 1.1fr) minmax(22rem, 28rem);
    gap: 4rem;
  }
  .auth-brief {
    display: block;
  }
}
</style>
