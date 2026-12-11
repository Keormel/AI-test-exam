import { CheckCircle2, ClipboardCheck, Sparkles } from 'lucide-react'
import { useI18n } from '../lib/i18n'
import type { ProcessFull } from '../lib/types'
import { Card, ExecutorBadge } from './ui'

export function ProcessWorkSummary({ process: p }: { process: ProcessFull }) {
  const { t, pick } = useI18n()
  const groups = [
    { key: 'auto', icon: CheckCircle2, items: p.tasks.filter(x => x.executor === 'auto' && x.status === 'done') },
    { key: 'ai', icon: Sparkles, items: p.tasks.filter(x => x.executor === 'ai' && x.status === 'done') },
    { key: 'human', icon: ClipboardCheck, items: p.tasks.filter(x => x.executor === 'human' && x.status === 'todo') },
  ] as const
  return <div className="grid gap-3 lg:grid-cols-3">{groups.map(group => <Card key={group.key} className="p-4">
    <div className="flex items-center gap-2 text-sm font-semibold"><group.icon className="size-4 text-pine-600" />{t(`summary.${group.key}`)}<span className="ml-auto text-stone-500">{group.items.length}</span></div>
    {group.key === 'ai' && <p className="mt-2 text-xs text-stone-500">{t('summary.review')}</p>}
    <ul className="mt-3 space-y-2 text-xs leading-relaxed text-stone-600 dark:text-stone-300">{group.items.slice(0, 3).map(task => <li key={task.id} className="flex gap-2"><span className="mt-1 size-1 shrink-0 rounded-full bg-stone-400" /><span>{pick(task, 'title')}</span></li>)}</ul>
    {group.items.length === 0 && <p className="mt-3 text-xs text-stone-500">{t('summary.none')}</p>}
    {group.items.length > 3 && <details className="mt-3 text-xs"><summary className="cursor-pointer text-pine-700 dark:text-pine-300">+{group.items.length - 3}</summary><ul className="mt-2 space-y-2">{group.items.slice(3).map(task => <li key={task.id}>{pick(task, 'title')}</li>)}</ul></details>}
    <div className="mt-3"><ExecutorBadge executor={group.key} compact /></div>
  </Card>)}</div>
}
