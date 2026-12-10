import { toast } from 'sonner'
import { create } from 'zustand'
import { getMe, signIn, signOut } from '../api/auth'
import type { Account, Session } from '../api/auth'
import { HttpError } from '../api/client'
import { forgetPushDevice } from '../storage/chatPushPreference'

type SignedIn = {
  session: Session
  account: Account
}

type AuthState = {
  signedIn: SignedIn | null
  busy: boolean
  login: (login: string, password: string) => Promise<void>
  logout: () => Promise<void>
}

export const useAuthStore = create<AuthState>()((set, get) => {
  let expiryTimer: number | undefined

  function setSignedIn(signedIn: SignedIn | null) {
    window.clearTimeout(expiryTimer)
    set({ signedIn })
    if (!signedIn) return

    const expires = Date.parse(signedIn.session.expires_at)
    function checkExpiry() {
      const remaining = expires - Date.now()
      if (!Number.isFinite(remaining) || remaining <= 0) setSignedIn(null)
      else expiryTimer = window.setTimeout(checkExpiry, Math.min(remaining, 2_000_000_000))
    }
    checkExpiry()
  }

  return {
    signedIn: null,
    busy: false,

    async login(login, password) {
      if (get().busy || get().signedIn) return

      const normalizedLogin = login.trim()
      if (!normalizedLogin || !password) {
        toast.error('Заполни логин и пароль.', { id: 'auth-login-error', duration: Infinity })
        return
      }

      set({ busy: true })
      let session: Session | undefined
      try {
        session = await signIn(normalizedLogin, password)
        const account = await getMe(session.access_token)
        toast.dismiss('auth-login-error')
        setSignedIn({ session, account })
      } catch (reason) {
        if (session) await signOut(session.access_token).catch(() => undefined)
        const status = reason instanceof HttpError ? reason.status : undefined
        const message =
          !session && status === 401
            ? 'Неверный логин или пароль.'
            : status === 429
              ? 'Слишком много попыток. Попробуй чуть позже.'
              : 'Не удалось войти. Попробуй ещё раз.'
        toast.error(message, { id: 'auth-login-error', duration: Infinity })
      } finally {
        set({ busy: false })
      }
    },

    async logout() {
      const { signedIn, busy } = get()
      if (!signedIn || busy) return

      set({ busy: true })
      try {
        await signOut(signedIn.session.access_token)
        void forgetPushDevice().catch(() => undefined)
        toast.dismiss('auth-logout-error')
        setSignedIn(null)
      } catch {
        toast.error('Не удалось выйти. Попробуй ещё раз.', {
          id: 'auth-logout-error',
          duration: Infinity,
        })
      } finally {
        set({ busy: false })
      }
    },
  }
})
