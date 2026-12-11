import type { ButtonHTMLAttributes, ComponentProps, HTMLAttributes, ReactNode, SelectHTMLAttributes, TextareaHTMLAttributes } from 'react'
import { useEffect, useRef } from 'react'
import { AlertTriangle, Bot, Cog, Loader2, Sparkles, UserRound, X } from 'lucide-react'
import { useI18n } from '../lib/i18n'
import { initials } from '../lib/format'
import type { Executor } from '../lib/types'

export function cx(...parts: (string | false | null | undefined)[]) {
  return parts.filter(Boolean).join(' ')
}

/* ------------------------------------------------------------------ buttons */

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'success'
const BTN: Record<ButtonVariant, string> = {
  primary: 'bg-pine-600 text-white hover:bg-pine-700 shadow-sm dark:bg-pine-500 dark:hover:bg-pine-400 dark:text-pine-950',
  secondary:
    'border border-stone-300 bg-white text-stone-800 hover:bg-stone-50 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-100 dark:hover:bg-stone-800',
  ghost: 'text-stone-700 hover:bg-stone-100 dark:text-stone-300 dark:hover:bg-stone-800',
  danger: 'bg-red-600 text-white hover:bg-red-700 shadow-sm',
  success: 'bg-emerald-600 text-white hover:bg-emerald-700 shadow-sm',
}

export function Button({
  variant = 'primary',
  size = 'md',
  loading,
  icon,
  className,
  children,
  disabled,
  ...rest
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant; size?: 'sm' | 'md'; loading?: boolean; icon?: ReactNode }) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition focus-visible:ring-2 focus-visible:ring-pine-500 focus-visible:ring-offset-2 focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 dark:focus-visible:ring-offset-stone-950',
        size === 'sm' ? 'h-8 px-3 text-xs' : 'h-10 px-4 text-sm',
        BTN[variant],
        className,
      )}
    >
      {loading ? <Loader2 className="size-4 animate-spin" /> : icon}
      {children}
    </button>
  )
}

/* ------------------------------------------------------------------ surfaces */

export function Card({ className, children, ...rest }: { className?: string; children: ReactNode } & HTMLAttributes<HTMLDivElement>) {
  return (
    <div {...rest} className={cx('rounded-2xl border border-stone-200/80 bg-white shadow-[0_1px_2px_rgb(0_0_0/0.04)] dark:border-stone-800 dark:bg-stone-900', className)}>
      {children}
    </div>
  )
}

