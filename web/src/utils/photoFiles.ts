export const photoLimit = 10
export const photoAccept = 'image/jpeg,image/png,image/webp,image/heif,image/heic,.heif,.heic'

const photoTypes = ['image/jpeg', 'image/png', 'image/webp']

export function isHeif(file: File) {
  return ['image/heic', 'image/heif'].includes(file.type) || /\.(heic|heif)$/i.test(file.name)
}

export function validatePhotoFiles(files: File[], existing: number) {
  if (existing + files.length > photoLimit) return `Можно добавить до ${photoLimit} фото.`
  if (files.some((file) => file.size > 20_000_000)) {
    return 'Размер каждого фото не должен превышать 20 МБ.'
  }
  if (files.some((file) => file.type && !photoTypes.includes(file.type) && !isHeif(file))) {
    return 'Можно загрузить JPEG, PNG, WebP или HEIC/HEIF.'
  }
  return null
}
