import * as SecureStore from "expo-secure-store";

export type Session = { user: { id: string; name: string }; access_token: string; expires_at: string };
export type Mission = {
  can_complete_without_transport?: boolean;
  id: string;
  status: string;
  case_id?: string;
  incident_category?: string;
  incident_address?: string;
  incident_nav_url?: string;
  crew_entrance?: string;
  crew_entrance_nav_url?: string;
  incident_latitude?: number | null;
  incident_longitude?: number | null;
  immediate_hazards?: string;
  casualties_count?: number | null;
  ambulance_registration?: string;
  eta_label?: string;
  hospital_destinations?: {
    referral_id: string; referral_status: string; hospital_nav_url: string | null;
    patient_name?: string | null; referral_notes?: string | null; reservation_deadline_passed?: boolean;
    hospital: { name: string; ambulance_access_instructions?: string | null; entrance_latitude?: number | null };
  }[];
};

export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message);
  }
}

const serverStorageKey = "tera.responder.server";
const storageOptions = { keychainAccessible: SecureStore.AFTER_FIRST_UNLOCK_THIS_DEVICE_ONLY };

function normalizeServer(value: string): string {
  // React Native's URL implementation does not consistently expose all URL
  // components. Accept an origin only, with any trailing slash removed.
  const parsed = /^(https?):\/\/([a-z0-9.-]+)(?::([0-9]{1,5}))?\/?$/i.exec(value.trim());
  if (!parsed) throw new Error("Enter your TERA server as an HTTPS origin without a path.");
  const [, scheme, rawHost, port] = parsed;
  const host = rawHost.toLowerCase();
  const loopback = ["localhost", "127.0.0.1", "10.0.2.2"].includes(host);
  if (port && (Number(port) < 1 || Number(port) > 65535)) throw new Error("Enter a valid server port.");
  if (scheme.toLowerCase() !== "https" && !(__DEV__ && loopback)) {
    throw new Error("Use an HTTPS TERA server.");
  }
  return new URL(`${scheme.toLowerCase()}://${host}${port ? `:${port}` : ""}`).origin;
}

export function defaultServer(): string | undefined {
  const value = process.env.EXPO_PUBLIC_TERA_API_URL?.trim();
  return value ? normalizeServer(value) : undefined;
}

export async function configuredServer(): Promise<string | undefined> {
  const saved = await SecureStore.getItemAsync(serverStorageKey, storageOptions);
  return saved ? normalizeServer(saved) : defaultServer();
}

export async function saveServer(value: string): Promise<string> {
  const origin = normalizeServer(value);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(origin + "/api/v1/ready", {
      signal: controller.signal, credentials: "omit", redirect: "error",
    });
    if (!response.ok || (await response.json()).status !== "ready") {
      throw new Error("This TERA server did not report that it is ready.");
    }
    await SecureStore.setItemAsync(serverStorageKey, origin, storageOptions);
    return origin;
  } finally {
    clearTimeout(timeout);
  }
}

export async function request<T>(
  path: string, token?: string, body?: unknown, expectedOrigin?: string,
): Promise<T> {
  const origin = await configuredServer();
  if (!origin) throw new Error("Connect to your TERA server first.");
  if (expectedOrigin && expectedOrigin !== origin) throw new Error("This mission belongs to a different TERA server.");
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(origin + "/api/v1" + path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: "Bearer " + token } : {}),
      },
      credentials: "omit",
      redirect: "error",
      signal: controller.signal,
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (response.status === 204) return undefined as T;
    const result = await response.json();
    if (!response.ok) {
      throw new ApiError(response.status, typeof result.detail === "string" ? result.detail : "TERA rejected this request.");
    }
    return result as T;
  } finally {
    clearTimeout(timeout);
  }
}
