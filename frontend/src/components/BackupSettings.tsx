import { useState } from 'react'
import { get, post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useLoad } from '../lib/useLoad'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { fmtDateTime } from '../lib/format'
import { Badge, Button, Card, CardHeader } from './ui'

interface Backup { filename: string; created_at: string; bytes: number; restore_verified: boolean }
export function BackupSettings() {
  const { user } = useAuth()
  if (user?.role !== 'admin') return null
  return <AdminBackups />
}
function AdminBackups() {
  const { t, lang, errorText } = useI18n()
  const { toast } = useUi()
  const { data, reload } = useLoad(() => get<{ isolated_demo: boolean; items: Backup[] }>('/backups'))
  const [busy, setBusy] = useState(false)
  const make = async () => {
    setBusy(true)
    try { await post('/backups'); reload(); toast(t('backup.ok')) } catch (e) { toast(errorText(e), 'error') } finally { setBusy(false) }
  }
  if (!data || data.isolated_demo) return null
  return <Card><CardHeader title={t('backup.title')} subtitle={t('backup.hint')} action={<Button variant="secondary" size="sm" loading={busy} onClick={make}>{t('backup.create')}</Button>} /><div className="space-y-2 px-5 pb-5">{data.items.length === 0 && <p className="text-sm text-stone-500">{t('backup.none')}</p>}{data.items.map(item => <div key={item.filename} className="flex flex-wrap items-center justify-between gap-2 text-xs"><span>{fmtDateTime(item.created_at, lang)} · {Math.ceil(item.bytes / 1024)} KB</span><Badge tone="green">{t('backup.ok')}</Badge></div>)}</div></Card>
}
