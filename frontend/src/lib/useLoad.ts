import { useCallback, useEffect, useRef, useState, type DependencyList } from 'react'
import { useUi } from './ui-state'

/** Fetch on mount, when deps change, and after any app mutation (ui.version). */
export function useLoad<T>(fn: () => Promise<T>, deps: DependencyList = []) {
  const { version } = useUi()
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [loading, setLoading] = useState(true)
  const fnRef = useRef(fn)
  fnRef.current = fn
  const seq = useRef(0)

  const reload = useCallback(async () => {
    const id = ++seq.current
    setLoading(true)
    try {
      const result = await fnRef.current()
      if (id === seq.current) {
        setData(result)
        setError(null)
      }
    } catch (e) {
      if (id === seq.current) setError(e)
    } finally {
      if (id === seq.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    void reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reload, version, ...deps])

  return { data, error, loading, reload, setData }
}
