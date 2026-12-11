import { useState } from 'react'
import { useI18n } from '../lib/i18n'
import { cx } from './ui'

export interface BarDatum {
  label: string
  value: number
  detail?: string
}

/** Horizontal bars, one series: single hue, value labels in text ink, hover tooltip, table view. */
export function HBarChart({ data, unit, showTable }: { data: BarDatum[]; unit?: string; showTable?: boolean }) {
  const { t } = useI18n()
  const [hover, setHover] = useState<number | null>(null)
  const max = Math.max(1, ...data.map((d) => d.value))
  if (showTable) {
    return (
      <table className="w-full text-sm">
        <tbody>
          {data.map((d) => (
            <tr key={d.label} className="border-b border-stone-100 last:border-0 dark:border-stone-800">
              <td className="py-1.5 text-stone-600 dark:text-stone-300">{d.label}</td>
              <td className="py-1.5 text-right font-semibold tabular-nums">{d.value}{unit ? ` ${unit}` : ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    )
  }
  if (!data.length) return <p className="py-6 text-center text-sm text-stone-500">{t('common.none')}</p>
  return (
    <div className="space-y-2.5" role="list">
      {data.map((d, i) => (
        <div
          key={d.label}
          role="listitem"
          className="group relative grid grid-cols-[minmax(90px,38%)_1fr] items-center gap-3"
          onMouseEnter={() => setHover(i)}
          onMouseLeave={() => setHover(null)}
          onFocus={() => setHover(i)}
          onBlur={() => setHover(null)}
          tabIndex={0}
          aria-label={`${d.label}: ${d.value}${unit ? ` ${unit}` : ''}`}
        >
          <span className="truncate text-xs text-stone-600 dark:text-stone-300">{d.label}</span>
          <div className="flex items-center gap-2">
            <div className="h-3.5 flex-1">
              <div
                className={cx('h-full rounded-r-[4px] transition-[width,opacity] duration-700 ease-out', hover !== null && hover !== i && 'opacity-50')}
                style={{ width: `${(d.value / max) * 100}%`, minWidth: d.value > 0 ? 3 : 0, background: 'var(--viz-bar)' }}
              />
            </div>
            <span className="w-8 text-right text-xs font-semibold tabular-nums">{d.value}</span>
          </div>
          {hover === i && (
            <div className="pointer-events-none absolute -top-9 left-[38%] z-10 rounded-md bg-stone-900 px-2 py-1 text-xs whitespace-nowrap text-white shadow-lg dark:bg-stone-100 dark:text-stone-900">
              <span className="font-semibold">{d.label}</span>: {d.value}{unit ? ` ${unit}` : ''}{d.detail ? ` - ${d.detail}` : ''}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

export interface Segment {
  key: string
  label: string
  value: number
  color: string
}

/** Tall segmented bar (one whole split into parts), 2px gaps, share printed inside, legend with counts. */
export function SegmentedBar({ parts }: { parts: Segment[] }) {
  const [hover, setHover] = useState<string | null>(null)
  const total = parts.reduce((s, p) => s + p.value, 0) || 1
  return (
    <div>
      <div className="relative flex h-7 gap-[2px]">
        {parts.filter((p) => p.value > 0).map((p) => {
          const pct = Math.round((p.value / total) * 100)
          return (
            <div
              key={p.key}
              className={cx('relative flex items-center rounded-[4px] px-2 transition-opacity', hover && hover !== p.key && 'opacity-50')}
              style={{ width: `${(p.value / total) * 100}%`, background: p.color }}
              onMouseEnter={() => setHover(p.key)}
              onMouseLeave={() => setHover(null)}
              aria-label={`${p.label}: ${p.value} (${pct}%)`}
              role="img"
            >
              {pct >= 12 && <span className="text-xs font-bold text-white">{pct}%</span>}
              {hover === p.key && (
                <div className="pointer-events-none absolute -top-9 left-0 z-10 rounded-md bg-stone-900 px-2 py-1 text-xs whitespace-nowrap text-white shadow-lg dark:bg-stone-100 dark:text-stone-900">
                  <span className="font-semibold">{p.label}</span>: {p.value} ({pct}%)
                </div>
              )}
            </div>
          )
        })}
      </div>
      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5">
        {parts.map((p) => (
          <span key={p.key} className="flex items-center gap-1.5 text-xs text-stone-600 dark:text-stone-300">
            <span className="size-2.5 rounded-sm" style={{ background: p.color }} />
            {p.label}
            <span className="font-semibold text-stone-900 tabular-nums dark:text-stone-100">{p.value}</span>
          </span>
        ))}
      </div>
    </div>
  )
}
