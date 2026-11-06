/** The website's fonts, loaded once at start-up (see ui/Splash.tsx) and named here so screens do not repeat them. */
export const FONT_FILES = {
  Coolvetica: require('../../assets/fonts/Coolvetica.otf'),
  CoolveticaIt: require('../../assets/fonts/CoolveticaIt.otf'),
  CoolveticaCond: require('../../assets/fonts/CoolveticaCond.otf'),
}

export const F = {
  /** Body text. */
  sans: 'Coolvetica',
  /** Titles and numbers: the italic the website uses for headings. */
  it: 'CoolveticaIt',
  /** Labels, eyebrows and buttons: set in capitals with wide spacing. */
  cond: 'CoolveticaCond',
} as const
