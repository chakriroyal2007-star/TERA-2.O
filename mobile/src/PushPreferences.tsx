import { useEffect, useState } from "react";
import { Button, Platform, Text, View } from "react-native";
import * as Notifications from "expo-notifications";
import { request } from "./api";

const endpoint = "/responder/notifications/device";
type DeviceStatus = { available: boolean; enabled: boolean };

export function PushPreferences({ token }: { token: string }) {
  const [state, setState] = useState<DeviceStatus>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  useEffect(() => {
    let active = true;
    request<DeviceStatus>(endpoint, token).then((value) => {
      if (active) setState(value);
    }).catch(() => {
      if (active) setMessage("Push preferences could not be loaded.");
    });
    return () => { active = false; };
  }, [token]);

  async function setPush(enable: boolean) {
    setBusy(true);
    setMessage("");
    try {
      let pushToken: string | null = null;
      if (enable) {
        const projectId = process.env.EXPO_PUBLIC_TERA_EXPO_PROJECT_ID?.trim();
        if (!projectId) throw new Error("This build has no Expo push project configured.");
        if (Platform.OS === "android") {
          await Notifications.setNotificationChannelAsync("tera-responder", {
            name: "TERA responder inbox", importance: Notifications.AndroidImportance.HIGH,
          });
        }
        const existing = await Notifications.getPermissionsAsync();
        const permission = existing.granted ? existing : await Notifications.requestPermissionsAsync();
        if (!permission.granted) throw new Error("Allow notifications in device settings to enable push.");
        pushToken = (await Notifications.getExpoPushTokenAsync({ projectId })).data;
      }
      const result = await request<{ enabled: boolean }>(endpoint, token, { token: pushToken });
      setState((previous) => ({ available: previous?.available ?? false, enabled: result.enabled }));
      setMessage(result.enabled ? "This device can receive responder inbox alerts." : "Responder push is off.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Push preferences could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  if (!state?.available && !state?.enabled) return message ? <Text accessibilityRole="alert">{message}</Text> : null;
  return <View>
    {state.available && <Button title={state.enabled ? "Use this device for push alerts" : "Enable push alerts"}
      disabled={busy} onPress={() => void setPush(true)} />}
    {state.enabled && <Button title="Turn off push alerts" disabled={busy} onPress={() => void setPush(false)} />}
    {!!message && <Text accessibilityLiveRegion="polite">{message}</Text>}
  </View>;
}
