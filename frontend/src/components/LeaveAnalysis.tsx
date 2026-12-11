import { AlertTriangle, CheckCircle2, Info, OctagonX, ShieldAlert, ThumbsUp } from 'lucide-react'
import { fmtDate, fmtRange } from '../lib/format'
import { useI18n } from '../lib/i18n'
import type { Check, LeaveAnalysis } from '../lib/types'
import { cx, ExecutorBadge, StatusBadge } from './ui'

function checkText(c: Check, t: (k: string, p?: Record<string, string | number>) => string) {
  if (c.code === 'overlap' || c.code === 'coverage') return t(`check.${c.code}.${c.level === 'ok' ? 'ok' : 'warn'}`, c.params)
  return t(`check.${c.code}`, c.params)
}

const LEVEL_ICON = {
  ok: <CheckCircle2 className="size-4 text-emerald-600 dark:text-emerald-400" />,
  warn: <AlertTriangle className="size-4 text-amber-600 dark:text-amber-400" />,
  block: <OctagonX className="size-4 text-red-600 dark:text-red-400" />,
  info: <Info className="size-4 text-sky-600 dark:text-sky-400" />,
}

export function RecommendationBanner({ rec }: { rec: LeaveAnalysis['recommendation'] }) {
  const { t } = useI18n()
  const style = {
    approve: 'border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200',
    review: 'border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200',
    reject: 'border-red-200 bg-red-50 text-red-900 dark:border-red-900 dark:bg-red-950/40 dark:text-red-200',
  }[rec]
  const Icon = rec === 'approve' ? ThumbsUp : rec === 'review' ? ShieldAlert : OctagonX
  return (
    <div className={cx('flex items-center gap-2 rounded-xl border px-3 py-2 text-sm font-semibold', style)}>
      <Icon className="size-4" />
      {t(`rec.${rec}`)}
      <span className="ml-auto"><ExecutorBadge executor="auto" /></span>
    </div>
  )
}

export function LeaveAnalysisPanel({ a, showEmployee = false }: { a: LeaveAnalysis; showEmployee?: boolean }) {
  const { t, lang, pick } = useI18n()
  return (
    <div className="space-y-3">
      <RecommendationBanner rec={a.recommendation} />
      <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-sm">
        {showEmployee && <span className="font-semibold">{a.employee.name}</span>}
        <span className="font-display text-2xl font-extrabold tabular-nums">{a.working_days}</span>
        <span className="text-stone-500">{t('leave.days_summary', { days: a.working_days, calendar: a.calendar_days })}</span>
      </div>
      {a.holidays.length > 0 && (
        <p className="text-xs text-stone-500">{t('leave.holidays_excluded', { list: a.holidays.map((h) => `${pick(h, 'name')} (${fmtDate(h.date, lang, false)})`).join(', ') })}</p>
      )}
      <ul className="space-y-1.5">
        {a.checks.map((c) => (
          <li key={c.code} className="flex items-start gap-2 text-sm">
            <span className="mt-0.5">{LEVEL_ICON[c.level]}</span>
            <span>{checkText(c, t)}</span>
          </li>
        ))}
      </ul>
      {a.overlaps.length > 0 && (
        <div className="rounded-xl bg-stone-50 p-3 dark:bg-stone-800/50">
          <div className="mb-1.5 text-xs font-semibold text-stone-500">{t('leave.overlaps')}</div>
          <ul className="space-y-1 text-sm">
            {a.overlaps.map((o) => (
              <li key={o.request_id} className="flex flex-wrap items-center gap-2">
                <span className="font-medium">{o.name}</span>
                <span className="text-stone-500">{fmtRange(o.start, o.end, lang)} · {t('common.working_days', { n: o.overlap_working_days })}</span>
                <StatusBadge kind="leave" status={o.status} />
              </li>
            ))}
          </ul>
        </div>
      )}
      {a.coverage.shortage_days.length > 0 && (
        <div className="rounded-xl bg-amber-50/70 p-3 dark:bg-amber-950/30">
          <div className="mb-1.5 text-xs font-semibold text-amber-800 dark:text-amber-300">
            {t('leave.shortage')} · {t('leave.team', { size: a.coverage.team_size, pct: Math.round(a.coverage.min_coverage * 100) })}
          </div>
          <ul className="grid gap-1 text-sm sm:grid-cols-2">
            {a.coverage.shortage_days.map((d) => (
              <li key={d.date}><span className="font-medium">{fmtDate(d.date, lang, false)}</span>: {t('leave.shortage_row', { present: d.present, required: d.required })}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
