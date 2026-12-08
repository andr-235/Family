import { ChevronLeft } from 'lucide-react'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { useDeletedPosts } from '../hooks/useDeletedPosts'
import './DeletedPosts.css'

type Props = { token: string; onBack: () => void }

const date = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })

export function DeletedPosts({ token, onBack }: Props) {
  const { items, loading, failed, restoringId, retry, restore } = useDeletedPosts(token)

  return (
    <main>
      <PageHeader title="Удалённые записи" leading={
        <Button variant="plain" aria-label="Назад в профиль" disabled={restoringId !== null} onClick={onBack}>
          <ChevronLeft aria-hidden="true" size={22} />
        </Button>
      } />
      <section className="deleted-posts" aria-label="Мои удалённые записи" aria-busy={loading}>
        {loading && <p role="status">Загружаем записи…</p>}
        {failed && (
          <>
            <p role="alert">Не удалось загрузить удалённые записи.</p>
            <Button onClick={retry}>Повторить</Button>
          </>
        )}
        {!loading && !failed && (items.length === 0
          ? <p>Пока нет записей, которые можно восстановить.</p>
          : (
            <ul>
              {items.map(({ id, text, photo_count, deleted_at, restore_until }) => (
                <li key={id}>
                  <p className="deleted-post-text">{text || 'Запись без подписи'}</p>
                  <p>Фото: {photo_count} · Удалена <time dateTime={deleted_at}>{date.format(new Date(deleted_at))}</time></p>
                  <p>Восстановить до <time dateTime={restore_until}>{date.format(new Date(restore_until))}</time></p>
                  <Button disabled={restoringId !== null} onClick={() => void restore(id)}>
                    {restoringId === id ? 'Восстанавливаем…' : 'Восстановить'}
                  </Button>
                </li>
              ))}
            </ul>
          ))}
      </section>
    </main>
  )
}
