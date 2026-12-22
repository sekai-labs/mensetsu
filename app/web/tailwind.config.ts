import type { Config } from 'tailwindcss'
export default {
  darkMode: 'class',
  content: [
    './components/**/*.{vue,ts}',
    './layouts/**/*.vue',
    './pages/**/*.vue',
    './features/**/*.{vue,ts}',
    './plugins/**/*.ts',
    './app.vue',
    './error.vue',
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          DEFAULT: '#2b59c3',
          hover: '#185cc0',
        },
        surface: {
          base: 'var(--surface-card, #ffffff)',
          elevated: 'var(--bg-main, #fafafa)',
          border: 'var(--border-color, #e8e8e8)',
        },
        text: {
          primary: 'var(--text-primary, #262626)',
          muted: 'var(--text-muted, #595959)',
        },
        slate: {
          850: '#232529',
          950: '#191a1c',
        },
      },
      fontFamily: {
        sans: ['Albert Sans', 'ui-sans-serif', 'system-ui', '-apple-system', 'sans-serif'],
        mono: ['ui-monospace', 'SFMono-Regular', 'Consolas', 'monospace'],
      },
    },
  },
  plugins: [],
} satisfies Config
