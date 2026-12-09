import type { Account } from '../../api/auth'
import { usePostPages } from '../../hooks/usePostPages'
import { PostFavoriteAction } from '../posts/PostFavoriteAction'
import { PostCollection } from './PostCollection'

type Props = { token: string; account: Account; onBack: () => void }

export function Favorites({ token, account, onBack }: Props) {
  const page = usePostPages(token, { favorites: true })

  return (
    <PostCollection
      title="Избранное"
      token={token}
      account={account}
      onBack={onBack}
      page={page}
      loadingText="Загружаем избранное…"
      errorText="Не удалось загрузить избранное."
      emptyText="Пока нет избранных записей."
      moreText="Ещё записи"
      actionsFor={(post) => (
        <PostFavoriteAction
          token={token}
          postId={post.id}
          saved={post.is_favorite}
          compact
          onSavedChange={page.reload}
        />
      )}
    />
  )
}
