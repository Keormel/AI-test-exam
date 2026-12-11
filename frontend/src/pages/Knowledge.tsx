import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { BookOpen, FileUp } from 'lucide-react'
import { fileBody, get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useLoad } from '../lib/useLoad'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { Markdown } from '../components/Markdown'
import { AiModeBadge, Badge, Button, Card, CardHeader, EmptyState, ErrorBox, Field, Input, PageHeader, Select, Textarea } from '../components/ui'

export interface PolicySource { id: string; policy_id: number; title: string; version: number; section: number; text: string; href: string }
interface Policy { id: number; policy_key: string; title: string; version: number; status: string; audience: string; sections: { number: number; text: string }[] }
export default function Knowledge() {
  const { t, errorText } = useI18n()
  const { user } = useAuth()
  const { confirm, toast } = useUi()
  const [params] = useSearchParams()
  const { data: policies, error, reload } = useLoad(() => get<Policy[]>('/knowledge'), [user?.id])
  const [title, setTitle] = useState('')
  const [code, setCode] = useState('')
  const [audience, setAudience] = useState('all')
  const [file, setFile] = useState<File | null>(null)
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<{ answer: string; sources: PolicySource[]; mode: 'demo' | 'live'; error?: string } | null>(null)
  const [busy, setBusy] = useState('')
  useEffect(() => {
    if (policies && params.get('source')) document.getElementById(`policy-${params.get('source')}-${params.get('section') ?? '1'}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [policies, params])
  const upload = async (e: FormEvent) => {
    e.preventDefault(); if (!file) return
    setBusy('upload')
    try { await post('/knowledge', { ...await fileBody(file), title, policy_key: code, audience }); setFile(null); setTitle(''); setCode(''); reload() }
    catch (err) { toast(errorText(err), 'error') } finally { setBusy('') }
  }
  const approve = async (id: number) => {
    if (!await confirm(t('knowledge.approve_confirm'))) return
    setBusy(String(id))
    try { await post(`/knowledge/${id}/approve`); reload() } catch (err) { toast(errorText(err), 'error') } finally { setBusy('') }
  }
  const ask = async (e: FormEvent) => {
    e.preventDefault(); setBusy('ask')
    try { setAnswer(await post('/knowledge/ask', { question })) } catch (err) { toast(errorText(err), 'error') } finally { setBusy('') }
  }
  return <div className="space-y-5"><PageHeader title={t('knowledge.title')} subtitle={t('knowledge.hint')} />
    {!!error && <ErrorBox error={error} onRetry={reload} />}
    <div className="grid items-start gap-5 xl:grid-cols-[1fr_1fr]">
      <Card><CardHeader title={t('knowledge.ask')} icon={<BookOpen className="size-4" />} /><form onSubmit={ask} className="space-y-3 px-5 pb-5"><Field label={t('knowledge.question')}><Textarea value={question} onChange={e => setQuestion(e.target.value)} minLength={3} maxLength={2000} required /></Field><Button loading={busy === 'ask'} disabled={!!busy}>{t('knowledge.ask')}</Button></form>
        {answer && <div className="space-y-3 border-t border-stone-100 p-5 dark:border-stone-800"><AiModeBadge mode={answer.mode} error={answer.error} /><Markdown text={answer.answer} /><SourceLinks sources={answer.sources} /></div>}
      </Card>
      {user?.role === 'admin' && <Card><CardHeader title={t('knowledge.upload')} icon={<FileUp className="size-4" />} /><form onSubmit={upload} className="space-y-3 px-5 pb-5">
        <Field label={t('knowledge.title_field')}><Input value={title} onChange={e => setTitle(e.target.value)} minLength={3} maxLength={160} required /></Field>
        <div className="grid gap-3 sm:grid-cols-2"><Field label={t('knowledge.key')}><Input value={code} onChange={e => setCode(e.target.value)} pattern="[a-zA-Z0-9_-]{3,60}" placeholder="leave-policy" required /></Field><Field label={t('knowledge.audience')}><Select value={audience} onChange={e => setAudience(e.target.value)}><option value="all">{t('knowledge.all')}</option><option value="staff">{t('knowledge.staff')}</option></Select></Field></div>
        <input type="file" accept=".pdf,.docx,.txt,.md" aria-label={t('files.upload')} onChange={e => setFile(e.target.files?.[0] ?? null)} required className="block max-w-full text-sm" /><p className="text-xs text-stone-500">{t('files.hint')}</p><Button loading={busy === 'upload'} disabled={!file || !!busy}>{t('knowledge.upload')}</Button>
      </form></Card>}
    </div>
    {policies?.length === 0 && <EmptyState text={t('knowledge.empty')} />}
    <div className="space-y-3">{policies?.map(policy => <Card key={policy.id} className="p-5"><div className="flex flex-wrap items-center gap-3"><h2 className="font-semibold">{policy.title}</h2><span className="text-xs text-stone-500">{policy.policy_key} · v{policy.version}</span><Badge tone={policy.status === 'approved' ? 'green' : 'gray'}>{t(`knowledge.${policy.status}`)}</Badge>
      {user?.role === 'admin' && policy.status === 'draft' && <Button size="sm" variant="success" loading={busy === String(policy.id)} disabled={!!busy} onClick={() => approve(policy.id)}>{t('knowledge.approve')}</Button>}</div>
      <details className="mt-3" open={params.get('source') === String(policy.id)}><summary className="cursor-pointer text-sm text-pine-700 dark:text-pine-300">{t('common.view')}</summary><div className="mt-3 space-y-3">{policy.sections.map(section => <div id={`policy-${policy.id}-${section.number}`} key={section.number} className={`scroll-mt-24 rounded-lg p-4 ${params.get('source') === String(policy.id) && params.get('section') === String(section.number) ? 'bg-amber-50 ring-2 ring-amber-300 dark:bg-amber-950/30' : 'bg-stone-50 dark:bg-stone-800/50'}`}><span className="text-xs font-semibold text-stone-500">§{section.number} · K{policy.id}:{section.number}</span><p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed">{section.text}</p></div>)}</div></details>
    </Card>)}</div>
  </div>
}

export function SourceLinks({ sources }: { sources: PolicySource[] }) {
  const { t } = useI18n()
  if (!sources?.length) return null
  return <div className="flex flex-wrap gap-2">{sources.map(source => <a key={source.id} href={source.href} className="rounded-lg border border-pine-200 px-3 py-2 text-xs font-medium text-pine-700 hover:bg-pine-50 dark:border-pine-800 dark:text-pine-300">{t('knowledge.source')}: {source.title} · v{source.version} · §{source.section}</a>)}</div>
}
