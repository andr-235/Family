import { useEffect, useMemo, useState } from 'react'
import { getFavoriteIds } from '../api/favorites'
import type { Post } from '../api/posts'

type Flags = { token: string; key: string; saved: Set<string> | null }

export function useFavoriteFlags(token: string, posts: Post[]) {
  const key = useMemo(() => posts.map(({ id }) => id).join(','), [posts])
  const [flags, setFlags] = useState<Flags | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (!key) return
    const controller = new AbortController()
    void getFavoriteIds(token, key.split(','), controller.signal).then((saved) => {
      if (!controller.signal.aborted) setFlags({ token, key, saved })
    }).catch(() => {
      if (!controller.signal.aborted) setFlags({ token, key, saved: null })
    })
    return () => controller.abort()
  }, [token, key, attempt])

  const current = flags?.token === token && flags.key === key ? flags : null
  return {
    savedIds: current?.saved,
    failed: current?.saved === null,
    retry: () => { setFlags(null); setAttempt((value) => value + 1) },
  }
}
