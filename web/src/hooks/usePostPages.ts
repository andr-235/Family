import { useInfiniteQuery, useQueryClient } from '@tanstack/react-query'
import type { InfiniteData } from '@tanstack/react-query'
import { getFavoritePosts } from '../api/favorites'
import { getMemories } from '../api/memories'
import { getPosts } from '../api/posts'
import type { Post } from '../api/posts'

type Page = { items: Post[]; nextOffset: number | undefined }

export function usePostPages(token: string, { refreshOnReturn = false, pinFirst = false, archive = false, archiveMonth = '', memoriesDay = '', favorites = false } = {}) {
  const queryClient = useQueryClient()
  const queryKey = ['post-pages', { pinFirst, archive, archiveMonth, memoriesDay, favorites }] as const
  const query = useInfiniteQuery({
    queryKey,
    initialPageParam: 0,
    async queryFn({ pageParam, signal }): Promise<Page> {
      const { items, limit, offset } = await (favorites
        ? getFavoritePosts(token, pageParam, signal)
        : memoriesDay
          ? getMemories(token, memoriesDay, pageParam, signal)
          : getPosts(token, pageParam, signal, { pinFirst, archive, archiveMonth }))
      return { items, nextOffset: items.length === limit ? offset + items.length : undefined }
    },
    getNextPageParam: (lastPage) => lastPage.nextOffset,
    // Returning after a publish/edit starts again at the first page, as before.
    gcTime: 0,
    retry: false,
    networkMode: 'always',
    refetchOnReconnect: false,
    refetchOnWindowFocus: (current) => refreshOnReturn && current.state.data !== undefined,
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

  function replacePost(postId: string, post: Post | null) {
    queryClient.setQueryData<InfiniteData<Page, number>>(queryKey, (previous) => previous && ({
      ...previous,
      pages: previous.pages.map((page) => ({
        ...page,
        items: page.items.flatMap((item) => item.id !== postId ? [item] : post ? [post] : []),
      })),
    }))
  }

  return { posts: [...byId.values()], status, hasMore: query.hasNextPage, showMore, retry, reload, replacePost }
}
