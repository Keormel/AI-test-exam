import { Link } from 'react-router-dom'
import { AlertTriangle, ArrowRight, Info } from 'lucide-react'
import { relativeTime } from '../lib/format'
import { useI18n } from '../lib/i18n'
import type { AuditEntry, Balance, Insight } from '../lib/types'
import { Badge, cx } from './ui'

export function ActivityList({ items }: { items: AuditEntry[] }) {
  const { t, lang } = useI18n()
  if (!items.length) return <p className="px-5 pb-5 text-sm text-stone-500">{t('common.none')}</p>
  return (
    <ol className="relative space-y-0 px-5 pb-4">
      {items.map((a) => {
        const who = a.details.employee as string | undefined
        return (
          <li key={a.id} className="relative flex gap-3 py-2 pl-5">
            <span className="absolute top-0 bottom-0 left-[5px] w-px bg-stone-200 dark:bg-stone-800" />
            <span className={cx('absolute top-3.5 left-0 size-[11px] rounded-full border-2 border-white dark:border-stone-900', a.actor_role === 'system' ? 'bg-(--viz-auto)' : a.action.startsWith('ai.') ? 'bg-(--viz-ai)' : 'bg-pine-500')} />
            <div className="min-w-0 flex-1 text-sm">
              <span className="font-medium">{a.actor_name}</span>{' '}
              <span className="text-stone-600 dark:text-stone-400">{t(`act.${a.action}`).toLowerCase()}</span>
              {who && <span className="font-medium"> · {who}</span>}
              <div className="text-[11px] text-stone-400">{relativeTime(a.created_at, lang)} · {t(`role.${a.actor_role}`)}</div>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

export function InsightList({ items }: { items: Insight[] }) {
  const { t, pick } = useI18n()
  if (!items.length) return <p className="px-5 pb-5 text-sm text-stone-500">{t('dash.no_insights')}</p>
  return (
    <ul className="space-y-2 px-5 pb-5">
      {items.map((i, idx) => (
        <li key={idx}>
          <Link
            to={i.link ?? '#'}
            className={cx(
              'group flex items-start gap-3 rounded-xl border p-3 text-sm transition hover:shadow-sm',
              i.severity === 'high'
                ? 'border-red-200 bg-red-50/60 dark:border-red-900/70 dark:bg-red-950/30'
                : i.severity === 'medium'
                  ? 'border-amber-200 bg-amber-50/60 dark:border-amber-900/60 dark:bg-amber-950/20'
                  : 'border-stone-200 bg-stone-50 dark:border-stone-800 dark:bg-stone-800/40',
            )}
          >
            {i.severity === 'low' ? (
              <Info className="mt-0.5 size-4 shrink-0 text-sky-600 dark:text-sky-400" />
            ) : (
              <AlertTriangle className={cx('mt-0.5 size-4 shrink-0', i.severity === 'high' ? 'text-red-600 dark:text-red-400' : 'text-amber-600 dark:text-amber-400')} />
            )}
            <span className="flex-1 leading-snug">{pick(i, 'text')}</span>
            <ArrowRight className="mt-0.5 size-4 shrink-0 text-stone-400 transition group-hover:translate-x-0.5" />
          </Link>
        </li>
      ))}
    </ul>
  )
}

export function BalanceSummary({ balance, compact }: { balance: Balance; compact?: boolean }) {
  const { t } = useI18n()
  const total = Math.max(1, balance.total)
  return (
    <div>
      <div className="flex items-end gap-2">
        <span className={cx('font-display font-extrabold tabular-nums', compact ? 'text-3xl' : 'text-5xl')}>{balance.available}</span>
        <span className="mb-1 text-sm text-stone-500">{t('bal.available')} / {balance.total}</span>
      </div>
      <div className="mt-3 flex h-2.5 gap-[2px] overflow-hidden rounded-full">
        <div className="rounded-l-full bg-stone-400 dark:bg-stone-500" style={{ width: `${(balance.used / total) * 100}%` }} title={t('bal.used')} />
        <div className="bg-baton-400" style={{ width: `${(balance.pending / total) * 100}%` }} title={t('bal.pending')} />
        <div className="flex-1 rounded-r-full bg-pine-500" title={t('bal.available')} />
      </div>
      <div className="mt-2.5 flex flex-wrap gap-x-4 gap-y-1 text-xs text-stone-600 dark:text-stone-400">
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-sm bg-stone-400" />{t('bal.used')}: <b className="text-stone-900 dark:text-stone-100">{balance.used}</b></span>
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-sm bg-baton-400" />{t('bal.pending')}: <b className="text-stone-900 dark:text-stone-100">{balance.pending}</b></span>
        <span className="flex items-center gap-1.5"><span className="size-2 rounded-sm bg-pine-500" />{t('bal.available')}: <b className="text-stone-900 dark:text-stone-100">{balance.available}</b></span>
        <span>{t('bal.entitlement')}: {balance.entitlement} · {t('bal.carried')}: {balance.carried_over}</span>
      </div>
    </div>
  )
}

export function LeaveTypeBadge({ type }: { type: string }) {
  const { t } = useI18n()
  const tone = type === 'annual' ? 'pine' : type === 'sick' ? 'red' : type === 'parental' ? 'violet' : type === 'family' ? 'blue' : 'gray'
  return <Badge tone={tone}>{t(`ltype.${type}`)}</Badge>
}