export function CardHeader({ title, subtitle, action, icon }: { title: ReactNode; subtitle?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-3 px-5 pt-5 pb-3">
      <div className="flex min-w-0 items-start gap-2.5">
        {icon && <div className="mt-0.5 text-stone-500 dark:text-stone-400">{icon}</div>}
        <div className="min-w-0">
          <h3 className="text-[15px] font-semibold">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-stone-500 dark:text-stone-400">{subtitle}</p>}
        </div>
      </div>
      {action}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: ReactNode; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div>
        <h1 className="text-2xl font-bold tracking-tight sm:text-[28px]">{title}</h1>
        {subtitle && <p className="mt-1 text-sm text-stone-500 dark:text-stone-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  )
}

/* ------------------------------------------------------------------ badges */

const TONES = {
  gray: 'bg-stone-100 text-stone-700 ring-stone-200 dark:bg-stone-800 dark:text-stone-300 dark:ring-stone-700',
  green: 'bg-emerald-50 text-emerald-800 ring-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:ring-emerald-900',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:ring-amber-900',
  red: 'bg-red-50 text-red-700 ring-red-200 dark:bg-red-950/50 dark:text-red-300 dark:ring-red-900',
  blue: 'bg-sky-50 text-sky-800 ring-sky-200 dark:bg-sky-950/50 dark:text-sky-300 dark:ring-sky-900',
  violet: 'bg-violet-50 text-violet-800 ring-violet-200 dark:bg-violet-950/50 dark:text-violet-300 dark:ring-violet-900',
  pine: 'bg-pine-50 text-pine-800 ring-pine-200 dark:bg-pine-950 dark:text-pine-300 dark:ring-pine-800',
}
export type Tone = keyof typeof TONES

export function Badge({ tone = 'gray', children, icon, className, title }: { tone?: Tone; children: ReactNode; icon?: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ring-1 ring-inset', TONES[tone], className)}>
      {icon}
      {children}
    </span>
  )
}

const EXEC_STYLE: Record<Executor, { tone: string; Icon: typeof Cog }> = {
  auto: { tone: 'text-(color:--viz-auto) ring-(color:--viz-auto)/40 bg-(color:--viz-auto)/10', Icon: Cog },
  ai: { tone: 'text-(color:--viz-ai) ring-(color:--viz-ai)/40 bg-(color:--viz-ai)/10', Icon: Sparkles },
  human: { tone: 'text-(color:--viz-human) ring-(color:--viz-human)/40 bg-(color:--viz-human)/10', Icon: UserRound },
}

/** Marks who executes a step: the system, the AI, or a person. Icon + label, never color alone. */
export function ExecutorBadge({ executor, compact }: { executor: Executor; compact?: boolean }) {
  const { t } = useI18n()
  const s = EXEC_STYLE[executor]
  return (
    <span
      title={t(`exec.${executor}.hint`)}
      className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap ring-1 ring-inset', s.tone)}
    >
      <s.Icon className="size-3" />
      {!compact && <span className="text-stone-800 dark:text-stone-100">{t(`exec.${executor}`)}</span>}
    </span>
  )
}

export function AiModeBadge({ mode, model, error }: { mode: 'live' | 'demo' | null | undefined; model?: string | null; error?: string | null }) {
  const { t } = useI18n()
  if (!mode) return null
  if (mode === 'live')
    return (
      <Badge tone="violet" icon={<Sparkles className="size-3" />} title={t('ai.live.hint', { model: model ?? 'Claude' })}>
        {t('ai.live')}
      </Badge>
    )
  return (
    <Badge tone="amber" icon={<Bot className="size-3" />} title={error ? t('ai.fallback') : t('ai.demo.hint')}>
      {t('ai.demo')}
    </Badge>
  )
}

export function StatusBadge({ kind, status }: { kind: 'process' | 'leave' | 'employee'; status: string }) {
  const { t } = useI18n()
  const map: Record<string, Tone> = {
    pending_approval: 'amber', in_progress: 'blue', awaiting_confirmation: 'violet', completed: 'green', cancelled: 'gray',
    pending: 'amber', approved: 'green', rejected: 'red',
    onboarding: 'blue', active: 'green', offboarding: 'amber', archived: 'gray',
  }
  const prefix = kind === 'process' ? 'pstatus' : kind === 'leave' ? 'lstatus' : 'status'
  return <Badge tone={map[status] ?? 'gray'}>{t(`${prefix}.${status}`)}</Badge>
}

/* ------------------------------------------------------------------ misc */

export function Avatar({ name, hue, size = 36 }: { name: string; hue: number; size?: number }) {
  return (
    <div
      aria-hidden
      className="flex shrink-0 items-center justify-center rounded-full font-semibold text-white"
      style={{ width: size, height: size, fontSize: size * 0.38, background: `linear-gradient(135deg, hsl(${hue} 45% 48%), hsl(${(hue + 40) % 360} 50% 38%))` }}
    >
      {initials(name)}
    </div>
  )
}

export function Progress({ value, className, tone = 'pine' }: { value: number; className?: string; tone?: 'pine' | 'amber' }) {
  return (
    <div className={cx('h-2 overflow-hidden rounded-full bg-stone-200/80 dark:bg-stone-800', className)} role="progressbar" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
      <div
        className={cx('h-full rounded-full transition-[width] duration-700 ease-out', tone === 'pine' ? 'bg-pine-500' : 'bg-baton-400')}
        style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
      />
    </div>
  )
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-sm text-stone-500">
      <Loader2 className="size-4 animate-spin" />
      {label}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cx('skeleton rounded-lg', className)} />
}

export function EmptyState({ icon, text, action }: { icon?: ReactNode; text: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 px-6 py-12 text-center text-sm text-stone-500 dark:text-stone-400">
      {icon && <div className="text-stone-300 dark:text-stone-600">{icon}</div>}
      <p>{text}</p>
      {action}
    </div>
  )
}

export function ErrorBox({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const { errorText, t } = useI18n()
  return (
    <div className="flex items-center gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200">
      <AlertTriangle className="size-4 shrink-0" />
      <p className="flex-1">{errorText(error)}</p>
      {onRetry && (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          {t('common.retry')}
        </Button>
      )}
    </div>
  )
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string; count?: number }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="mb-5 flex gap-1 overflow-x-auto rounded-xl bg-stone-200/60 p-1 dark:bg-stone-800/70" role="tablist">
      {tabs.map((tab) => (
        <button
          key={tab.id}
          role="tab"
          aria-selected={tab.id === value}
          onClick={() => onChange(tab.id)}
          className={cx(
            'flex items-center gap-2 rounded-lg px-3.5 py-1.5 text-sm font-medium whitespace-nowrap transition',
            tab.id === value ? 'bg-white text-stone-900 shadow-sm dark:bg-stone-950 dark:text-white' : 'text-stone-600 hover:text-stone-900 dark:text-stone-400 dark:hover:text-white',
          )}
        >
          {tab.label}
          {tab.count !== undefined && tab.count > 0 && (
            <span className="rounded-full bg-baton-400 px-1.5 text-[11px] font-bold text-stone-900">{tab.count}</span>
          )}
        </button>
      ))}
    </div>
  )
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  const { t } = useI18n()
  const closeRef = useRef(onClose)
  closeRef.current = onClose
  const panel = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const previous = document.activeElement as HTMLElement | null
    panel.current?.focus()
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeRef.current()
    }
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('keydown', onKey)
      previous?.focus?.()
    }
  }, [open])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex animate-fade-in items-end justify-center bg-stone-950/50 p-0 backdrop-blur-sm sm:items-center sm:p-4" role="dialog" aria-modal="true" onMouseDown={onClose}>
      <div
        ref={panel}
        tabIndex={-1}
        aria-label={title}
        onMouseDown={(e) => e.stopPropagation()}
        className={cx('max-h-[92vh] outline-none w-full animate-slide-up overflow-y-auto rounded-t-2xl bg-white shadow-2xl sm:rounded-2xl dark:bg-stone-900', wide ? 'sm:max-w-3xl' : 'sm:max-w-lg')}
      >
        <div className="sticky top-0 z-10 flex items-center justify-between border-b border-stone-200 bg-white/95 px-5 py-4 backdrop-blur dark:border-stone-800 dark:bg-stone-900/95">
          <h2 className="text-base font-semibold">{title}</h2>
          <button onClick={onClose} className="rounded-lg p-1 text-stone-500 hover:bg-stone-100 dark:hover:bg-stone-800" aria-label={t('common.close')}>
            <X className="size-5" />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ form */

