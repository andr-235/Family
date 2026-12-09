import { Button } from './Button'
import './OffsetPagination.css'

type Props = {
  previous?: number | null
  next?: number | null
  onPage: (offset: number) => void
  buttonClassName?: string
}

export function OffsetPagination({ previous, next, onPage, buttonClassName }: Props) {
  const links = [
    { label: 'Назад', offset: previous },
    { label: 'Дальше', offset: next },
  ]

  return (
    <div className="offset-pagination">
      {links.map(
        ({ label, offset }) =>
          typeof offset === 'number' && (
            <Button
              key={label}
              variant="plain"
              className={buttonClassName}
              onClick={() => onPage(offset)}
            >
              {label}
            </Button>
          ),
      )}
    </div>
  )
}
