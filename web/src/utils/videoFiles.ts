export const videoAccept = 'video/mp4,video/webm,.mp4,.webm'

export function validateVideoFile(file: File) {
  if (file.size > 20_000_000) return 'Размер видео не должен превышать 20 МБ.'
  if (!/\.(mp4|webm)$/i.test(file.name) && !['video/mp4', 'video/webm'].includes(file.type)) {
    return 'Выбери видео MP4 или WebM.'
  }
  return null
}
