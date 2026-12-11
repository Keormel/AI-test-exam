import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Activity, BarChart3, CalendarRange, CheckSquare, Clock3, Lightbulb, Plane, Sparkles, UserMinus, UserPlus, Users } from 'lucide-react'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { fmtDate, fmtRange } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { useLoad } from '../lib/useLoad'
import type { AuditEntry, Balance, Insight, LeaveRequest, TaskItem } from '../lib/types'
import { HBarChart, SegmentedBar } from '../components/charts'
import { LeaveTimeline } from '../components/LeaveTimeline'
import { Markdown } from '../components/Markdown'
import { ActivityList, BalanceSummary, InsightList, LeaveTypeBadge } from '../components/shared'
import { AiModeBadge, Avatar, Button, Card, CardHeader, ErrorBox, ExecutorBadge, PageHeader, Progress, Skeleton, StatusBadge } from '../components/ui'

interface ProcRow { id: number; name: string; position: string; status: string; date: string; percent: number; done: number; total: number; overdue: number }
interface ManagerDash {
  view: 'manager'
  today: string
  kpis: { active_employees: number; on_leave_today: number; approvals_waiting: number; pending_leave: number; new_hires: number; upcoming_departures: number }
  on_leave_today: { name: string; type: string; until: string }[]
  departments: { id: number; name_ro: string; name_en: string; name_ru: string; count: number }[]
  leave_days_by_type: Record<string, number>
  leave_decisions: { decided: number; approval_rate: number; avg_hours_to_decision: number | null }
  automation: { tasks_total: number; auto: number; ai: number; human: number }
  processes: { onboarding: ProcRow[]; offboarding: ProcRow[] }
  insights: Insight[]
  activity: AuditEntry[]
}
interface EmployeeDash {
  view: 'employee'
  balance: Balance
  my_tasks: TaskItem[]
  my_requests: LeaveRequest[]
  team_away: LeaveRequest[]
  activity: AuditEntry[]
}

export default function Dashboard() {
  const { data, error, loading, reload } = useLoad(() => get<ManagerDash | EmployeeDash>('/dashboard'))
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !data) return <DashSkeleton />
  if (!data) return null
  return data.view === 'employee' ? <EmployeeDashboard d={data} /> : <ManagerDashboard d={data} />
}

function DashSkeleton() {
  return (
    <div className="space-y-6">
      <Skeleton className="h-10 w-72" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      <div className="grid gap-4 lg:grid-cols-2"><Skeleton className="h-72" /><Skeleton className="h-72" /></div>
    </div>
  )
}

function Kpi({ label, value, sub, icon, to, accent }: { label: string; value: number; sub: string; icon: React.ReactNode; to: string; accent?: boolean }) {
  return (
    <Link to={to} className="group">
      <Card className="h-full p-4 transition group-hover:-translate-y-0.5 group-hover:shadow-md">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium text-stone-500 dark:text-stone-400">{label}</span>
          <span className={accent ? 'rounded-lg bg-baton-400/20 p-1.5 text-baton-500' : 'rounded-lg bg-pine-50 p-1.5 text-pine-700 dark:bg-pine-950 dark:text-pine-300'}>{icon}</span>
        </div>
        <div className="mt-2 font-display text-3xl font-extrabold tabular-nums">{value}</div>
        <div className="mt-0.5 truncate text-xs text-stone-500">{sub}</div>
      </Card>
    </Link>
  )
}

