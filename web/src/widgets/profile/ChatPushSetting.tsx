import { Bell } from 'lucide-react'
import type { useChatPush } from '../../hooks/useChatPush'
import { ProfileRow } from './ProfileRow'

type Props = { push: ReturnType<typeof useChatPush> }

export function ChatPushSetting({ push }: Props) {
  if (!push.available) return null
  return (
    <ProfileRow
      icon={Bell}
      label={push.enabled ? 'Выключить уведомления чата' : 'Включить уведомления чата'}
      hint={push.enabled ? 'Включены на этом устройстве' : 'Без текста сообщения'}
      busy={push.busy}
      onClick={() => void push.toggle()}
    />
  )
}