const INPUT =
  'w-full rounded-lg border border-stone-300 bg-white px-3 py-2 text-sm shadow-sm transition placeholder:text-stone-400 focus:border-pine-500 focus:ring-2 focus:ring-pine-500/25 focus:outline-none disabled:opacity-60 dark:border-stone-700 dark:bg-stone-950 dark:placeholder:text-stone-500'

export function Field({ label, hint, error, children, optional }: { label: string; hint?: string; error?: string | null; children: ReactNode; optional?: boolean }) {
  const { t } = useI18n()
  return (
    <label className="block">
      <span className="mb-1.5 flex items-baseline gap-1.5 text-xs font-semibold text-stone-700 dark:text-stone-300">
        {label}
        {optional && <span className="font-normal text-stone-400">({t('common.optional')})</span>}
      </span>
      {children}
      {error ? <span className="mt-1 block text-xs text-red-600 dark:text-red-400">{error}</span> : hint ? <span className="mt-1 block text-xs text-stone-500">{hint}</span> : null}
    </label>
  )
}

export function Input({ invalid, className, ...rest }: ComponentProps<'input'> & { invalid?: boolean }) {
  return <input {...rest} aria-invalid={invalid || undefined} className={cx(INPUT, invalid && 'border-red-400 focus:border-red-500 focus:ring-red-500/25', className)} />
}

export function Select({ invalid, className, children, ...rest }: SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }) {
  return (
    <select {...rest} aria-invalid={invalid || undefined} className={cx(INPUT, 'pr-8', invalid && 'border-red-400', className)}>
      {children}
    </select>
  )
}

export function Textarea({ className, ...rest }: TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return <textarea {...rest} className={cx(INPUT, 'min-h-[80px] resize-y', className)} />
}
