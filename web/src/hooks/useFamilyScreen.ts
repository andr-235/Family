import { useState } from 'react'
import type { Post } from '../api/posts'
import type { FamilyScreen } from '../components/BottomNav'

type Screen = { name: FamilyScreen | 'security' | 'whats-new' | 'memories' | 'deleted' | 'archive' | 'favorites' | 'search' | 'storage' } | { name: 'albums'; albumId?: string } | { name: 'edit'; post: Post }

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
    openAlbumFromFeed: (albumId: string) => show({ name: 'albums', albumId }),
    openDeleted: () => show({ name: 'deleted' }),
    openMemories: () => show({ name: 'memories' }),
    openWhatsNew: () => show({ name: 'whats-new' }),
    openFavorites: () => show({ name: 'favorites' }),
    openSecurity: () => show({ name: 'security' }),
    openSearch: () => show({ name: 'search' }),
    openStorage: () => show({ name: 'storage' }),
    editPost: (post: Post) => show({ name: 'edit', post }),
  }
}
