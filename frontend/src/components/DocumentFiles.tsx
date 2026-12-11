import { useState } from 'react'
import { Download, FileUp, History } from 'lucide-react'
import { downloadFile, fileBody, get, post } from '../lib/api'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { useLoad } from '../lib/useLoad'
import { fmtDateTime } from '../lib/format'
import type { ProcessFull } from '../lib/types'
import { Button, Card, CardHeader, Modal, Select } from './ui'

interface Revision { id: number; actor: string; status: string; created_at: string; content: string | null; filename: string | null; has_file: boolean }
export function DocumentFiles({ process: p, onChange }: { process: ProcessFull; onChange: () => void }) {
  const { t, pick, lang, errorText } = useI18n()
  const { toast } = useUi()
  const [selected, setSelected] = useState(p.documents[0]?.id ?? 0)
  const [busy, setBusy] = useState('')
  const [preview, setPreview] = useState<{ image: string; page: number; total: number } | null>(null)
  const doc = p.documents.find(d => d.id === selected)
  const { data: revisions, reload } = useLoad(() => doc ? get<Revision[]>(`/documents/${doc.id}/versions`) : Promise.resolve([]), [doc?.id, doc?.updated_at])
  const run = async (key: string, work: () => Promise<unknown>) => {
    setBusy(key)
    try { await work() } catch (err) { toast(errorText(err), 'error') } finally { setBusy('') }
  }
  const upload = async (file: File | undefined) => {
    if (!file || !doc) return
    await run('upload', async () => {
      await post(`/documents/${doc.id}/upload`, await fileBody(file)); onChange(); reload(); toast(t('files.saved'))
    })
  }
  if (!doc) return null
  const edit = p.can_edit_documents && !['completed', 'cancelled'].includes(p.status)
  return <Card><CardHeader title={t('files.title')} subtitle={t('files.hint')} action={<Button size="sm" variant="secondary" disabled={!!busy} loading={busy === 'packet'} icon={<Download className="size-4" />} onClick={() => run('packet', () => downloadFile(`/processes/${p.id}/packet`, `relevo-${p.id}.zip`))}>{t('files.packet')}</Button>} />
    <div className="space-y-4 px-5 pb-5"><Select aria-label={t('files.title')} value={selected} onChange={e => setSelected(Number(e.target.value))}>{p.documents.map(d => <option key={d.id} value={d.id}>{pick(d, 'title')}</option>)}</Select>
      <div className="flex flex-wrap gap-2">
        {doc.content && <><Button size="sm" variant="secondary" disabled={!!busy} loading={busy === 'preview'} onClick={() => run('preview', async () => setPreview(await get(`/documents/${doc.id}/preview`)))}>{t('files.preview')}</Button>
          {(['pdf', 'docx'] as const).map(fmt => <Button key={fmt} size="sm" variant="secondary" disabled={!!busy} onClick={() => run(fmt, () => downloadFile(`/documents/${doc.id}/export/${fmt}`, `relevo-${doc.id}.${fmt}`))}>{fmt.toUpperCase()}</Button>)}</>}
        {edit && <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-stone-300 px-3 py-2 text-xs font-medium dark:border-stone-700"><FileUp className="size-4" />{busy === 'upload' ? '...' : t('files.upload')}<input type="file" accept=".pdf,.docx,.txt" disabled={!!busy} className="sr-only" onChange={e => { void upload(e.target.files?.[0]); e.target.value = '' }} /></label>}
      </div>
      <div><h3 className="mb-3 flex items-center gap-2 text-sm font-semibold"><History className="size-4" />{t('files.history')}</h3>
        {!revisions?.length ? <p className="text-xs text-stone-500">{t('files.no_history')}</p> : <div className="max-h-80 space-y-2 overflow-y-auto">{revisions.map((revision, index) => <details key={revision.id} className="rounded-lg border border-stone-200 p-3 text-sm dark:border-stone-800"><summary className="cursor-pointer">v{revisions.length - index} · {revision.actor} · {fmtDateTime(revision.created_at, lang)}{revision.filename ? ` · ${revision.filename}` : ''}</summary><p className="mt-2 whitespace-pre-wrap text-xs leading-relaxed text-stone-600 dark:text-stone-300">{revision.content}</p>{revision.has_file && <Button size="sm" variant="ghost" disabled={!!busy} onClick={() => run('original', () => downloadFile(`/documents/${doc.id}/versions/${revision.id}/file`, revision.filename ?? 'document'))}>{t('files.original')}</Button>}</details>)}</div>}
      </div>
    </div>
    <Modal open={!!preview} onClose={() => setPreview(null)} title={t('files.preview')} wide>{preview && <div className="space-y-3"><div className="flex items-center justify-between"><Button size="sm" variant="secondary" disabled={preview.page <= 1 || !!busy} onClick={() => run('page', async () => setPreview(await get(`/documents/${doc.id}/preview`, { page: preview.page - 1 })))}>{t('files.previous')}</Button><span className="text-xs">{preview.page}/{preview.total}</span><Button size="sm" variant="secondary" disabled={preview.page >= preview.total || !!busy} onClick={() => run('page', async () => setPreview(await get(`/documents/${doc.id}/preview`, { page: preview.page + 1 })))}>{t('files.next')}</Button></div><img src={preview.image} alt={t('files.preview')} className="h-auto w-full border border-stone-200" /></div>}</Modal>
  </Card>
}
