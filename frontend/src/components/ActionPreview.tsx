import { useState } from 'react'
import { Link } from 'react-router-dom'
import { post } from '../lib/api'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { fmtDateTime } from '../lib/format'
import { Markdown } from './Markdown'
import { Badge, Button, Card } from './ui'

export interface ActionProposal {
  id: string
  kind: string
  title: string
  status: string
  details: Record<string, unknown>
  analysis?: { working_days: number; recommendation: string; balance: { after: number } } | null
  expires_at: string
  result?: { url?: string } | null
}

export function ActionPreview({ proposal, onResolved }: { proposal: ActionProposal; onResolved?: () => void }) {
  const { t, lang, errorText } = useI18n()
  const { bump } = useUi()
  const [p, setProposal] = useState(proposal)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const expired = new Date(p.expires_at).getTime() <= Date.now()
  const act = async (action: 'execute' | 'cancel') => {
    setBusy(true)
    setError('')
    try {
      const result = await post<ActionProposal>(`/assistant/actions/${p.id}/${action}`)
      setProposal(action === 'cancel' ? { ...p, status: 'cancelled' } : result)
      bump()
      onResolved?.()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Card className="space-y-3 border-violet-200 p-4 dark:border-violet-900">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-semibold">{p.title}</h3>
        <Badge tone={p.status === 'executed' ? 'green' : 'amber'}>{t(`auto.action.${expired && p.status === 'pending' ? 'expired' : p.status}`)}</Badge>
      </div>
      <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[minmax(120px,1fr)_2fr]">
        {Object.entries(p.details).filter(([k, v]) => !['content', 'updated_at'].includes(k) && v !== null).map(([k, v]) => (
          <div key={k} className="contents"><dt className="text-stone-500">{t(`auto.field.${k}`)}</dt><dd className="break-words">{String(v)}</dd></div>
        ))}
      </dl>
      {typeof p.details.content === 'string' && <details className="text-sm"><summary className="cursor-pointer">{t('auto.document')}</summary><div className="mt-2 max-h-60 overflow-auto"><Markdown text={p.details.content} /></div></details>}
      {p.analysis && <p className="text-sm">{t('auto.analysis', { days: p.analysis.working_days, balance: p.analysis.balance.after })} <b>{t(`rec.${p.analysis.recommendation}`)}</b></p>}
      <p className="text-sm text-stone-600 dark:text-stone-300">{t(`auto.effect.${p.kind}`)}</p>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {p.status === 'pending' && <div className="flex flex-wrap items-center gap-2">
        <Button disabled={busy || expired} loading={busy} onClick={() => act('execute')}>{t('auto.confirm')}</Button>
        <Button variant="secondary" disabled={busy} onClick={() => act('cancel')}>{t('common.cancel')}</Button>
        <span className="text-xs text-stone-500">{t('auto.expires', { date: fmtDateTime(p.expires_at, lang) })}</span>
      </div>}
      {p.status === 'executed' && p.result?.url && <Link className="text-sm text-pine-700 underline dark:text-pine-300" to={p.result.url}>{t('auto.open')}</Link>}
    </Card>
  )
}
