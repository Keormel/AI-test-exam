import type { ReactNode } from 'react'

/** Small, safe Markdown subset for AI output: headings, lists, bold, italic, code. No HTML injection. */
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(\*\*[^*]+\*\*|`[^`]+`|_[^_]+_)/g
  let last = 0
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index))
    const tok = m[0]
    const key = `${keyBase}-${i++}`
    if (tok.startsWith('**')) out.push(<strong key={key} className="font-semibold">{tok.slice(2, -2)}</strong>)
    else if (tok.startsWith('`')) out.push(<code key={key} className="rounded bg-stone-100 px-1 py-0.5 text-[0.85em] dark:bg-stone-800">{tok.slice(1, -1)}</code>)
    else out.push(<em key={key} className="text-stone-500 dark:text-stone-400">{tok.slice(1, -1)}</em>)
    last = m.index + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function Markdown({ text, className }: { text: string; className?: string }) {
  const lines = text.replace(/\r/g, '').split('\n')
  const blocks: ReactNode[] = []
  let list: { ordered: boolean; items: string[] } | null = null
  let para: string[] = []

  const flushPara = () => {
    if (para.length) {
      const k = `p${blocks.length}`
      blocks.push(
        <p key={k} className="leading-relaxed">
          {para.map((ln, i) => (
            <span key={i}>
              {i > 0 && <br />}
              {inline(ln, `${k}-${i}`)}
            </span>
          ))}
        </p>,
      )
      para = []
    }
  }
  const flushList = () => {
    if (list) {
      const Tag = list.ordered ? 'ol' : 'ul'
      blocks.push(
        <Tag key={`l${blocks.length}`} className={list.ordered ? 'list-decimal space-y-1 pl-5' : 'list-disc space-y-1 pl-5 marker:text-stone-400'}>
          {list.items.map((it, i) => <li key={i} className="leading-relaxed">{inline(it, `li${blocks.length}-${i}`)}</li>)}
        </Tag>,
      )
      list = null
    }
  }

  for (const raw of lines) {
    const line = raw.trimEnd()
    const ul = /^\s*[-*]\s+(.*)$/.exec(line)
    const ol = /^\s*\d+[.)]\s+(.*)$/.exec(line)
    if (/^#{1,2}\s/.test(line)) {
      flushPara(); flushList()
      blocks.push(<h3 key={`h${blocks.length}`} className="pt-1 text-base font-semibold">{inline(line.replace(/^#+\s/, ''), `h${blocks.length}`)}</h3>)
    } else if (/^#{3,}\s/.test(line)) {
      flushPara(); flushList()
      blocks.push(<h4 key={`h${blocks.length}`} className="pt-2 text-sm font-semibold text-pine-700 dark:text-pine-300">{inline(line.replace(/^#+\s/, ''), `h${blocks.length}`)}</h4>)
    } else if (ul || ol) {
      flushPara()
      const ordered = Boolean(ol)
      if (!list || list.ordered !== ordered) {
        flushList()
        list = { ordered, items: [] }
      }
      list.items.push((ul ?? ol)![1])
    } else if (!line.trim()) {
      flushPara(); flushList()
    } else {
      flushList()
      para.push(line)
    }
  }
  flushPara(); flushList()
  return <div className={`space-y-2 text-sm ${className ?? ''}`}>{blocks}</div>
}
