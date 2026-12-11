import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Eye, KeyRound, Laptop, Lock, UserMinus } from 'lucide-react'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtRange } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { useLoad } from '../lib/useLoad'
import type { Balance, EmployeeBrief, LeaveRequest, ProcessSummary } from '../lib/types'
import { BalanceSummary, LeaveTypeBadge } from '../components/shared'
import { Avatar, Badge, Button, Card, CardHeader, ErrorBox, Progress, Skeleton, StatusBadge } from '../components/ui'

interface Personal {
  personal_email: string | null
  phone: string | null
  personal_id: string | null
  address: string | null
  birth_date: string | null
  masked?: boolean
  can_reveal?: boolean
}
interface EmployeeFull extends EmployeeBrief {
  personal: Personal
  contract_type: string
  annual_leave_days: number
  responsibilities: string[]
  balance: Balance
  equipment: { id: number; kind: string; name: string; serial: string; status: string }[]
  access: { id: number; system: string; status: string }[]
  processes: ProcessSummary[]
  leave_requests: LeaveRequest[]
  reports: EmployeeBrief[]
}

export default function EmployeeDetail() {
  const { id } = useParams()
  const { t, lang, pick, errorText } = useI18n()
  const { user } = useAuth()
  const { toast } = useUi()
  const { data: e, error, loading, reload } = useLoad(() => get<EmployeeFull>(`/employees/${id}`), [id])
  const [revealed, setRevealed] = useState<Personal | null>(null)
  const [revealing, setRevealing] = useState(false)

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !e) return <div className="space-y-4"><Skeleton className="h-28" /><Skeleton className="h-64" /></div>
  if (!e) return null

  const personal = revealed ?? e.personal
  const canOffboard = user?.role !== 'employee' && ['active', 'onboarding'].includes(e.status) && user?.employee?.id !== e.id

  const reveal = async () => {
    setRevealing(true)
    try {
      setRevealed(await post<Personal>(`/employees/${e.id}/reveal`))
      toast(t('emp.revealed'), 'info')
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setRevealing(false)
    }
  }

  const info: [string, string][] = [
    [t('emp.field.email'), e.email],
    [t('common.department'), pick(e.department, 'name')],
    [t('common.manager'), e.manager_name ?? '-'],
    [t('emp.field.hire_date'), fmtDate(e.hire_date, lang)],
    [t('emp.field.work_mode'), t(`mode.${e.work_mode}`)],
    [t('emp.field.contract'), t(`contract.${e.contract_type}`)],
  ]
  if (e.end_date) info.push([t('emp.field.end_date'), fmtDate(e.end_date, lang)])

  return (
    <div className="space-y-5">
      <Link to={user?.role === 'employee' ? '/' : '/employees'} className="inline-flex items-center gap-1.5 text-sm text-stone-500 hover:text-stone-900 dark:hover:text-white">
        <ArrowLeft className="size-4" />{t('common.back')}
      </Link>
      <Card className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center">
        <Avatar name={e.name} hue={e.avatar_hue} size={64} />
        <div className="flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold">{e.name}</h1>
            <StatusBadge kind="employee" status={e.status} />
          </div>
          <p className="text-sm text-stone-500">{e.position} · {pick(e.department, 'name')}</p>
        </div>
        {canOffboard && (
          <Link to={`/offboarding/new?employee=${e.id}`}>
            <Button variant="secondary" icon={<UserMinus className="size-4" />}>{t('emp.start_offboarding')}</Button>
          </Link>
        )}
      </Card>

      <div className="grid gap-5 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          <Card>
            <CardHeader title={t('emp.profile')} />
            <dl className="grid gap-x-6 gap-y-4 px-5 pb-5 sm:grid-cols-2">
              {info.map(([k, v]) => (
                <div key={k}><dt className="text-xs text-stone-500">{k}</dt><dd className="mt-0.5 text-sm font-medium">{v}</dd></div>
              ))}
            </dl>
          </Card>

          <Card>
            <CardHeader
              title={t('emp.personal')}
              icon={<Lock className="size-4" />}
              subtitle={personal.masked && !revealed ? t('emp.personal.masked') : undefined}
              action={e.personal.can_reveal && !revealed ? <Button size="sm" variant="secondary" icon={<Eye className="size-3.5" />} loading={revealing} onClick={reveal}>{t('emp.reveal')}</Button> : undefined}
            />
            <dl className="grid gap-x-6 gap-y-4 px-5 pb-5 sm:grid-cols-2">
              {([
                ['emp.field.personal_email', personal.personal_email],
                ['emp.field.phone', personal.phone],
                ['emp.field.personal_id', personal.personal_id],
                ['emp.field.address', personal.address],
                ['emp.field.birth_date', personal.birth_date ? fmtDate(personal.birth_date, lang) : null],
              ] as [string, string | null][]).map(([k, v]) => (
                <div key={k}><dt className="text-xs text-stone-500">{t(k)}</dt><dd className="mt-0.5 font-mono text-sm">{v ?? '-'}</dd></div>
              ))}
            </dl>
          </Card>

          <Card>
            <CardHeader title={t('emp.leave_history')} />
            <ul className="divide-y divide-stone-100 px-5 pb-3 dark:divide-stone-800">
              {e.leave_requests.length === 0 && <li className="py-3 text-sm text-stone-500">{t('common.none')}</li>}
              {e.leave_requests.map((r) => (
                <li key={r.id} className="flex flex-wrap items-center gap-3 py-3 text-sm">
                  <LeaveTypeBadge type={r.leave_type} />
                  <span className="flex-1">{fmtRange(r.start_date, r.end_date, lang)} <span className="text-stone-500">· {t('common.working_days', { n: r.working_days })}</span></span>
                  {r.decision_comment && <span className="max-w-xs truncate text-xs text-stone-500" title={r.decision_comment}>{r.decision_comment}</span>}
                  <StatusBadge kind="leave" status={r.status} />
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <div className="space-y-5">
          {e.status !== 'archived' && (
            <Card className="p-5">
              <h3 className="mb-3 text-sm font-semibold">{t('emp.balance_title', { year: e.balance.year })}</h3>
              <BalanceSummary balance={e.balance} compact />
            </Card>
          )}
          {e.processes.length > 0 && (
            <Card>
              <CardHeader title={t('emp.processes')} />
              <div className="space-y-2 px-5 pb-5">
                {e.processes.map((p) => (
                  <Link key={p.id} to={`/${p.kind}/${p.id}`} className="block rounded-xl border border-stone-200 p-3 hover:border-pine-300 dark:border-stone-800">
                    <div className="flex items-center justify-between text-sm font-semibold"><span>{t(`nav.${p.kind}`)}</span><StatusBadge kind="process" status={p.status} /></div>
                    <Progress value={p.progress.percent} className="mt-2" />
                  </Link>
                ))}
              </div>
            </Card>
          )}
          <Card>
            <CardHeader title={t('emp.equipment')} icon={<Laptop className="size-4" />} />
            <ul className="space-y-2 px-5 pb-5">
              {e.equipment.length === 0 && <li className="text-sm text-stone-500">{t('common.none')}</li>}
              {e.equipment.map((x) => (
                <li key={x.id} className="flex items-center justify-between gap-2 text-sm">
                  <span>{x.name}<span className="block font-mono text-[11px] text-stone-500">{x.serial}</span></span>
                  <Badge tone={x.status === 'assigned' ? 'green' : x.status === 'returned' ? 'gray' : 'amber'}>{t(`eq.${x.status}`)}</Badge>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader title={t('emp.access')} icon={<KeyRound className="size-4" />} />
            <ul className="flex flex-wrap gap-1.5 px-5 pb-5">
              {e.access.map((a) => (
                <Badge key={a.id} tone={a.status === 'active' ? 'green' : a.status === 'revoked' ? 'gray' : 'amber'} title={t(`acc.${a.status}`)}>
                  {a.system} · {t(`acc.${a.status}`)}
                </Badge>
              ))}
            </ul>
          </Card>
          {e.responsibilities.length > 0 && (
            <Card>
              <CardHeader title={t('emp.responsibilities')} />
              <ul className="list-disc space-y-1 px-5 pb-5 pl-9 text-sm marker:text-stone-400">{e.responsibilities.map((r) => <li key={r}>{r}</li>)}</ul>
            </Card>
          )}
          {e.reports.length > 0 && (
            <Card>
              <CardHeader title={t('emp.reports')} />
              <ul className="space-y-2 px-5 pb-5">
                {e.reports.map((r) => (
                  <li key={r.id}><Link to={`/employees/${r.id}`} className="flex items-center gap-2 text-sm hover:underline"><Avatar name={r.name} hue={r.avatar_hue} size={26} />{r.name}<span className="text-xs text-stone-500">{r.position}</span></Link></li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </div>
  )
}
