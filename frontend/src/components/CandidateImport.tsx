import { useState } from 'react'
import { FileUp } from 'lucide-react'
import { fileBody, post } from '../lib/api'
import { useI18n } from '../lib/i18n'
import { AiModeBadge, Button, Card, CardHeader } from './ui'

interface Extraction { fields: Record<string, { value: string; evidence: string }>; mode: 'demo' | 'live'; error?: string; missing: string[] }
export function CandidateImport({ onApply }: { onApply: (fields: Record<string, string>) => void }) {
  const { t, errorText } = useI18n()
  const [file, setFile] = useState<File | null>(null)
  const [result, setResult] = useState<Extraction | null>(null)
  const [fields, setFields] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const analyze = async () => {
    if (!file) return
    setBusy(true); setError(''); setResult(null)
    try {
      const response = await post<Extraction>('/onboarding/extract', await fileBody(file))
      setResult(response); setFields(Object.fromEntries(Object.entries(response.fields).map(([key, value]) => [key, value.value])))
    } catch (e) { setError(errorText(e)) } finally { setBusy(false) }
  }
  return <Card><CardHeader title={t('extract.title')} subtitle={t('extract.hint')} icon={<FileUp className="size-4" />} />
    <div className="space-y-4 px-5 pb-5"><div className="flex flex-wrap items-center gap-3"><input type="file" accept=".pdf,.docx,.txt" aria-label={t('extract.title')} onChange={e => { setFile(e.target.files?.[0] ?? null); setResult(null) }} className="max-w-full text-sm" /><Button type="button" variant="secondary" loading={busy} disabled={!file} onClick={analyze}>{t('extract.analyze')}</Button></div>
      {error && <p role="alert" className="text-sm text-red-600">{error}</p>}
      {result && <div className="space-y-3"><AiModeBadge mode={result.mode} error={result.error} />{Object.entries(result.fields).map(([key, field]) => <label key={key} className="block rounded-lg bg-stone-50 p-3 dark:bg-stone-800/50"><span className="text-sm font-medium">{t(`onb.form.${key === 'first_name' ? 'first_name' : key === 'last_name' ? 'last_name' : key}`)}</span><input value={fields[key] ?? ''} maxLength={key === 'position' ? 100 : 60} onChange={e => setFields(old => ({ ...old, [key]: e.target.value }))} className="mt-1 block w-full rounded border border-stone-300 bg-white p-2 text-sm dark:border-stone-700 dark:bg-stone-900" /><span className="mt-2 block text-xs text-stone-500">{t('extract.evidence')}: «{field.evidence}»</span></label>)}
        {Object.keys(result.fields).length ? <Button type="button" onClick={() => { onApply(fields); setResult(null); setFile(null) }}>{t('extract.apply')}</Button> : <p className="text-sm text-stone-500">{t('extract.empty')}</p>}
      </div>}
    </div>
  </Card>
}
