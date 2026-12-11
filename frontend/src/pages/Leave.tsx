import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Check, Inbox, Plane, RefreshCw, Sparkles, X } from 'lucide-react'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { addDays, fmtDateTime, fmtRange, toIso } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { useLoad } from '../lib/useLoad'
import type { LeaveAnalysis, LeaveRequest } from '../lib/types'
import { LeaveAnalysisPanel } from '../components/LeaveAnalysis'
import { LeaveTimeline } from '../components/LeaveTimeline'
import { BalanceSummary, LeaveTypeBadge } from '../components/shared'
import { AiModeBadge, Avatar, Button, Card, CardHeader, EmptyState, ErrorBox, ExecutorBadge, Field, Input, PageHeader, Select, Skeleton, StatusBadge, Tabs, Textarea } from '../components/ui'
import type { Balance } from '../lib/types'

type Tab = 'mine' | 'approvals' | 'calendar'

export default function Leave() {
  const { t, lang } = useI18n()
  const { user } = useAuth()
  const [params, setParams] = useSearchParams()
  const canApprove = user?.role === 'manager' || user?.role === 'admin'
  const hasProfile = !!user?.employee
  const initial = (params.get('tab') as Tab) || (hasProfile ? 'mine' : 'approvals')
  const [tab, setTab] = useState<Tab>(initial)
  const pending = useLoad(() => (canApprove ? get<LeaveRequest[]>('/leave/requests', { scope: 'approvals', status: 'pending', lang }) : Promise.resolve([])), [canApprove, lang])

  useEffect(() => {
    const p = params.get('tab') as Tab | null
    if (p && p !== tab) setTab(p)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params])

  const change = (v: Tab) => {
    setTab(v)
    setParams(v === 'mine' ? {} : { tab: v })
  }

  const tabs: { id: Tab; label: string; count?: number }[] = []
  if (hasProfile) tabs.push({ id: 'mine', label: t('leave.tab.mine') })
  if (canApprove) tabs.push({ id: 'approvals', label: t('leave.tab.approvals'), count: (pending.data ?? []).filter((r) => r.can_decide).length })
  tabs.push({ id: 'calendar', label: t('leave.tab.calendar') })

  return (
    <div>
      <PageHeader title={t('leave.title')} subtitle={t('leave.subtitle')} />
      <Tabs tabs={tabs} value={tab} onChange={change} />
      {tab === 'mine' && hasProfile && <MyLeave autoFocus={params.get('new') === '1'} />}
      {tab === 'approvals' && canApprove && <Approvals />}
      {tab === 'calendar' && (
        <Card className="p-5"><LeaveTimeline /></Card>
      )}
    </div>
  )
}

/* ====================================================================== employee side */

