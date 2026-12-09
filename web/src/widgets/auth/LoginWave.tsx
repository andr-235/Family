import { useLoginWave } from '../../hooks/useLoginWave'
import './LoginWave.css'

export function LoginWave() {
  const path = useLoginWave()

  return (
    <svg className="login-wave" viewBox="0 0 480 126" preserveAspectRatio="none" aria-hidden="true">
      <path {...path} />
    </svg>
  )
}
