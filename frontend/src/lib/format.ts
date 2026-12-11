import type { Lang } from './types'

const MONTHS_RO = ['ian.', 'feb.', 'mar.', 'apr.', 'mai', 'iun.', 'iul.', 'aug.', 'sept.', 'oct.', 'nov.', 'dec.']
const MONTHS_RO_LONG = ['ianuarie', 'februarie', 'martie', 'aprilie', 'mai', 'iunie', 'iulie', 'august', 'septembrie', 'octombrie', 'noiembrie', 'decembrie']
const MONTHS_EN = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const MONTHS_EN_LONG = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
const MONTHS_RU = ['янв.', 'февр.', 'мар.', 'апр.', 'мая', 'июн.', 'июл.', 'авг.', 'сент.', 'окт.', 'нояб.', 'дек.']
const MONTHS_RU_LONG = ['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь']
const MONTHS = { ro: MONTHS_RO, en: MONTHS_EN, ru: MONTHS_RU }
const MONTHS_LONG = { ro: MONTHS_RO_LONG, en: MONTHS_EN_LONG, ru: MONTHS_RU_LONG }
export const WEEKDAYS = {
  ro: ['L', 'Ma', 'Mi', 'J', 'V', 'S', 'D'],
  en: ['M', 'Tu', 'W', 'Th', 'F', 'Sa', 'Su'],
  ru: ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'],
}

export function parseDate(iso: string): Date {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toIso(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function addDays(d: Date, n: number): Date {
  const r = new Date(d)
  r.setDate(r.getDate() + n)
  return r
}

export function fmtDate(iso: string | null | undefined, lang: Lang, withYear = true): string {
  if (!iso) return '-'
  const d = parseDate(iso)
  const m = MONTHS[lang][d.getMonth()]
  if (lang === 'en') return withYear ? `${m} ${d.getDate()}, ${d.getFullYear()}` : `${m} ${d.getDate()}`
  return withYear ? `${d.getDate()} ${m} ${d.getFullYear()}` : `${d.getDate()} ${m}`
}

export function fmtRange(a: string, b: string, lang: Lang): string {
  const da = parseDate(a)
  const db = parseDate(b)
  const sameYear = da.getFullYear() === db.getFullYear()
  return `${fmtDate(a, lang, !sameYear)} - ${fmtDate(b, lang)}`
}

export function monthTitle(d: Date, lang: Lang): string {
  const name = MONTHS_LONG[lang][d.getMonth()]
  return `${name.charAt(0).toUpperCase() + name.slice(1)} ${d.getFullYear()}`
}

export function fmtDateTime(iso: string | null | undefined, lang: Lang): string {
  if (!iso) return '-'
  const [date, time] = iso.split('T')
  return `${fmtDate(date, lang)}, ${(time ?? '').slice(0, 5)}`
}

export function relativeTime(iso: string, lang: Lang, now = new Date()): string {
  const then = new Date(iso)
  const mins = Math.round((now.getTime() - then.getTime()) / 60000)
  const hours = Math.round(mins / 60)
  const days = Math.round(hours / 24)
  const text = {
    ro: { now: 'acum', min: `acum ${mins} min`, hour: `acum ${hours} h`, yesterday: 'ieri', days: `acum ${days} zile` },
    en: { now: 'just now', min: `${mins} min ago`, hour: `${hours} h ago`, yesterday: 'yesterday', days: `${days} days ago` },
    ru: { now: 'только что', min: `${mins} мин назад`, hour: `${hours} ч назад`, yesterday: 'вчера', days: `${days} дн. назад` },
  }[lang]
  if (mins < 1) return text.now
  if (mins < 60) return text.min
  if (hours < 24) return text.hour
  if (days < 30) return days === 1 ? text.yesterday : text.days
  return fmtDate(iso.slice(0, 10), lang)
}

export function daysBetween(a: string, b: string): number {
  return Math.round((parseDate(b).getTime() - parseDate(a).getTime()) / 86400000)
}

export function initials(name: string): string {
  return name.split(' ').filter(Boolean).slice(0, 2).map((p) => p[0]).join('').toUpperCase()
}
