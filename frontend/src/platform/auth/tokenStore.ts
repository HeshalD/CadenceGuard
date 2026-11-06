// The access token lives only in memory: not in localStorage or a cookie, so a script injected into the
// page cannot read it from storage, and it disappears when the tab closes. After a reload the app gets a
// new one from the httpOnly refresh cookie (see AuthProvider).
let accessToken: string | null = null

export const tokenStore = {
  get: () => accessToken,
  set: (token: string | null) => {
    accessToken = token
  },
}
