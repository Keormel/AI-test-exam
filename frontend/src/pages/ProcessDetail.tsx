import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import {
  ArrowLeft, CheckCheck, CheckCircle2, CircleAlert, ClipboardCopy, FileText, Lock, Mail, MessageSquareQuote, PencilLine, ShieldCheck, Sparkles, XCircle,
} from 'lucide-react'
import { get, patch, post } from '../lib/api'
import { fmtDate, fmtDateTime } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { useLoad } from '../lib/useLoad'
import type { DocumentItem, ProcessFull, TaskItem } from '../lib/types'
import { SegmentedBar } from '../components/charts'
import { Markdown } from '../components/Markdown'
import { ActionPreview, type ActionProposal } from '../components/ActionPreview'
import { ProcessWorkSummary } from '../components/ProcessSummary'
import { DocumentFiles } from '../components/DocumentFiles'
import {
  AiModeBadge, Avatar, Badge, Button, Card, CardHeader, cx, ErrorBox, ExecutorBadge, Modal, Progress, Skeleton, StatusBadge, Tabs, Textarea,
} from '../components/ui'

type Tab = 'checklist' | 'documents' | 'ai'

export default function ProcessDetail({ kind }: { kind: 'onboarding' | 'offboarding' }) {
  const { id } = useParams()
  const [params] = useSearchParams()
  const { t, lang } = useI18n()
  const { data: p, error, loading, reload, setData: setLocal } = useLoad(() => get<ProcessFull>(`/processes/${id}`), [id, lang])
  const [tab, setTab] = useState<Tab>(params.get('tab') === 'documents' ? 'documents' : 'checklist')
  const needsPolling = !!p && (!['completed', 'cancelled'].includes(p.status) || p.documents.some((d) => d.signature && ['queued', 'running', 'retry', 'awaiting'].includes(d.signature.status)))
  useEffect(() => {
    if (!needsPolling) return
    const timer = window.setInterval(reload, 15000)
    return () => window.clearInterval(timer)
  }, [needsPolling, reload])

  if (error) return <ErrorBox error={error} onRetry={reload} />
  if (loading && !p) return <div className="space-y-4"><Skeleton className="h-40" /><Skeleton className="h-96" /></div>
  if (!p) return null
  if (p.kind !== kind) return <ErrorBox error={{ code: 'process.not_found' }} />

  const docCount = p.documents.length
  return (
    <div className="space-y-5">
      <Link to={`/${kind}`} className="inline-flex items-center gap-1.5 text-sm text-stone-500 hover:text-stone-900 dark:hover:text-white">
        <ArrowLeft className="size-4" />{t(kind === 'onboarding' ? 'onb.title' : 'off.title')}
      </Link>
      <Header p={p} />
      <StateBanner p={p} onChange={setLocal} />
      <ProcessWorkSummary process={p} />
      {p.kind === 'offboarding' && p.can_manage && !p.approved_at && !['completed', 'cancelled'].includes(p.status) && <DepartureAuthorization p={p} onChange={reload} />}
      <Tabs
        tabs={[
          { id: 'checklist', label: t('proc.checklist'), count: p.progress.total - p.progress.done },
          { id: 'documents', label: t('proc.documents'), count: docCount },
          { id: 'ai', label: t(kind === 'onboarding' ? 'onb.plan' : 'off.plan') },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === 'checklist' && <Checklist p={p} onChange={setLocal} />}
      {tab === 'documents' && <><Documents p={p} onChange={setLocal} /><DocumentFiles process={p} onChange={reload} /></>}
      {tab === 'ai' && (kind === 'onboarding' ? <OnboardingAi p={p} /> : <OffboardingAi p={p} />)}
    </div>
  )
}

function DepartureAuthorization({ p, onChange }: { p: ProcessFull; onChange: () => void }) {
  const { t, lang, errorText } = useI18n()
  const [proposal, setProposal] = useState<ActionProposal | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const prepare = async () => {
    setBusy(true)
    try { setProposal(await post<ActionProposal>('/assistant/actions', { kind: 'authorize_departure', payload: { process_id: p.id } }, { lang })) }
    catch (err) { setError(errorText(err)) }
    finally { setBusy(false) }
  }
  return <div className="space-y-3"><Button variant="secondary" loading={busy} onClick={prepare}>{t('auto.authorize_departure')}</Button>{error && <p className="text-sm text-red-600">{error}</p>}{proposal && <ActionPreview proposal={proposal} onResolved={onChange} />}</div>
}

/* ---------------------------------------------------------------- header */

function Header({ p }: { p: ProcessFull }) {
  const { t, lang, pick } = useI18n()
  const isOn = p.kind === 'onboarding'
  const by = p.progress.by_executor
  return (
    <Card className="p-5">
      <div className="flex flex-col gap-5 lg:flex-row lg:items-center">
        <div className="flex flex-1 items-center gap-4">
          <Avatar name={p.employee.name} hue={p.employee.avatar_hue} size={56} />
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-bold sm:text-2xl">{p.employee.name}</h1>
              <StatusBadge kind="process" status={p.status} />
            </div>
            <p className="text-sm text-stone-500">{p.employee.position} · {pick(p.employee.department, 'name')}</p>
            <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-stone-600 dark:text-stone-400">
              <span>{isOn ? t('onb.starts', { date: fmtDate(p.key_date, lang) }) : t('off.last_day', { date: fmtDate(p.key_date, lang) })}</span>
              {p.reason && <span>{t(`reason.${p.reason}`)}</span>}
              {p.buddy && <span>{t('onb.buddy', { name: p.buddy.name })}</span>}
              {p.handover_to && <span>{t('off.handover_to', { name: p.handover_to.name })}</span>}
              {p.unused_leave_days !== null && !isOn && <span className="font-medium">{t('off.unused', { n: p.unused_leave_days })}</span>}
              <Link to={`/employees/${p.employee.id}`} className="font-medium text-pine-700 hover:underline dark:text-pine-300">{t('proc.employee_profile')}</Link>
            </div>
          </div>
        </div>
        <div className="w-full lg:w-[380px]">
          <div className="mb-1.5 flex items-center justify-between text-xs">
            <span className="font-semibold">{t('proc.progress')}</span>
            <span className="text-stone-500 tabular-nums">{t('proc.tasks_done', { done: p.progress.done, total: p.progress.total })} · {p.progress.percent}%</span>
          </div>
          <Progress value={p.progress.percent} />
          <div className="mt-4 text-xs font-semibold text-stone-500">{t('proc.split')}</div>
          <div className="mt-2">
            <SegmentedBar parts={[
              { key: 'auto', label: t('exec.auto'), value: by.auto ?? 0, color: 'var(--viz-auto)' },
              { key: 'ai', label: t('exec.ai'), value: by.ai ?? 0, color: 'var(--viz-ai)' },
              { key: 'human', label: t('exec.human'), value: by.human ?? 0, color: 'var(--viz-human)' },
            ]} />
          </div>
        </div>
      </div>
      {p.notes && <p className="mt-4 rounded-lg bg-stone-50 px-3 py-2 text-sm text-stone-600 dark:bg-stone-800/50 dark:text-stone-300"><b>{t('proc.notes')}:</b> {p.notes}</p>}
    </Card>
  )
}

/* ---------------------------------------------------------------- state banner */

function StateBanner({ p, onChange }: { p: ProcessFull; onChange: (p: ProcessFull) => void }) {
  const { t, lang, errorText } = useI18n()
  const { toast, confirm, bump } = useUi()
  const [busy, setBusy] = useState<string | null>(null)

  const act = async (key: string, path: string, done: string, question?: string, danger = false) => {
    if (question && !(await confirm(question, danger))) return
    setBusy(key)
    try {
      onChange(await post<ProcessFull>(path))
      toast(done)
      bump()
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(null)
    }
  }

  const remaining = p.progress.total - p.progress.done
  let tone = 'border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900'
  let icon = <CircleAlert className="size-5 text-stone-500" />
  let text = ''
  let actions: React.ReactNode = null

  if (p.kind === 'onboarding') {
    if (p.status === 'pending_approval') {
      tone = 'border-amber-200 bg-amber-50 dark:border-amber-900/70 dark:bg-amber-950/30'
      icon = <Lock className="size-5 text-amber-600" />
      text = p.can_manage ? t('onb.pending_banner_manager') : t('onb.pending_banner')
      if (p.can_manage) {
        actions = (
          <>
            <Button variant="secondary" loading={busy === 'cancel'} disabled={!!busy} icon={<XCircle className="size-4" />} onClick={() => act('cancel', `/processes/${p.id}/cancel`, t('onb.cancelled'), t('onb.reject_confirm'), true)}>{t('onb.reject')}</Button>
            <Button variant="success" loading={busy === 'approve'} disabled={!!busy} icon={<ShieldCheck className="size-4" />} onClick={() => act('approve', `/processes/${p.id}/approve`, t('onb.approved'))}>{t('onb.approve')}</Button>
          </>
        )
      }
    } else if (p.status === 'in_progress') {
      tone = 'border-sky-200 bg-sky-50/70 dark:border-sky-900/60 dark:bg-sky-950/25'
      icon = <CheckCircle2 className="size-5 text-sky-600" />
      text = t('proc.onb_running', { date: p.approved_at ? fmtDateTime(p.approved_at, lang) : '-' })
    } else if (p.status === 'completed') {
      tone = 'border-emerald-200 bg-emerald-50 dark:border-emerald-900/60 dark:bg-emerald-950/30'
      icon = <CheckCheck className="size-5 text-emerald-600" />
      text = t('proc.onb_completed', { date: fmtDateTime(p.completed_at, lang) })
    } else if (p.status === 'cancelled') {
      icon = <XCircle className="size-5 text-stone-500" />
      text = t('proc.cancelled_banner')
    }
  } else {
    if (p.status === 'in_progress') {
      tone = 'border-sky-200 bg-sky-50/70 dark:border-sky-900/60 dark:bg-sky-950/25'
      icon = <Lock className="size-5 text-sky-600" />
      text = t('off.open_banner', { n: remaining })
    } else if (p.status === 'awaiting_confirmation') {
      tone = 'border-amber-200 bg-amber-50 dark:border-amber-900/70 dark:bg-amber-950/30'
      icon = <ShieldCheck className="size-5 text-amber-600" />
      text = p.can_manage ? t('off.ready_banner') : `${t('off.ready_banner')} ${t('proc.wait_manager')}`
      if (p.can_manage) {
        actions = <Button variant="success" loading={busy === 'confirm'} icon={<ShieldCheck className="size-4" />} onClick={() => act('confirm', `/processes/${p.id}/confirm`, t('off.confirmed'), t('off.confirm_q'))}>{t('off.confirm')}</Button>
      }
    } else if (p.status === 'completed') {
      tone = 'border-emerald-200 bg-emerald-50 dark:border-emerald-900/60 dark:bg-emerald-950/30'
      icon = <CheckCheck className="size-5 text-emerald-600" />
      text = t('proc.off_completed', { date: fmtDateTime(p.completed_at, lang) })
    }
  }
  if (!text) return null
  return (
    <div className={cx('flex animate-fade-in flex-col gap-3 rounded-2xl border p-4 sm:flex-row sm:items-center', tone)}>
      <div className="flex flex-1 items-start gap-3">
        {icon}
        <div className="text-sm">
          <p className="font-medium">{text}</p>
          {actions && <p className="mt-1 flex items-center gap-2 text-xs text-stone-500"><ExecutorBadge executor="human" compact />{t('proc.human_decides')}</p>}
        </div>
      </div>
      {actions && <div className="flex shrink-0 gap-2">{actions}</div>}
    </div>
  )
}

/* ---------------------------------------------------------------- checklist */

function TaskRow({ task, locked, onToggle, busy }: { task: TaskItem; locked: boolean; onToggle: (t: TaskItem) => void; busy: boolean }) {
  const { t, lang, pick } = useI18n()
  const done = task.status === 'done'
  const owner = task.assignee ? task.assignee.name : t(`who.${task.assignee_type}`)
  const disabled = busy || !task.can_complete || (locked && task.executor === 'human')
  return (
    <li className={cx('flex items-start gap-3 px-4 py-3 transition', done && 'bg-stone-50/60 dark:bg-stone-800/20')}>
      <button
        onClick={() => onToggle(task)}
        disabled={disabled}
        aria-label={task.title_ro}
        className={cx(
          'mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-md border-2 transition',
          done ? 'border-pine-600 bg-pine-600 text-white dark:border-pine-500 dark:bg-pine-500' : 'border-stone-300 dark:border-stone-600',
          disabled ? 'cursor-not-allowed opacity-60' : 'hover:border-pine-500',
        )}
      >
        {done && <CheckCheck className="size-3" />}
      </button>
      <div className="min-w-0 flex-1">
        <div className={cx('text-sm font-medium', done && 'text-stone-500 line-through decoration-stone-300 dark:decoration-stone-600')}>{pick(task, 'title')}</div>
        {task.detail && <div className="mt-0.5 text-xs text-stone-500">{task.detail}</div>}
        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-stone-500">
          <span>{t('proc.assignee')}: <b className="font-medium text-stone-700 dark:text-stone-300">{owner}</b></span>
          {task.due_date && <span className={cx(task.overdue && 'font-semibold text-red-600 dark:text-red-400')}>{t('proc.due', { date: fmtDate(task.due_date, lang, false) })}</span>}
          {done && task.completed_by && <span>{t('proc.done_by', { name: task.completed_by })} · {fmtDateTime(task.completed_at, lang)}</span>}
          {locked && task.executor === 'human' && !done && <span className="flex items-center gap-1"><Lock className="size-3" />{t('proc.locked')}</span>}
        </div>
      </div>
      <ExecutorBadge executor={task.executor} />
    </li>
  )
}

function Checklist({ p, onChange }: { p: ProcessFull; onChange: (p: ProcessFull) => void }) {
  const { t, errorText } = useI18n()
  const { toast, bump } = useUi()
  const [busy, setBusy] = useState<string | null>(null)
  const locked = p.kind === 'onboarding' && p.status === 'pending_approval'
  const closed = ['completed', 'cancelled'].includes(p.status)

  const phases: string[] = []
  for (const task of p.tasks) if (!phases.includes(task.phase)) phases.push(task.phase)

  const toggle = async (task: TaskItem) => {
    setBusy(`t${task.id}`)
    try {
      onChange(await patch<ProcessFull>(`/tasks/${task.id}`, { done: task.status !== 'done' }))
      toast(t(task.status === 'done' ? 'proc.task_reopened' : 'proc.task_done'))
      bump()
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(null)
    }
  }
  const completePhase = async (phase: string) => {
    setBusy(`p${phase}`)
    try {
      onChange(await post<ProcessFull>(`/processes/${p.id}/phases/${phase}/complete`))
      toast(t('proc.task_done'))
      bump()
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      {phases.map((phase) => {
        const tasks = p.tasks.filter((x) => x.phase === phase)
        const done = tasks.filter((x) => x.status === 'done').length
        const mine = tasks.some((x) => x.status === 'todo' && x.can_complete && !(locked && x.executor === 'human'))
        return (
          <Card key={phase} className="overflow-hidden">
            <div className="flex items-center gap-3 border-b border-stone-100 px-4 py-3 dark:border-stone-800">
              <div className="flex-1">
                <h3 className="text-sm font-semibold">{t(`phase.${phase}`)}</h3>
                <div className="mt-1.5 flex items-center gap-2">
                  <Progress value={(done / tasks.length) * 100} className="w-40" />
                  <span className="text-[11px] text-stone-500 tabular-nums">{done}/{tasks.length}</span>
                </div>
              </div>
              {mine && !closed && (
                <Button size="sm" variant="ghost" icon={<CheckCheck className="size-3.5" />} loading={busy === `p${phase}`} disabled={!!busy} onClick={() => completePhase(phase)}>
                  {t('proc.complete_phase')}
                </Button>
              )}
            </div>
            <ul className="divide-y divide-stone-100 dark:divide-stone-800">
              {tasks.map((task) => <TaskRow key={task.id} task={task} locked={locked} busy={!!busy || closed} onToggle={toggle} />)}
            </ul>
          </Card>
        )
      })}
    </div>
  )
}

/* ---------------------------------------------------------------- documents */

function GeneratedBy({ d }: { d: DocumentItem }) {
  const { t } = useI18n()
  if (d.generated_by === 'template') return <Badge tone="gray" icon={<FileText className="size-3" />}>{t('proc.doc.template')}</Badge>
  if (d.generated_by === 'ai_live') return <AiModeBadge mode="live" />
  if (d.generated_by === 'ai_demo') return <AiModeBadge mode="demo" />
  return null
}

function SignatureBadge({ d }: { d: DocumentItem }) {
  const { t } = useI18n()
  if (!d.signature) return null
  return <Badge tone={d.signature.status === 'succeeded' ? 'green' : 'amber'}>{t('auto.signature_status')}: {t(`auto.signature.${d.signature.status}`) === `auto.signature.${d.signature.status}` ? t(`auto.job.${d.signature.status}`) : t(`auto.signature.${d.signature.status}`)}</Badge>
}

function Documents({ p, onChange }: { p: ProcessFull; onChange: (p: ProcessFull) => void }) {
  const { t, lang, pick, errorText } = useI18n()
  const { toast, bump } = useUi()
  const [open, setOpen] = useState<DocumentItem | null>(null)
  const [draft, setDraft] = useState('')
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState<number | null>(null)
  const [signature, setSignature] = useState<ActionProposal | null>(null)
  const [signer, setSigner] = useState(p.personal_email ?? '')
  const [signerName, setSignerName] = useState(p.employee.name)
  const closed = ['completed', 'cancelled'].includes(p.status)
  const canEdit = p.can_edit_documents && !closed
  const required = p.documents.filter((d) => d.kind === 'required')
  const drafts = p.documents.filter((d) => d.kind === 'draft')
  useEffect(() => {
    if (open) setOpen(p.documents.find((d) => d.id === open.id) ?? null)
  }, [p.documents, open?.id])

  const update = async (d: DocumentItem, body: { status?: string; content?: string }) => {
    setBusy(d.id)
    try {
      const res = await patch<ProcessFull>(`/documents/${d.id}`, body)
      onChange(res)
      toast(t('proc.doc.saved'))
      bump()
      const fresh = res.documents.find((x) => x.id === d.id) ?? null
      if (open) setOpen(fresh)
      setEditing(false)
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setBusy(null)
    }
  }

  const requestSignature = async (d: DocumentItem) => {
    setBusy(d.id)
    try {
      setSignature(await post<ActionProposal>('/assistant/actions', { kind: 'request_signature', payload: { document_id: d.id, signer_email: signer, signer_name: signerName } }, { lang }))
    } catch (err) { toast(errorText(err), 'error') }
    finally { setBusy(null) }
  }

  return (
    <div className="grid gap-4 xl:grid-cols-[1fr_1.3fr]">
      {required.length > 0 && (
        <Card className="h-fit">
          <CardHeader title={t('proc.required_docs')} subtitle={`${required.filter((d) => d.status === 'received').length}/${required.length}`} />
          <ul className="divide-y divide-stone-100 px-1 pb-2 dark:divide-stone-800">
            {required.map((d) => (
              <li key={d.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                {d.status === 'received' ? <CheckCircle2 className="size-4 text-pine-600" /> : <CircleAlert className="size-4 text-amber-500" />}
                <span className="flex-1">{pick(d, 'title')}</span>
                {canEdit ? (
                  <Button size="sm" variant="ghost" loading={busy === d.id} onClick={() => update(d, { status: d.status === 'received' ? 'pending' : 'received' })}>
                    {t(d.status === 'received' ? 'proc.doc.mark_pending' : 'proc.doc.mark_received')}
                  </Button>
                ) : (
                  <Badge tone={d.status === 'received' ? 'green' : 'amber'}>{t(d.status === 'received' ? 'proc.doc.received' : 'proc.doc.pending')}</Badge>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
      <Card className="h-fit">
        <CardHeader title={t('proc.drafts')} subtitle={t('proc.drafts_hint')} />
        <ul className="space-y-2 px-5 pb-5">
          {drafts.map((d) => (
            <li key={d.id} className="flex flex-wrap items-center gap-3 rounded-xl border border-stone-200 p-3 dark:border-stone-800">
              <FileText className="size-5 text-stone-400" />
              <div className="min-w-0 flex-1">
                <div className="text-sm font-medium">{pick(d, 'title')}</div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5">
                  <GeneratedBy d={d} />
                  <SignatureBadge d={d} />
                  <Badge tone={d.status === 'approved' ? 'green' : 'gray'}>{t(d.status === 'approved' ? 'proc.doc.approved' : 'proc.doc.draft')}</Badge>
                </div>
              </div>
              <Button size="sm" variant="secondary" onClick={() => { setOpen(d); setDraft(d.content ?? ''); setEditing(false) }}>{t('common.view')}</Button>
            </li>
          ))}
        </ul>
      </Card>

      <Modal open={!!open} onClose={() => setOpen(null)} title={open ? pick(open, 'title') : ''} wide>
        {open && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <GeneratedBy d={open} />
              <SignatureBadge d={open} />
              <Badge tone={open.status === 'approved' ? 'green' : 'gray'}>{t(open.status === 'approved' ? 'proc.doc.approved' : 'proc.doc.draft')}</Badge>
              <span className="text-xs text-stone-500">{fmtDateTime(open.updated_at, lang)}</span>
            </div>
            {editing ? (
              <Textarea value={draft} onChange={(e) => setDraft(e.target.value)} className="min-h-[360px] font-mono text-xs" />
            ) : (
              <div className="max-h-[55vh] overflow-y-auto rounded-xl bg-stone-50 p-4 dark:bg-stone-800/40"><Markdown text={open.content ?? ''} /></div>
            )}
            <p className="text-xs text-stone-500">{t('proc.doc.review_hint')}</p>
            {open.signature?.external_id && <p className="break-all text-xs text-stone-500">{t('auto.receipt')}: {open.signature.external_id}</p>}
            {canEdit && open.status === 'approved' && <div className="space-y-3 rounded-xl border border-stone-200 p-3 dark:border-stone-800">
              <label className="block text-sm">{t('auto.field.signer_name')}<input value={signerName} onChange={(e) => setSignerName(e.target.value)} maxLength={100} className="mt-1 block w-full rounded border p-2 dark:bg-stone-900" /></label>
              <label className="block text-sm">{t('auto.field.signer_email')}<input type="email" value={signer} onChange={(e) => setSigner(e.target.value)} className="mt-1 block w-full rounded border p-2 dark:bg-stone-900" /></label>
              <Button variant="secondary" loading={busy === open.id} disabled={!signer || !signerName.trim() || !!busy} onClick={() => requestSignature(open)}>{t('auto.signature')}</Button>
              {signature && <ActionPreview key={signature.id} proposal={signature} />}
            </div>}
            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="ghost" icon={<ClipboardCopy className="size-4" />} onClick={() => navigator.clipboard.writeText(open.content ?? '').then(() => toast(t('common.copied')))}>{t('common.copy')}</Button>
              {canEdit && !editing && <Button variant="secondary" icon={<PencilLine className="size-4" />} onClick={() => setEditing(true)}>{t('common.edit')}</Button>}
              {canEdit && editing && <Button variant="secondary" loading={busy === open.id} onClick={() => update(open, { content: draft })}>{t('common.save')}</Button>}
              {canEdit && open.status !== 'approved' && (
                <Button variant="success" loading={busy === open.id && !editing} icon={<CheckCheck className="size-4" />} onClick={() => update(open, editing ? { content: draft, status: 'approved' } : { status: 'approved' })}>{t('proc.doc.approve')}</Button>
              )}
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}

/* ---------------------------------------------------------------- AI content */

function AiCard({ title, mode, children, action }: { title: string; mode: 'live' | 'demo' | null; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <Card>
      <CardHeader icon={<Sparkles className="size-4 text-(color:--viz-ai)" />} title={title} action={<div className="flex items-center gap-2">{action}<AiModeBadge mode={mode} /></div>} />
      <div className="px-5 pb-5">{children}</div>
    </Card>
  )
}

function splitEmail(text: string) {
  const lines = text.split('\n')
  const m = /^(subiect|subject)\s*:\s*(.+)$/i.exec(lines[0] ?? '')
  return m ? { subject: m[2].trim(), body: lines.slice(1).join('\n').trim() } : { subject: 'Bun venit la Nordvia Tech', body: text }
}

function OnboardingAi({ p }: { p: ProcessFull }) {
  const { t } = useI18n()
  const { toast } = useUi()
  const email = p.welcome_email ? splitEmail(p.welcome_email) : null
  return (
    <div className="grid gap-4 xl:grid-cols-[1.3fr_1fr]">
      <AiCard title={t('onb.plan')} mode={p.ai_mode}>
        {p.ai_plan ? <Markdown text={p.ai_plan} /> : <p className="text-sm text-stone-500">{t('common.none')}</p>}
      </AiCard>
      {email && (
        <AiCard
          title={t('onb.welcome')}
          mode={p.ai_mode}
          action={<button onClick={() => navigator.clipboard.writeText(p.welcome_email ?? '').then(() => toast(t('common.copied')))} className="rounded p-1 text-stone-500 hover:bg-stone-100 dark:hover:bg-stone-800" title={t('common.copy')} aria-label={t('common.copy')}><ClipboardCopy className="size-4" /></button>}
        >
          <div className="rounded-xl border border-stone-200 dark:border-stone-800">
            <div className="border-b border-stone-100 px-4 py-2 text-xs text-stone-500 dark:border-stone-800">
              <div>{t('proc.email.to')}: <span className="font-medium text-stone-800 dark:text-stone-200">{p.personal_email ?? '-'}</span></div>
              <div>{t('proc.email.subject')}: <span className="font-medium text-stone-800 dark:text-stone-200">{email.subject}</span></div>
            </div>
            <div className="px-4 py-3"><Markdown text={email.body} /></div>
          </div>
          {p.personal_email && (
            <a href={`mailto:${p.personal_email}?subject=${encodeURIComponent(email.subject)}&body=${encodeURIComponent(email.body)}`} className="mt-3 inline-block">
              <Button variant="secondary" size="sm" icon={<Mail className="size-3.5" />}>{t('onb.send_email')}</Button>
            </a>
          )}
          <p className="mt-2 text-xs text-stone-500">{t('onb.send_email_hint')}</p>
        </AiCard>
      )}
    </div>
  )
}

function OffboardingAi({ p }: { p: ProcessFull }) {
  const { t } = useI18n()
  return (
    <div className="grid gap-4 xl:grid-cols-[1.3fr_1fr]">
      <AiCard title={t('off.plan')} mode={p.ai_mode}>
        {p.ai_plan ? <Markdown text={p.ai_plan} /> : <p className="text-sm text-stone-500">{t('common.none')}</p>}
      </AiCard>
      <AiCard title={t('off.exit')} mode={p.ai_mode}>
        <ol className="space-y-2.5">
          {p.exit_questions.map((q, i) => (
            <li key={i} className="flex gap-3 text-sm">
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-violet-100 text-xs font-bold text-violet-700 dark:bg-violet-950 dark:text-violet-300">{i + 1}</span>
              <span className="pt-0.5">{q}</span>
            </li>
          ))}
        </ol>
        <p className="mt-4 flex items-start gap-2 text-xs text-stone-500"><MessageSquareQuote className="mt-0.5 size-3.5 shrink-0" />{t('proc.exit_hint')}</p>
      </AiCard>
    </div>
  )
}
