import { LoginWave } from './LoginWave'
import './LoginHeader.css'

export function LoginHeader({ title = 'Вход' }: { title?: string }) {
  return (
    <header className="login-header">
      <div className="login-brand">
        <img src="/favicon.svg" width="36" height="36" alt="" />
        Family
      </div>
      <h1>{title}</h1>
      <LoginWave />
    </header>
  )
}
