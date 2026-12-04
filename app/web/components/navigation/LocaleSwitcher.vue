<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { onClickOutside, useEventListener } from '@vueuse/core'
import { Languages, ChevronDown } from 'lucide-vue-next'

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

    <div v-if="isOpen" class="locale-menu" role="menu">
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
  gap: 0.35rem;
  min-height: 2rem;
  padding: 0.25rem 0.5rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline, #252a34);
  background: transparent;
  color: var(--ink-muted, #8b949e);
  font: 600 0.68rem/1 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.03em;
  cursor: pointer;
}

.locale-trigger:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.locale-icon,
.locale-caret {
  width: 0.85rem;
  height: 0.85rem;
}

.locale-menu {
  position: absolute;
  right: 0;
  top: calc(100% + 0.35rem);
  z-index: 60;
  width: 10rem;
  padding: 0.25rem 0;
  border-radius: 3px;
  border: 1px solid var(--border-strong, #363e4d);
  background: var(--bg-panel, #14171c);
  box-shadow: 0 12px 28px rgb(15 23 42 / 0.14);
  text-align: left;
}

.locale-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 0.45rem 0.7rem;
  border: 0;
  border-left: 2px solid transparent;
  background: transparent;
  color: var(--ink-secondary, #b1bac4);
  font-size: 0.76rem;
  text-align: left;
  cursor: pointer;
}

.locale-option:hover {
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.locale-option.is-active {
  border-left-color: var(--accent-teal, #2dd4bf);
  background: var(--bg-active, #202731);
  color: var(--accent-teal, #2dd4bf);
  font-weight: 600;
}

.locale-check {
  font-size: 0.68rem;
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
