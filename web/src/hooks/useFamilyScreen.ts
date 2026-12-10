import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import type { Post } from '../api/posts'

export type FamilyScreen = 'feed' | 'new' | 'profile' | 'chat'

type Screen =
  | {
      name: FamilyScreen | 'security' | 'memories' | 'archive' | 'favorites' | 'search' | 'storage'
    }
  | { name: 'albums'; albumId?: string }
  | { name: 'edit'; post: Post }
  | { name: 'linked-post'; postId: string }

type FeedPosition = { postId: string; top: number; scrollY: number; focus?: HTMLElement }

function findFeedCard(postId: string) {
  return document.querySelector<HTMLElement>(`.feed [data-post-id="${CSS.escape(postId)}"]`)
}

export function useFamilyScreen(linkedPostId?: string, chatRequest = 0) {
  const [screen, setScreen] = useState<Screen>(() =>
    chatRequest
      ? { name: 'chat' }
      : linkedPostId
        ? { name: 'linked-post', postId: linkedPostId }
        : { name: 'feed' },
  )
  const handledChatRequest = useRef(chatRequest)
  useEffect(() => {
    if (chatRequest === handledChatRequest.current) return
    handledChatRequest.current = chatRequest
    setScreen({ name: 'chat' })
  }, [chatRequest])
  const position = useRef<FeedPosition | null>(null)

  useLayoutEffect(() => {
    const saved = screen.name === 'feed' ? position.current : null
    if (!saved) {
      window.scrollTo(0, 0)
      return
    }
    position.current = null
    const card = findFeedCard(saved.postId)
    window.scrollTo(
      0,
      card ? window.scrollY + card.getBoundingClientRect().top - saved.top : saved.scrollY,
    )
    if (saved.focus?.isConnected) saved.focus.focus({ preventScroll: true })
  }, [screen])

  function show(next: Screen, returnPostId?: string) {
    if (next.name === screen.name) return
    if (screen.name === 'feed' && returnPostId) {
      const card = findFeedCard(returnPostId)
      const focus = document.activeElement
      position.current = {
        postId: returnPostId,
        top: card?.getBoundingClientRect().top ?? 0,
        scrollY: window.scrollY,
        focus: focus instanceof HTMLElement && card?.contains(focus) ? focus : undefined,
      }
    } else if (next.name !== 'feed') {
      position.current = null
    }
    setScreen(next)
  }

  return {
    screen,
    navigate: (name: FamilyScreen) => show({ name }),
    openFeed: () => show({ name: 'feed' }),
    openNewPost: () => show({ name: 'new' }),
    openProfile: () => show({ name: 'profile' }),
    openArchive: () => show({ name: 'archive' }),
    openAlbums: () => show({ name: 'albums' }),
    openAlbumFromFeed: (albumId: string, postId: string) =>
      show({ name: 'albums', albumId }, postId),
    openMemories: () => show({ name: 'memories' }),
    openFavorites: () => show({ name: 'favorites' }),
    openSecurity: () => show({ name: 'security' }),
    openSearch: () => show({ name: 'search' }),
    openStorage: () => show({ name: 'storage' }),
    editPost: (post: Post) => show({ name: 'edit', post }, post.id),
  }
}
