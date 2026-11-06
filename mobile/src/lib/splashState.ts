import { Animated } from 'react-native'

/**
 * How far the start-up splash has risen away, 0 (covering the screen) to 1 (gone). The splash drives it and the
 * home screen reads it, so the home content can rise into place together with the logo, as one movement.
 * It starts at 0 only for the splash's own launch; once the splash is done it stays at 1, so a screen opened
 * later (for example after signing in) simply appears in place.
 */
export const splashExit = new Animated.Value(0)
