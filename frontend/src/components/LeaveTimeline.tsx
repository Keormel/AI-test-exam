import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { get } from '../lib/api'
import { addDays, fmtRange, monthTitle, parseDate, toIso, WEEKDAYS } from '../lib/format'
import { useI18n } from '../lib/i18n'
import { useLoad } from '../lib/useLoad'
import type { EmployeeBrief } from '../lib/types'
import { Avatar, cx, ErrorBox, Select, Skeleton } from './ui'

interface CalendarData {
  start: string
  end: string
  entries: { id: number; employee_id: number; start_date: string; end_date: string; status: string; leave_type: string; working_days: number }[]
  people: EmployeeBrief[]
  departments: { id: number; name_ro: string; name_en: string; name_ru: string; min_coverage: number }[]
  holidays: { date: string; name_ro: string; name_en: string; name_ru: string }[]
}

export function LeaveTimeline({ compact = false, initialMonth }: { compact?: boolean; initialMonth?: Date }) {
  const { t, lang, pick } = useI18n()
  const [month, setMonth] = useState(() => {
    const d = initialMonth ?? new Date()
    return new Date(d.getFullYear(), d.getMonth(), 1)
  })
  const [dept, setDept] = useState<number | ''>('')
  const [hover, setHover] = useState<number | null>(null)
  const monthEnd = new Date(month.getFullYear(), month.getMonth() + 1, 0)
  const startIso = toIso(month)
  const endIso = toIso(monthEnd)
  const { data, error, loading, reload } = useLoad(
    () => get<CalendarData>('/leave/calendar', { start: startIso, end: endIso, department_id: dept || undefined }),
    [startIso, dept],
  )

  const days = useMemo(() => {
    const out: Date[] = []
    for (let d = new Date(month); d <= monthEnd; d = addDays(d, 1)) out.push(d)
    return out
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startIso])
  const n = days.length
  const todayIso = toIso(new Date())
  const holidaySet = new Map((data?.holidays ?? []).map((h) => [h.date, h]))

  const rows = useMemo(() => {
    if (!data) return []
    const withEntries = new Set(data.entries.map((e) => e.employee_id))
    const people = compact ? data.people.filter((p) => withEntries.has(p.id)) : data.people
    return people
  }, [data, compact])

  const groups = useMemo(() => {
    const map = new Map<number, EmployeeBrief[]>()
    for (const p of rows) map.set(p.department_id, [...(map.get(p.department_id) ?? []), p])
    return [...map.entries()]
  }, [rows])

  const dayClass = (d: Date) => {
    const iso = toIso(d)
    if (holidaySet.has(iso)) return 'bg-baton-300/25 dark:bg-baton-500/10'
    if (d.getDay() === 0 || d.getDay() === 6) return 'bg-stone-100 dark:bg-stone-800/60'
    return ''
  }

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <button className="rounded-lg p-1.5 hover:bg-stone-100 dark:hover:bg-stone-800" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))} aria-label={t('cal.prev')}>
            <ChevronLeft className="size-4" />
          </button>
          <span className="min-w-36 text-center text-sm font-semibold">{monthTitle(month, lang)}</span>
          <button className="rounded-lg p-1.5 hover:bg-stone-100 dark:hover:bg-stone-800" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))} aria-label={t('cal.next')}>
            <ChevronRight className="size-4" />
          </button>
        </div>
        {!compact && data && (
          <Select value={dept} onChange={(e) => setDept(e.target.value ? Number(e.target.value) : '')} className="h-9 w-auto py-1">
            <option value="">{t('cal.all_departments')}</option>
            {data.departments.map((d) => (
              <option key={d.id} value={d.id}>{pick(d, 'name')}</option>
            ))}
          </Select>
        )}
        <div className="ml-auto flex flex-wrap items-center gap-3 text-[11px] text-stone-500 dark:text-stone-400">
          <span className="flex items-center gap-1"><span className="h-2.5 w-4 rounded-sm bg-pine-500" />{t('cal.legend.approved')}</span>
          <span className="flex items-center gap-1"><span className="h-2.5 w-4 rounded-sm border border-baton-500 bg-[repeating-linear-gradient(135deg,var(--color-baton-300)_0_3px,transparent_3px_6px)]" />{t('cal.legend.pending')}</span>
          <span className="flex items-center gap-1"><span className="h-2.5 w-4 rounded-sm bg-baton-300/40" />{t('cal.legend.holiday')}</span>
          <span className="flex items-center gap-1"><span className="h-2.5 w-4 rounded-sm bg-stone-200 dark:bg-stone-700" />{t('cal.legend.weekend')}</span>
        </div>
      </div>

      {error ? <ErrorBox error={error} onRetry={reload} /> : loading && !data ? (
        <div className="space-y-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-8" />)}</div>
      ) : rows.length === 0 ? (
        <div className="flex flex-col items-center gap-2 py-10 text-sm text-stone-500"><CalendarDays className="size-6 text-stone-300" />{t('cal.nobody')}</div>
      ) : (
        <div className="scrollbar-thin overflow-x-auto">
          <div style={{ minWidth: 180 + n * 22 }} className={cx('transition-opacity', loading && 'opacity-60')}>
            {/* header */}
            <div className="grid" style={{ gridTemplateColumns: `180px repeat(${n}, minmax(0, 1fr))` }}>
              <div />
              {days.map((d) => {
                const iso = toIso(d)
                const h = holidaySet.get(iso)
                return (
                  <div key={iso} title={h ? pick(h, 'name') : undefined} className={cx('flex flex-col items-center py-1 text-[10px] leading-tight text-stone-400', dayClass(d), iso === todayIso && 'font-bold text-pine-700 dark:text-pine-300')}>
                    <span>{WEEKDAYS[lang][(d.getDay() + 6) % 7]}</span>
                    <span className={cx('mt-0.5 flex size-5 items-center justify-center rounded-full text-[11px]', iso === todayIso ? 'bg-pine-600 text-white' : 'text-stone-600 dark:text-stone-300')}>{d.getDate()}</span>
                  </div>
                )
              })}
            </div>
            {groups.map(([deptId, people]) => {
              const department = data!.departments.find((d) => d.id === deptId)
              return (
                <div key={deptId}>
                  {!dept && (
                    <div className="mt-2 border-b border-stone-100 pb-1 text-[11px] font-semibold tracking-wide text-stone-400 uppercase dark:border-stone-800">
                      {department ? pick(department, 'name') : ''}
                    </div>
                  )}
                  {people.map((p) => {
                    const entries = data!.entries.filter((e) => e.employee_id === p.id)
                    return (
                      <div key={p.id} className="grid items-center" style={{ gridTemplateColumns: `180px 1fr` }}>
                        <Link to={`/employees/${p.id}`} className="flex min-w-0 items-center gap-2 py-1.5 pr-2 hover:underline">
                          <Avatar name={p.name} hue={p.avatar_hue} size={22} />
                          <span className="truncate text-xs font-medium">{p.name}</span>
                        </Link>
                        <div className="relative h-8">
                          <div className="absolute inset-0 grid" style={{ gridTemplateColumns: `repeat(${n}, minmax(0, 1fr))` }}>
                            {days.map((d) => <div key={toIso(d)} className={cx('border-l border-stone-100 dark:border-stone-800/70', dayClass(d))} />)}
                          </div>
                          {entries.map((e) => {
                            const s = Math.max(0, Math.round((parseDate(e.start_date).getTime() - month.getTime()) / 86400000))
                            const en = Math.min(n - 1, Math.round((parseDate(e.end_date).getTime() - month.getTime()) / 86400000))
                            if (en < 0 || s > n - 1) return null
                            const pending = e.status === 'pending'
                            return (
                              <div
                                key={e.id}
                                onMouseEnter={() => setHover(e.id)}
                                onMouseLeave={() => setHover(null)}
                                className={cx(
                                  'absolute top-1.5 bottom-1.5 cursor-default rounded-[4px] transition-opacity',
                                  pending
                                    ? 'border border-baton-500 bg-[repeating-linear-gradient(135deg,var(--color-baton-300)_0_4px,transparent_4px_8px)]'
                                    : 'bg-pine-500 dark:bg-pine-400',
                                  hover !== null && hover !== e.id && 'opacity-60',
                                )}
                                style={{ left: `calc(${(s / n) * 100}% + 1px)`, width: `calc(${((en - s + 1) / n) * 100}% - 2px)` }}
                                aria-label={`${p.name}: ${t(`ltype.${e.leave_type}`)}, ${fmtRange(e.start_date, e.end_date, lang)}`}
                              >
                                {hover === e.id && (
                                  <div className="pointer-events-none absolute bottom-full left-0 z-20 mb-1 rounded-md bg-stone-900 px-2 py-1 text-xs whitespace-nowrap text-white shadow-lg dark:bg-stone-100 dark:text-stone-900">
                                    <span className="font-semibold">{p.name}</span> · {t(`ltype.${e.leave_type}`)} · {fmtRange(e.start_date, e.end_date, lang)} · {t('common.working_days', { n: e.working_days })} · {t(`lstatus.${e.status}`)}
                                  </div>
                                )}
                              </div>
                            )
                          })}
                        </div>
                      </div>
                    )
                  })}
                </div>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}
