import { Button } from '../../components/Button'
import { PageHeader } from '../../components/PageHeader'
import { useStorageUsage } from '../../hooks/useStorageUsage'
import { formatBytes } from '../../storage/formatBytes'
import './StorageUsage.css'

export function StorageUsage({ token, onBack }: { token: string; onBack: () => void }) {
  const { result, reload } = useStorageUsage(token)

  return (
    <main>
      <PageHeader title="Место в хранилище" back={{ label: 'Назад в профиль', onClick: onBack }} />
      <section className="storage-usage" aria-label="Оригиналы фото и видео">
        <p>Размер оригиналов, учтённых в записях. Это не свободное место на диске.</p>
        {!result ? (
          <p role="status">Считаем объём файлов…</p>
        ) : 'failed' in result ? (
          <>
            <p role="alert">Не удалось загрузить отчёт.</p>
            <Button variant="plain" onClick={reload}>
              Повторить
            </Button>
          </>
        ) : (
          <dl className="storage-usage-metrics">
            <div>
              <dt>Всего оригиналов</dt>
              <dd>{formatBytes(result.usage.total_bytes)}</dd>
            </div>
            <div>
              <dt>Фото</dt>
              <dd>{formatBytes(result.usage.photos_bytes)}</dd>
            </div>
            <div>
              <dt>Видео</dt>
              <dd>{formatBytes(result.usage.videos_bytes)}</dd>
            </div>
            <div>
              <dt>Из них в удалённых записях</dt>
              <dd>{formatBytes(result.usage.pending_cleanup_bytes)}</dd>
            </div>
          </dl>
        )}
      </section>
    </main>
  )
}
