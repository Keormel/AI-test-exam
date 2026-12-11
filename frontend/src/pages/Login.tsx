import { useEffect, useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router-dom'
import { CalendarCheck2, ShieldCheck, UserMinus, UserPlus, UserRound, Users } from 'lucide-react'
import { get } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useI18n } from '../lib/i18n'
import type { Role } from '../lib/types'
import { LangToggle, ThemeToggle } from '../components/Layout'
import { Button, Field, Input } from '../components/ui'

interface DemoAccount {
  role: Role
  email: string
  password: string
  name: string
  position: string | null
}

export default function Login() {
  const { t, errorText } = useI18n()
  const { login, demoLogin, startDemo } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [accounts, setAccounts] = useState<DemoAccount[]>([])

  useEffect(() => {
    get<{ enabled: boolean; accounts: DemoAccount[] }>('/auth/demo-accounts').then((r) => setAccounts(r.accounts)).catch(() => undefined)
  }, [])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy('form')
    setError(null)
    try {
      await login(email, password)
      navigate('/')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(null)
    }
  }

  const quick = async (role: Role) => {
    setBusy(role)
    setError(null)
    try {
      await demoLogin(role)
      navigate('/')
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(null)
    }
  }

  const roleIcon = { admin: ShieldCheck, manager: Users, employee: UserRound }

  return (
    <div className="grid min-h-screen lg:grid-cols-[1.05fr_1fr]">
      <section className="relative hidden overflow-hidden bg-pine-800 p-12 text-white lg:flex lg:flex-col">
        <div className="absolute -top-24 -right-24 size-96 rounded-full bg-pine-600/40 blur-3xl" />
        <div className="absolute bottom-0 left-0 size-80 rounded-full bg-baton-400/20 blur-3xl" />
        <div className="relative flex items-center gap-3">
          <div className="relative flex size-11 items-center justify-center rounded-xl bg-white/10 ring-1 ring-white/20">
            <span className="font-display text-xl font-extrabold">R</span>
            <span className="absolute -top-1 -right-1 size-3.5 rounded-full border-2 border-pine-800 bg-baton-400" />
          </div>
          <span className="font-display text-2xl font-extrabold">Relevo</span>
        </div>
        <div className="relative mt-auto max-w-lg">
          <p className="text-sm font-semibold tracking-widest text-baton-300 uppercase">{t('app.tagline')}</p>
          <h1 className="mt-3 text-4xl leading-tight font-extrabold">{t('login.subtitle')}</h1>
          <ul className="mt-10 space-y-4 text-pine-100">
            {[
              [UserPlus, t('login.feature1')],
              [CalendarCheck2, t('login.feature2')],
              [UserMinus, t('login.feature3')],
            ].map(([Icon, text], i) => {
              const I = Icon as typeof UserPlus
              return (
                <li key={i} className="flex items-start gap-3">
                  <span className="mt-0.5 rounded-lg bg-white/10 p-1.5"><I className="size-4" /></span>
                  <span className="text-[15px]">{text as string}</span>
                </li>
              )
            })}
          </ul>
        </div>
        <p className="relative mt-12 text-xs text-pine-300">Nordvia Tech SRL · Cluj-Napoca</p>
      </section>

      <section className="flex flex-col p-6 sm:p-10">
        <div className="flex justify-end gap-2"><LangToggle /><ThemeToggle /></div>
        <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-10">
          <h2 className="text-2xl font-bold">{t('login.title')}</h2>
          <p className="mt-1 text-sm text-stone-500 lg:hidden">{t('login.subtitle')}</p>

          {accounts.length > 0 && (
            <div className="mt-8">
              <div className="text-sm font-semibold">{t('login.demo_title')}</div>
              <p className="mt-0.5 text-xs text-stone-500">{t('login.demo_hint')}</p>
              <Button className="mt-4 w-full" loading={busy === 'tour'} disabled={busy !== null} onClick={async () => {
                setBusy('tour'); setError(null)
                try { await startDemo(); navigate('/demo') } catch (err) { setError(errorText(err)) } finally { setBusy(null) }
              }}>{t('demo.start')}</Button>
              <div className="mt-3 grid gap-2">
                {accounts.map((a) => {
                  const Icon = roleIcon[a.role]
                  return (
                    <button
                      key={a.role}
                      onClick={() => quick(a.role)}
                      disabled={busy !== null}
                      className="group flex items-center gap-3 rounded-xl border border-stone-200 bg-white p-3 text-left transition hover:border-pine-400 hover:shadow-md disabled:opacity-60 dark:border-stone-800 dark:bg-stone-900 dark:hover:border-pine-600"
                    >
                      <span className="flex size-10 items-center justify-center rounded-lg bg-pine-50 text-pine-700 dark:bg-pine-950 dark:text-pine-300"><Icon className="size-5" /></span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-sm font-semibold">{t(`role.${a.role}`)} · {a.name}</span>
                        <span className="block truncate text-xs text-stone-500">{a.position} · {a.email}</span>
                      </span>
                      <span className="text-xs font-semibold text-pine-700 opacity-0 transition group-hover:opacity-100 dark:text-pine-300">{busy === a.role ? '...' : t('login.as', { role: '' }).trim()}</span>
                    </button>
                  )
                })}
              </div>
            </div>
          )}

          <form onSubmit={submit} className="mt-8 space-y-4 border-t border-stone-200 pt-8 dark:border-stone-800">
            <Field label={t('login.email')}>
              <Input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </Field>
            <Field label={t('login.password')}>
              <Input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </Field>
            {error && <p className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700 dark:bg-red-950/40 dark:text-red-300">{error}</p>}
            <Button type="submit" className="w-full" loading={busy === 'form'}>{t('login.submit')}</Button>
          </form>
        </div>
      </section>
    </div>
  )
}
