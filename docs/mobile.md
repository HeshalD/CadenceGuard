# CadenceGuard mobile app

> The full record of version 1 (what was built, design, release, install guide for researchers, limits) is in
> [mobile-app-v1.md](mobile-app-v1.md). This page is the developer how-to.

Expo (React Native, TypeScript) app in [`mobile/`](../mobile). It talks to the same API as the website
(`https://cadenceguard.duckdns.org/api/v1`). Android is the first target; iOS needs a paid Apple Developer
account and is not set up.

## What it does (v1)

| Screen | Content |
|---|---|
| Sign in | The same accounts as the website; every role may sign in. The refresh token is kept in the phone's secure storage (Keystore). |
| Home | Alert counts and one card per active pump, coloured by its worst sensor |
| Pump | The nine sensor tiles with live values; tap a tile for its chart |
| Alerts | Active and resolved; open one to read it, and (operators and admins) Acknowledge or Resolve |
| Charts | Any sensor of any pump over 15 min, 1 h, 6 h or 24 h |
| Settings | Notifications inbox, signed-in devices (sign out a lost phone), push status, sign out |

**Offline.** Every read is saved on the phone. With no connection the screens show the last saved data with
an "Offline, showing what was saved N min ago" banner; pull down to retry. The saved data is per user and is
deleted on sign out. Writes (acknowledge, resolve) need a connection.

**Signing in.** The app sends `client: "mobile"` so the server returns the refresh token in the body (a phone
has no cookie jar). It is valid 90 days and renews on every use; a session cannot be renewed past a year.
Losing the connection mid-refresh does not sign anyone out: a refresh that fails because the phone is offline is
retried later, and the server allows a repeat of the same token for 5 minutes. Only a refusal from the server
ends the session.

## Run it on your computer (development)

```bash
cd mobile
npm install
npx expo start          # scan the QR code with a development build (see below)
npm run typecheck
```

Expo Go is fine for looking at the screens, **but it cannot receive push notifications on Android**. For push you
need a build of the app itself (next section).

To point the app at another server, change `extra.apiUrl` in `mobile/app.json`.

## Build an APK for your Android phone

One-time setup (you do these; they need your accounts):

1. Create a free account at <https://expo.dev> and run `npx eas-cli@latest login`.
2. In `mobile/`, run `npx eas-cli@latest init`. This creates the project on Expo and writes its
   `extra.eas.projectId` into `app.json`. Push notifications need that id.
3. Firebase (Android push goes through Google's FCM):
   * <https://console.firebase.google.com> > create a project (free).
   * Add an **Android app** with the package name `com.cadenceguard.app`.
   * Download `google-services.json` into `mobile/` and commit it (client configuration, not a secret; EAS only
     uploads files git can see). Never commit the service-account private key: `*-firebase-adminsdk-*.json` is
     git-ignored.
   * In `app.json` add `"googleServicesFile": "./google-services.json"` under `expo.android`.
   * Create an FCM V1 service account key and upload it to Expo: follow
     <https://docs.expo.dev/push-notifications/fcm-credentials/> (`eas credentials`).

Then build and install:

```bash
cd mobile
npx eas-cli@latest build -p android --profile preview     # a cloud build, ~10-20 minutes
```

When it finishes, open the link it prints **on your phone**, download the `.apk` and install it (allow "install
unknown apps" for your browser when asked). Sign in, allow notifications when asked, and the **Settings** tab should
say "Push notifications are on".

## Testing push

1. Sign in on the phone and allow notifications.
2. Make an alert happen (for example a test rule on the website, "temperature above 0").
3. The phone should show the notification within about a minute; tapping it opens that alert.

If nothing arrives, check in this order: the **Settings** tab says push is on; the server has a `push` row for you
(`select channel,status,last_error from notifications order by created_at desc limit 5`); the FCM key is uploaded
to Expo; the phone has notifications allowed for the app.

## How it is organised

```
mobile/
  app.json, eas.json         app and build settings (package com.cadenceguard.app)
  src/app/                   screens (Expo Router: every file is a route)
    sign-in.tsx  (tabs)/index, alerts, charts, more  alert/[id]  pump/[id]  notifications  devices
  src/lib/http.ts            the one place that talks to the server: token refresh, offline cache
  src/lib/auth.tsx           signed-in state, push registration on sign in
  src/lib/push.ts            permission, Android channels, Expo push token
  src/lib/useResource.ts     load + saved copy + polling + pull to refresh
  src/ui/                    shared components, theme, line chart
```

Keep `src/lib/types.ts` in step with the backend schemas.
