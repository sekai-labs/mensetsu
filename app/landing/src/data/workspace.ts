export function getWorkspaceUrl(): string {
  const envUrl = (typeof import.meta !== 'undefined' && import.meta.env?.PUBLIC_WORKSPACE_URL)
    || (typeof process !== 'undefined' && process.env?.PUBLIC_WORKSPACE_URL)
    || 'http://localhost:3001';
  return envUrl.replace(/\/+$/, '');
}

export function getWorkspaceLinks() {
  const base = getWorkspaceUrl();
  const githubUrl =
    (typeof import.meta !== 'undefined' && import.meta.env?.PUBLIC_GITHUB_URL) ||
    (typeof process !== 'undefined' && process.env?.PUBLIC_GITHUB_URL) ||
    'https://github.com/sekai-labs/mensetsu';
  const codebergUrl =
    (typeof import.meta !== 'undefined' && import.meta.env?.PUBLIC_CODEBERG_URL) ||
    (typeof process !== 'undefined' && process.env?.PUBLIC_CODEBERG_URL) ||
    'https://codeberg.org/sekai-labs/mensetsu';

  return {
    baseUrl: base,
    loginUrl: `${base}/login`,
    registerUrl: `${base}/register`,
    dashboardUrl: `${base}/dashboard`,
    newInterviewUrl: `${base}/interviews/new`,
    githubUrl,
    codebergUrl,
    resolvePath: (path: string) => `${base}${path.startsWith('/') ? path : `/${path}`}`,
  };
}
