import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  Bell, Bot, CalendarRange, ChevronDown, ClipboardList, LayoutDashboard, LogOut, Menu, Moon, Settings, ShieldCheck, Sun, UserMinus, UserPlus, UserRound, Users, X,
} from 'lucide-react'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { relativeTime } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import type { Role } from '../lib/types'
import { AiModeBadge, Avatar, cx } from './ui'

interface NotificationItem {
  id: number
  title_ro: string
  title_en: string
  title_ru: string
  body_ro: string | null
  body_en: string | null
  body_ru: string | null
  link: string | null
  is_read: boolean
  created_at: string
}

function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <Link to="/" className="flex items-center gap-2.5 px-2">
      <div className="relative flex size-9 items-center justify-center rounded-xl bg-pine-600 text-white shadow-sm">
        <span className="font-display text-lg font-extrabold">R</span>
        <span className="absolute -top-0.5 -right-0.5 size-3 rounded-full border-2 border-white bg-baton-400 dark:border-stone-900" />
      </div>
      <div className={compact ? 'hidden leading-tight sm:block' : 'leading-tight'}>
        <div className="font-display text-[17px] font-extrabold tracking-tight">Relevo</div>
        <div className="text-[10px] font-medium text-stone-500 dark:text-stone-400">Nordvia Tech SRL</div>
      </div>
    </Link>
  )
}

function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  const { user, meta } = useAuth()
  if (!user) return null
  const role = user.role
  const items: { section: string; links: { to: string; label: string; icon: ReactNode; show: boolean }[] }[] = [
    {
      section: t('nav.section.work'),
      links: [
        { to: '/', label: t('nav.dashboard'), icon: <LayoutDashboard className="size-4" />, show: true },
        { to: '/inbox', label: t('nav.inbox'), icon: <ClipboardList className="size-4" />, show: true },
        { to: '/employees', label: t('nav.employees'), icon: <Users className="size-4" />, show: role !== 'employee' },
        { to: `/employees/${user.employee?.id ?? ''}`, label: t('nav.profile'), icon: <UserRound className="size-4" />, show: role === 'employee' && !!user.employee },
        { to: '/leave', label: t('nav.leave'), icon: <CalendarRange className="size-4" />, show: true },
        { to: '/assistant', label: t('nav.assistant'), icon: <Bot className="size-4" />, show: true },
        { to: '/knowledge', label: t('nav.knowledge'), icon: <ClipboardList className="size-4" />, show: true },
      ],
    },
    {
      section: t('nav.section.processes'),
      links: [
        { to: '/demo', label: t('nav.demo'), icon: <LayoutDashboard className="size-4" />, show: !!meta?.demo_mode },
        { to: '/onboarding', label: t('nav.onboarding'), icon: <UserPlus className="size-4" />, show: role !== 'employee' },
        { to: '/offboarding', label: t('nav.offboarding'), icon: <UserMinus className="size-4" />, show: role !== 'employee' },
      ],
    },
    {
      section: t('nav.section.system'),
      links: [
        { to: '/audit', label: t('nav.audit'), icon: <ClipboardList className="size-4" />, show: role === 'admin' },
        { to: '/settings', label: t('nav.settings'), icon: <Settings className="size-4" />, show: true },
      ],
    },
  ]
  return (
    <nav className="flex flex-1 flex-col gap-5 overflow-y-auto px-3 py-4">
      {items.map((group) => {
        const links = group.links.filter((l) => l.show)
        if (!links.length) return null
        return (
          <div key={group.section}>
            <div className="mb-1.5 px-3 text-[10px] font-semibold tracking-widest text-stone-400 uppercase">{group.section}</div>
            <div className="space-y-0.5">
              {links.map((l) => (
                <NavLink
                  key={l.to}
                  to={l.to}
                  end={l.to === '/'}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    cx(
                      'flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition',
                      isActive
                        ? 'bg-pine-50 text-pine-800 dark:bg-pine-950 dark:text-pine-200'
                        : 'text-stone-600 hover:bg-stone-100 hover:text-stone-900 dark:text-stone-400 dark:hover:bg-stone-800/70 dark:hover:text-stone-100',
                    )
                  }
                >
                  {l.icon}
                  {l.label}
                </NavLink>
              ))}
            </div>
          </div>
        )
      })}
    </nav>
  )
}

