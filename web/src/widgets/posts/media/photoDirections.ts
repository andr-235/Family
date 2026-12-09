import { ChevronLeft, ChevronRight } from 'lucide-react'

export const photoDirections = [
  { direction: 'prev', label: 'Предыдущее фото', Icon: ChevronLeft, step: -1 },
  { direction: 'next', label: 'Следующее фото', Icon: ChevronRight, step: 1 },
] as const
