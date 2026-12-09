import { Button } from '../../components/Button'

type Props = { month: string; onChange: (month: string) => void }

export function ArchiveMonthFilter({ month, onChange }: Props) {
  return (
    <form
      key={month}
      className="archive-month-filter"
      onSubmit={(event) => {
        event.preventDefault()
        const value = new FormData(event.currentTarget).get('month')
        if (
          typeof value === 'string' &&
          /^[0-9]{4}-(0[1-9]|1[0-2])$/.test(value) &&
          !value.startsWith('0000-')
        )
          onChange(value)
      }}
    >
      <label>
        Месяц архива{' '}
        <input
          type="month"
          name="month"
          defaultValue={month}
          min="0001-01"
          max="9999-12"
          required
        />
      </label>
      <Button variant="plain" className="family-profile-link" type="submit">
        Показать
      </Button>
      {month && (
        <Button variant="plain" className="family-profile-link" onClick={() => onChange('')}>
          Все даты
        </Button>
      )}
    </form>
  )
}
