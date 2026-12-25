# TERA Responder

The Expo React Native app uses the existing TERA responder accounts, assigned missions, and mission update receipts. Use a local or staging installation with synthetic incidents during development.

## Run locally

1. Install Node.js 22 and the toolchain for your target platform. An iOS development build requires Xcode. Android requires the Android SDK and a device or emulator.
2. In `mobile/`, run `npm ci`.
3. Copy `.env.example` to `.env` and set `EXPO_PUBLIC_TERA_API_URL` to the origin of your TERA backend. Prefer a staging HTTPS origin for a physical device. A development simulator can use `http://127.0.0.1:8000` on iOS or `http://10.0.2.2:8000` on Android when the backend is reachable.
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

Background GPS, push notifications, general operator messaging and remaining exceptional-state workflows, and a complete native device acceptance run remain open. The [responder web portal](http://127.0.0.1:5173/app/missions) remains available in the local preview.
