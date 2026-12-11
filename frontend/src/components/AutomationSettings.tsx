import { useEffect, useState } from 'react'
import { api, get, post, getDemoToken } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { fmtDateTime } from '../lib/format'
import { Badge, Button, Card, CardHeader } from './ui'

interface Policy { enabled: boolean; max_days: number; min_notice_days: number }
interface Job { id: number; operation: string; status: string; attempts: number; run_after: string; last_error: string | null; external_id: string | null }
interface Status { worker_enabled: boolean; interval_seconds: number; connectors: Record<string, boolean> }

export function AutomationSettings() {
  const { user } = useAuth()
  const { t, lang, errorText } = useI18n()
  const { toast, confirm } = useUi()
  const [policy, setPolicy] = useState<Policy | null>(null)
  const [status, setStatus] = useState<Status | null>(null)
  const [jobs, setJobs] = useState<Job[]>([])
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const admin = user?.role === 'admin'
  const manager = user?.role === 'manager'
  useEffect(() => {
    let active = true
    setStatus(null); setPolicy(null); setJobs([]); setError('')
    const load = async () => {
      try {
        if (admin) {
          const [s, j] = await Promise.all([get<Status>('/automation/status'), get<Job[]>('/automation/jobs')])
          if (active) { setStatus(s); setJobs(j) }
        } else if (manager) {
          const p = await get<Policy>('/automation/policy')
          if (active) setPolicy(p)
        }
      } catch (err) { if (active) setError(errorText(err)) }
    }
    void load()
    const timer = admin ? window.setInterval(load, 15000) : undefined
    return () => { active = false; window.clearInterval(timer) }
  }, [admin, manager, user?.id, errorText])

  const save = async () => {
    if (!policy) return
    setBusy(true)
    try {
      setPolicy(await api<Policy>('PUT', '/automation/policy', policy))
      toast(t('auto.saved'))
    } catch (err) { toast(errorText(err), 'error') }
    finally { setBusy(false) }
  }
  const run = async () => {
    setBusy(true)
    try {
      await post('/automation/run')
      setJobs(await get<Job[]>('/automation/jobs'))
    } catch (err) { toast(errorText(err), 'error') }
    finally { setBusy(false) }
  }
  const retry = async (job: Job, resolution: 'retry' | 'confirmed_delivered' = 'retry') => {
    if (job.status === 'needs_review' && !(await confirm(t(resolution === 'retry' ? 'auto.resend_confirm' : 'auto.delivered_confirm')))) return
    setBusy(true)
    try {
      await post(`/automation/jobs/${job.id}/retry`, { resolution, acknowledge_duplicate_risk: job.status === 'needs_review' })
      setJobs(await get<Job[]>('/automation/jobs'))
    } catch (err) { toast(errorText(err), 'error') }
    finally { setBusy(false) }
  }
  if (!admin && !manager) return null
  return (
    <Card>
      <CardHeader title={t('auto.title')} subtitle={t('auto.subtitle')} />
      <div className="space-y-4 px-5 pb-5">
        {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
        {manager && policy && <div className="space-y-3 text-sm">
          <label className="flex items-start gap-3"><input type="checkbox" checked={policy.enabled} onChange={(e) => setPolicy({ ...policy, enabled: e.target.checked })} className="mt-1" />{t('auto.policy')}</label>
          <p className="text-xs text-stone-500">{t('auto.policy_hint')}</p>
          <div className="flex flex-wrap gap-4">
            <label>{t('auto.max_days')}<input type="number" min={1} max={10} value={policy.max_days} onChange={(e) => setPolicy({ ...policy, max_days: Number(e.target.value) })} className="ml-2 w-16 rounded border p-1 dark:bg-stone-900" /></label>
            <label>{t('auto.notice')}<input type="number" min={5} max={90} value={policy.min_notice_days} onChange={(e) => setPolicy({ ...policy, min_notice_days: Number(e.target.value) })} className="ml-2 w-16 rounded border p-1 dark:bg-stone-900" /></label>
          </div>
          <Button loading={busy} onClick={save}>{t('common.save')}</Button>
        </div>}
        {admin && status && <>
          <div className="flex flex-wrap gap-2">
            <Badge tone={status.worker_enabled ? 'green' : 'amber'}>{t('auto.worker')}: {t(status.worker_enabled ? 'auto.on' : 'auto.off')}</Badge>
            {Object.entries(status.connectors).map(([key, ready]) => <Badge key={key} tone={ready ? 'green' : 'gray'}>{t(`auto.connector.${key}`)}: {t(ready ? 'auto.ready' : 'auto.missing')}</Badge>)}
          </div>
          <p className="text-xs text-stone-500">{t('auto.config_hint')}</p>
          <Button variant="secondary" loading={busy} disabled={!!getDemoToken()} onClick={run}>{t('auto.run')}</Button>
          {jobs.length === 0 ? <p className="text-sm text-stone-500">{t('auto.no_jobs')}</p> : <div className="max-h-[520px] overflow-auto rounded-xl border border-stone-200 dark:border-stone-800">
            <table className="w-full text-left text-xs"><thead className="bg-stone-50 dark:bg-stone-800"><tr>
              <th className="p-3">{t('auto.operation')}</th><th className="p-3">{t('auto.status')}</th><th className="p-3">{t('auto.when')}</th><th className="p-3">{t('auto.actions')}</th>
            </tr></thead><tbody>
              {jobs.map((j) => <tr key={j.id} className="border-t border-stone-100 dark:border-stone-800">
                <td className="p-3">#{j.id} {t(`auto.operation.${j.operation}`)}</td>
                <td className="p-3"><Badge tone={j.status === 'succeeded' ? 'green' : ['failed', 'blocked', 'needs_review'].includes(j.status) ? 'amber' : 'gray'}>{t(`auto.job.${j.status}`)}</Badge>{j.last_error && <p className="mt-1 max-w-60 break-words text-stone-500">{t(`auto.error.${j.last_error}`) === `auto.error.${j.last_error}` ? j.last_error : t(`auto.error.${j.last_error}`)}</p>}</td>
                <td className="whitespace-nowrap p-3">{fmtDateTime(j.run_after, lang)}<p className="text-stone-500">{t('auto.attempts', { n: j.attempts })}</p></td>
                <td className="p-3">{['blocked', 'failed', 'retry', 'needs_review'].includes(j.status) && <div className="flex flex-wrap gap-1"><Button size="sm" variant="secondary" disabled={busy} onClick={() => retry(j)}>{t(j.status === 'needs_review' ? 'auto.resend' : 'auto.retry')}</Button>{j.status === 'needs_review' && <Button size="sm" variant="ghost" disabled={busy} onClick={() => retry(j, 'confirmed_delivered')}>{t('auto.delivered')}</Button>}</div>}</td>
              </tr>)}
            </tbody></table>
          </div>}
        </>}
      </div>
    </Card>
  )
}
