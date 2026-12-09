import { HttpError } from '../api/client'
import { getFamilyExport } from '../api/downloads'
import { getPhotoZip } from '../api/photos'
import { useFileDownload } from './useFileDownload'

export function useZipDownload() {
  const { download, downloading } = useFileDownload()

  function downloadZip(
    load: (signal: AbortSignal) => Promise<Blob>,
    filename: string,
    notFound?: string,
  ) {
    return download(load, filename, (error) => {
      const status = error instanceof HttpError ? error.status : undefined
      return status === 413
        ? 'Слишком много записей или файлов для одного ZIP.'
        : status === 429
          ? 'Другой архив ещё скачивается. Попробуй чуть позже.'
          : status === 404 && notFound
            ? notFound
            : 'Не удалось скачать ZIP.'
    })
  }

  function downloadPost(token: string, postId: string) {
    return downloadZip(
      (signal) => getPhotoZip(token, { post_id: postId }, signal),
      `family-${postId}.zip`,
    )
  }

  function downloadAlbum(token: string, albumId: string) {
    return downloadZip(
      (signal) => getPhotoZip(token, { album_id: albumId }, signal),
      `family-album-${albumId}.zip`,
      'В альбоме нет доступных фото или один файл недоступен.',
    )
  }

  function downloadFamily(token: string) {
    return downloadZip(
      (signal) => getFamilyExport(token, signal),
      'family-export.zip',
      'Один из исходных файлов недоступен.',
    )
  }

  return { download: downloadZip, downloadPost, downloadAlbum, downloadFamily, downloading }
}
