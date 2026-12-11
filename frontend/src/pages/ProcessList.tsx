import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, UserMinus, UserPlus } from 'lucide-react'
import { get } from '../lib/api'
import { fmtDate } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useLoad } from '../lib/useLoad'
import type { ProcessSummary } from '../lib/types'
import { AiModeBadge, Avatar, Button, Card, EmptyState, ErrorBox, Input, PageHeader, Progress, Skeleton, StatusBadge } from '../components/ui'

const FILTERS = ['open', 'completed', 'all'] as const

export default function ProcessList({ kind }: { kind: 'onboarding' | 'offboarding' }) {
  const { t, lang, pick } = useI18n()
  const [q, setQ] = useState('')
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('open')
  const { data, error, loading, reload } = useLoad(() => get<ProcessSummary[]>('/processes', { kind }), [kind])
  const isOn = kind === 'onboarding'

  const rows = (data ?? []).filter((p) => {
    const open = ['pending_approval', 'in_progress', 'awaiting_confirmation'].includes(p.status)
    if (filter === 'open' && !open) return false
    if (filter === 'completed' && open) return false
    return !q || p.employee.name.toLowerCase().includes(q.toLowerCase()) || p.employee.position.toLowerCase().includes(q.toLowerCase())
  })
  const filterLabel = { open: t('pstatus.in_progress'), completed: t('pstatus.completed'), all: t('common.all') }

  return (
    <div>
      <PageHeader
        title={t(isOn ? 'onb.title' : 'off.title')}
        subtitle={t(isOn ? 'onb.subtitle' : 'off.subtitle')}
        actions={<Link to={`/${kind}/new`}><Button icon={isOn ? <UserPlus className="size-4" /> : <UserMinus className="size-4" />}>{t(isOn ? 'onb.new' : 'off.new')}</Button></Link>}
      />
      <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center">
        <div className="relative flex-1 sm:max-w-sm">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-stone-400" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('common.search')} className="pl-9" />
        </div>
        <div className="flex gap-2">
          {FILTERS.map((f) => (
            <button key={f} onClick={() => setFilter(f)} className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ${filter === f ? 'bg-stone-900 text-white ring-stone-900 dark:bg-white dark:text-stone-900' : 'text-stone-600 ring-stone-300 dark:text-stone-300 dark:ring-stone-700'}`}>
              {filterLabel[f]}
            </button>
          ))}
        </div>
      </div>
      {error ? <ErrorBox error={error} onRetry={reload} /> : loading && !data ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{[0, 1, 2].map((i) => <Skeleton key={i} className="h-44" />)}</div>
      ) : rows.length === 0 ? (
        <Card><EmptyState icon={isOn ? <UserPlus className="size-8" /> : <UserMinus className="size-8" />} text={t(isOn ? 'onb.empty' : 'off.empty')} /></Card>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {rows.map((p) => (
            <Link key={p.id} to={`/${kind}/${p.id}`} className="group">
              <Card className="h-full p-5 transition group-hover:-translate-y-0.5 group-hover:shadow-md">
                <div className="flex items-start gap-3">
                  <Avatar name={p.employee.name} hue={p.employee.avatar_hue} size={42} />
                  <div className="min-w-0 flex-1">
                    <div className="truncate font-semibold">{p.employee.name}</div>
                    <div className="truncate text-xs text-stone-500">{p.employee.position} · {pick(p.employee.department, 'name')}</div>
                  </div>
                  <StatusBadge kind="process" status={p.status} />
                </div>
                <div className="mt-4 text-xs text-stone-500">
                  {isOn ? t('onb.starts', { date: fmtDate(p.key_date, lang) }) : t('off.last_day', { date: fmtDate(p.key_date, lang) })}
                  {p.reason && ` · ${t(`reason.${p.reason}`)}`}
                </div>
                <div className="mt-3 flex items-center gap-3">
                  <Progress value={p.progress.percent} className="flex-1" />
                  <span className="text-xs font-semibold tabular-nums">{p.progress.percent}%</span>
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-stone-500">
                  <span>{t('proc.tasks_done', { done: p.progress.done, total: p.progress.total })}{p.progress.overdue > 0 && <span className="ml-1 font-semibold text-red-600">· {t('proc.overdue', { n: p.progress.overdue })}</span>}</span>
                  <AiModeBadge mode={p.ai_mode} />
                </div>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
