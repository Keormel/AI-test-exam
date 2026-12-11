import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ArrowLeft, CheckCircle2, Circle, Loader2 } from 'lucide-react'
import { ApiError, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { addDays, toIso } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import type { ProcessFull } from '../lib/types'
import { Button, Card, CardHeader, cx, ExecutorBadge, Field, Input, PageHeader, Select, Textarea } from '../components/ui'
import { CandidateImport } from '../components/CandidateImport'

const LEAD = /(head|lead|manager|director|șef)/i

/** First Monday at least two weeks away: a usual start day, and never a weekend. */
function defaultStart() {
  const r = addDays(new Date(), 14)
  while (r.getDay() !== 1) r.setDate(r.getDate() + 1)
  return r
}

export default function OnboardingNew() {
  const { t, lang, pick, errorText } = useI18n()
  const { meta } = useAuth()
  const { toast, bump } = useUi()
  const navigate = useNavigate()
  const [form, setForm] = useState({
    first_name: '', last_name: '', personal_email: '', phone: '', personal_id: '', position: '',
    department_id: '', manager_id: '', buddy_id: '', start_date: toIso(defaultStart()),
    work_mode: 'hybrid', contract_type: 'permanent', annual_leave_days: '21', notes: '',
  })
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [submitting, setSubmitting] = useState(false)
  const [step, setStep] = useState(-1)

  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => {
    setForm((f) => ({ ...f, [k]: e.target.value }))
    setFieldErrors((errs) => ({ ...errs, [k]: '' }))
  }

  const people = meta?.people ?? []
  const deptPeople = useMemo(() => people.filter((p) => String(p.department_id) === form.department_id), [people, form.department_id])

  useEffect(() => {
    if (!form.department_id) return
    const lead = deptPeople.find((p) => LEAD.test(p.position))
    setForm((f) => ({ ...f, manager_id: lead ? String(lead.id) : f.manager_id, buddy_id: '' }))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [form.department_id])

  const steps = [
    { key: 'profile', exec: 'auto' as const }, { key: 'checklist', exec: 'auto' as const }, { key: 'equipment', exec: 'auto' as const },
    { key: 'docs', exec: 'auto' as const }, { key: 'ai', exec: 'ai' as const }, { key: 'notify', exec: 'auto' as const },
  ]

  useEffect(() => {
    if (!submitting) return
    setStep(0)
    const id = window.setInterval(() => setStep((s) => Math.min(s + 1, steps.length - 1)), 550)
    return () => window.clearInterval(id)
  }, [submitting, steps.length])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    setFieldErrors({})
    try {
      const body = {
        ...form,
        department_id: Number(form.department_id), manager_id: Number(form.manager_id),
        buddy_id: form.buddy_id ? Number(form.buddy_id) : null, annual_leave_days: Number(form.annual_leave_days),
        phone: form.phone || null, personal_id: form.personal_id || null, notes: form.notes || null,
      }
      const p = await post<ProcessFull>('/onboarding', body, { lang })
      setStep(steps.length)
      toast(t('onb.created'))
      bump()
      window.setTimeout(() => navigate(`/onboarding/${p.id}`), 450)
    } catch (err) {
      setSubmitting(false)
      setStep(-1)
      if (err instanceof ApiError && err.errors.length) {
        const map: Record<string, string> = {}
        for (const x of err.errors) map[x.field || '_'] = t(`err.${x.code}`) !== `err.${x.code}` ? t(`err.${x.code}`) : x.message
        setFieldErrors(map)
      }
      toast(errorText(err), 'error')
    }
  }

  const fe = (k: string) => fieldErrors[k] || null

  return (
    <div>
      <Link to="/onboarding" className="mb-4 inline-flex items-center gap-1.5 text-sm text-stone-500 hover:text-stone-900 dark:hover:text-white"><ArrowLeft className="size-4" />{t('common.back')}</Link>
      <PageHeader title={t('onb.form.title')} subtitle={t('onb.form.subtitle')} />
      <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
        <form onSubmit={submit} className="space-y-5">
          <CandidateImport onApply={fields => setForm(old => ({ ...old, ...Object.fromEntries(Object.entries(fields).filter(([key]) => ['first_name', 'last_name', 'position'].includes(key))) }))} />
          <Card>
            <CardHeader title={t('onb.form.person')} />
            <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
              <Field label={t('onb.form.first_name')} error={fe('first_name')}><Input value={form.first_name} onChange={set('first_name')} required maxLength={60} invalid={!!fe('first_name')} /></Field>
              <Field label={t('onb.form.last_name')} error={fe('last_name')}><Input value={form.last_name} onChange={set('last_name')} required maxLength={60} invalid={!!fe('last_name')} /></Field>
              <Field label={t('onb.form.personal_email')} error={fe('personal_email')}><Input type="email" value={form.personal_email} onChange={set('personal_email')} required invalid={!!fe('personal_email')} /></Field>
              <Field label={t('onb.form.phone')} optional error={fe('phone')}><Input value={form.phone} onChange={set('phone')} placeholder="+40 7xx xxx xxx" invalid={!!fe('phone')} /></Field>
              <div className="sm:col-span-2">
                <Field label={t('onb.form.cnp')} optional error={fe('personal_id')} hint={t('onb.form.cnp_hint')}>
                  <Input value={form.personal_id} onChange={set('personal_id')} inputMode="numeric" maxLength={13} className="font-mono" invalid={!!fe('personal_id')} />
                </Field>
              </div>
            </div>
          </Card>
          <Card>
            <CardHeader title={t('onb.form.role')} />
            <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
              <Field label={t('onb.form.position')} error={fe('position')}><Input value={form.position} onChange={set('position')} required minLength={2} maxLength={100} placeholder={t('onb.form.position_ph')} /></Field>
              <Field label={t('onb.form.department')} error={fe('department_id')}>
                <Select value={form.department_id} onChange={set('department_id')} required>
                  <option value="" disabled>-</option>
                  {meta?.departments.map((d) => <option key={d.id} value={d.id}>{pick(d, 'name')}</option>)}
                </Select>
              </Field>
              <Field label={t('onb.form.manager')} error={fe('manager_id')}>
                <Select value={form.manager_id} onChange={set('manager_id')} required>
                  <option value="" disabled>-</option>
                  {[...deptPeople, ...people.filter((p) => String(p.department_id) !== form.department_id)].filter((p) => p.status !== 'onboarding').map((p) => (
                    <option key={p.id} value={p.id}>{p.name} · {p.position}</option>
                  ))}
                </Select>
              </Field>
              <Field label={t('onb.form.buddy')} optional error={fe('_') || fe('buddy_id')}>
                <Select value={form.buddy_id} onChange={set('buddy_id')}>
                  <option value="">{t('onb.form.no_buddy')}</option>
                  {(deptPeople.length ? deptPeople : people).filter((p) => String(p.id) !== form.manager_id && p.status === 'active').map((p) => (
                    <option key={p.id} value={p.id}>{p.name} · {p.position}</option>
                  ))}
                </Select>
              </Field>
              <Field label={t('onb.form.start')} error={fe('start_date')}><Input type="date" value={form.start_date} onChange={set('start_date')} required /></Field>
              <Field label={t('onb.form.work_mode')}>
                <Select value={form.work_mode} onChange={set('work_mode')}>{['office', 'hybrid', 'remote'].map((m) => <option key={m} value={m}>{t(`mode.${m}`)}</option>)}</Select>
              </Field>
              <Field label={t('onb.form.contract')}>
                <Select value={form.contract_type} onChange={set('contract_type')}>{['permanent', 'fixed_term', 'internship'].map((m) => <option key={m} value={m}>{t(`contract.${m}`)}</option>)}</Select>
              </Field>
              <Field label={t('onb.form.leave_days')} error={fe('annual_leave_days')}><Input type="number" min={20} max={30} value={form.annual_leave_days} onChange={set('annual_leave_days')} required /></Field>
              <div className="sm:col-span-2">
                <Field label={t('onb.form.notes')} optional><Textarea value={form.notes} onChange={set('notes')} maxLength={1000} placeholder={t('onb.form.notes_ph')} /></Field>
              </div>
            </div>
          </Card>
          <div className="flex justify-end">
            <Button type="submit" loading={submitting}>{submitting ? t('onb.creating') : t('onb.form.submit')}</Button>
          </div>
        </form>

        <Card className="h-fit p-5 xl:sticky xl:top-20">
          <h3 className="text-sm font-semibold">{t('onb.form.what_happens')}</h3>
          <ol className="mt-4 space-y-3">
            {steps.map((s, i) => {
              const state = step > i ? 'done' : step === i ? 'running' : 'idle'
              return (
                <li key={s.key} className={cx('flex items-start gap-3 text-sm transition', state === 'idle' && step >= 0 && 'opacity-50')}>
                  {state === 'done' ? <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-pine-600 dark:text-pine-400" /> : state === 'running' ? <Loader2 className="mt-0.5 size-4 shrink-0 animate-spin text-pine-600" /> : <Circle className="mt-0.5 size-4 shrink-0 text-stone-300" />}
                  <span className="flex-1">{t(`onb.step.${s.key}`)}</span>
                  <ExecutorBadge executor={s.exec} compact />
                </li>
              )
            })}
          </ol>
          <div className="mt-5 flex items-start gap-3 border-t border-stone-100 pt-4 text-sm dark:border-stone-800">
            <ExecutorBadge executor="human" compact />
            <span className="text-stone-600 dark:text-stone-300">{t('onb.pending_banner_manager')}</span>
          </div>
        </Card>
      </div>
    </div>
  )
}
