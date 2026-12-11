const TOKEN_KEY = 'relevo.token'
const DEMO_KEY = 'relevo.demo'
export const getDemoToken = () => localStorage.getItem(DEMO_KEY)
export function setDemoToken(token: string | null) {
  if (token) localStorage.setItem(DEMO_KEY, token)
  else localStorage.removeItem(DEMO_KEY)
}

export function requestHeaders(): Record<string, string> {
  const headers: Record<string, string> = { 'X-Relevo-Lang': localStorage.getItem('relevo.lang') ?? 'ro' }
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const demo = getDemoToken()
  if (demo) headers['X-Relevo-Demo'] = demo
  return headers
}

export async function fileBody(file: File) {
  if (file.size > 5 * 1024 * 1024) throw new ApiError(413, 'file.size')
  const bytes = new Uint8Array(await file.arrayBuffer())
  let raw = ''
  for (let i = 0; i < bytes.length; i += 8192) raw += String.fromCharCode(...bytes.subarray(i, i + 8192))
  return { filename: file.name, data: btoa(raw) }
}

export async function downloadFile(path: string, filename: string, preview = false) {
  const response = await fetch(`/api${path}`, { headers: requestHeaders() })
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    throw new ApiError(response.status, body.detail ?? 'server.error')
  }
  const url = URL.createObjectURL(await response.blob())
  if (preview) return url
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export class ApiError extends Error {
  status: number
  code: string
  errors: { field: string; code: string; message: string }[]

  constructor(status: number, code: string, errors: ApiError['errors'] = []) {
    super(code)
    this.status = status
    this.code = code
    this.errors = errors
  }
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY)
}

export function setToken(token: string | null) {
  if (token) localStorage.setItem(TOKEN_KEY, token)
  else localStorage.removeItem(TOKEN_KEY)
}

export async function api<T>(method: string, path: string, body?: unknown, params?: Record<string, string | number | undefined | null>): Promise<T> {
  let url = `/api${path}`
  if (params) {
    const qs = new URLSearchParams()
    for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== null && v !== '') qs.set(k, String(v))
    const s = qs.toString()
    if (s) url += (url.includes('?') ? '&' : '?') + s
  }
  const headers = requestHeaders()
  const token = getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  // Server-side texts (checklists, AI templates) come back in the interface language
  headers['X-Relevo-Lang'] = localStorage.getItem('relevo.lang') ?? 'ro'

  let res: Response
  try {
    res = await fetch(url, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (res.status === 401 && token) {
    setToken(null)
    window.dispatchEvent(new Event('relevo:logout'))
  }
  if (!res.ok) {
    let code = 'server.error'
    let errors: ApiError['errors'] = []
    try {
      const data = await res.json()
      if (typeof data.detail === 'string') code = data.detail
      if (Array.isArray(data.errors)) errors = data.errors
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, code, errors)
  }
  return (await res.json()) as T
}

export const get = <T,>(path: string, params?: Record<string, string | number | undefined | null>) => api<T>('GET', path, undefined, params)
export const post = <T,>(path: string, body?: unknown, params?: Record<string, string | number | undefined | null>) =>
  api<T>('POST', path, body ?? {}, params)
export const patch = <T,>(path: string, body: unknown) => api<T>('PATCH', path, body)
