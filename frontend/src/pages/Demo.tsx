import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CheckCircle2, ArrowRight, Play, RotateCcw } from 'lucide-react'
import { get, getDemoToken, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import type { LeaveRequest, ProcessFull } from '../lib/types'
import { LeaveAnalysisPanel } from '../components/LeaveAnalysis'
import { ProcessWorkSummary } from '../components/ProcessSummary'
import { Badge, Button, Card, Field, Input, PageHeader, ExecutorBadge, ErrorBox } from '../components/ui'

interface Scenario { department_id: number; manager_id: number; departing_id: number; receiver_id: number; start_date: string; leave_date: string; last_day: string }
interface Journey { step: number; hire?: ProcessFull; leave?: LeaveRequest; departure?: ProcessFull }
export default function Demo() {
  const { t, lang, errorText } = useI18n()
  const { meta, user, startDemo, demoLogin } = useAuth()
  const { bump } = useUi()
  const storage = `relevo.journey.${getDemoToken()?.slice(-18) ?? 'none'}`
  const [journey, setJourney] = useState<Journey>(() => { try { return JSON.parse(localStorage.getItem(storage) ?? '{"step":0}') } catch { return { step: 0 } } })
  const [scenario, setScenario] = useState<Scenario | null>(null)
  const [firstName, setFirstName] = useState('Elena')
  const [lastName, setLastName] = useState('Marinescu')
  const [position, setPosition] = useState('Frontend Developer')
  const [day, setDay] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const step = journey.step
  useEffect(() => { localStorage.setItem(storage, JSON.stringify(journey)) }, [journey, storage])
  useEffect(() => {
    if (getDemoToken()) get<Scenario>('/demo/scenario').then(s => { setScenario(s); setDay(s.leave_date) }).catch(e => setError(errorText(e)))
  }, [storage, errorText])
  const fresh = async () => {
    setBusy(true); setError('')
    try { await startDemo(); setJourney({ step: 0 }); bump() } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  const advance = async () => {
    if (!scenario) return
    setBusy(true); setError('')
    try {
      let next = { ...journey, step: step + 1 }
      if (step === 0) {
        await demoLogin('manager')
        const hire = await post<ProcessFull>('/onboarding', { first_name: firstName, last_name: lastName,
          position, personal_email: `${firstName.toLowerCase()}.${lastName.toLowerCase()}@example.test`, department_id: scenario.department_id,
          manager_id: scenario.manager_id, start_date: scenario.start_date, work_mode: 'hybrid', contract_type: 'permanent', annual_leave_days: 21 }, { lang })
        next = { ...next, hire }
      } else if (step === 1 && journey.hire) {
        await demoLogin('manager')
        next.hire = await post<ProcessFull>(`/processes/${journey.hire.id}/approve`)
        await demoLogin('employee')
      } else if (step === 2) {
        await demoLogin('employee')
        next.leave = await post<LeaveRequest>('/leave/requests', { leave_type: 'annual', start_date: day, end_date: day, comment: 'Demo' }, { lang })
        await demoLogin('manager')
      } else if (step === 3 && journey.leave) {
        await demoLogin('manager')
        next.leave = await post<LeaveRequest>(`/leave/requests/${journey.leave.id}/decision`, { decision: 'approve' })
      } else if (step === 4) {
        await demoLogin('manager')
        next.departure = await post<ProcessFull>('/offboarding', { employee_id: scenario.departing_id, last_day: scenario.last_day,
          reason: 'mutual', handover_to_id: scenario.receiver_id }, { lang })
      }
      setJourney(next); bump()
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  if (!meta?.demo_mode) return <ErrorBox error={{ code: 'auth.demo_disabled' }} />
  return <div className="space-y-5">
    <PageHeader title={t('demo.title')} subtitle={t('demo.hint')} actions={<Button variant="secondary" loading={busy} icon={<RotateCcw className="size-4" />} onClick={fresh}>{t('demo.new')}</Button>} />
    {!getDemoToken() ? <Card className="p-6"><Button loading={busy} onClick={fresh}>{t('demo.start')}</Button></Card> : <>
      <ol className="grid gap-2 sm:grid-cols-3 xl:grid-cols-6">{Array.from({ length: 6 }, (_, i) => <li key={i} className={`rounded-xl border p-3 text-xs ${i === step ? 'border-pine-500 bg-pine-50 dark:bg-pine-950' : 'border-stone-200 dark:border-stone-800'}`}><div className="mb-2 flex items-center gap-2 font-bold">{i < step ? <CheckCircle2 className="size-4 text-pine-600" /> : i + 1}</div>{t(`demo.step.${i}`)}</li>)}</ol>
      <Card className="p-5 sm:p-7">
        <div className="flex flex-wrap items-center gap-3"><h2 className="text-xl font-bold">{t(`demo.step.${step}`)}</h2><Badge tone="gray">{t(`role.${user?.role}`)}</Badge></div>
        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <div className="rounded-xl bg-pine-50 p-4 dark:bg-pine-950/40"><ExecutorBadge executor="auto" /><p className="mt-3 text-sm leading-relaxed">{t(`demo.auto.${step}`)}</p></div>
          <div className="rounded-xl bg-amber-50 p-4 dark:bg-amber-950/30"><ExecutorBadge executor="human" /><p className="mt-3 text-sm leading-relaxed">{t(`demo.human.${step}`)}</p></div>
        </div>
        {step === 0 && <div className="mt-6 grid gap-4 sm:grid-cols-3"><Field label={t('onb.form.first_name')}><Input value={firstName} onChange={e => setFirstName(e.target.value)} /></Field><Field label={t('onb.form.last_name')}><Input value={lastName} onChange={e => setLastName(e.target.value)} /></Field><Field label={t('onb.form.position')}><Input value={position} onChange={e => setPosition(e.target.value)} /></Field></div>}
        {step === 2 && <div className="mt-6 max-w-xs"><Field label={t('leave.form.start')}><Input type="date" value={day} onChange={e => setDay(e.target.value)} /></Field></div>}
        {step === 3 && journey.leave && <div className="mt-5 space-y-3"><p className="text-sm">{journey.leave.employee.name} · {journey.leave.start_date} · {t('common.days', { n: journey.leave.working_days })}</p>{journey.leave.analysis && <LeaveAnalysisPanel a={journey.leave.analysis} />}</div>}
        {step === 4 && <p className="mt-5 text-sm">Ana Dumitrescu → Vlad Georgescu · {scenario?.last_day}</p>}
        {step < 5 && <div className="mt-6 flex flex-wrap gap-3"><Button loading={busy} disabled={!scenario || !firstName.trim() || !lastName.trim() || !position.trim()} icon={<ArrowRight className="size-4" />} onClick={advance}>{t(`demo.step.${step}`)}</Button>
          {journey.hire && step === 1 && <Link to={`/onboarding/${journey.hire.id}`} className="inline-flex items-center text-sm text-pine-700 dark:text-pine-300">{t('demo.open')}</Link>}</div>}
      </Card>
      {step === 1 && journey.hire && <ProcessWorkSummary process={journey.hire} />}
      {step === 5 && journey.departure && <><ProcessWorkSummary process={journey.departure} /><div className="flex flex-wrap gap-3"><Link to={`/offboarding/${journey.departure.id}`}><Button icon={<Play className="size-4" />}>{t('demo.open')}</Button></Link><Link to="/inbox"><Button variant="secondary">{t('inbox.title')}</Button></Link>{journey.hire && <Link to={`/onboarding/${journey.hire.id}`}><Button variant="secondary">{t('nav.onboarding')}</Button></Link>}</div></>}
    </>}
    {error && <p role="alert" className="rounded-xl bg-red-50 p-4 text-sm text-red-700 dark:bg-red-950/30 dark:text-red-300">{error}</p>}
  </div>
}
