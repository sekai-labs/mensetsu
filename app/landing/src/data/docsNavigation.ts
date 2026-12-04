export interface DocItem {
  id: string;
  title: string;
  description: string;
  path: string;
  badge?: string;
  tags?: string[];
}

export interface DocSection {
  title: string;
  items: DocItem[];
}

export const DOCS_SECTIONS: DocSection[] = [
  {
    title: 'For candidates',
    items: [
      {
        id: 'overview',
        title: 'Start here',
        description: 'How to prepare for one role, what to bring, and where to review your results.',
        path: '/docs',
        badge: 'Guide',
        tags: ['overview', 'start', 'preparation', 'candidate', 'evidence'],
      },
      {
        id: 'prepare',
        title: 'Create a preparation',
        description: 'Enter a target company and role, add sources, and provide your résumé and job description.',
        path: '/docs/prepare',
        badge: 'Task guide',
        tags: ['workspace', 'resume', 'résumé', 'job description', 'create'],
      },
      {
        id: 'results',
        title: 'Use your results',
        description: 'Review match analysis, company sources, learning units, and practice questions.',
        path: '/docs/results',
        badge: 'Task guide',
        tags: ['match', 'sources', 'learning', 'practice', 'questions'],
      },
      {
        id: 'account',
        title: 'Account and privacy',
        description: 'Sign in, manage résumé files, and understand what to ask your instance operator.',
        path: '/docs/account',
        badge: 'Account',
        tags: ['privacy', 'account', 'resume', 'résumé', 'upload', 'data'],
      },
    ],
  },
  {
    title: 'Run an instance',
    items: [
      {
        id: 'setup',
        title: 'Install and configure',
        description: 'Set required secrets and model credentials, start the Compose stack, and check readiness.',
        path: '/docs/setup',
        badge: 'Operator',
        tags: ['docker', 'compose', 'env', 'secrets', 'installation', 'minio', 'surrealdb', 'deployment'],
      },
      {
        id: 'operations',
        title: 'Operate and maintain',
        description: 'Check service health, inspect logs, back up data, and rehearse upgrades.',
        path: '/docs/operations',
        badge: 'Runbook',
        tags: ['operations', 'migrations', 'backup', 'restore', 'upgrade', 'health', 'logs', 'troubleshooting'],
      },
      {
        id: 'metrics',
        title: 'Usage and token records',
        description: 'Find user-scoped usage in the workspace and review the corresponding API routes.',
        path: '/docs/metrics',
        badge: 'Usage',
        tags: ['metrics', 'token usage', 'analytics', 'usage', 'admin', 'observability'],
      },
      {
        id: 'security',
        title: 'Data and security boundaries',
        description: 'Review upload storage, source-URL protections, and limitations of generated material.',
        path: '/docs/security',
        badge: 'Security',
        tags: ['security', 'ssrf', 'prompt injection', 'privacy', 'pii', 'retention', 'secrets'],
      },
      {
        id: 'auth',
        title: 'Configure sign-in',
        description: 'Understand local sign-in, two-factor prompts, and instance-specific external providers.',
        path: '/docs/auth',
        badge: 'Identity',
        tags: ['auth', 'oauth', 'oidc', 'sso', 'jwt', 'session', 'security'],
      },
    ],
  },
  {
    title: 'Developer reference',
    items: [
      {
        id: 'workflows',
        title: 'Workflow runs',
        description: 'How tracked runs, tasks, events, and artifacts move through the application.',
        path: '/docs/workflows',
        badge: 'Runtime',
        tags: ['workflows', 'resume', 'job description', 'redis', 'pipeline', 'research', 'sse'],
      },
      {
        id: 'architecture',
        title: 'System architecture',
        description: 'Current service boundaries and the Compose deployment topology.',
        path: '/docs/architecture',
        badge: 'Topology',
        tags: ['rust', 'axum', 'python', 'grpc', 'redis', 'surrealdb', 'searxng', 'architecture'],
      },
      {
        id: 'modules',
        title: 'Repository map',
        description: 'Find the API, intelligence service, web clients, contracts, migrations, and infrastructure.',
        path: '/docs/modules',
        badge: 'Code map',
        tags: ['modules', 'module tree', 'repository', 'rust', 'python', 'web', 'landing', 'contracts', 'infra'],
      },
      {
        id: 'contributing',
        title: 'Contribute',
        description: 'Set up development tools, update generated contracts, and run focused checks.',
        path: '/docs/contributing',
        badge: 'Community',
        tags: ['contributing', 'standards', 'contracts', 'openapi', 'testing', 'review'],
      },
    ],
  },
];

export const ALL_DOC_ITEMS: DocItem[] = DOCS_SECTIONS.flatMap((s) => s.items);
export function canonicalDocPath(path: string): string {
  const cleanPath = path.replace(/\/+$/, '') || '/docs';
  return `${cleanPath}/`;
}

export function getItemByPath(path: string): DocItem | undefined {
  const cleanPath = path.replace(/\/+$/, '') || '/docs';
  return ALL_DOC_ITEMS.find((item) => item.path.replace(/\/+$/, '') === cleanPath);
}

export function getSectionByPath(path: string): DocSection | undefined {
  const cleanPath = path.replace(/\/+$/, '') || '/docs';
  return DOCS_SECTIONS.find((section) =>
    section.items.some((item) => item.path.replace(/\/+$/, '') === cleanPath),
  );
}

export function getAdjacentItems(path: string): { prev?: DocItem; next?: DocItem } {
  const cleanPath = path.replace(/\/+$/, '') || '/docs';
  const section = getSectionByPath(cleanPath);
  if (!section) return {};

  const index = section.items.findIndex((item) => item.path.replace(/\/+$/, '') === cleanPath);
  return {
    prev: index > 0 ? section.items[index - 1] : undefined,
    next: index < section.items.length - 1 ? section.items[index + 1] : undefined,
  };
}

export function searchDocs(query: string): DocItem[] {
  const q = query.trim().toLowerCase();
  if (!q) return [];
  return ALL_DOC_ITEMS.filter((item) => {
    const matchTitle = item.title.toLowerCase().includes(q);
    const matchDesc = item.description.toLowerCase().includes(q);
    const matchTags = item.tags?.some((t) => t.toLowerCase().includes(q));
    return matchTitle || matchDesc || matchTags;
  });
}
