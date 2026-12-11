import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Bot, Cog, Database, RotateCcw, SendHorizontal, Sparkles } from 'lucide-react'
import { get, post, getDemoToken } from '../lib/api'
import { SourceLinks, type PolicySource } from './Knowledge'
import { useAuth } from '../lib/auth'
import { useI18n } from '../lib/i18n'
import { Markdown } from '../components/Markdown'
import { ActionPreview, type ActionProposal } from '../components/ActionPreview'
import { addDays, toIso } from '../lib/format'
import { AiModeBadge, Avatar, Button, Card, cx, PageHeader } from '../components/ui'

interface ChatTurn {
  role: 'user' | 'assistant'
  content: string
  mode?: 'live' | 'demo'
  tools?: string[]
  error?: string | null
  sources?: PolicySource[]
}

const STORAGE = 'relevo.chat'

export default function Assistant() {
  const { t, lang, errorText } = useI18n()
  const { user, meta } = useAuth()
  const key = `${STORAGE}.${getDemoToken()?.slice(-18) ?? 'main'}.${user?.id ?? 0}`
  const [turns, setTurns] = useState<ChatTurn[]>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(key) ?? '[]') as ChatTurn[]
    } catch {
      return []
    }
  })
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [proposals, setProposals] = useState<ActionProposal[]>([])
  useEffect(() => {
    let active = true
    setProposals([])
    get<ActionProposal[]>('/assistant/actions').then((items) => { if (active) setProposals(items) }).catch(() => {})
    return () => { active = false }
  }, [user?.id])
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    sessionStorage.setItem(key, JSON.stringify(turns))
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [turns, key, busy])

  const ask = async (text: string) => {
    const q = text.trim()
    if (!q || busy) return
    const next: ChatTurn[] = [...turns, { role: 'user', content: q }]
    setTurns(next)
    setInput('')
    setBusy(true)
    try {
      const history = next.slice(-20).map((m) => ({ role: m.role, content: m.content.slice(0, 6000) }))
      const res = await post<{ answer: string; mode: 'live' | 'demo'; tools_used: string[]; error?: string | null; proposals?: ActionProposal[]; sources?: PolicySource[] }>('/assistant/chat', { messages: history }, { lang })
      setProposals((old) => [...old.filter((p) => !res.proposals?.some((n) => n.id === p.id)), ...(res.proposals ?? [])])
      setTurns([...next, { role: 'assistant', content: res.answer, mode: res.mode, tools: res.tools_used, error: res.error ?? null, sources: res.sources }])
    } catch (err) {
      setTurns([...next, { role: 'assistant', content: `${t('asst.error')} (${errorText(err)})`, error: 'request' }])
    } finally {
      setBusy(false)
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    void ask(input)
  }

  const suggestions = user?.role === 'employee' ? ['asst.s1', 'asst.s2', 'asst.s6', 'asst.s8'] : ['asst.s4', 'asst.s3', 'asst.s2', 'asst.s5', 'asst.s7', 'asst.s8', 'asst.s6']
  const name = user?.employee?.name ?? user?.email ?? ''

  return (
    <div className="flex h-[calc(100vh-7.5rem)] flex-col">
      <PageHeader
        title={t('asst.title')}
        subtitle={t('asst.subtitle')}
        actions={
          <>
            <AiModeBadge mode={meta?.ai.mode} model={meta?.ai.model} />
            {turns.length > 0 && <Button variant="secondary" size="sm" icon={<RotateCcw className="size-3.5" />} onClick={() => setTurns([])}>{t('asst.clear')}</Button>}
          </>
        }
      />
      <Card className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="scrollbar-thin flex-1 space-y-5 overflow-y-auto p-4 sm:p-6">
          {turns.length === 0 && (
            <div className="mx-auto max-w-2xl py-6 text-center">
              <div className="mx-auto flex size-14 items-center justify-center rounded-2xl bg-violet-100 text-(color:--viz-ai) dark:bg-violet-950"><Bot className="size-7" /></div>
              <p className="mt-4 text-sm leading-relaxed text-stone-600 dark:text-stone-300">{t('asst.intro')}</p>
              <div className="mt-6 grid gap-2 text-left sm:grid-cols-2">
                <div className="flex items-start gap-2 rounded-xl bg-stone-50 p-3 text-xs text-stone-600 dark:bg-stone-800/50 dark:text-stone-300"><Cog className="mt-0.5 size-4 shrink-0 text-(color:--viz-auto)" />{t('asst.cap.rules')}</div>
                <div className="flex items-start gap-2 rounded-xl bg-stone-50 p-3 text-xs text-stone-600 dark:bg-stone-800/50 dark:text-stone-300"><Sparkles className="mt-0.5 size-4 shrink-0 text-(color:--viz-ai)" />{t('asst.cap.ai')}</div>
              </div>
              <div className="mt-6 flex flex-wrap justify-center gap-2">
                <button onClick={() => ask(t('auto.chat.leave', { start: toIso(addDays(new Date(), 30)), end: toIso(addDays(new Date(), 32)) }))} className="rounded-full border border-violet-200 px-3 py-1.5 text-xs font-medium text-violet-700 dark:border-violet-800 dark:text-violet-300">{t('auto.chat.leave', { start: toIso(addDays(new Date(), 30)), end: toIso(addDays(new Date(), 32)) })}</button>
                {suggestions.map((s) => (
                  <button key={s} onClick={() => ask(t(s))} className="rounded-full border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-700 transition hover:border-violet-300 hover:bg-violet-50 dark:border-stone-700 dark:bg-stone-900 dark:text-stone-200 dark:hover:border-violet-700 dark:hover:bg-violet-950/40">
                    {t(s)}
                  </button>
                ))}
              </div>
            </div>
          )}
          {turns.map((m, i) => (
            <div key={i} className={cx('flex animate-slide-up gap-3', m.role === 'user' && 'flex-row-reverse')}>
              {m.role === 'user' ? (
                <Avatar name={name} hue={user?.employee?.avatar_hue ?? 160} size={32} />
              ) : (
                <div className="flex size-8 shrink-0 items-center justify-center rounded-full bg-violet-100 text-(color:--viz-ai) dark:bg-violet-950"><Bot className="size-4" /></div>
              )}
              <div className={cx('max-w-[85%] rounded-2xl px-4 py-3', m.role === 'user' ? 'rounded-tr-sm bg-pine-600 text-sm text-white dark:bg-pine-700' : 'rounded-tl-sm border border-stone-200 bg-white dark:border-stone-800 dark:bg-stone-900')}>
                {m.role === 'user' ? <p className="whitespace-pre-wrap">{m.content}</p> : <Markdown text={m.content} />}
                {m.sources && <div className="mt-3"><SourceLinks sources={m.sources} /></div>}
                {m.role === 'assistant' && (m.mode || (m.tools && m.tools.length > 0)) && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-stone-100 pt-2 dark:border-stone-800">
                    {m.mode && <AiModeBadge mode={m.mode} error={m.error} />}
                    {m.tools && m.tools.length > 0 && (
                      <span className="flex flex-wrap items-center gap-1 text-[11px] text-stone-500">
                        <Database className="size-3" />{t('asst.sources')}:
                        {[...new Set(m.tools)].map((tool) => <span key={tool} className="rounded bg-stone-100 px-1.5 py-0.5 dark:bg-stone-800">{t(`tool.${tool}`)}</span>)}
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          {busy && (
            <div className="flex items-center gap-3">
              <div className="flex size-8 items-center justify-center rounded-full bg-violet-100 text-(color:--viz-ai) dark:bg-violet-950"><Bot className="size-4" /></div>
              <div className="flex items-center gap-2 rounded-2xl rounded-tl-sm border border-stone-200 bg-white px-4 py-3 text-sm text-stone-500 dark:border-stone-800 dark:bg-stone-900">
                <span className="flex gap-1">{[0, 1, 2].map((d) => <span key={d} className="size-1.5 animate-bounce rounded-full bg-violet-400" style={{ animationDelay: `${d * 120}ms` }} />)}</span>
                {t('asst.thinking')}
              </div>
            </div>
          )}
          {proposals.map((p) => <ActionPreview key={p.id} proposal={p} />)}
          <div ref={endRef} />
        </div>
        <form onSubmit={submit} className="flex items-end gap-2 border-t border-stone-100 p-3 dark:border-stone-800">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault()
                void ask(input)
              }
            }}
            maxLength={2000}
            rows={1}
            placeholder={t('asst.placeholder')}
            className="max-h-40 min-h-[44px] flex-1 resize-none rounded-xl border border-stone-300 bg-white px-3.5 py-2.5 text-sm outline-none focus:border-pine-500 focus:ring-2 focus:ring-pine-500/25 dark:border-stone-700 dark:bg-stone-950"
          />
          <Button type="submit" disabled={!input.trim() || busy} icon={<SendHorizontal className="size-4" />} className="h-11">{t('asst.send')}</Button>
        </form>
      </Card>
      <p className="mt-2 text-center text-[11px] text-stone-400">{t('ai.not_decision')}</p>
    </div>
  )
}