function ManagerDashboard({ d }: { d: ManagerDash }) {
  const { t, lang, pick, errorText } = useI18n()
  const { user } = useAuth()
  const { toast } = useUi()
  const [brief, setBrief] = useState<{ text: string; mode: 'live' | 'demo'; error: string | null } | null>(null)
  const [briefLoading, setBriefLoading] = useState(false)
  const [tables, setTables] = useState(false)

  const runBrief = async () => {
    setBriefLoading(true)
    try {
      setBrief(await post('/dashboard/brief', {}, { lang }))
    } catch (e) {
      toast(errorText(e), 'error')
    } finally {
      setBriefLoading(false)
    }
  }

  const auto = d.automation
  const automatedPct = auto.tasks_total ? Math.round(((auto.auto + auto.ai) / auto.tasks_total) * 100) : 0
  const year = d.today.slice(0, 4)
  const firstName = user?.employee?.first_name ?? ''

  return (
    <div className="space-y-6">
      <PageHeader
        title={t('dash.hello', { name: firstName })}
        subtitle={t('dash.subtitle', { date: fmtDate(d.today, lang) })}
        actions={
          <>
            <Link to="/leave?tab=approvals"><Button variant="secondary" icon={<CheckSquare className="size-4" />}>{t('leave.tab.approvals')}</Button></Link>
            <Link to="/onboarding/new"><Button icon={<UserPlus className="size-4" />}>{t('onb.new')}</Button></Link>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
        <Kpi label={t('dash.kpi.active')} value={d.kpis.active_employees} sub={t('dash.kpi.active.sub')} icon={<Users className="size-4" />} to="/employees" />
        <Kpi label={t('dash.kpi.on_leave')} value={d.kpis.on_leave_today} sub={d.on_leave_today.map((x) => x.name.split(' ')[0]).join(', ') || t('dash.kpi.on_leave.sub')} icon={<Plane className="size-4" />} to="/leave?tab=calendar" />
        <Kpi label={t('dash.kpi.waiting')} value={d.kpis.approvals_waiting} sub={t('dash.kpi.waiting.sub', { n: d.kpis.pending_leave })} icon={<Clock3 className="size-4" />} to="/leave?tab=approvals" accent={d.kpis.approvals_waiting > 0} />
        <Kpi label={t('dash.kpi.new_hires')} value={d.kpis.new_hires} sub={t('dash.kpi.new_hires.sub')} icon={<UserPlus className="size-4" />} to="/onboarding" />
        <Kpi label={t('dash.kpi.departures')} value={d.kpis.upcoming_departures} sub={t('dash.kpi.departures.sub')} icon={<UserMinus className="size-4" />} to="/offboarding" />
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <Card>
          <CardHeader
            icon={<Lightbulb className="size-4" />}
            title={t('dash.insights')}
            subtitle={t('dash.insights.hint')}
            action={<Button size="sm" variant="secondary" loading={briefLoading} icon={<Sparkles className="size-3.5 text-(color:--viz-ai)" />} onClick={runBrief}>{t('dash.brief.button')}</Button>}
          />
          {brief && (
            <div className="mx-5 mb-4 animate-slide-up rounded-xl border border-violet-200 bg-violet-50/60 p-4 dark:border-violet-900/60 dark:bg-violet-950/30">
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="flex items-center gap-1.5 text-sm font-semibold"><Sparkles className="size-4 text-(color:--viz-ai)" />{t('dash.brief.title')}</span>
                <AiModeBadge mode={brief.mode} error={brief.error} />
              </div>
              <Markdown text={brief.text} />
            </div>
          )}
          <InsightList items={d.insights} />
        </Card>
        <Card>
          <CardHeader icon={<Activity className="size-4" />} title={t('dash.activity')} />
          <ActivityList items={d.activity.slice(0, 9)} />
        </Card>
      </div>

      <Card>
        <CardHeader icon={<CalendarRange className="size-4" />} title={t('dash.calendar')} action={<Link to="/leave?tab=calendar" className="text-xs font-semibold text-pine-700 hover:underline dark:text-pine-300">{t('common.open_page')}</Link>} />
        <div className="px-5 pb-5"><LeaveTimeline compact /></div>
      </Card>

      <div>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="flex items-center gap-2 text-lg font-bold"><BarChart3 className="size-5 text-stone-400" />{t('dash.stats')}</h2>
          <div className="flex rounded-lg bg-stone-200/70 p-0.5 text-xs font-medium dark:bg-stone-800">
            <button onClick={() => setTables(false)} className={`rounded-md px-2.5 py-1 ${!tables ? 'bg-white shadow-sm dark:bg-stone-950' : 'text-stone-500'}`}>{t('dash.chart_view')}</button>
            <button onClick={() => setTables(true)} className={`rounded-md px-2.5 py-1 ${tables ? 'bg-white shadow-sm dark:bg-stone-950' : 'text-stone-500'}`}>{t('dash.table_view')}</button>
          </div>
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="p-5">
            <h3 className="mb-4 text-sm font-semibold">{t('dash.automation')}</h3>
            {tables ? (
              <HBarChart showTable data={[{ label: t('exec.auto'), value: auto.auto }, { label: t('exec.ai'), value: auto.ai }, { label: t('exec.human'), value: auto.human }]} />
            ) : (
              <SegmentedBar parts={[
                { key: 'auto', label: t('exec.auto'), value: auto.auto, color: 'var(--viz-auto)' },
                { key: 'ai', label: t('exec.ai'), value: auto.ai, color: 'var(--viz-ai)' },
                { key: 'human', label: t('exec.human'), value: auto.human, color: 'var(--viz-human)' },
              ]} />
            )}
            <p className="mt-4 text-xs text-stone-500">{t('dash.automation.caption', { pct: automatedPct })}</p>
            <div className="mt-5 grid grid-cols-2 gap-3 border-t border-stone-100 pt-4 dark:border-stone-800">
              <div>
                <div className="font-display text-2xl font-extrabold">{d.leave_decisions.approval_rate}%</div>
                <div className="text-xs text-stone-500">{t('dash.decisions.rate')}</div>
              </div>
              <div>
                <div className="font-display text-2xl font-extrabold">{d.leave_decisions.avg_hours_to_decision !== null ? t('dash.decisions.hours', { n: d.leave_decisions.avg_hours_to_decision }) : '-'}</div>
                <div className="text-xs text-stone-500">{t('dash.decisions.time')}</div>
              </div>
            </div>
          </Card>
          <Card className="p-5">
            <h3 className="mb-4 text-sm font-semibold">{t('dash.headcount')}</h3>
            <HBarChart showTable={tables} data={d.departments.map((x) => ({ label: pick(x, 'name'), value: x.count }))} />
          </Card>
          <Card className="p-5">
            <h3 className="mb-4 text-sm font-semibold">{t('dash.leave_by_type', { year })}</h3>
            <HBarChart
              showTable={tables}
              unit={t('unit.days')}
              data={Object.entries(d.leave_days_by_type).sort((a, b) => b[1] - a[1]).map(([k, v]) => ({ label: t(`ltype.${k}`), value: v }))}
            />
          </Card>
        </div>
      </div>

      <Card>
        <CardHeader title={t('dash.processes')} />
        <div className="grid gap-x-8 gap-y-2 px-5 pb-5 md:grid-cols-2">
          {[...d.processes.onboarding.map((p) => ({ ...p, kind: 'onboarding' as const })), ...d.processes.offboarding.map((p) => ({ ...p, kind: 'offboarding' as const }))].map((p) => (
            <Link key={`${p.kind}${p.id}`} to={`/${p.kind}/${p.id}`} className="flex items-center gap-3 rounded-xl p-2 hover:bg-stone-50 dark:hover:bg-stone-800/50">
              <span className={p.kind === 'onboarding' ? 'rounded-lg bg-sky-50 p-2 text-sky-700 dark:bg-sky-950 dark:text-sky-300' : 'rounded-lg bg-amber-50 p-2 text-amber-700 dark:bg-amber-950 dark:text-amber-300'}>
                {p.kind === 'onboarding' ? <UserPlus className="size-4" /> : <UserMinus className="size-4" />}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="truncate text-sm font-semibold">{p.name}</span>
                  <StatusBadge kind="process" status={p.status} />
                </div>
                <div className="mt-1.5 flex items-center gap-2">
                  <Progress value={p.percent} className="flex-1" />
                  <span className="w-20 text-right text-xs text-stone-500 tabular-nums">{p.done}/{p.total} · {p.percent}%</span>
                </div>
              </div>
            </Link>
          ))}
        </div>
      </Card>
    </div>
  )
}

function EmployeeDashboard({ d }: { d: EmployeeDash }) {
  const { t, lang, pick } = useI18n()
  const { user } = useAuth()
  return (
    <div className="space-y-6">
      <PageHeader
        title={t('dash.hello', { name: user?.employee?.first_name ?? '' })}
        subtitle={`${user?.employee?.position ?? ''} · ${user?.employee ? pick(user.employee.department, 'name') : ''}`}
        actions={<Link to="/leave?new=1"><Button icon={<Plane className="size-4" />}>{t('dash.new_request')}</Button></Link>}
      />
      <div className="grid gap-4 lg:grid-cols-[1fr_1.2fr]">
        <Card className="p-5">
          <h3 className="mb-4 text-sm font-semibold">{t('dash.my_balance', { year: d.balance.year })}</h3>
          <BalanceSummary balance={d.balance} />
        </Card>
        <Card>
          <CardHeader title={t('dash.my_tasks')} />
          <div className="px-5 pb-5">
            {d.my_tasks.length === 0 ? (
              <p className="text-sm text-stone-500">{t('dash.no_tasks')}</p>
            ) : (
              <ul className="space-y-2">
                {d.my_tasks.map((task) => (
                  <li key={task.id}>
                    <Link to={`/${task.process_kind}/${task.process_id}`} className="flex items-center gap-3 rounded-xl border border-stone-200 p-3 text-sm hover:border-pine-300 dark:border-stone-800">
                      <ExecutorBadge executor={task.executor} compact />
                      <span className="flex-1">{pick(task, 'title')}<span className="block text-xs text-stone-500">{task.process_employee}</span></span>
                      {task.due_date && <span className={task.overdue ? 'text-xs font-semibold text-red-600' : 'text-xs text-stone-500'}>{fmtDate(task.due_date, lang, false)}</span>}
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </Card>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('dash.my_requests')} action={<Link to="/leave" className="text-xs font-semibold text-pine-700 hover:underline dark:text-pine-300">{t('common.open_page')}</Link>} />
          <ul className="divide-y divide-stone-100 px-5 pb-3 dark:divide-stone-800">
            {d.my_requests.length === 0 && <li className="py-3 text-sm text-stone-500">{t('leave.empty_mine')}</li>}
            {d.my_requests.map((r) => (
              <li key={r.id} className="flex items-center gap-3 py-3 text-sm">
                <LeaveTypeBadge type={r.leave_type} />
                <span className="flex-1">{fmtRange(r.start_date, r.end_date, lang)} <span className="text-stone-500">· {t('common.working_days', { n: r.working_days })}</span></span>
                <StatusBadge kind="leave" status={r.status} />
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title={t('dash.team_away')} />
          <ul className="space-y-1 px-5 pb-4">
            {d.team_away.length === 0 && <li className="py-2 text-sm text-stone-500">{t('cal.nobody')}</li>}
            {d.team_away.map((r) => (
              <li key={r.id} className="flex items-center gap-3 py-2 text-sm">
                <Avatar name={r.employee.name} hue={r.employee.avatar_hue} size={28} />
                <span className="flex-1 font-medium">{r.employee.name}</span>
                <span className="text-xs text-stone-500">{fmtRange(r.start_date, r.end_date, lang)}</span>
              </li>
            ))}
          </ul>
        </Card>
      </div>
      <Card>
        <CardHeader title={t('dash.calendar')} />
        <div className="px-5 pb-5"><LeaveTimeline compact /></div>
      </Card>
    </div>
  )
}
