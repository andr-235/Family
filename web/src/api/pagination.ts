export type OffsetPage<T> = {
  items: T[]
  next_offset: number | null
  previous_offset: number | null
}
