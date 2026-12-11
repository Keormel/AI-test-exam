import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { DICTS } from './dict'
import type { Lang } from './types'

type Params = Record<string, string | number | null | undefined>

interface I18n {
  lang: Lang
  setLang: (l: Lang) => void
  t: (key: string, params?: Params) => string
  /** Pick obj[`${field}_${lang}`], e.g. pick(dept, 'name'). */
  pick: (obj: object | null | undefined, field: string) => string
  errorText: (err: unknown) => string
}

const I18nContext = createContext<I18n | null>(null)

function format(template: string, params?: Params) {
  if (!params) return template
  return template.replace(/\{(\w+)\}/g, (_, k) => (params[k] === undefined || params[k] === null ? '' : String(params[k])))
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    const saved = localStorage.getItem('relevo.lang')
    return saved === 'en' || saved === 'ru' ? saved : 'ro'
  })

  const setLang = useCallback((l: Lang) => {
    localStorage.setItem('relevo.lang', l)
    setLangState(l)
  }, [])

  useEffect(() => {
    document.documentElement.lang = lang
  }, [lang])

  const value = useMemo<I18n>(() => {
    const dict = DICTS[lang] as Record<string, string>
    const t = (key: string, params?: Params) => format(dict[key] ?? (DICTS.ro as Record<string, string>)[key] ?? key, params)
    return {
      lang,
      setLang,
      t,
      pick: (obj, field) => {
        if (!obj) return ''
        const rec = obj as Record<string, unknown>
        return String(rec[`${field}_${lang}`] ?? rec[`${field}_ro`] ?? '')
      },
      errorText: (err) => {
        const code = (err as { code?: string })?.code
        if (code && dict[`err.${code}`]) return dict[`err.${code}`]
        return dict['err.generic']
      },
    }
  }, [lang, setLang])

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n() {
  const ctx = useContext(I18nContext)
  if (!ctx) throw new Error('useI18n outside provider')
  return ctx
}
