<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { onClickOutside, useEventListener } from '@vueuse/core'
import { Languages, ChevronDown } from 'lucide-vue-next'

interface Props {
  placement?: 'top' | 'bottom'
}

const props = withDefaults(defineProps<Props>(), {
  placement: 'bottom',
})

const { locale, setLocale } = useI18n()
const isOpen = ref(false)
const containerRef = ref<HTMLElement | null>(null)

const availableLocales = [
  { code: 'en', label: 'EN', fullName: 'English' },
  { code: 'ja', label: '日本語', fullName: '日本語' },
  { code: 'fr', label: 'FR', fullName: 'Français' },
] as const

type LocaleCode = (typeof availableLocales)[number]['code']

/**
 * Short label for the active locale's dropdown trigger (e.g. `EN`, `日本語`),
 * falling back to the uppercased locale code when it is not in the known list.
 */
const currentLocaleDisplay = computed(() => {
  const found = availableLocales.find((l) => l.code === locale.value)
  return found?.label || locale.value.toUpperCase()
})

/**
 * Switch the active i18n locale and close the dropdown.
 *
 * @param code Locale code to activate; must be one of `availableLocales`.
 * @returns Promise that resolves once the locale change has been applied.
 */
const changeLocale = async (code: LocaleCode) => {
  await setLocale(code)
  isOpen.value = false
}

onClickOutside(containerRef, () => {
  isOpen.value = false
})

useEventListener('keydown', (e: KeyboardEvent) => {
  if (e.key === 'Escape' && isOpen.value) {
    isOpen.value = false
  }
})
</script>

<template>
  <div ref="containerRef" class="locale-switcher">
    <button
      type="button"
      class="locale-trigger"
      :aria-expanded="isOpen"
      aria-label="Switch Language"
      @click="isOpen = !isOpen"
    >
      <Languages class="locale-icon" aria-hidden="true" />
      <span>{{ currentLocaleDisplay }}</span>
      <ChevronDown class="locale-caret" aria-hidden="true" />
    </button>

    <div v-if="isOpen" class="locale-menu" :class="{ 'is-top': placement === 'top' }" role="menu">
      <button
        v-for="l in availableLocales"
        :key="l.code"
        type="button"
        class="locale-option"
        :class="{ 'is-active': locale === l.code }"
        role="menuitemradio"
        :aria-checked="locale === l.code"
        @click="changeLocale(l.code)"
      >
        <span>{{ l.fullName }}</span>
        <span v-if="locale === l.code" class="locale-check" aria-hidden="true">✓</span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.locale-switcher {
  position: relative;
  display: inline-block;
}

.locale-trigger {
  display: inline-flex;
  align-items: center;
  gap: 0.4rem;
  min-height: 2.4rem;
  padding: 0.35rem 0.7rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  transition: background-color 150ms ease, border-color 150ms ease, color 150ms ease;
}

.locale-trigger:hover {
  background: var(--bg-elevated);
  border-color: var(--border-strong);
  color: var(--ink-primary);
}

.locale-icon,
.locale-caret {
  width: 0.9rem;
  height: 0.9rem;
}

.locale-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 0.45rem);
  z-index: 60;
  width: 10.5rem;
  padding: 0.3rem;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-strong);
  background: var(--bg-panel);
  box-shadow: var(--shadow-float);
  text-align: left;
  display: grid;
  gap: 0.1rem;
}

.locale-menu.is-top {
  top: auto;
  bottom: calc(100% + 0.45rem);
}

.locale-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: 2.25rem;
  padding: 0.4rem 0.7rem;
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-secondary);
  font-size: 0.84rem;
  font-weight: 500;
  text-align: left;
  cursor: pointer;
}

.locale-option:hover {
  background: var(--bg-elevated);
  color: var(--ink-primary);
}

.locale-option.is-active {
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-weight: 650;
}

.locale-check {
  font-size: 0.78rem;
  color: var(--brand-blue);
}

@media (max-width: 560px) {
  .locale-trigger {
    min-height: 44px;
    min-width: 44px;
    justify-content: center;
  }
  .locale-caret {
    display: none;
  }
}
</style>
