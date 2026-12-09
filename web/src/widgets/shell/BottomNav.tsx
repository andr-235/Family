import { House, Plus, UserRound } from 'lucide-react'
import { Button } from '../../components/Button'
import type { FamilyScreen } from '../../hooks/useFamilyScreen'
import './BottomNav.css'

const items = [
  { screen: 'feed', label: 'Лента', Icon: House },
  { screen: 'new', label: 'Новая запись', Icon: Plus },
  { screen: 'profile', label: 'Профиль', Icon: UserRound },
] as const

type Props = { screen: FamilyScreen; onNavigate: (screen: FamilyScreen) => void }

export function BottomNav({ screen, onNavigate }: Props) {
  return (
    <nav className="bottom-nav" aria-label="Основная навигация">
      {items.map(({ screen: target, label, Icon }) => (
        <Button
          key={target}
          variant={target === 'new' ? 'gradient' : 'plain'}
          className={
            target === 'new' ? 'bottom-nav-button button-outline-pulse' : 'bottom-nav-button'
          }
          aria-label={label}
          aria-current={target === screen ? 'page' : undefined}
          onClick={() => onNavigate(target)}
        >
          <Icon aria-hidden="true" size={23} />
        </Button>
      ))}
    </nav>
  )
}
