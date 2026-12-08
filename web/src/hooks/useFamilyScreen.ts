import { useState } from 'react'
import type { FamilyScreen } from '../components/BottomNav'

export function useFamilyScreen() {
  const [screen, setScreen] = useState<FamilyScreen>('feed')
  function navigate(next: FamilyScreen) {
    if (next === screen) return
    setScreen(next)
    window.scrollTo(0, 0)
  }
  return { screen, navigate, openFeed: () => navigate('feed'), openNewPost: () => navigate('new') }
}
