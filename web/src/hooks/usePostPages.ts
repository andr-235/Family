import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'
import { getFavoritePosts } from '../api/favorites'
import { getMemories } from '../api/memories'
import { getPosts } from '../api/posts'
import type { Post } from '../api/posts'

type PageParam = number | string | null
type Page = { items: Post[]; next: PageParam }

export function usePostPages(token: string, { mainFeed = false, archive = false, archiveMonth = '', memoriesDay = '', favorites = false } = {}) {
  const queryClient = useQueryClient()
  const queryKey = ['post-pages', { mainFeed, archive, archiveMonth, memoriesDay, favorites }] as const
  const query = useInfiniteQuery({
    queryKey,
    initialPageParam: null as PageParam,
    async queryFn({ pageParam, signal }): Promise<Page> {
      const offset = typeof pageParam === 'number' ? pageParam : null
      if (mainFeed) {
        const cursor = typeof pageParam === 'string' ? pageParam : null
        return getPosts(token, null, signal, { cursor })
      }
      if (!favorites && !memoriesDay) return getPosts(token, offset, signal, { archive, archiveMonth })
      const page = await (favorites ? getFavoritePosts(token, offset, signal) : getMemories(token, memoriesDay, offset, signal))
      return { items: page.items, next: page.next_offset }
    },
    getNextPageParam: (lastPage) => lastPage.next,
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    refetchOnReconnect: false,
    refetchOnWindowFocus: false,
  })

  const byId = new Map<string, Post>()
  for (const page of query.data?.pages ?? []) {
    for (const post of page.items) byId.set(post.id, post)
  }

  const status = query.isPending || query.isFetchingNextPage || (!query.data && query.isFetching)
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
    void query.refetch()
  }

  function replacePost(postId: string, post: Post | null) {
    queryClient.setQueryData<InfiniteData<Page, PageParam>>(queryKey, (previous) => previous && ({
      ...previous,
      pages: previous.pages.map((page) => ({
        ...page,
        items: page.items.flatMap((item) => item.id !== postId ? [item] : post ? [post] : []),
      })),
    }))
  }

  return {
    posts: [...byId.values()], status, hasMore: query.hasNextPage, showMore, retry, reload, refresh, replacePost,
    hasLoaded: query.data !== undefined, loadingMore: query.isFetchingNextPage, moreFailed: query.isFetchNextPageError,
  }
}