function useClickOutside(ref: React.RefObject<HTMLElement | null>, onOutside: () => void) {
  useEffect(() => {
    const h = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onOutside()
    }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [ref, onOutside])
}

function Notifications() {
  const { t, lang, pick } = useI18n()
  const { version } = useUi()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [data, setData] = useState<{ unread: number; items: NotificationItem[] }>({ unread: 0, items: [] })
  const ref = useRef<HTMLDivElement>(null)
  useClickOutside(ref, () => setOpen(false))

  const load = () => get<{ unread: number; items: NotificationItem[] }>('/notifications').then(setData).catch(() => undefined)
  useEffect(() => {
    void load()
    const id = window.setInterval(load, 20000)
    return () => window.clearInterval(id)
  }, [version])

  const openItem = async (n: NotificationItem) => {
    if (!n.is_read) await post(`/notifications/${n.id}/read`).catch(() => undefined)
    setOpen(false)
    void load()
    if (n.link) navigate(n.link)
  }

  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="relative rounded-lg p-2 text-stone-600 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-stone-800" aria-label={t('notif.title')}>
        <Bell className="size-5" />
        {data.unread > 0 && (
          <span className="absolute top-1 right-1 flex min-w-4 items-center justify-center rounded-full bg-red-500 px-1 text-[10px] font-bold text-white">{data.unread}</span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-[min(92vw,360px)] animate-slide-up overflow-hidden rounded-xl border border-stone-200 bg-white shadow-xl dark:border-stone-700 dark:bg-stone-900">
          <div className="flex items-center justify-between border-b border-stone-100 px-4 py-3 dark:border-stone-800">
            <span className="text-sm font-semibold">{t('notif.title')}</span>
            {data.unread > 0 && (
              <button className="text-xs font-medium text-pine-700 hover:underline dark:text-pine-300" onClick={() => post('/notifications/read-all').then(load)}>
                {t('notif.read_all')}
              </button>
            )}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {data.items.length === 0 && <p className="px-4 py-8 text-center text-sm text-stone-500">{t('notif.empty')}</p>}
            {data.items.map((n) => (
              <button key={n.id} onClick={() => openItem(n)} className={cx('flex w-full gap-3 border-b border-stone-50 px-4 py-3 text-left hover:bg-stone-50 dark:border-stone-800/60 dark:hover:bg-stone-800/60', !n.is_read && 'bg-pine-50/60 dark:bg-pine-950/40')}>
                <span className={cx('mt-1.5 size-2 shrink-0 rounded-full', n.is_read ? 'bg-transparent' : 'bg-pine-500')} />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium">{pick(n, 'title')}</span>
                  {pick(n, 'body') && <span className="block truncate text-xs text-stone-500">{pick(n, 'body')}</span>}
                  <span className="mt-0.5 block text-[11px] text-stone-400">{relativeTime(n.created_at, lang)}</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function RoleSwitcher() {
  const { t, errorText } = useI18n()
  const { user, meta, demoLogin, logout } = useAuth()
  const { toast, bump } = useUi()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useClickOutside(ref, () => setOpen(false))
  if (!user) return null
  const name = user.employee?.name ?? user.email

  const switchTo = async (role: Role) => {
    setOpen(false)
    try {
      const u = await demoLogin(role)
      bump()
      navigate('/')
      toast(t('role.switched', { name: u.employee?.name ?? u.email, role: t(`role.${u.role}`) }), 'info')
    } catch (e) {
      toast(errorText(e), 'error')
    }
  }

  return (
    <div className="relative" ref={ref}>
      <button onClick={() => setOpen((o) => !o)} className="flex items-center gap-2.5 rounded-xl py-1 pr-2 pl-1 hover:bg-stone-100 dark:hover:bg-stone-800">
        <Avatar name={name} hue={user.employee?.avatar_hue ?? 160} size={32} />
        <span className="hidden text-left leading-tight sm:block">
          <span className="block max-w-40 truncate text-sm font-semibold">{name}</span>
          <span className="block text-[11px] text-stone-500">{t(`role.${user.role}`)}</span>
        </span>
        <ChevronDown className="size-4 text-stone-400" />
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-2 w-64 animate-slide-up overflow-hidden rounded-xl border border-stone-200 bg-white p-1.5 shadow-xl dark:border-stone-700 dark:bg-stone-900">
          {meta?.demo_mode && (
            <>
              <div className="px-2.5 pt-1.5 pb-1 text-[10px] font-semibold tracking-widest text-stone-400 uppercase">{t('role.switch')}</div>
              {(['admin', 'manager', 'employee'] as Role[]).map((r) => (
                <button
                  key={r}
                  onClick={() => switchTo(r)}
                  className={cx('flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm hover:bg-stone-100 dark:hover:bg-stone-800', user.role === r && 'font-semibold text-pine-700 dark:text-pine-300')}
                >
                  {r === 'admin' ? <ShieldCheck className="size-4" /> : r === 'manager' ? <Users className="size-4" /> : <UserRound className="size-4" />}
                  {t(`role.${r}`)}
                  {user.role === r && <span className="ml-auto size-2 rounded-full bg-pine-500" />}
                </button>
              ))}
              <div className="my-1 border-t border-stone-100 dark:border-stone-800" />
            </>
          )}
          <button onClick={() => { logout(); navigate('/login') }} className="flex w-full items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-950/40">
            <LogOut className="size-4" />
            {t('common.logout')}
          </button>
        </div>
      )}
    </div>
  )
}

export function LangToggle() {
  const { lang, setLang, t } = useI18n()
  return (
    <div className="flex rounded-lg bg-stone-100 p-0.5 text-xs font-semibold dark:bg-stone-800" role="group" aria-label={t('common.language')}>
      {(['ro', 'en', 'ru'] as const).map((l) => (
        <button key={l} onClick={() => setLang(l)} className={cx('rounded-md px-2 py-1 uppercase transition', lang === l ? 'bg-white text-stone-900 shadow-sm dark:bg-stone-950 dark:text-white' : 'text-stone-500')}>
          {l}
        </button>
      ))}
    </div>
  )
}

export function ThemeToggle() {
  const { theme, toggleTheme } = useUi()
  const { t } = useI18n()
  return (
    <button onClick={toggleTheme} className="rounded-lg p-2 text-stone-600 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-stone-800" aria-label={theme === 'dark' ? t('common.theme_light') : t('common.theme_dark')} title={theme === 'dark' ? t('common.theme_light') : t('common.theme_dark')}>
      {theme === 'dark' ? <Sun className="size-5" /> : <Moon className="size-5" />}
    </button>
  )
}

export function Layout({ children }: { children: ReactNode }) {
  const { meta } = useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)
  const location = useLocation()
  useEffect(() => setMobileOpen(false), [location.pathname])

  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-r border-stone-200 bg-white lg:flex dark:border-stone-800 dark:bg-stone-900">
        <div className="flex h-16 items-center border-b border-stone-100 px-3 dark:border-stone-800"><Logo /></div>
        <Sidebar />
        <div className="border-t border-stone-100 p-4 dark:border-stone-800">
          <AiModeBadge mode={meta?.ai.mode} model={meta?.ai.model} />
        </div>
      </aside>

      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 animate-fade-in bg-stone-950/50" onClick={() => setMobileOpen(false)} />
          <aside className="absolute inset-y-0 left-0 flex w-72 animate-slide-up flex-col bg-white shadow-2xl dark:bg-stone-900">
            <div className="flex h-16 items-center justify-between border-b border-stone-100 px-3 dark:border-stone-800">
              <Logo />
              <button onClick={() => setMobileOpen(false)} className="rounded-lg p-2 hover:bg-stone-100 dark:hover:bg-stone-800"><X className="size-5" /></button>
            </div>
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center gap-2 border-b border-stone-200 bg-white/85 px-4 backdrop-blur-md sm:px-6 dark:border-stone-800 dark:bg-stone-900/85">
          <button className="rounded-lg p-2 hover:bg-stone-100 lg:hidden dark:hover:bg-stone-800" onClick={() => setMobileOpen(true)} aria-label="Menu">
            <Menu className="size-5" />
          </button>
          <div className="lg:hidden"><Logo compact /></div>
          <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
            <LangToggle />
            <ThemeToggle />
            <Notifications />
            <RoleSwitcher />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] flex-1 animate-fade-in px-4 py-6 sm:px-6 lg:px-8">{children}</main>
      </div>
    </div>
  )
}
