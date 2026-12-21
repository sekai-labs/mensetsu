import { ref, computed } from 'vue'
import { useRoute } from 'vue-router'
import {
  LayoutGrid,
  Briefcase,
  Workflow,
  FileText,
  Send,
  User,
  KeyRound,
  SlidersHorizontal,
  ShieldCheck,
  Coins,
  Puzzle,
  LayoutDashboard,
  Cpu,
  Users,
} from 'lucide-vue-next'
import { WORKSPACE_NAV_SECTIONS } from '~/components/navigation/types'
import { useAuthService } from '~/features/auth/services/auth.service'

export interface NavItem {
  id: string
  to: string
  label: string
  icon: unknown
  badge?: string
  match?: () => boolean
}

export interface NavGroup {
  id: string
  title?: string
  collapsible?: boolean
  items: NavItem[]
}

export function useNavigation() {
  const route = useRoute()
  const { t, te } = useI18n()
  const { user } = useAuthService()

  const isSidebarCollapsed = useState<boolean>('nav-sidebar-collapsed', () => false)
  const expandedGroups = useState<Record<string, boolean>>('nav-expanded-groups', () => ({
    main: true,
    workspace: true,
    account: true,
    ai: true,
    admin: true,
  }))

  const toggleSidebar = () => {
    isSidebarCollapsed.value = !isSidebarCollapsed.value
  }

  const isGroupExpanded = (groupId: string) => {
    return expandedGroups.value[groupId] !== false
  }

  const toggleGroup = (groupId: string) => {
    expandedGroups.value[groupId] = !isGroupExpanded(groupId)
  }

  const labelOrFallback = (key?: string, fallback?: string) => {
    if (!key) return fallback || ''
    return te(key) ? t(key) : (fallback || key)
  }

  const isPathActive = (path: string, exact = false) => {
    if (exact) return route.path === path
    return route.path === path || route.path.startsWith(`${path}/`)
  }

  const workspaceMainGroup = computed<NavGroup>(() => ({
    id: 'main',
    title: 'Workspace',
    collapsible: true,
    items: [
      {
        id: 'overview',
        to: '/dashboard',
        label: labelOrFallback('navigation.items.overview', 'Overview'),
        icon: LayoutGrid,
        match: () => route.path === '/dashboard',
      },
      {
        id: 'workspaces',
        to: '/interviews',
        label: labelOrFallback('dashboard.shortcuts.workspaces', 'Workspaces'),
        icon: Briefcase,
        match: () => route.path === '/interviews',
      },
      {
        id: 'workflows',
        to: '/workflows',
        label: labelOrFallback('navigation.workflows', 'Workflows'),
        icon: Workflow,
        match: () => isPathActive('/workflows'),
      },
      {
        id: 'cvs',
        to: '/cvs',
        label: labelOrFallback('navigation.items.cvLibrary', 'CV Library'),
        icon: FileText,
        match: () => isPathActive('/cvs'),
      },
      {
        id: 'applications',
        to: '/applications',
        label: labelOrFallback('dashboard.shortcuts.applications', 'Applications'),
        icon: Send,
        match: () => isPathActive('/applications'),
      },
    ],
  }))

  const getWorkspaceSubGroups = (workspaceId: string): NavGroup[] => {
    if (!workspaceId) return []
    const encodedId = encodeURIComponent(workspaceId)
    return WORKSPACE_NAV_SECTIONS.map((section) => ({
      id: `ws-${section.title.toLowerCase()}`,
      title: labelOrFallback(section.titleKey, section.title),
      collapsible: true,
      items: section.items.map((item) => {
        const target = `/interviews/${encodedId}/${item.path}`
        return {
          id: item.id,
          to: target,
          label: labelOrFallback(item.nameKey, item.name),
          icon: item.icon,
          badge: item.badge,
          match: () => isPathActive(target),
        }
      }),
    }))
  }

  const workspaceUtilityItems = computed<NavItem[]>(() => {
    const items: NavItem[] = [
      {
        id: 'settings',
        to: '/settings',
        label: labelOrFallback('navigation.items.settings', 'Settings'),
        icon: SlidersHorizontal,
        match: () => isPathActive('/settings') || isPathActive('/profile'),
      },
    ]
    if (user.value?.role === 'admin') {
      items.push({
        id: 'admin',
        to: '/admin',
        label: 'Admin dashboard',
        icon: ShieldCheck,
        match: () => isPathActive('/admin'),
      })
    }
    return items
  })

  const settingsGroups = computed<NavGroup[]>(() => [
    {
      id: 'account',
      title: 'Account',
      collapsible: true,
      items: [
        {
          id: 'profile',
          to: '/profile',
          label: 'Profile',
          icon: User,
          match: () => route.path === '/profile',
        },
        {
          id: 'security',
          to: '/settings?tab=security',
          label: 'Security & 2FA',
          icon: ShieldCheck,
          match: () => route.path === '/settings' && route.query.tab === 'security',
        },
        {
          id: 'usage',
          to: '/settings?tab=usage',
          label: 'Token usage',
          icon: Coins,
          match: () => route.path === '/settings' && route.query.tab === 'usage',
        },
      ],
    },
    {
      id: 'ai',
      title: 'AI & Integrations',
      collapsible: true,
      items: [
        {
          id: 'providers',
          to: '/settings?tab=providers',
          label: 'Provider credentials',
          icon: KeyRound,
          match: () =>
            route.path === '/settings' &&
            (!route.query.tab || route.query.tab === 'providers'),
        },
        {
          id: 'routing',
          to: '/settings?tab=routing',
          label: 'Model routing',
          icon: SlidersHorizontal,
          match: () => route.path === '/settings' && route.query.tab === 'routing',
        },
        {
          id: 'extension',
          to: '/settings?tab=extension',
          label: 'Browser extension',
          icon: Puzzle,
          match: () => route.path === '/settings' && route.query.tab === 'extension',
        },
      ],
    },
  ])

  const adminGroups = computed<NavGroup[]>(() => [
    {
      id: 'admin',
      title: 'Administration',
      collapsible: true,
      items: [
        {
          id: 'admin-overview',
          to: '/admin',
          label: 'Overview',
          icon: LayoutDashboard,
          match: () => route.path === '/admin',
        },
        {
          id: 'admin-tokens',
          to: '/admin/tokens',
          label: 'Token management',
          icon: Coins,
          match: () => isPathActive('/admin/tokens'),
        },
        {
          id: 'admin-models',
          to: '/admin/models',
          label: 'Models & providers',
          icon: Cpu,
          match: () => isPathActive('/admin/models'),
        },
        {
          id: 'admin-settings',
          to: '/admin/settings',
          label: 'System & guardrails',
          icon: SlidersHorizontal,
          match: () => isPathActive('/admin/settings'),
        },
        {
          id: 'admin-pipelines',
          to: '/admin/pipelines',
          label: 'Pipelines',
          icon: Workflow,
          match: () => isPathActive('/admin/pipelines'),
        },
        {
          id: 'admin-users',
          to: '/admin/users',
          label: 'Users & access',
          icon: Users,
          match: () => isPathActive('/admin/users'),
        },
      ],
    },
  ])

  return {
    isSidebarCollapsed,
    toggleSidebar,
    isGroupExpanded,
    toggleGroup,
    workspaceMainGroup,
    getWorkspaceSubGroups,
    workspaceUtilityItems,
    settingsGroups,
    adminGroups,
  }
}