function MyLeave({ autoFocus }: { autoFocus: boolean }) {
  const { t, lang, errorText } = useI18n()
  const { toast, bump } = useUi()
  const list = useLoad(() => get<LeaveRequest[]>('/leave/requests', { scope: 'mine', lang }), [lang])
  const [type, setType] = useState('annual')
  const defaultStart = toIso(addDays(new Date(), 21))
  const [start, setStart] = useState(defaultStart)
  const [end, setEnd] = useState(toIso(addDays(new Date(), 25)))
  const [comment, setComment] = useState('')
  const [preview, setPreview] = useState<{ errors: string[]; analysis: LeaveAnalysis | null } | null>(null)
  const [previewLoading, setPreviewLoading] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<LeaveRequest | null>(null)
  const [alternatives, setAlternatives] = useState<{ start_date: string; end_date: string }[] | null>(null)
  const [finding, setFinding] = useState(false)
  useEffect(() => setAlternatives(null), [type, start, end])
  const startRef = useRef<HTMLInputElement>(null)
  const balance = useLoad(() => get<Balance>('/leave/balance', { year: start.slice(0, 4) }), [start.slice(0, 4)])

  useEffect(() => {
    if (autoFocus) startRef.current?.focus()
  }, [autoFocus])

  useEffect(() => {
    if (!start || !end) return
    setPreviewLoading(true)
    const id = window.setTimeout(() => {
      post<{ errors: string[]; analysis: LeaveAnalysis | null }>('/leave/analyze', { leave_type: type, start_date: start, end_date: end })
        .then(setPreview)
        .catch(() => setPreview(null))
        .finally(() => setPreviewLoading(false))
    }, 300)
    return () => window.clearTimeout(id)
  }, [type, start, end, list.data])

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setSubmitting(true)
    try {
      const r = await post<LeaveRequest>('/leave/requests', { leave_type: type, start_date: start, end_date: end, comment: comment || null }, { lang })
      setResult(r)
      setComment('')
      toast(t('leave.submitted'))
      bump()
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setSubmitting(false)
    }
  }

  const cancel = async (r: LeaveRequest) => {
    try {
      await post(`/leave/requests/${r.id}/cancel`)
      toast(t('leave.cancelled'))
      bump()
    } catch (err) {
      toast(errorText(err), 'error')
    }
  }

  const errors = preview?.errors ?? []
  const findAlternatives = async () => {
    if (!preview?.analysis) return
    setFinding(true)
    try { setAlternatives(await post('/leave/alternatives', { start_date: start, working_days_count: preview.analysis.working_days })) }
    catch (err) { toast(errorText(err), 'error') }
    finally { setFinding(false) }
  }
  return (
    <div className="grid gap-5 xl:grid-cols-[1.1fr_1fr]">
      <Card>
        <CardHeader title={t('leave.new')} icon={<Plane className="size-4" />} />
        <form onSubmit={submit} className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
          <Field label={t('leave.form.type')}>
            <Select value={type} onChange={(e) => setType(e.target.value)}>
              {['annual', 'sick', 'unpaid', 'family', 'parental'].map((x) => <option key={x} value={x}>{t(`ltype.${x}`)}</option>)}
            </Select>
          </Field>
          <div className="hidden sm:block" />
          <Field label={t('leave.form.start')}>
            <Input ref={startRef} type="date" value={start} onChange={(e) => { setStart(e.target.value); if (e.target.value > end) setEnd(e.target.value) }} required />
          </Field>
          <Field label={t('leave.form.end')}>
            <Input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} required />
          </Field>
          <div className="sm:col-span-2">
            <Field label={t('leave.form.comment')} optional>
              <Textarea value={comment} maxLength={500} onChange={(e) => setComment(e.target.value)} placeholder={t('leave.form.comment_ph')} />
            </Field>
          </div>

          <div className="rounded-xl border border-dashed border-stone-300 p-4 sm:col-span-2 dark:border-stone-700">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-sm font-semibold">{t('leave.form.preview')}</span>
              {previewLoading && <RefreshCw className="size-3.5 animate-spin text-stone-400" />}
            </div>
            {errors.length > 0 ? (
              <ul className="space-y-1 text-sm text-red-700 dark:text-red-300">{errors.map((c) => <li key={c} className="flex gap-2"><X className="mt-0.5 size-4" />{t(`err.${c}`)}</li>)}</ul>
            ) : preview?.analysis ? (
              <LeaveAnalysisPanel a={preview.analysis} />
            ) : (
              <p className="text-sm text-stone-500">{t('leave.form.preview_hint')}</p>
            )}
          </div>
          <div className="flex items-center justify-between gap-3 sm:col-span-2">
            <p className="text-xs text-stone-500">{t('ai.not_decision')}</p>
            <Button type="submit" loading={submitting} disabled={errors.length > 0}>{submitting ? t('leave.form.submitting') : t('leave.form.submit')}</Button>
          </div>
          {type === 'annual' && preview?.analysis && preview.analysis.working_days > 0 && preview.analysis.working_days <= 20 && preview.analysis.recommendation !== 'approve' && <div className="space-y-2 sm:col-span-2">
            <Button type="button" variant="secondary" loading={finding} onClick={findAlternatives}>{t('auto.alternatives')}</Button>
            {alternatives && <div className="flex flex-wrap gap-2">{alternatives.length === 0 ? <p className="text-xs text-stone-500">{t('auto.no_alternatives')}</p> : alternatives.map((a) => <Button type="button" key={a.start_date} size="sm" variant="ghost" onClick={() => { setStart(a.start_date); setEnd(a.end_date) }}>{fmtRange(a.start_date, a.end_date, lang)}</Button>)}</div>}
          </div>}
        </form>
        {result && (
          <div className="mx-5 mb-5 animate-slide-up rounded-xl border border-pine-200 bg-pine-50 p-4 text-sm dark:border-pine-800 dark:bg-pine-950/50">
            <div className="flex items-center justify-between gap-2 font-semibold">
              <span className="flex items-center gap-2"><Check className="size-4 text-pine-600" />{t('leave.submitted')}</span>
              <AiModeBadge mode={result.ai_mode} />
            </div>
            {result.ai_explanation && <p className="mt-2 leading-relaxed text-stone-700 dark:text-stone-300">{result.ai_explanation}</p>}
          </div>
        )}
      </Card>

      <div className="space-y-5">
        {balance.data && (
          <Card className="p-5">
            <h3 className="mb-3 text-sm font-semibold">{t('dash.my_balance', { year: balance.data.year })}</h3>
            <BalanceSummary balance={balance.data} compact />
          </Card>
        )}
        <Card>
          <CardHeader title={t('leave.tab.mine')} />
          {list.error ? <div className="p-5"><ErrorBox error={list.error} onRetry={list.reload} /></div> : !list.data ? (
            <div className="space-y-2 p-5"><Skeleton className="h-14" /><Skeleton className="h-14" /></div>
          ) : list.data.length === 0 ? (
            <EmptyState icon={<Inbox className="size-8" />} text={t('leave.empty_mine')} />
          ) : (
            <ul className="divide-y divide-stone-100 px-5 pb-2 dark:divide-stone-800">
              {list.data.map((r) => (
                <li key={r.id} className="py-3">
                  <div className="flex flex-wrap items-center gap-2 text-sm">
                    <LeaveTypeBadge type={r.leave_type} />
                    <span className="font-medium">{fmtRange(r.start_date, r.end_date, lang)}</span>
                    <span className="text-stone-500">· {t('common.working_days', { n: r.working_days })}</span>
                    <span className="ml-auto"><StatusBadge kind="leave" status={r.status} /></span>
                  </div>
                  {r.decision_comment && <p className="mt-1.5 text-xs text-stone-500">{r.decided_by ? `${r.decided_by}: ` : ''}{r.decision_comment}</p>}
                  {r.status === 'pending' && (
                    <button onClick={() => cancel(r)} className="mt-1.5 text-xs font-medium text-red-600 hover:underline dark:text-red-400">{t('leave.cancel')}</button>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  )
}

/* ====================================================================== manager side */

function Approvals() {
  const { t, lang } = useI18n()
  const [filter, setFilter] = useState<'pending' | 'decided'>('pending')
  const { data, error, loading, reload } = useLoad(() => get<LeaveRequest[]>('/leave/requests', { scope: 'approvals', lang }), [lang])
  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !data) return <div className="space-y-3"><Skeleton className="h-64" /><Skeleton className="h-64" /></div>
  const rows = (data ?? []).filter((r) => (filter === 'pending' ? r.status === 'pending' : r.status !== 'pending'))
  return (
    <div>
      <div className="mb-4 flex gap-2">
        {(['pending', 'decided'] as const).map((f) => (
          <button key={f} onClick={() => setFilter(f)} className={`rounded-full px-3 py-1 text-xs font-semibold ring-1 ${filter === f ? 'bg-stone-900 text-white ring-stone-900 dark:bg-white dark:text-stone-900' : 'text-stone-600 ring-stone-300 dark:text-stone-300 dark:ring-stone-700'}`}>
            {t(`leave.filter.${f}`)} ({(data ?? []).filter((r) => (f === 'pending' ? r.status === 'pending' : r.status !== 'pending')).length})
          </button>
        ))}
      </div>
      {rows.length === 0 ? (
        <Card><EmptyState icon={<Inbox className="size-8" />} text={t('leave.empty_approvals')} /></Card>
      ) : (
        <div className="grid gap-4 2xl:grid-cols-2">{rows.map((r) => <ApprovalCard key={r.id} r={r} />)}</div>
      )}
    </div>
  )
}

function ApprovalCard({ r }: { r: LeaveRequest }) {
  const { t, lang, pick, errorText } = useI18n()
  const { toast, bump } = useUi()
  const [comment, setComment] = useState('')
  const [busy, setBusy] = useState<string | null>(null)
  const [explanation, setExplanation] = useState({ text: r.ai_explanation, mode: r.ai_mode })

  const decide = async (decision: 'approve' | 'reject') => {
    setBusy(decision)
    try {
      await post(`/leave/requests/${r.id}/decision`, { decision, comment: comment || null })
      toast(t(decision === 'approve' ? 'leave.approved_toast' : 'leave.rejected_toast'))
      bump()
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(null)
    }
  }

  const regenerate = async () => {
    setBusy('explain')
    try {
      const res = await post<{ ai_explanation: string; ai_mode: 'live' | 'demo' }>(`/leave/requests/${r.id}/explain`, {}, { lang })
      setExplanation({ text: res.ai_explanation, mode: res.ai_mode })
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(null)
    }
  }

  return (
    <Card className="animate-slide-up">
      <div className="flex flex-wrap items-center gap-3 border-b border-stone-100 p-4 dark:border-stone-800">
        <Avatar name={r.employee.name} hue={r.employee.avatar_hue} size={40} />
        <div className="min-w-0 flex-1">
          <div className="font-semibold">{r.employee.name}</div>
          <div className="text-xs text-stone-500">{r.employee.position} · {pick(r.employee.department, 'name')}</div>
        </div>
        <div className="text-right">
          <div className="flex items-center justify-end gap-2"><LeaveTypeBadge type={r.leave_type} /><StatusBadge kind="leave" status={r.status} /></div>
          <div className="mt-1 text-sm font-semibold">{fmtRange(r.start_date, r.end_date, lang)}</div>
        </div>
      </div>
      <div className="space-y-4 p-4">
        {r.comment && <p className="rounded-lg bg-stone-50 px-3 py-2 text-sm text-stone-700 italic dark:bg-stone-800/50 dark:text-stone-300">"{r.comment}"</p>}
        {r.analysis && (
          <div>
            <div className="mb-2 flex items-center justify-between text-xs text-stone-500">
              <span className="font-semibold">{t('leave.analysis')}</span>
              {r.status === 'pending' && <span>{t('leave.analysis.refreshed')}</span>}
            </div>
            <LeaveAnalysisPanel a={r.analysis} />
          </div>
        )}
        {explanation.text && (
          <div className="rounded-xl border border-violet-200 bg-violet-50/50 p-3 dark:border-violet-900/60 dark:bg-violet-950/25">
            <div className="mb-1.5 flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5 text-xs font-semibold"><Sparkles className="size-3.5 text-(color:--viz-ai)" />{t('leave.ai_explanation')}</span>
              <span className="flex items-center gap-1.5">
                <AiModeBadge mode={explanation.mode} />
                {r.status === 'pending' && (
                  <button onClick={regenerate} disabled={busy !== null} className="rounded p-1 text-stone-500 hover:bg-white dark:hover:bg-stone-800" title={t('leave.regenerate')} aria-label={t('leave.regenerate')}>
                    <RefreshCw className={`size-3.5 ${busy === 'explain' ? 'animate-spin' : ''}`} />
                  </button>
                )}
              </span>
            </div>
            <p className="text-sm leading-relaxed">{explanation.text}</p>
          </div>
        )}
        {r.status === 'pending' && r.can_decide ? (
          <div className="space-y-3 border-t border-stone-100 pt-4 dark:border-stone-800">
            <Field label={t('leave.decision_comment')} optional hint={t('leave.decision_comment_reject')}>
              <Textarea value={comment} onChange={(e) => setComment(e.target.value)} maxLength={500} className="min-h-[60px]" />
            </Field>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-xs text-stone-500"><ExecutorBadge executor="human" />{t('ai.not_decision')}</span>
              <div className="flex gap-2">
                <Button variant="secondary" loading={busy === 'reject'} disabled={busy !== null} icon={<X className="size-4" />} onClick={() => decide('reject')}>{t('leave.reject')}</Button>
                <Button variant="success" loading={busy === 'approve'} disabled={busy !== null} icon={<Check className="size-4" />} onClick={() => decide('approve')}>{t('leave.approve')}</Button>
              </div>
            </div>
          </div>
        ) : r.status === 'pending' ? (
          <p className="border-t border-stone-100 pt-3 text-xs text-stone-500 dark:border-stone-800">{t('leave.readonly')}</p>
        ) : (
          <p className="border-t border-stone-100 pt-3 text-xs text-stone-500 dark:border-stone-800">
            {r.decided_by && t('leave.decided_by', { name: r.decided_by })} {r.decided_at && `· ${fmtDateTime(r.decided_at, lang)}`} {r.decision_comment && `· "${r.decision_comment}"`}
          </p>
        )}
      </div>
    </Card>
  )
}
