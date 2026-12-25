import * as SecureStore from "expo-secure-store";
import { randomUUID } from "expo-crypto";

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

function key(userId: string) {
  return "tera.responder.queue." + userId;
}

export async function readQueue(userId: string): Promise<QueuedProgress[]> {
  const value = await SecureStore.getItemAsync(key(userId));
  return value ? JSON.parse(value) as QueuedProgress[] : [];
}

export async function saveQueue(userId: string, queue: QueuedProgress[]) {
  if (!queue.length) await SecureStore.deleteItemAsync(key(userId));
  else await SecureStore.setItemAsync(key(userId), JSON.stringify(queue));
}

export function createQueuedProgress(missionId: string, current: string): QueuedProgress {
  return {
    mission_id: missionId,
    expected_status: current,
    status: nextOfflineStatus[current],
    client_update_id: randomUUID(),
  };
}
