import { House, MessageCircle, UserRound } from 'lucide-react'
import { Button } from '../../components/Button'
import type { FamilyScreen } from '../../hooks/useFamilyScreen'
import './BottomNav.css'

const items = [
  { screen: 'feed', label: 'Лента', Icon: House },
  { screen: 'chat', label: 'Чат', Icon: MessageCircle },
  { screen: 'profile', label: 'Профиль', Icon: UserRound },
] as const

type Props = { screen: FamilyScreen; unread: number; onNavigate: (screen: FamilyScreen) => void }

export function BottomNav({ screen, unread, onNavigate }: Props) {
  return (
    <nav className="bottom-nav" aria-label="Основная навигация">
      {items.map(({ screen: target, label, Icon }) => {
        const name = target === 'chat' && unread ? `Чат ${unread} непрочитанных` : label
        return (
          <Button
            key={target}
            variant="plain"
            className="bottom-nav-button"
            aria-label={name}
            aria-current={target === screen ? 'page' : undefined}
            onClick={() => onNavigate(target)}
          >
            <Icon aria-hidden="true" size={23} />
            {target === 'chat' && unread > 0 && (
              <span className="chat-unread-badge" aria-hidden="true">
                {unread}
              </span>
            )}
          </Button>
        )
      })}
    </nav>
  )
}
