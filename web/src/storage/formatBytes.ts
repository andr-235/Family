const units = ['Б', 'КиБ', 'МиБ', 'ГиБ', 'ТиБ']
const quantity = new Intl.NumberFormat('ru', { maximumFractionDigits: 1 })

export function formatBytes(bytes: number) {
  let index = 0
  while (bytes >= 1024 && index < units.length - 1) {
    bytes /= 1024
    index++
  }
  return `${quantity.format(bytes)} ${units[index]}`
}
