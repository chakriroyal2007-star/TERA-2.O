# TERA Responder

The Expo React Native app uses the existing TERA responder accounts, assigned missions, and mission update receipts. Use a local or staging installation with synthetic incidents during development.

## Install on a phone

### Android

Open `TERA-Responder-Android.apk` shared by your project maintainer. Published builds appear in [GitHub Releases](https://github.com/chakriroyal2007-star/TERA-2.O/releases). Open the file on an Android device and follow the system's install prompt. The release includes a SHA-256 checksum for the APK.

Open **TERA Responder**, enter the HTTPS server supplied by your dispatch team, and sign in with your assigned responder account. An installed app cannot reach a backend at another computer's `localhost`. Use an authorized, reachable HTTPS environment with a responder account and synthetic incidents for the preview.

### iPhone

Install the signed build through Apple TestFlight when the project owner shares an invite. An iPhone preview requires an Apple Developer team and App Store Connect access. The maintainer can link the project to Expo from this directory, then build and submit with:

```sh
npx eas-cli@latest init
npx eas-cli@latest build --platform ios --profile testflight
npx eas-cli@latest submit --platform ios --profile testflight
```

[Expo TestFlight setup](https://docs.expo.dev/submit/testflight/)

### Web app on either phone

Open the deployed HTTPS TERA web address. In Safari on iPhone, use **Share → Add to Home Screen → Open as Web App**. On Android, use the browser’s **Install app** or **Add to Home screen** option. The web app supports public reporting and role-based portals. Native background mission GPS and native push are part of TERA Responder.

[Apple Home Screen installation instructions](https://support.apple.com/guide/iphone/open-as-web-app-iphea86e5236/27/ios/27)

### Publish a new Android preview

Run **Build TERA Responder APK** under GitHub Actions on `main`. By default the workflow builds and verifies a signed APK and leaves it in the run artifacts. This preview uses a fresh signing key, so installing a differently signed build requires uninstalling the previous preview. Choose **publish** to create a public prerelease signed by the maintained project key. Repository maintainers configure `TERA_ANDROID_KEYSTORE_B64` and `TERA_ANDROID_KEYSTORE_PASSWORD` as Actions secrets. Use a PKCS#12 signing key with alias `tera-responder` and matching store and key password. Retain the signing key for future updates.

## Run locally

1. Install Node.js 22 and the toolchain for your target platform. An iOS development build requires Xcode. Android requires the Android SDK and a device or emulator.
2. In `mobile/`, run `npm ci`.
3. Optionally copy `.env.example` to `.env` and set `EXPO_PUBLIC_TERA_API_URL` to the origin of your TERA backend. Prefer a staging HTTPS origin for a physical device. A development simulator can use `http://127.0.0.1:8000` on iOS or `http://10.0.2.2:8000` on Android when the backend is reachable.
4. Run `npm run ios` or `npm run android` to make and launch a development build. Use an assigned responder account and a current authenticator code if required.

Run `npm run typecheck` to validate TypeScript and `npm run bundle` to compile iOS and Android JavaScript bundles.

## Mission behavior

- Select an eligible vehicle from your organization, start a shift, and confirm readiness before making yourself available. Setting yourself unavailable stops eligibility for new dispatch while preserving the active assignment. An active assignment must be completed, declined where permitted, or reassigned by dispatch before ending a shift.

- Acceptance, departure, and manually confirmed scene arrival can queue on the device. The queue is scoped to the responder account and stored using the operating system's secure storage. Pending updates remain separate from the last status the server confirmed.
- The private mission inbox shows assignment, reassignment, and cancellation updates after sync. Marking a notice read leaves the mission status unchanged.
- The app retries on foreground resume, during foreground polling, and when you select **Sync now**. Conflicts are visible and can be discarded after the responder reviews the current assignment.
- The access token is held in memory and expires after 15 minutes. Sign in again to recover pending updates after a restart or expiration.
- Pickup and hospital buttons open Google Maps. GPS sharing uses a recent foreground device fix and requires explicit action. The app displays the reported accuracy after submission. Sharing location does not confirm arrival.
- Use **Dispatch support** to request backup, report a delay or breakdown, and check acknowledgement or resolution. These requests require connectivity.
- Declining, transport, handover, and completion require a server response. Completing a mission remains subject to the existing hospital handover checks.

Background GPS and push registration are opt-in. Live push requires the deployment to configure Expo and platform credentials. Native device acceptance, live delivery, and general operator messaging are still open. The responder web portal is available on the same TERA server.
