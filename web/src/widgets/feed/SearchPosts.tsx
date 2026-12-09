import type { Account } from '../../api/auth'
import { PageHeader } from '../../components/PageHeader'
import { usePostSearch } from '../../hooks/usePostSearch'
import { PostDetailScreen } from '../posts/PostDetailScreen'
import { SearchPostsForm } from './SearchPostsForm'
import { SearchPostsResults } from './SearchPostsResults'
import './SearchPosts.css'

type Props = { token: string; account: Account; onBack: () => void }

export function SearchPosts({ token, account, onBack }: Props) {
  const search = usePostSearch(token, account.id)
  const { openPostId, setOpenPostId, markUnavailable } = search

  return openPostId ? (
    <PostDetailScreen
      key={openPostId}
      token={token}
      account={account}
      postId={openPostId}
      backLabel="Назад к поиску"
      onBack={() => setOpenPostId(null)}
      onRefresh={(id, post) => {
        if (!post) markUnavailable(id)
      }}
    />
  ) : (
    <main className="search-posts">
      <PageHeader title="Поиск" back={{ label: 'Назад в ленту', onClick: onBack }} />
      <SearchPostsForm search={search} />
      {search.submitted && <SearchPostsResults search={search} onOpenPost={setOpenPostId} />}
    </main>
  )
}
