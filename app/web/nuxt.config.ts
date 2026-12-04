import { fileURLToPath } from 'node:url'
import { defineNuxtConfig } from 'nuxt/config'
export default defineNuxtConfig({
  compatibilityDate: '2024-11-01',
  runtimeConfig: {
    public: {
      demoMode: false,
    },
  },
  devtools: { enabled: false },
  modules: ['@nuxtjs/tailwindcss', '@nuxtjs/i18n'],
  // jsdom (via isomorphic-dompurify in MarkdownRenderer) lazily requires
  // `undici`; @vercel/nft does not trace that dynamic require. traceInclude
  // entries are repo-relative file paths, not bare module names, so resolve
  // the real entry point of the installed package.
  nitro: {
    externals: {
      traceInclude: [fileURLToPath(new URL('./node_modules/undici/index.js', import.meta.url))],
    },
  },
  i18n: {
    strategy: 'no_prefix',
    defaultLocale: 'en',
    langDir: '../locales',
    locales: [
      { code: 'en', iso: 'en-US', name: 'English', file: 'en.json' },
      { code: 'ja', iso: 'ja-JP', name: '日本語', file: 'ja.json' },
      { code: 'fr', iso: 'fr-FR', name: 'Français', file: 'fr.json' },
    ],
    detectBrowserLanguage: {
      useCookie: true,
      cookieKey: 'mensetsu_locale',
      redirectOn: 'root',
      fallbackLocale: 'en',
    },
  },
  css: ['~/assets/css/main.css'],
  postcss: {
    plugins: {
      'postcss-nested': {},
      'tailwindcss/nesting': false,
    },
  },
  alias: {
    '@mensetsu/contracts': fileURLToPath(new URL('../../contracts/rest/src/index.ts', import.meta.url)),
  },
  vite: {
    optimizeDeps: {
      include: [
        '@vue-flow/core',
        '@vueuse/core',
        'lucide-vue-next',
      ],
    },
  },
  app: {
    head: {
      title: 'Mensetsu | Evidence-Backed Technical Interview Workspace',
      meta: [
        { charset: 'utf-8' },
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'description', content: 'AI-driven, evidence-backed technical interview preparation workspace for engineers and systems architects.' }
      ],
      link: [
        { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
        { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: '' },
        { rel: 'stylesheet', href: 'https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500;600&display=swap' },
        { rel: 'icon', type: 'image/svg+xml', href: '/favicon.svg' },
        { rel: 'apple-touch-icon', href: '/logo.svg' }
      ]
    }
  }
})
