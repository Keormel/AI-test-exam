import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowUpRight, CircleAlert, Inbox as InboxIcon } from 'lucide-react'
import { get } from '../lib/api'
import { useLoad } from '../lib/useLoad'
import { useI18n } from '../lib/i18n'
import { fmtDate } from '../lib/format'
import { Badge, Button, Card, EmptyState, ErrorBox, PageHeader, Skeleton } from '../components/ui'

interface Item { key: string; kind: string; title: string; person: string; href: string; due: string | null; overdue: boolean; detail: string | null }
export default function Inbox() {
  const { t, lang } = useI18n()
  const [filter, setFilter] = useState('all')
  const { data, error, loading, reload } = useLoad(() => get<{ items: Item[]; total: number; overdue: number }>('/inbox'), [lang])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  const items = data?.items.filter(i => filter === 'all' || (filter === 'overdue' ? i.overdue : i.kind === filter || (filter === 'decision' && i.kind === 'leave'))) ?? []
  return <div className="space-y-5">
    <PageHeader title={t('inbox.title')} subtitle={t('inbox.subtitle')} actions={<Badge tone="amber">{data?.total ?? 0}</Badge>} />
    <div className="flex flex-wrap gap-2">{['all', 'decision', 'document', 'task', 'policy', 'overdue'].map(key =>
      <Button key={key} size="sm" variant={filter === key ? 'primary' : 'secondary'} onClick={() => setFilter(key)}>{t(`inbox.${key}`)}{key === 'overdue' ? ` (${data?.overdue ?? 0})` : ''}</Button>)}</div>
    {loading && !data ? <Skeleton className="h-64" /> : items.length === 0 ? <EmptyState text={t('inbox.empty')} icon={<InboxIcon className="size-6" />} /> :
      <Card><ul className="divide-y divide-stone-100 dark:divide-stone-800">{items.map(item => <li key={item.key}>
        <Link to={item.href} className="flex items-start gap-3 p-5 transition hover:bg-stone-50 dark:hover:bg-stone-800/50">
          <span className="mt-1 rounded-lg bg-pine-50 p-2 text-pine-700 dark:bg-pine-950"><CircleAlert className="size-4" /></span>
          <div className="min-w-0 flex-1"><div className="flex flex-wrap items-center gap-2"><span className="font-semibold">{item.title.startsWith('inbox.') ? t(item.title) : item.title}</span>{item.overdue && <Badge tone="red">{t('inbox.overdue')}</Badge>}</div>
            <p className="mt-1 text-sm text-stone-500">{item.person}{item.detail ? ` · ${item.detail}` : ''}</p>
            {item.due && <p className="mt-1 text-xs text-stone-500">{fmtDate(item.due, lang)}</p>}</div>
          <span className="flex items-center gap-1 text-sm font-medium text-pine-700 dark:text-pine-300">{t('inbox.open')}<ArrowUpRight className="size-4" /></span>
        </Link></li>)}</ul></Card>}
  </div>
}
