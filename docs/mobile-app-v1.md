# CadenceGuard mobile app, version 1.0

The Android app for CadenceGuard: pump health, sensor status, alerts and charts on a phone, with push
notifications. This document records what was built, how it works, how it was released, and what is left. For the
day-to-day developer how-to (running, building, testing push) see [mobile.md](mobile.md).

| | |
|---|---|
| App name / package | CadenceGuard, `com.cadenceguard.app` |
| Version | 1.0.0 (Android build number increments on every preview build) |
| Platform | Android (iOS is not set up: it needs a paid Apple Developer account) |
| Stack | Expo SDK 58, React Native 0.88, React 19, TypeScript, Expo Router |
| Server | The same FastAPI backend as the website: `https://cadenceguard.duckdns.org/api/v1` |
| Code | [`mobile/`](../mobile) |

---

## 1. For the researchers: install and use

### Install
1. Open the download link (or the `.apk` file you were sent) **on your Android phone**.
2. If Android asks, allow your browser or file app to **install unknown apps**. This is normal for apps shared
   outside the Play Store.
3. Open **CadenceGuard**. A short animated start screen plays, then the sign-in screen appears.

### Sign in
Use your CadenceGuard website account (an administrator creates accounts under **Admin** on the website; ask them
for one if you do not have it). Roles decide what you receive:

| Role | Sees the app | Alerts you can act on | Push notifications | Email |
|---|---|---|---|---|
| Viewer | Yes | Read only | No (in-app list only) | No |
| Operator | Yes | Acknowledge and resolve | Yes | Yes |
| Admin | Yes | Acknowledge and resolve | Yes | Yes |

When asked, **allow notifications** (Android 13 and newer ask once). The app registers the phone with the server so
alerts reach it.

### What is in the app
* **Home**: live alert counts, an animated drawing of the CadenceGuard pipeline (tap a stage to open Charts or
  Alerts), one card per pump showing its sensor health, and the rest of the project story from the website
  (problem, the four research components, architecture, dashboard, impact, team).
* **Alerts**: active and resolved alerts as cards with severity badges. Open one for details; operators and admins
  can Acknowledge or Resolve.
* **Charts**: pick a pump, a sensor (grouped A1 mechanical and A2 water quality) and a range (15 min, 1 h, 6 h,
  24 h). Touch the chart to read a value.
* **Settings**: notifications inbox, signed-in devices, push status and sign out.
* **Profile button** (top right of every main screen): your details, signed-in devices, sign out.

### Good to know
* With no connection the app shows the **last saved data** and says how old it is. Pull down to retry. Acknowledge
  and Resolve need a connection.
* A lost phone: sign it out from **Profile > Signed-in devices** on another device, or ask an admin to end all
  your sessions.
* The "Sample feed" ticker and the "Pump A1-014, 18 days" example on the Home page are **illustrative**, as on the
  website. Everything else on Home, Alerts and Charts is live.
* Updating: install the newer APK over the old one. Your sign-in is kept.

### If something is wrong
| Symptom | Try |
|---|---|
| "App not installed" | Uninstall any older CadenceGuard first, then install again. |
| Cannot sign in | Check the phone has internet; confirm the account works on the website. |
| No notifications | Settings tab must say "Push notifications are on". If it says off, allow notifications for CadenceGuard in the phone settings. Viewers never get push. |
| Blank charts | The pump may have sent no data in that range; try a longer range. |
| App feels slow | Close other apps; the Home page draws a lot of animation. Report the phone model. |

---

## 2. What was built

### 2.1 Backend work for the app (roadmap items R3 and R5, part 1)
The app uses the website's API. These server changes were made so a phone can use it safely:

* **Alert engine and notifications (R3).** A separate worker service (`cadenceguard-alerts`) checks the nine
  sensors every minute (silent, stuck, impossible, invalid and abnormal readings against a learned 7-day
  baseline), evaluates alert rules, deduplicates alerts, auto-resolves after three clean checks, and delivers
  notifications through a Postgres outbox: in-app for everyone, email and push for operators and admins, with
  retries and rate limits.
