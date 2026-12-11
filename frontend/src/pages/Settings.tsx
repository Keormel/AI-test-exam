import { useState } from 'react'
import { Database, Lock, Moon, RotateCcw, Sparkles, Sun } from 'lucide-react'
import { post } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useI18n } from '../lib/i18n'
import { useUi } from '../lib/ui-state'
import { AiModeBadge, Button, Card, CardHeader, cx, ExecutorBadge, PageHeader } from '../components/ui'
import { AutomationSettings } from '../components/AutomationSettings'
import { BackupSettings } from '../components/BackupSettings'

const LANG_NAMES = { ro: 'Română', en: 'English', ru: 'Русский' } as const

export default function Settings() {
  const { t, lang, setLang, errorText } = useI18n()
  const { theme, toggleTheme, confirm, toast, bump } = useUi()
  const { user, meta, demoLogin, refreshMeta } = useAuth()
  const [resetting, setResetting] = useState(false)

  const reset = async () => {
    if (!(await confirm(t('set.demo.confirm'), true))) return
    setResetting(true)
    try {
      await post('/system/reset-demo')
      // Accounts are recreated by the seed, so take a fresh session.
      await demoLogin('admin')
      await refreshMeta()
      sessionStorage.clear()
      bump()
      toast(t('set.demo.done'))
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      setResetting(false)
    }
  }

  const split: { exec: 'auto' | 'ai' | 'human'; items: string[] }[] = [
    { exec: 'auto', items: ['set.split.auto.1', 'set.split.auto.2', 'set.split.auto.3', 'set.split.auto.4'] },
    { exec: 'ai', items: ['set.split.ai.1', 'set.split.ai.2', 'set.split.ai.3', 'set.split.ai.4'] },
    { exec: 'human', items: ['set.split.human.1', 'set.split.human.2', 'set.split.human.3', 'set.split.human.4'] },
  ]

  return (
    <div className="space-y-5">
      <PageHeader title={t('set.title')} subtitle={t('set.subtitle')} />
      <AutomationSettings />
      <BackupSettings />
      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('set.appearance')} />
          <div className="space-y-4 px-5 pb-5">
            <div className="flex items-center justify-between gap-4">
              <span className="text-sm">{t('common.language')}</span>
              <div className="flex rounded-lg bg-stone-100 p-0.5 text-sm font-medium dark:bg-stone-800">
                {(['ro', 'en', 'ru'] as const).map((l) => (
                  <button key={l} onClick={() => setLang(l)} className={cx('rounded-md px-3 py-1', lang === l ? 'bg-white shadow-sm dark:bg-stone-950' : 'text-stone-500')}>{LANG_NAMES[l]}</button>
                ))}
              </div>
            </div>
            <div className="flex items-center justify-between gap-4">
              <span className="text-sm">{t('set.theme')}</span>
              <Button variant="secondary" size="sm" onClick={toggleTheme} icon={theme === 'dark' ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}>
                {theme === 'dark' ? t('common.theme_light') : t('common.theme_dark')}
              </Button>
            </div>
          </div>
        </Card>

        <Card>
          <CardHeader title={t('set.ai')} icon={<Sparkles className="size-4 text-(color:--viz-ai)" />} />
          <div className="space-y-3 px-5 pb-5 text-sm">
            <div className="flex items-center justify-between"><span className="text-stone-500">{t('set.ai.mode')}</span><AiModeBadge mode={meta?.ai.mode} model={meta?.ai.model} /></div>
            <div className="flex items-center justify-between"><span className="text-stone-500">{t('set.ai.model')}</span><span className="font-mono text-xs">{meta?.ai.model ?? '-'}</span></div>
            <p className="text-xs leading-relaxed text-stone-500">{meta?.ai.mode === 'live' ? t('set.ai.live_text') : t('ai.demo.hint')}</p>
            {meta?.ai.mode !== 'live' && (
              <div className="rounded-xl bg-stone-50 p-3 text-xs leading-relaxed dark:bg-stone-800/50">
                <div className="mb-1 font-semibold">{t('set.ai.how')}</div>
                {t('set.ai.how_text')}
              </div>
            )}
          </div>
        </Card>
      </div>

      <Card>
        <CardHeader title={t('set.split')} subtitle={t('set.split.hint')} />
        <div className="grid gap-4 px-5 pb-5 md:grid-cols-3">
          {split.map((col) => (
            <div key={col.exec} className="rounded-xl border border-stone-200 p-4 dark:border-stone-800">
              <ExecutorBadge executor={col.exec} />
              <p className="mt-2 text-xs text-stone-500">{t(`exec.${col.exec}.hint`)}</p>
              <ul className="mt-3 space-y-1.5 text-sm">
                {col.items.map((k) => <li key={k} className="flex gap-2"><span className="mt-2 size-1 shrink-0 rounded-full bg-stone-400" />{t(k)}</li>)}
              </ul>
            </div>
          ))}
        </div>
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader title={t('set.privacy')} icon={<Lock className="size-4" />} />
          <ul className="space-y-2 px-5 pb-5 text-sm">
            {['set.privacy.1', 'set.privacy.2', 'set.privacy.3', 'set.privacy.4'].map((k) => (
              <li key={k} className="flex gap-2"><Lock className="mt-0.5 size-3.5 shrink-0 text-stone-400" />{t(k)}</li>
            ))}
          </ul>
        </Card>
        {user?.role === 'admin' && meta?.demo_mode && (
          <Card>
            <CardHeader title={t('set.demo')} icon={<Database className="size-4" />} />
            <div className="px-5 pb-5">
              <p className="text-sm text-stone-600 dark:text-stone-300">{t('set.demo.text')}</p>
              <Button variant="danger" className="mt-4" loading={resetting} icon={<RotateCcw className="size-4" />} onClick={reset}>{t('set.demo.reset')}</Button>
            </div>
          </Card>
        )}
      </div>
    </div>
  )
}
