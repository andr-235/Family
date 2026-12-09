import { domMax, LazyMotion } from 'motion/react'
import { Toaster } from 'sonner'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <LazyMotion features={domMax} strict>
      <App />
    </LazyMotion>
    <Toaster
      className="family-toaster"
      theme="dark"
      position="top-center"
      closeButton
      richColors
      containerAriaLabel="Уведомления"
      toastOptions={{ closeButtonAriaLabel: 'Закрыть уведомление' }}
    />
  </StrictMode>,
)
