import type { ReactNode } from 'react'
import './PageHeader.css'

type Props = {
  title: string
  leading?: ReactNode
}

export function PageHeader({ title, leading }: Props) {
  return (
    <header className="page-header">
      {leading}
      <h1>{title}</h1>
    </header>
  )
}
