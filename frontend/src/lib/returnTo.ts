/** The page to go back to after signing in. It stays in this tab: an address with it could be forged. */
const KEY = 'golden_return'

/** Only a page of this site, and never the sign-in page itself. */
export function safePath(path: unknown): string {
  if (typeof path !== 'string' || !path.startsWith('/')) return '/'
  try {
    const url = new URL(path, 'https://site.invalid')
    // The parsed path, because browsers read "/\\host" and "/<tab>/host" as another site.
    const inside = url.pathname + url.search
    return url.origin === 'https://site.invalid' && !inside.startsWith('//') && url.pathname !== '/login' ? inside : '/'
  } catch {
    return '/'
  }
}

export function rememberReturn(path: string) {
  try {
    sessionStorage.setItem(KEY, safePath(path))
  } catch {
    /* the home page then */
  }
}
export function readReturn(): string {
  try {
    return safePath(sessionStorage.getItem(KEY))
  } catch {
    return '/'
  }
}
