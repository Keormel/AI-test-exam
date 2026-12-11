import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowDownUp, Search, Users } from 'lucide-react'
import { get } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useLoad } from '../lib/useLoad'
import type { EmployeeBrief } from '../lib/types'
import { Avatar, Card, cx, EmptyState, ErrorBox, Input, PageHeader, Select, Skeleton, StatusBadge } from '../components/ui'

type SortKey = 'name' | 'department' | 'hire_date' | 'leave'

export default function Employees() {
  const { t, lang, pick } = useI18n()
  const { meta, user } = useAuth()
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [dept, setDept] = useState<number | ''>('')
  const [status, setStatus] = useState('current')
  const [sort, setSort] = useState<{ key: SortKey; dir: 1 | -1 }>({ key: 'name', dir: 1 })
  const { data, error, loading, reload } = useLoad(
    () => get<EmployeeBrief[]>('/employees', { q: q.trim() || undefined, department_id: dept || undefined, status }),
    [q, dept, status],
  )

  const rows = useMemo(() => {
    const list = [...(data ?? [])]
    list.sort((a, b) => {
      const v = (x: EmployeeBrief) =>
        sort.key === 'name' ? `${x.last_name} ${x.first_name}` : sort.key === 'department' ? pick(x.department, 'name') : sort.key === 'hire_date' ? x.hire_date : (x.leave_available ?? -1)
      const va = v(a)
      const vb = v(b)
      return (va < vb ? -1 : va > vb ? 1 : 0) * sort.dir
    })
    return list
  }, [data, sort, pick])

  const header = (key: SortKey, label: string, className = '') => (
    <th className={cx('px-4 py-3 text-left text-xs font-semibold text-stone-500', className)}>
      <button className="inline-flex items-center gap-1 hover:text-stone-900 dark:hover:text-white" onClick={() => setSort((s) => ({ key, dir: s.key === key ? (s.dir === 1 ? -1 : 1) : 1 }))}>
        {label}
        <ArrowDownUp className={cx('size-3', sort.key === key ? 'opacity-100' : 'opacity-30')} />
      </button>
    </th>
  )
  const canSeeLeave = user?.role !== 'employee'

  return (
    <div>
      <PageHeader title={t('emp.title')} subtitle={data ? t('emp.subtitle', { n: data.length }) : undefined} />
      <Card>
        <div className="flex flex-col gap-2 border-b border-stone-100 p-4 sm:flex-row dark:border-stone-800">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-stone-400" />
            <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder={t('emp.search')} className="pl-9" aria-label={t('common.search')} />
          </div>
          <Select value={dept} onChange={(e) => setDept(e.target.value ? Number(e.target.value) : '')} className="sm:w-56" aria-label={t('common.department')}>
            <option value="">{t('cal.all_departments')}</option>
            {meta?.departments.map((d) => <option key={d.id} value={d.id}>{pick(d, 'name')}</option>)}
          </Select>
          {user?.role !== 'employee' && (
            <Select value={status} onChange={(e) => setStatus(e.target.value)} className="sm:w-52" aria-label={t('common.status')}>
              <option value="current">{t('emp.filter.status.current')}</option>
              <option value="onboarding">{t('status.onboarding')}</option>
              <option value="offboarding">{t('status.offboarding')}</option>
              <option value="archived">{t('status.archived')}</option>
              <option value="all">{t('emp.filter.status.all')}</option>
            </Select>
          )}
        </div>
        {error ? (
          <div className="p-4"><ErrorBox error={error} onRetry={reload} /></div>
        ) : loading && !data ? (
          <div className="space-y-2 p-4">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-12" />)}</div>
        ) : rows.length === 0 ? (
          <EmptyState icon={<Users className="size-8" />} text={t('emp.empty')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead className="bg-stone-50/80 dark:bg-stone-800/40">
                <tr>
                  {header('name', t('emp.col.name'))}
                  {header('department', t('emp.col.department'))}
                  <th className="px-4 py-3 text-left text-xs font-semibold text-stone-500">{t('common.manager')}</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-stone-500">{t('emp.col.status')}</th>
                  {header('hire_date', t('emp.col.hire'))}
                  {canSeeLeave && header('leave', t('emp.col.leave'), 'text-right')}
                </tr>
              </thead>
              <tbody className={cx('divide-y divide-stone-100 transition-opacity dark:divide-stone-800', loading && 'opacity-60')}>
                {rows.map((e) => (
                  <tr
                    key={e.id}
                    onClick={() => e.can_view && navigate(`/employees/${e.id}`)}
                    className={cx(e.can_view ? 'cursor-pointer hover:bg-pine-50/40 dark:hover:bg-pine-950/30' : '')}
                  >
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <Avatar name={e.name} hue={e.avatar_hue} size={34} />
                        <div className="min-w-0">
                          {e.can_view ? <Link to={`/employees/${e.id}`} className="font-semibold hover:underline" onClick={(ev) => ev.stopPropagation()}>{e.name}</Link> : <span className="font-semibold">{e.name}</span>}
                          <div className="truncate text-xs text-stone-500">{e.position} · {e.email}</div>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 text-stone-600 dark:text-stone-300">{pick(e.department, 'name')}</td>
                    <td className="px-4 py-3 text-stone-600 dark:text-stone-300">{e.manager_name ?? '-'}</td>
                    <td className="px-4 py-3"><StatusBadge kind="employee" status={e.status} /></td>
                    <td className="px-4 py-3 text-stone-600 tabular-nums dark:text-stone-300">{fmtDate(e.hire_date, lang)}</td>
                    {canSeeLeave && <td className="px-4 py-3 text-right font-semibold tabular-nums">{e.leave_available ?? '-'}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  )
}
