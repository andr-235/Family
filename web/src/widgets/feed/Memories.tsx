import { useState } from 'react'
import type { Account } from '../../api/auth'
import { usePostPages } from '../../hooks/usePostPages'
import { PostCollection } from './PostCollection'

type Props = { token: string; account: Account; onBack: () => void }

function localDay() {
  const today = new Date()
  const month = String(today.getMonth() + 1).padStart(2, '0')
  const day = String(today.getDate()).padStart(2, '0')
  return `${today.getFullYear()}-${month}-${day}`
}

export function Memories({ token, account, onBack }: Props) {
  const [day] = useState(localDay)
  const page = usePostPages(token, { memoriesDay: day })

  return (
    <PostCollection
      title="В этот день"
      token={token}
      account={account}
      onBack={onBack}
      page={page}
      loadingText="Загружаем воспоминания…"
      errorText="Не удалось загрузить воспоминания."
      emptyText="В этот день пока нет воспоминаний."
      moreText="Смотреть более ранние записи"
      labelFor={(post) => {
        const date = post.event_date ?? post.created_at
        return (
          <time className="feed-pin" dateTime={date}>
            {date.slice(0, 4)} г.
          </time>
        )
      }}
    />
  )
}
