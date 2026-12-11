import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, Circle, Loader2 } from 'lucide-react'
import { post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { toIso } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import type { ProcessFull } from '../lib/types'
import { Button, Card, CardHeader, cx, ExecutorBadge, Field, Input, PageHeader, Select, Textarea } from '../components/ui'

/** Adds n working days (weekends only; the backend applies public holidays). */
function addWorkdays(d: Date, n: number) {
  const r = new Date(d)
  let added = 0
  while (added < n) {
    r.setDate(r.getDate() + 1)
    if (r.getDay() !== 0 && r.getDay() !== 6) added++
  }
  return r
}

export default function OffboardingNew() {
  const { t, lang, errorText } = useI18n()
  const { meta, user } = useAuth()
  const { toast, bump } = useUi()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [form, setForm] = useState({
    employee_id: params.get('employee') ?? '', last_day: toIso(addWorkdays(new Date(), 20)), reason: 'resignation', handover_to_id: '', notes: '',
  })
  const [submitting, setSubmitting] = useState(false)
  const [step, setStep] = useState(-1)
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }))
  const people = (meta?.people ?? []).filter((p) => p.status !== 'offboarding' && p.id !== user?.employee?.id)
  const chosen = meta?.people.find((p) => String(p.id) === form.employee_id)
  const colleagues = (meta?.people ?? []).filter((p) => String(p.id) !== form.employee_id && p.status === 'active')

  const steps = [
    { key: 'off.s1', exec: 'auto' as const }, { key: 'off.s2', exec: 'auto' as const }, { key: 'off.s3', exec: 'auto' as const },
    { key: 'off.s4', exec: 'auto' as const }, { key: 'off.s5', exec: 'ai' as const }, { key: 'off.s6', exec: 'auto' as const },
  ]
  useEffect(() => {
    if (!submitting) return
    setStep(0)
    const id = window.setInterval(() => setStep((s) => Math.min(s + 1, steps.length - 1)), 500)
    return () => window.clearInterval(id)
  }, [submitting, steps.length])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      const p = await post<ProcessFull>('/offboarding', {
        employee_id: Number(form.employee_id), last_day: form.last_day, reason: form.reason,
        handover_to_id: form.handover_to_id ? Number(form.handover_to_id) : null, notes: form.notes || null,
      }, { lang })
      setStep(steps.length)
      toast(t('off.created'))
      bump()
      window.setTimeout(() => navigate(`/offboarding/${p.id}`), 400)
    } catch (err) {
      setSubmitting(false)
      setStep(-1)
      toast(errorText(err), 'error')
    }
  }

  return (
    <div>
      <Link to="/offboarding" className="mb-4 inline-flex items-center gap-1.5 text-sm text-stone-500 hover:text-stone-900 dark:hover:text-white"><ArrowLeft className="size-4" />{t('common.back')}</Link>
      <PageHeader title={t('off.form.title')} subtitle={t('off.form.subtitle')} />
      <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
        <form onSubmit={submit}>
          <Card>
            <CardHeader title={t('off.form.employee')} />
            <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
              <div className="sm:col-span-2">
                <Field label={t('off.form.employee')}>
                  <Select value={form.employee_id} onChange={set('employee_id')} required>
                    <option value="" disabled>{t('off.form.choose')}</option>
                    {people.map((p) => <option key={p.id} value={p.id}>{p.name} · {p.position}</option>)}
                  </Select>
                </Field>
              </div>
              <Field label={t('off.form.last_day')} hint={t('off.form.notice_hint')}>
                <Input type="date" value={form.last_day} min={toIso(new Date())} onChange={set('last_day')} required />
              </Field>
              <Field label={t('off.form.reason')}>
                <Select value={form.reason} onChange={set('reason')}>
                  {['resignation', 'mutual', 'contract_end', 'dismissal', 'retirement'].map((r) => <option key={r} value={r}>{t(`reason.${r}`)}</option>)}
                </Select>
              </Field>
              <div className="sm:col-span-2">
                <Field label={t('off.form.handover')} optional>
                  <Select value={form.handover_to_id} onChange={set('handover_to_id')}>
                    <option value="">{t('off.form.handover_default')}</option>
                    {[...colleagues.filter((c) => chosen && c.department_id === chosen.department_id), ...colleagues.filter((c) => !chosen || c.department_id !== chosen.department_id)].map((p) => (
                      <option key={p.id} value={p.id}>{p.name} · {p.position}</option>
                    ))}
                  </Select>
                </Field>
              </div>
              <div className="sm:col-span-2">
                <Field label={t('off.form.notes')} optional><Textarea value={form.notes} onChange={set('notes')} maxLength={1000} /></Field>
              </div>
              <div className="flex justify-end sm:col-span-2">
                <Button type="submit" loading={submitting} disabled={!form.employee_id}>{submitting ? t('off.creating') : t('off.form.submit')}</Button>
              </div>
            </div>
          </Card>
        </form>
        <Card className="h-fit p-5 xl:sticky xl:top-20">
          <h3 className="text-sm font-semibold">{t('onb.form.what_happens')}</h3>
          <ol className="mt-4 space-y-3">
            {steps.map((s, i) => {
              const state = step > i ? 'done' : step === i ? 'running' : 'idle'
              return (
                <li key={s.key} className={cx('flex items-start gap-3 text-sm transition', state === 'idle' && step >= 0 && 'opacity-50')}>
                  {state === 'done' ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-pine-600 dark:text-pine-400" /> : state === 'running' ? <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-pine-600" /> : <Circle className="mt-0.5 size-4 shrink-0 text-stone-300" />}
                  <span className="flex-1">{t(s.key)}</span>
                  <ExecutorBadge executor={s.exec} compact />
                </li>
              )
            })}
          </ol>
          <div className="mt-5 flex items-start gap-3 border-t border-stone-100 pt-4 text-sm dark:border-stone-800">
            <ExecutorBadge executor="human" compact />
            <span className="text-stone-600 dark:text-stone-300">{t('off.s7')}</span>
          </div>
        </Card>
      </div>
    </div>
  )
}
