import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { toast } from 'sonner'
import { deleteChatMessage } from '../api/chat'
import { applyChatChange } from './useChatHistory'

export function useChatDelete(token: string) {
  const client = useQueryClient()
  const dialog = useRef<HTMLDialogElement>(null)
  const [target, setTarget] = useState<string | null>(null)
  const deletion = useMutation({
    mutationFn: (id: string) => deleteChatMessage(token, id),
    retry: false,
    onSuccess: (_, id) => applyChatChange(client, id, null),
    onError: () => toast.error('Не удалось удалить сообщение. Попробуй ещё раз.'),
  })

  function ask(id: string) {
    if (deletion.isPending || dialog.current?.open) return
    setTarget(id)
    dialog.current?.showModal()
  }

  function confirm() {
    if (target && !deletion.isPending) deletion.mutate(target)
  }

  return { dialog, ask, confirm, busy: deletion.isPending }
}
