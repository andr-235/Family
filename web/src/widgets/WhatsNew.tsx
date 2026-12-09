import { ChevronLeft } from 'lucide-react'
import { useState } from 'react'
import type { Account } from '../api/auth'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { useWhatsNew } from '../hooks/useWhatsNew'
import { ArchivedPost } from './ArchivedPost'
import './WhatsNew.css'

type Props = { token: string; account: Account; onBack: () => void }
type Selection = { postId: string; comments: boolean }

const formatDate = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeStyle: 'short' })

export function WhatsNew({ token, account, onBack }: Props) {
  const [selection, setSelection] = useState<Selection | null>(null)
  const { result, reload, mark, marking } = useWhatsNew(token)
  const summary = result && 'summary' in result ? result.summary : null
  const newest = summary?.posts[0]

  function open(postId: string, comments = false) {
    setSelection({ postId, comments })
    window.scrollTo(0, 0)
  }

  if (selection) return (
    <ArchivedPost token={token} account={account} postId={selection.postId}
      backLabel="Назад к списку нового" commentsInitiallyOpen={selection.comments}
      onBack={() => { setSelection(null); reload() }} />
  )

  return (
    <main>
      <PageHeader title="Что нового" leading={
        <Button variant="plain" aria-label="Назад в профиль" onClick={onBack}>
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      } />
      <div className="whats-new" aria-busy={!result || marking}>
        {!result && <p role="status">Загружаем обновления…</p>}
        {result && 'failed' in result && (
          <>
            <p role="alert">Не удалось загрузить обновления.</p>
            <Button onClick={reload}>Повторить</Button>
          </>
        )}
        {summary && !newest && summary.comments.length === 0 && <p>Пока ничего нового.</p>}
        {summary && newest && (
          <section aria-labelledby="whats-new-posts">
            <h2 id="whats-new-posts">Новые записи</h2>
            <ul>
              {summary.posts.map((post) => (
                <li key={post.id}>
                  <Button variant="plain" className="family-profile-link" disabled={marking} onClick={() => open(post.id)}>
                    <span>{post.text || 'Запись с вложением'}</span>
                    <time dateTime={post.created_at}>{formatDate.format(new Date(post.created_at))}</time>
                  </Button>
                </li>
              ))}
            </ul>
            <Button variant="plain" className="family-profile-link" disabled={marking} onClick={() => void mark(newest.id)}>
              {marking ? 'Отмечаем…' : 'Отметить новые записи просмотренными'}
            </Button>
          </section>
        )}
        {summary && summary.comments.length > 0 && (
          <section aria-labelledby="whats-new-comments">
            <h2 id="whats-new-comments">Непрочитанные комментарии</h2>
            <ul>
              {summary.comments.map((comment) => (
                <li key={comment.id}>
                  <Button variant="plain" className="family-profile-link" disabled={marking} onClick={() => open(comment.post_id, true)}>
                    <span>{comment.text}</span>
                    <time dateTime={comment.created_at}>{formatDate.format(new Date(comment.created_at))}</time>
                  </Button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  )
}
