import { computed, onMounted, watch } from 'vue'

export type WorkspaceTheme = 'light' | 'system' | 'dark'

const STORAGE_KEY = 'mensetsu.workspace-theme'

function resolveDark(mode: WorkspaceTheme): boolean {
  if (mode === 'dark') return true
  if (mode === 'light') return false
  if (typeof window === 'undefined') return false
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

function applyThemeClass(mode: WorkspaceTheme) {
  if (typeof document === 'undefined') return
  const dark = resolveDark(mode)
  document.documentElement.classList.toggle('dark', dark)
  document.documentElement.dataset.theme = dark ? 'dark' : 'light'
}

export function useWorkspaceTheme() {
  const theme = useState<WorkspaceTheme>('mensetsu-workspace-theme', () => 'system')
  const initialized = useState<boolean>('mensetsu-workspace-theme-init', () => false)

  const resolvedTheme = computed<'light' | 'dark'>(() =>
    resolveDark(theme.value) ? 'dark' : 'light'
  )

  const setTheme = (next: WorkspaceTheme) => {
    theme.value = next
    if (typeof window !== 'undefined') {
      try {
        window.localStorage.setItem(STORAGE_KEY, next)
      } catch {
      }
    }
    applyThemeClass(next)
  }

  onMounted(() => {
    if (!initialized.value) {
      initialized.value = true
      try {
        const stored = window.localStorage.getItem(STORAGE_KEY)
        if (stored === 'light' || stored === 'dark' || stored === 'system') {
          theme.value = stored
        }
      } catch {
      }
      applyThemeClass(theme.value)

      const media = window.matchMedia('(prefers-color-scheme: dark)')
      media.addEventListener('change', () => {
        if (theme.value === 'system') {
          applyThemeClass('system')
        }
      })
    }
  })

  watch(theme, (next) => {
    applyThemeClass(next)
  })

  return {
    theme,
    resolvedTheme,
    setTheme,
  }
}