* **Phone sign-in (R5).** Migration 0005 added `client` (`web` or `mobile`) and `device_name` to refresh tokens.
  * Mobile sign-in sends `client: "mobile"` and receives the refresh token in the response body (a phone has no
    cookie jar); web tokens still travel only in an httpOnly cookie, and the two are never interchangeable.
  * Mobile sessions last 90 days, slide forward on use, and cannot be renewed past one year.
  * A 5-minute grace window lets a retried refresh succeed, so a dropped connection never signs you out.
  * Ten phones per user (the least recently used is dropped); sessions can be listed and revoked, and an admin can
    revoke all of a user's sessions.
  * Logging out removes that phone's push token. The web and mobile responses use different schemas, so the web
    response never mentions a refresh token.
* 124 backend tests and the type check pass.

### 2.2 The app
* **Sign in** with the website accounts. Refresh token in the phone's secure storage (Android Keystore).
* **Offline reading.** Every read is saved per user and shown when the server is unreachable. Saved data is
  deleted on sign out. The last signed-in user is remembered so the app can start offline.
* **Live data.** Screens refresh every 30 seconds while visible (charts every 60 seconds), pause in the
  background, and support pull-to-refresh.
* **Push notifications** through Expo and Firebase Cloud Messaging, with Android channels for critical, warning
  and info alerts. Tapping a notification opens that alert, including when it launches the app from closed.
* **Alert actions** for operators and admins (acknowledge, resolve with a confirmation).
* **Devices screen** to see and sign out your phones.

### 2.3 Look and feel
The app copies the website's identity so it feels like one product:

* **Colours:** black and white with the pale-lavender plus-matrix background (spaced slightly wider than the
  website for a phone). Red/amber/green only for severity.
* **Fonts:** Coolvetica regular (body), italic (titles and numbers) and condensed (labels, buttons), the
  website's own font files. A shared `Text` component applies the body font everywhere by default.
* **Start screen** (every launch from closed, not when switching back to the app): the logo spins while loading,
  eases to rest, the wordmark slides out, then the logo and wordmark rise away while the Home content rises into
  place in the same movement.
* **Bottom menu:** a black bar with a white circle ringed in black (like a bulb rising from water) over the active
  tab. Switching tabs flows the bulb to the new tab, stretching as it travels, while a swell runs along the top
  edge; the screens slide sideways. Icons: the CadenceGuard logo (Home), a bell with a water-drop clapper
  (Alerts), a rolling line chart (Charts), a gear (Settings). The bar is still when you are not switching.
* **Home** follows the website's landing page: eyebrow line, big italic title with the water-filled word,
  outlined pill buttons, the animated pipeline drawing (flowing water, heartbeat pulse, gauges, tank with
  bubbles, spinning impeller, ECG line, dripping tap), the water surface with the reading ticker, jump links,
  a water rail that fills as you scroll, and sections that fade in as they arrive.
* **Alerts and Charts** use the same system: logo bar with profile button, italic headline with a water word,
  pill switches, outlined cards with round icon badges, rise-in animation, and a chart with a lavender fill,
  draw-in line and touch readout.
* **Shared building blocks** ([`mobile/src/ui/`](../mobile/src/ui)): `brand.tsx` (logo, eyebrow, tags, pill
  button, icons, rise-in), `components.tsx` (screen frame, cards, chips, empty and error states), `Profile.tsx`
  (top bar and profile sheet), `TabBar.tsx`, `Splash.tsx`, `LineChart.tsx`, `landing/` (pipeline drawing, water
  word, surface, sections, scroll helpers).

### 2.4 Performance decisions
The first version of the animated Home page was too slow to scroll. What fixed it, and what to keep doing:
* All drawn (SVG) animation runs from **one shared clock at 12 frames a second**, only while the Home, Alerts or
  Charts screen is showing and the app is in front, and it **holds still while the page is scrolling**.
* Parts that never move (pipe walls, flanges) are drawn once.
* Anything that can move on the native thread does: the bulb, the rail, rise-ins, the pipe flow lines on
  the lower sections, the logo spin on the start screen.
* The scroll handler does almost nothing per event.
* A development build is always slower than the installed APK; judge speed on the APK.

---

## 3. How it was built and released

1. Scaffolded with Expo in `mobile/` (inside the repo, not inside `backend/` or `frontend/`).
2. Sign-in, offline cache, push and the screens were built against the production API, with a typecheck in CI
   (`.github/workflows/mobile.yml`).
