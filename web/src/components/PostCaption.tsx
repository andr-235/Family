import { useId, useState } from 'react'
import { Button } from './Button'
import './PostCaption.css'

const maxPreviewLength = 180
const maxPreviewLines = 4

function captionPreview(text: string) {
  const lines = text.split(/\r?\n/)
  const characters = Array.from(lines.slice(0, maxPreviewLines).join('\n'))
  if (lines.length <= maxPreviewLines && characters.length <= maxPreviewLength) return null

  return characters.slice(0, maxPreviewLength).join('').trimEnd()
}

export function PostCaption({ text }: { text: string }) {
  const id = useId()
  const [expanded, setExpanded] = useState(false)
  const preview = captionPreview(text)
  if (preview === null) return <p className="feed-caption">{text}</p>

  return (
    <>
      <p className="feed-caption" id={id}>{expanded ? text : `${preview}…`}</p>
      <Button variant="plain" className="post-caption-toggle" aria-expanded={expanded} aria-controls={id}
        onClick={() => setExpanded(!expanded)}>
        {expanded ? 'Свернуть подпись' : 'Читать дальше'}
      </Button>
    </>
  )
}
