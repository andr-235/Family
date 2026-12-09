import type { ComponentProps } from 'react'
import { useState } from 'react'
import { Button } from './Button'
import { Input } from './Input'
import './PasswordInput.css'

type Props = Omit<ComponentProps<typeof Input>, 'type'>

export function PasswordInput({ id, ...props }: Props) {
  const [showPassword, setShowPassword] = useState(false)

  return (
    <div className="password-field">
      <Input {...props} id={id} type={showPassword ? 'text' : 'password'} />
      <Button
        variant="plain"
        className="password-toggle"
        aria-controls={id}
        onClick={() => setShowPassword(!showPassword)}
      >
        {showPassword ? 'Скрыть' : 'Показать'}
      </Button>
    </div>
  )
}
