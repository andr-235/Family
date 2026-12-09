import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { getAvatar, listHouseholdProfiles } from '../api/profiles'
import type { HouseholdProfile } from '../api/profiles'

type AvatarTarget = { id: string; revision: string }
type Household = { profiles: HouseholdProfile[]; avatarTargets: AvatarTarget[] }

export const HouseholdProfilesContext = createContext<ReturnType<
  typeof useHouseholdProfilesState
> | null>(null)

export function useHouseholdProfiles() {
  return useContext(HouseholdProfilesContext)
}

export function useHouseholdProfilesState(token: string) {
  const [{ profiles, avatarTargets }, setHousehold] = useState<Household>({
    profiles: [],
    avatarTargets: [],
  })
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading')
  const [avatars, setAvatars] = useState<Record<string, string>>({})
  const pending = useRef<AbortController | null>(null)

  const refresh = useCallback(async () => {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    setStatus((current) => (current === 'error' ? 'loading' : current))
    try {
      const next = await listHouseholdProfiles(token, controller.signal)
      if (!controller.signal.aborted) {
        setHousehold((current) => {
          const targets = next.flatMap(({ id, avatar_revision }) =>
            avatar_revision ? [{ id, revision: avatar_revision }] : [],
          )
          const unchangedAvatars =
            current.avatarTargets.length === targets.length &&
            current.avatarTargets.every(
              ({ id, revision }, index) =>
                id === targets[index].id && revision === targets[index].revision,
            )
          const unchangedProfiles =
            unchangedAvatars &&
            current.profiles.length === next.length &&
            current.profiles.every(
              (item, index) =>
                item.id === next[index].id &&
                item.display_name === next[index].display_name &&
                item.avatar_revision === next[index].avatar_revision,
            )
          return unchangedProfiles
            ? current
            : {
                profiles: next,
                avatarTargets: unchangedAvatars ? current.avatarTargets : targets,
              }
        })
        setStatus('ready')
      }
    } catch {
      if (!controller.signal.aborted) setStatus('error')
    } finally {
      if (pending.current === controller) pending.current = null
    }
  }, [token])

  useEffect(() => {
    const onVisible = () => {
      if (!document.hidden) void refresh()
    }
    const initial = window.setTimeout(onVisible, 0)
    document.addEventListener('visibilitychange', onVisible)
    return () => {
      window.clearTimeout(initial)
      pending.current?.abort()
      document.removeEventListener('visibilitychange', onVisible)
    }
  }, [refresh])

  useEffect(() => {
    const controller = new AbortController()
    const urls: string[] = []
    const downloads = avatarTargets.map(({ id, revision }) =>
      getAvatar(token, id, revision, controller.signal)
        .then((image) => {
          if (controller.signal.aborted) return []
          const url = URL.createObjectURL(image)
          urls.push(url)
          return [[revision, url]]
        })
        .catch(() => []),
    )
    void Promise.all(downloads).then((images) => {
      if (!controller.signal.aborted) setAvatars(Object.fromEntries(images.flat()))
    })
    return () => {
      controller.abort()
      urls.forEach((url) => URL.revokeObjectURL(url))
    }
  }, [avatarTargets, token])

  return {
    profiles,
    status,
    refresh,
    avatarFor: (revision: string | null | undefined) => (revision ? avatars[revision] : undefined),
  }
}
