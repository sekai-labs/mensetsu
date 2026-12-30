export function canonicalDocPath(path: string): string {
  const cleanPath = path.replace(/\/+$/, '') || '/docs';
  return `${cleanPath}/`;
}