3. **Firebase** project `cadenceguard-249b3` with an Android app `com.cadenceguard.app`. `google-services.json`
   is committed (it holds client configuration only). The **service-account private key** was uploaded to Expo
   with `eas credentials` and is **never committed** (`*-firebase-adminsdk-*.json` is git-ignored; keep your copy
   in a password manager).
4. **EAS Build** (Expo's cloud build service) produces the APKs:
   * `development`: with the dev launcher, for live UI changes (`npx expo start --dev-client`).
   * `preview`: a standalone APK for sharing (the version the researchers get). Build number auto-increments.
   * `production`: reserved for a Play Store bundle.
5. Fonts are bundled in the app (`mobile/assets/fonts/`) and loaded at start.

### Releasing a new APK
```bash
# 1. commit the work (EAS builds from git)
git add -A && git commit -m "Mobile app 1.0"
git push

# 2. build the shareable APK in the cloud (about 10 to 20 minutes)
cd mobile
npx eas-cli@latest build -p android --profile preview
```
When it finishes, EAS prints a build page link. Open it on a phone to install, or download the `.apk` from the
page and send the file (cloud drive, chat, email). Check the link works for someone who is not signed in to your
Expo account before relying on it; if it does not, send the file itself.

For a new version, raise `version` in `mobile/app.json`; the Android build number goes up by itself.

### Pitfalls met along the way (so nobody repeats them)
* EAS uploads only what git tracks or does not ignore, so ignored files (like a key) never reach the build, and
  uncommitted work is not built.
* `react-dom` must match React exactly (`19.3.0`); a newer patch made `npm ci` fail in the cloud build.
* Expo Go cannot receive Android push; use a development or preview build.
* The wrong Expo account in the browser looks like "Project not found"; the project belongs to account
  `heshald`.
* Windows line endings and heredocs in the shell caused repeated tooling failures; scripts were written to files.

---

## 4. Testing done
* Backend: 124 automated tests (sign-in rules, mobile sessions, alert engine, channels), mypy clean.
* App: `tsc --noEmit` clean; Android JS bundle builds.
* On a real phone: install, sign-in, a push delivered to the phone through Expo and Firebase, and the live
  UI-iteration workflow.
* Not covered: automated UI tests, accessibility audit, a range of phone models.

---

## 5. Known limits and what is next

**Limits of v1**
* Android only; sideloaded APK, not on the Play Store, so users must allow unknown apps and update manually.
* The detail screens (single alert, pump, devices, notifications) use the new cards, fonts and buttons but were not
  redesigned layout by layout; the Settings tab has not had its own visual overhaul.
* Home's sample feed and example pump card are illustrative.
* Push depends on Expo's service and Firebase; the app does not yet read Expo push receipts, so a rejected push
  is not visible to the server.
* A development build and the first start are slower than a warm app; very old phones may struggle with the
  Home animation.

**Planned (not built)**
* `/api/v1/overview` (one request for the Home page), ETag caching, a `max_points` option for series.
* `/api/v1/meta` with a minimum app version, plus a contract test on the OpenAPI schema.
* Expo push receipts, per-severity channel ids in push payloads, a "send test notification" button.
* Nginx rate limit for the refresh endpoint (written, not yet installed on the server).
* Play Store release, iOS build, automated UI tests.

**Server housekeeping that affects the app**
* Rotate the previously leaked InfluxDB admin token and keep the Firebase key out of the repo.
* Install the pending nginx change with `deploy/server/install-nginx.sh`.

---

## 6. Where things live

```
mobile/
  app.json, eas.json             app identity, versions, build profiles
  google-services.json           Firebase client config (committed)
  assets/                        icons and fonts/ (Coolvetica regular, italic, condensed)
  src/app/                       screens: sign-in, (tabs)/{index,alerts,charts,more}, alert/[id], pump/[id],
                                 notifications, devices, _layout (start screen, auth gate, notification taps)
  src/lib/                       http (token refresh, offline cache), auth, push, useResource, sensors, fonts,
                                 landingData, splashState, types
  src/ui/                        brand, components, Profile, TabBar, Splash, Text, LineChart, AlertRow, theme
  src/ui/landing/                Pipeline, WaterWord, Surface, Sections, scroll helpers, shared clock
backend/app/platform_services/   auth (mobile sessions), alerts (engine), notifications (outbox, channels)
docs/mobile.md                   developer how-to
docs/deployment.md               server and worker deployment (R3 section)
```
