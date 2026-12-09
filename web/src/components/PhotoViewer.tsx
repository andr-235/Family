import { Download, Maximize2, X } from 'lucide-react'
import { useRef } from 'react'
import { Button } from './Button'
import './PhotoViewer.css'

type Props = { src: string; alt: string; filename: string }

export function PhotoViewer({ src, alt, filename }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)

  return (
    <>
      <Button variant="plain" className="photo-viewer-trigger" aria-haspopup="dialog"
        aria-label={`Открыть на весь экран: ${alt}`} onClick={() => dialog.current?.showModal()}>
        <Maximize2 size={17} aria-hidden="true" />
      </Button>
      <dialog className="photo-viewer" ref={dialog} aria-label="Полноэкранный просмотр фото">
        <img src={src} alt={alt} />
        <a className="photo-viewer-download" href={src} download={filename} aria-label="Скачать оригинал фото">
          <Download size={22} aria-hidden="true" />
        </a>
        <form method="dialog">
          <Button variant="plain" type="submit" className="photo-viewer-close" aria-label="Закрыть фото">
            <X size={24} aria-hidden="true" />
          </Button>
        </form>
      </dialog>
    </>
  )
}
