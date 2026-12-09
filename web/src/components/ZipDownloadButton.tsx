import { getArchiveZip } from '../api/downloads'
import { useZipDownload } from '../hooks/useZipDownload'
import { Button } from './Button'

type Props = { token: string; albumId?: string; disabled?: boolean }

export function ZipDownloadButton({ token, albumId, disabled }: Props) {
  const { download, downloading } = useZipDownload()
  const label = albumId ? 'Скачать фото альбома (ZIP)' : 'Скачать семейный архив (ZIP)'
  const filename = albumId ? `family-album-${albumId}.zip` : 'family-export.zip'
  return (
    <Button variant="plain" className="family-profile-link" aria-busy={downloading}
      disabled={disabled || downloading} onClick={() => void download(
        (signal) => getArchiveZip(token, albumId, signal), filename,
        albumId ? 'В альбоме нет доступных фото или один файл недоступен.'
          : 'Один из исходных файлов недоступен.',
      )}>
      {downloading ? 'Готовим ZIP…' : label}
    </Button>
  )
}
