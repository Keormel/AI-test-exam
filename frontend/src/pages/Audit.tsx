import { useEffect, useState } from 'react'
import { ClipboardList, Search } from 'lucide-react'
import { get } from '../lib/api'
import { fmtDateTime } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import type { AuditEntry } from '../lib/types'
import { Badge, Button, Card, EmptyState, ErrorBox, Input, PageHeader, Select, Skeleton } from '../components/ui'

const ACTIONS = ['leave.', 'onboarding.', 'offboarding.', 'task.', 'document.', 'personal_data.', 'ai.', 'auth.']
const PAGE = 50
const HIDDEN_DETAILS = new Set(['employee'])

function detailText(details: Record<string, unknown>) {
  return Object.entries(details)
    .filter(([k, v]) => !HIDDEN_DETAILS.has(k) && v !== null && v !== undefined && v !== '')
    .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(', ') : typeof v === 'object' ? JSON.stringify(v) : String(v)}`)
    .join(' · ')
}

export default function Audit() {
  const { t, lang } = useI18n()
  const { version } = useUi()
  const [q, setQ] = useState('')
  const [action, setAction] = useState('')
  const [role, setRole] = useState('')
  const [items, setItems] = useState<AuditEntry[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  const load = async (offset: number) => {
    setLoading(true)
    try {
      const res = await get<{ total: number; items: AuditEntry[] }>('/audit', { q: q.trim() || undefined, action: action || undefined, role: role || undefined, limit: PAGE, offset })
      setItems((prev) => (offset === 0 ? res.items : [...prev, ...res.items]))
      setTotal(res.total)
      setError(null)
    } catch (e) {
      setError(e)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    const id = window.setTimeout(() => void load(0), 250)
    return () => window.clearTimeout(id)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [q, action, role, version])

  const roleTone = (r: string) => (r === 'system' ? 'pine' : r === 'admin' ? 'violet' : r === 'manager' ? 'blue' : 'gray')

  return (
    <div>
      <PageHeader title={t('audit.title')} subtitle={t('audit.subtitle')} />
      <Card>
        <div className="flex flex-col gap-2 border-b border-stone-100 p-4 sm:flex-row dark:border-stone-800">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-stone-400" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('audit.search')} className="pl-9" maxLength={80} />
          </div>
          <Select value={action} onChange={(e) => setAction(e.target.value)} className="sm:w-56" aria-label={t('audit.filter.action')}>
            <option value="">{t('audit.filter.action')}: {t('common.all')}</option>
            {ACTIONS.map((a) => <option key={a} value={a}>{t(`audit.group.${a.slice(0, -1)}`)}</option>)}
          </Select>
          <Select value={role} onChange={(e) => setRole(e.target.value)} className="sm:w-44" aria-label={t('audit.filter.role')}>
            <option value="">{t('audit.filter.role')}: {t('common.all')}</option>
            {['admin', 'manager', 'employee', 'system'].map((r) => <option key={r} value={r}>{t(`role.${r}`)}</option>)}
          </Select>
        </div>
        {error ? <div className="p-4"><ErrorBox error={error} onRetry={() => load(0)} /></div> : loading && items.length === 0 ? (
          <div className="space-y-2 p-4">{[0, 1, 2, 3, 4, 5].map((i) => <Skeleton key={i} className="h-10" />)}</div>
        ) : items.length === 0 ? (
          <EmptyState icon={<ClipboardList className="size-8" />} text={t('common.none')} />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-sm">
                <thead className="bg-stone-50/80 text-left text-xs text-stone-500 dark:bg-stone-800/40">
                  <tr>
                    <th className="px-4 py-3 font-semibold">{t('audit.col.when')}</th>
                    <th className="px-4 py-3 font-semibold">{t('audit.col.who')}</th>
                    <th className="px-4 py-3 font-semibold">{t('audit.col.action')}</th>
                    <th className="px-4 py-3 font-semibold">{t('audit.col.details')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-stone-100 dark:divide-stone-800">
                  {items.map((a) => (
                    <tr key={a.id} className="align-top hover:bg-stone-50/60 dark:hover:bg-stone-800/30">
                      <td className="px-4 py-2.5 whitespace-nowrap text-stone-500 tabular-nums">{fmtDateTime(a.created_at, lang)}</td>
                      <td className="px-4 py-2.5">
                        <div className="font-medium">{a.actor_name}</div>
                        <Badge tone={roleTone(a.actor_role)} className="mt-1">{t(`role.${a.actor_role}`)}</Badge>
                      </td>
                      <td className="px-4 py-2.5">
                        <div>{t(`act.${a.action}`)}</div>
                        {typeof a.details.employee === 'string' && <div className="text-xs text-stone-500">{a.details.employee}</div>}
                      </td>
                      <td className="max-w-md px-4 py-2.5 text-xs break-words text-stone-500">{detailText(a.details) || '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-stone-100 px-4 py-3 text-xs text-stone-500 dark:border-stone-800">
              <span>{t('audit.total', { n: total })}</span>
              {items.length < total && <Button size="sm" variant="secondary" loading={loading} onClick={() => load(items.length)}>{t('audit.more')}</Button>}
            </div>
          </>
        )}
      </Card>
    </div>
  )
}
