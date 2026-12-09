import { ChevronLeft } from 'lucide-react'
import type { ComponentProps, ReactNode } from 'react'
import { Button } from './Button'
import './PageHeader.css'

type Props = {
  title: string
  back?: Pick<ComponentProps<'button'>, 'ref' | 'disabled'> & {
    label: string
    onClick: () => void
  }
  trailing?: ReactNode
}

export function PageHeader({ title, back, trailing }: Props) {
  return (
    <header className="page-header">
      {back && (
        <Button
          ref={back.ref}
          variant="plain"
          aria-label={back.label}
          disabled={back.disabled}
          onClick={back.onClick}
        >
          <ChevronLeft size={22} aria-hidden="true" />
        </Button>
      )}
      <h1>{title}</h1>
      {trailing}
    </header>
  )
}
