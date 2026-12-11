import { createContext, useCallback, useContext, useMemo, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'
import { useI18n } from './i18n'

type Theme = 'light' | 'dark'
type ToastKind = 'success' | 'error' | 'info'
interface Toast {
  id: number
  kind: ToastKind
  text: string
}
interface ConfirmRequest {
  text: string
  danger?: boolean
  resolve: (ok: boolean) => void
}

interface UiState {
  theme: Theme
  toggleTheme: () => void
  toast: (text: string, kind?: ToastKind) => void
  confirm: (text: string, danger?: boolean) => Promise<boolean>
  /** Bumped after mutations so pages and the notification bell refetch. */
  version: number
  bump: () => void
}

const UiContext = createContext<UiState | null>(null)

export function UiProvider({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const [theme, setTheme] = useState<Theme>(() => (document.documentElement.classList.contains('dark') ? 'dark' : 'light'))
  const [toasts, setToasts] = useState<Toast[]>([])
  const [confirmReq, setConfirmReq] = useState<ConfirmRequest | null>(null)
  const [version, setVersion] = useState(0)
  const nextId = useRef(1)

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark'
      document.documentElement.classList.toggle('dark', next === 'dark')
      localStorage.setItem('relevo.theme', next)
      return next
    })
  }, [])

  const toast = useCallback((text: string, kind: ToastKind = 'success') => {
    const id = nextId.current++
    setToasts((list) => [...list, { id, kind, text }])
    window.setTimeout(() => setToasts((list) => list.filter((x) => x.id !== id)), kind === 'error' ? 6000 : 4000)
  }, [])

  const confirm = useCallback((text: string, danger = false) => new Promise<boolean>((resolve) => setConfirmReq({ text, danger, resolve })), [])
  const bump = useCallback(() => setVersion((v) => v + 1), [])

  const value = useMemo(() => ({ theme, toggleTheme, toast, confirm, version, bump }), [theme, toggleTheme, toast, confirm, version, bump])

  const close = (ok: boolean) => {
    confirmReq?.resolve(ok)
    setConfirmReq(null)
  }

  return (
    <UiContext.Provider value={value}>
      {children}
      <div className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-[min(92vw,380px)] flex-col gap-2" aria-live="polite">
        {toasts.map((x) => (
          <div
            key={x.id}
            className="pointer-events-auto flex animate-slide-up items-start gap-3 rounded-xl border border-stone-200 bg-white p-3.5 text-sm shadow-lg dark:border-stone-700 dark:bg-stone-900"
          >
            {x.kind === 'success' && <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-pine-600 dark:text-pine-400" />}
            {x.kind === 'error' && <AlertTriangle className="mt-0.5 size-4 shrink-0 text-red-600 dark:text-red-400" />}
            {x.kind === 'info' && <Info className="mt-0.5 size-4 shrink-0 text-sky-600 dark:text-sky-400" />}
            <p className="flex-1 leading-snug">{x.text}</p>
            <button
              className="text-stone-400 hover:text-stone-700 dark:hover:text-stone-200"
              onClick={() => setToasts((list) => list.filter((y) => y.id !== x.id))}
              aria-label={t('common.close')}
            >
              <X className="size-4" />
            </button>
          </div>
        ))}
      </div>
      {confirmReq && (
        <div className="fixed inset-0 z-[70] flex animate-fade-in items-center justify-center bg-stone-950/50 p-4 backdrop-blur-sm" role="dialog" aria-modal="true" onKeyDown={(e) => e.key === 'Escape' && close(false)}>
          <div className="w-full max-w-md animate-slide-up rounded-2xl bg-white p-6 shadow-2xl dark:bg-stone-900">
            <h2 className="text-lg font-semibold">{t('confirm.title')}</h2>
            <p className="mt-2 text-sm text-stone-600 dark:text-stone-300">{confirmReq.text}</p>
            <div className="mt-6 flex justify-end gap-2">
              <button className="rounded-lg px-4 py-2 text-sm font-medium hover:bg-stone-100 dark:hover:bg-stone-800" onClick={() => close(false)}>
                {t('common.cancel')}
              </button>
              <button
                autoFocus
                className={`rounded-lg px-4 py-2 text-sm font-semibold text-white ${confirmReq.danger ? 'bg-red-600 hover:bg-red-700' : 'bg-pine-600 hover:bg-pine-700'}`}
                onClick={() => close(true)}
              >
                {t('confirm.ok')}
              </button>
            </div>
          </div>
        </div>
      )}
    </UiContext.Provider>
  )
}

export function useUi() {
  const ctx = useContext(UiContext)
  if (!ctx) throw new Error('useUi outside provider')
  return ctx
}
