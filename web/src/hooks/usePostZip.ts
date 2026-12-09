import { getPostPhotoZip } from '../api/posts'
import { useZipDownload } from './useZipDownload'

export function usePostZip() {
  const { download, downloading } = useZipDownload()
  return {
    download: (token: string, postId: string) => download(
      (signal) => getPostPhotoZip(token, postId, signal), `family-${postId}.zip`,
    ),
    downloading,
  }
}
