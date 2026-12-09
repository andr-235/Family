import { Search } from 'lucide-react'
import { Button } from '../../components/Button'
import type { usePostSearch } from '../../hooks/usePostSearch'

type Props = {
  search: Pick<
    ReturnType<typeof usePostSearch>,
    'form' | 'message' | 'albums' | 'albumsFailed' | 'setFilter' | 'submit'
  >
}

const dateFields = [
  { key: 'date_from', label: 'Дата с' },
  { key: 'date_to', label: 'Дата по' },
] as const

export function SearchPostsForm({ search }: Props) {
  const { form, message, albums, albumsFailed, setFilter, submit } = search

  return (
    <form
      className="search-form"
      role="search"
      aria-label="Поиск записей"
      onSubmit={(event) => {
        event.preventDefault()
        submit()
      }}
    >
      <label>
        Слова в записи
        <input
          type="search"
          value={form.q}
          maxLength={120}
          autoComplete="off"
          placeholder="Например, лето море"
          onChange={(event) => setFilter('q', event.target.value)}
        />
      </label>
      <div className="search-dates">
        {dateFields.map(({ key, label }) => (
          <label key={key}>
            {label}
            <input
              type="date"
              value={form[key]}
              onChange={(event) => setFilter(key, event.target.value)}
            />
          </label>
        ))}
      </div>
      <label>
        Альбом
        <select
          value={form.album_id}
          onChange={(event) => setFilter('album_id', event.target.value)}
        >
          <option value="">Все альбомы</option>
          {albums?.map((album) => (
            <option key={album.id} value={album.id}>
              {album.name}
            </option>
          ))}
        </select>
      </label>
      {albumsFailed && (
        <p className="search-note">Список альбомов не загрузился. Можно искать по тексту и дате.</p>
      )}
      {message && (
        <p className="search-note" role="alert">
          {message}
        </p>
      )}
      <Button type="submit" className="search-submit">
        <Search size={16} aria-hidden="true" /> Найти
      </Button>
    </form>
  )
}
