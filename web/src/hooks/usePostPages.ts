import { useInfiniteQuery, useQuery, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData, QueryClient, QueryKey } from '@tanstack/react-query'
import { useMemo } from 'react'
import type { LikeType } from '../api/likes'
import type { OffsetPage } from '../api/pagination'
import { getFavoritePosts } from '../api/favorites'
import { getPhotoArchive } from '../api/photos'
import { getPost, getPosts } from '../api/posts'
import type { Post, PostDetail } from '../api/posts'

type PageParam = number | string | null
type Page = { items: Post[]; next: PageParam }
type PostUpdate = Post | null | ((current: Post) => Post)
const defaultFilters = {
  mainFeed: false,
  archive: false,
  archiveMonth: '',
  memoriesDay: '',
  favorites: false,
}
const feedKey = ['post-pages', { ...defaultFilters, mainFeed: true }] as const

export function updateFeedPost(queryClient: QueryClient, post: Post) {
  replaceCachedPost(queryClient, feedKey, post.id, ({ album, is_new }) => ({
    ...post,
    album,
    is_new,
  }))
}

export function updateCachedPostLike(
  queryClient: QueryClient,
  postId: string,
  like: LikeType | null,
) {
  function withLike<T extends Post>(post: T): T {
    return post.id === postId && post.like !== like ? { ...post, like } : post
  }
  function updatePage<T extends { items: Post[] }>(page: T): T {
    return page.items.some((post) => post.id === postId && post.like !== like)
      ? { ...page, items: page.items.map(withLike) }
      : page
  }
  queryClient.setQueriesData<InfiniteData<Page, PageParam>>(
    { queryKey: ['post-pages'] },
    (data) => {
      if (!data) return
      const pages = data.pages.map(updatePage)
      if (pages.some((page, index) => page !== data.pages[index])) return { ...data, pages }
    },
  )
  queryClient.setQueriesData<OffsetPage<Post>>({ queryKey: ['album-posts'] }, (page) => {
    if (!page) return
    const updated = updatePage(page)
    if (updated !== page) return updated
  })
  queryClient.setQueryData<PostDetail>(['post-detail', postId], (post) =>
    post && post.like !== like ? withLike(post) : undefined,
  )
}

export function usePostDetail(token: string, postId: string) {
  return useQuery({
    queryKey: ['post-detail', postId],
    queryFn: ({ signal }) => getPost(token, postId, signal),
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
  })
}

function replaceCachedPost(
  queryClient: QueryClient,
  queryKey: QueryKey,
  postId: string,
  replacement: PostUpdate,
) {
  queryClient.setQueryData<InfiniteData<Page, PageParam>>(queryKey, (previous) => {
    if (!previous) return previous
    const pages = previous.pages.map((page) => {
      const index = page.items.findIndex((item) => item.id === postId)
      if (index === -1) return page
      const current = page.items[index]
      const next = typeof replacement === 'function' ? replacement(current) : replacement
      if (current === next) return page
      const items = page.items.slice()
      items.splice(index, 1, ...(next ? [next] : []))
      return { ...page, items }
    })
    return pages.some((page, index) => page !== previous.pages[index])
      ? { ...previous, pages }
      : previous
  })
}

export function usePostPages(token: string, filters: Partial<typeof defaultFilters> = {}) {
  const resolved = { ...defaultFilters, ...filters }
  const { mainFeed, archive, archiveMonth, memoriesDay, favorites } = resolved
  const queryClient = useQueryClient()
  const queryKey = ['post-pages', resolved] as const
  const query = useInfiniteQuery({
    queryKey,
    initialPageParam: null as PageParam,
    async queryFn({ pageParam, signal }): Promise<Page> {
      const offset = typeof pageParam === 'number' ? pageParam : null
      if (mainFeed) {
        const cursor = typeof pageParam === 'string' ? pageParam : null
        return getPosts(token, null, signal, { cursor })
      }
      if (archive) return getPhotoArchive(token, offset, signal, archiveMonth)
      if (!favorites) return getPosts(token, offset, signal, { day: memoriesDay || undefined })
      const page = await getFavoritePosts(token, offset, signal)
      return { items: page.items, next: page.next_offset }
    },
    getNextPageParam: (lastPage) => lastPage.next,
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
  })

  const posts = useMemo(() => {
    const byId = new Map<string, Post>()
    for (const page of query.data?.pages ?? []) {
      for (const post of page.items) byId.set(post.id, post)
    }
    return [...byId.values()]
  }, [query.data])

  const status =
    query.isPending || query.isFetchingNextPage || (!query.data && query.isFetching)
      ? 'loading'
      : query.isFetchNextPageError || (query.isError && !query.data)
        ? 'error'
        : 'ready'

  function showMore() {
    if (status === 'ready' && query.hasNextPage && !query.isFetching) {
      void query.fetchNextPage({ cancelRefetch: false })
    }
  }

  function retry() {
    if (query.isFetching) return
    if (query.isFetchNextPageError) void query.fetchNextPage({ cancelRefetch: false })
    else if (status === 'error') void query.refetch()
  }

  function reload() {
    void queryClient.resetQueries({ queryKey, exact: true })
  }

  function refresh() {
    return query.refetch()
  }

  function replacePost(postId: string, post: PostUpdate) {
    replaceCachedPost(queryClient, queryKey, postId, post)
  }

  return {
    posts,
    status,
    hasMore: query.hasNextPage,
    showMore,
    retry,
    reload,
    refresh,
    replacePost,
    hasLoaded: query.data !== undefined,
    loadingMore: query.isFetchingNextPage,
    moreFailed: query.isFetchNextPageError,
  }
}
