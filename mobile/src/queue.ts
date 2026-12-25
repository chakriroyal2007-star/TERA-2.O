import * as SecureStore from "expo-secure-store";
import { CryptoDigestAlgorithm, digestStringAsync, randomUUID } from "expo-crypto";
import { configuredServer, defaultServer } from "./api";

export const nextOfflineStatus: Record<string, string> = {
  assigned: "acknowledged",
  acknowledged: "en_route",
  en_route: "on_scene",
};

export type QueuedProgress = {
  mission_id: string;
  expected_status: string;
  status: string;
  client_update_id: string;
  conflict?: boolean;
};

async function key(userId: string) {
  const origin = await configuredServer();
  if (!origin) throw new Error("Connect to your TERA server first.");
  const legacy = "tera.responder.queue." + userId;
  if (origin === defaultServer()) return legacy;
  return legacy + "." + await digestStringAsync(CryptoDigestAlgorithm.SHA256, origin);
}

export async function readQueue(userId: string): Promise<QueuedProgress[]> {
  const value = await SecureStore.getItemAsync(await key(userId));
  return value ? JSON.parse(value) as QueuedProgress[] : [];
}

export async function saveQueue(userId: string, queue: QueuedProgress[]) {
  if (!queue.length) await SecureStore.deleteItemAsync(await key(userId));
  else await SecureStore.setItemAsync(await key(userId), JSON.stringify(queue));
}

export function createQueuedProgress(missionId: string, current: string): QueuedProgress {
  return {
    mission_id: missionId,
    expected_status: current,
    status: nextOfflineStatus[current],
    client_update_id: randomUUID(),
  };
}
