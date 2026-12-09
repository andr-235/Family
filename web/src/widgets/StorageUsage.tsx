import { ChevronLeft } from 'lucide-react'
import { Button } from '../components/Button'
import { PageHeader } from '../components/PageHeader'
import { useStorageUsage } from '../hooks/useStorageUsage'
import './StorageUsage.css'

const units = ['Б', 'КиБ', 'МиБ', 'ГиБ', 'ТиБ']
const quantity = new Intl.NumberFormat('ru', { maximumFractionDigits: 1 })

function formatBytes(bytes: number) {
  let index = 0
  while (bytes >= 1024 && index < units.length - 1) {
    bytes /= 1024
    index++
  }
  return `${quantity.format(bytes)} ${units[index]}`
}

export function StorageUsage({ token, onBack }: { token: string; onBack: () => void }) {
  const { result, reload } = useStorageUsage(token)

  return (
    <main>
      <PageHeader title="Место в хранилище" leading={
        <Button variant="plain" aria-label="Назад в профиль" onClick={onBack}>
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      } />
      <section className="storage-usage" aria-label="Оригиналы фото и видео">
        <p>Размер оригиналов, учтённых в записях. Это не свободное место на диске.</p>
        {!result ? <p role="status">Считаем объём файлов…</p>
          : 'failed' in result ? (
            <>
              <p role="alert">Не удалось загрузить отчёт.</p>
              <Button variant="plain" onClick={reload}>Повторить</Button>
            </>
          ) : (
            <dl className="storage-usage-metrics">
              <div><dt>Всего оригиналов</dt><dd>{formatBytes(result.usage.total_bytes)}</dd></div>
              <div><dt>Фото</dt><dd>{formatBytes(result.usage.photos_bytes)}</dd></div>
              <div><dt>Видео</dt><dd>{formatBytes(result.usage.videos_bytes)}</dd></div>
              <div><dt>Из них в удалённых записях</dt><dd>{formatBytes(result.usage.pending_cleanup_bytes)}</dd></div>
            </dl>
          )}
      </section>
    </main>
  )
}
