import { useId, useRef } from 'react'
import { ChevronDown, Frown, Heart, Laugh, Smile } from 'lucide-react'
import type { LikeType } from '../../api/likes'
import { usePostLike } from '../../hooks/usePostLike'
import { Button } from '../../components/Button'
import './PostLike.css'

const likes = {
  like: { Icon: Heart, label: 'Нравится' },
  laugh: { Icon: Laugh, label: 'Смешно' },
  wow: { Icon: Smile, label: 'Удивительно' },
  sad: { Icon: Frown, label: 'Грустно' },
}

type Props = { postId: string; token: string; like: LikeType | null; own: boolean }

export function PostLike({ postId, token, like, own }: Props) {
  const { busy, changeLike } = usePostLike(token, postId, like)
  const { Icon, label } = likes[like ?? 'like']
  const active = like !== null
  const style = `post-like${active ? ' post-like--active' : ''}${active && Icon === Heart ? ' post-like--filled' : ''}`
  const choicesId = useId()
  const picker = useRef<HTMLDetailsElement>(null)
  const trigger = useRef<HTMLElement>(null)

  function closePicker() {
    if (picker.current) picker.current.open = false
    trigger.current?.focus({ preventScroll: true })
  }

  return own ? (
    active && (
      <span className={style} role="img" aria-label={`Реакция на запись: ${label}`}>
        <Icon size={20} aria-hidden="true" />
      </span>
    )
  ) : (
    <div className="post-like-controls">
      <Button
        variant="plain"
        className={style}
        aria-label={label}
        aria-pressed={active}
        disabled={busy}
        onClick={() => void changeLike(active ? null : 'like')}
      >
        <Icon size={20} aria-hidden="true" />
      </Button>
      <details
        ref={picker}
        className="post-like-picker"
        onBlur={(event) => {
          if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false
        }}
        onKeyDown={(event) => {
          if (event.key === 'Escape' && event.currentTarget.open) {
            event.preventDefault()
            closePicker()
          }
        }}
      >
        <summary
          ref={trigger}
          className="post-like"
          aria-label="Выбрать тип лайка"
          aria-controls={choicesId}
        >
          <ChevronDown size={17} aria-hidden="true" />
        </summary>
        <div id={choicesId} className="post-like-options" role="group" aria-label="Тип лайка">
          {(Object.keys(likes) as LikeType[]).map((type) => {
            const { Icon: OptionIcon, label: option } = likes[type]
            return (
              <Button
                key={type}
                variant="plain"
                className={`post-like${like === type ? ' post-like--active' : ''}`}
                aria-label={option}
                title={option}
                aria-pressed={like === type}
                disabled={busy}
                onClick={() => {
                  closePicker()
                  void changeLike(type)
                }}
              >
                <OptionIcon size={20} aria-hidden="true" />
              </Button>
            )
          })}
        </div>
      </details>
    </div>
  )
}
