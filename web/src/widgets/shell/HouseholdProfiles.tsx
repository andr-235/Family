import type { ReactNode } from 'react'
import {
  HouseholdProfilesContext,
  useHouseholdProfilesState,
} from '../../hooks/useHouseholdProfiles'

export function HouseholdProfiles({ token, children }: { token: string; children: ReactNode }) {
  const state = useHouseholdProfilesState(token)
  return (
    <HouseholdProfilesContext.Provider value={state}>{children}</HouseholdProfilesContext.Provider>
  )
}
