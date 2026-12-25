import * as Location from "expo-location";
import * as SecureStore from "expo-secure-store";
import * as TaskManager from "expo-task-manager";
import { ApiError, configuredServer, request, type Session } from "./api";

const taskName = "tera-mission-location";
const grantKey = "tera.mission-location-grant";
const storageOptions = { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY };
type Grant = { missionId: string; accessToken: string; expiresAt: string; origin: string };

async function readGrant(): Promise<Grant | null> {
  const value = await SecureStore.getItemAsync(grantKey, storageOptions);
  if (!value) return null;
  const grant: Grant = JSON.parse(value);
  return grant.origin && Date.parse(grant.expiresAt) > Date.now() ? grant : null;
}

export async function stopBackgroundLocation(): Promise<void> {
  await SecureStore.deleteItemAsync(grantKey, storageOptions);
  if (await Location.hasStartedLocationUpdatesAsync(taskName)) {
    await Location.stopLocationUpdatesAsync(taskName);
  }
}

export async function backgroundMission(): Promise<string | null> {
  const grant = await readGrant();
  return grant && await Location.hasStartedLocationUpdatesAsync(taskName) ? grant.missionId : null;
}

export async function startBackgroundLocation(missionId: string, session: Session): Promise<void> {
  if (!await TaskManager.isAvailableAsync()) throw new Error("Background location requires a TERA development or release build.");
  if (Date.parse(session.expires_at) <= Date.now()) throw new Error("Sign in again to share location.");
  const foreground = await Location.requestForegroundPermissionsAsync();
  if (!foreground.granted) throw new Error("Allow location access before starting mission sharing.");
  const background = await Location.requestBackgroundPermissionsAsync();
  if (!background.granted) throw new Error("Allow background location to share during this mission.");
  const origin = await configuredServer();
  if (!origin) throw new Error("Connect to your TERA server first.");
  await stopBackgroundLocation();
  await SecureStore.setItemAsync(grantKey, JSON.stringify({
    missionId, accessToken: session.access_token, expiresAt: session.expires_at, origin,
  } satisfies Grant), storageOptions);
  try {
    await Location.startLocationUpdatesAsync(taskName, {
      accuracy: Location.Accuracy.High,
      distanceInterval: 25,
      timeInterval: 10000,
      pausesUpdatesAutomatically: false,
      showsBackgroundLocationIndicator: true,
      foregroundService: {
        notificationTitle: "TERA mission location sharing",
        notificationBody: "Open TERA to stop sharing your position.",
        killServiceOnDestroy: true,
      },
    });
  } catch (error) {
    await stopBackgroundLocation();
    throw error;
  }
}

let sending = false;
TaskManager.defineTask<{ locations: Location.LocationObject[] }>(taskName, async ({ data, error }) => {
  if (error || !data?.locations.length || sending) return;
  sending = true;
  try {
    const grant = await readGrant();
    if (!grant) {
      await stopBackgroundLocation();
      return;
    }
    const latest = data.locations.reduce((a, b) => a.timestamp > b.timestamp ? a : b);
    if (Math.abs(Date.now() - latest.timestamp) > 30000) return;
    const { latitude, longitude, accuracy, heading, speed } = latest.coords;
    await request(`/missions/${grant.missionId}/telemetry`, grant.accessToken, {
      latitude, longitude, accuracy, consent: true,
      heading: heading !== null && heading >= 0 ? heading : null,
      speed: speed !== null && speed >= 0 ? speed : null,
    }, grant.origin);
  } catch (failure) {
    if (failure instanceof ApiError && [401, 403, 404, 409].includes(failure.status)) {
      await stopBackgroundLocation();
    }
    // Skip failed fixes. Sending stale locations after reconnection could mislead dispatch.
  } finally {
    sending = false;
  }
});
