import { ChevronRight, type LucideIcon } from 'lucide-react'
import { useId } from 'react'
import { Button } from '../../components/Button'

type RowProps = {
  icon: LucideIcon
  label: string
  hint?: string
  busy: boolean
  onClick: () => void
  variant?: 'logout'
}

export function ProfileRow({ icon: Icon, label, hint, busy, onClick, variant }: RowProps) {
  const hintId = useId()
  return (
    <Button
      variant="plain"
      className={variant ? `profile-row profile-row--${variant}` : 'profile-row'}
      aria-label={label}
      aria-describedby={hint ? hintId : undefined}
      disabled={busy}
      onClick={onClick}
    >
      <Icon className="profile-row-icon" size={20} aria-hidden="true" />
      <span className="profile-row-label">
        {label}
        {hint && <small id={hintId}>{hint}</small>}
      </span>
      {variant !== 'logout' && (
        <ChevronRight className="profile-row-arrow" size={18} aria-hidden="true" />
      )}
    </Button>
  )
}
