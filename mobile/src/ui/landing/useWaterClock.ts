import { useFocusEffect } from 'expo-router'
import { useCallback } from 'react'
import { AppState } from 'react-native'
import { startClock, stopClock } from './clock'

/** Runs the shared animation clock while the calling screen is showing and the app is in front. */
export function useWaterClock() {
  useFocusEffect(
    useCallback(() => {
      if (AppState.currentState === 'active') startClock()
      const sub = AppState.addEventListener('change', (st) => (st === 'active' ? startClock() : stopClock()))
      return () => {
        sub.remove()
        stopClock()
      }
    }, []),
  )
}
