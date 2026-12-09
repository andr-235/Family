import { useState } from 'react'
import type { Post } from '../api/posts'
import type { FamilyScreen } from '../components/BottomNav'

type Screen = { name: FamilyScreen | 'deleted' | 'archive' | 'albums' } | { name: 'edit'; post: Post }

export function useFamilyScreen() {
  const [screen, setScreen] = useState<Screen>({ name: 'feed' })

  function show(next: Screen) {
    if (next.name === screen.name) return
    setScreen(next)
    window.scrollTo(0, 0)
  }

  return {
    screen,
    navigate: (name: FamilyScreen) => show({ name }),
    openFeed: () => show({ name: 'feed' }),
    openNewPost: () => show({ name: 'new' }),
    openProfile: () => show({ name: 'profile' }),
    openArchive: () => show({ name: 'archive' }),
    openAlbums: () => show({ name: 'albums' }),
    openDeleted: () => show({ name: 'deleted' }),
    editPost: (post: Post) => show({ name: 'edit', post }),
  }
}
