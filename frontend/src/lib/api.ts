const BASE = import.meta.env.VITE_API_BASE ?? ''

export class ApiError extends Error {
  constructor(message: string, public status: number, public code: string | null = null) {
    super(message)
  }
}

async function request<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method,
    credentials: 'include',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let detail = `שגיאה (${res.status})`
    let code: string | null = null
    try {
      const parsed = await res.json()
      if (typeof parsed.detail === 'string') detail = parsed.detail
      else if (typeof parsed.detail?.code === 'string') code = parsed.detail.code
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(detail, res.status, code)
  }
  return res.status === 204 ? (undefined as T) : res.json()
}

export const api = {
  get: <T>(path: string) => request<T>(path),
  post: <T>(path: string) => request<T>(path, 'POST'),
  put: <T>(path: string, body: unknown) => request<T>(path, 'PUT', body),
  del: (path: string) => request<void>(path, 'DELETE'),
}

/** Signs in. To join, add which text was beside the button: joinUrl. */
export const googleLoginUrl = `${BASE}/api/auth/google/login`
export const joinUrl = (version: string | null) => `${googleLoginUrl}?agreed=${encodeURIComponent(version ?? '')}`
