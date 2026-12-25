export type Session = { user: { id: string; name: string }; access_token: string; expires_at: string };
export type Mission = {
  can_complete_without_transport?: boolean;
  id: string;
  status: string;
  case_id?: string;
  incident_category?: string;
  incident_address?: string;
  incident_nav_url?: string;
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

export async function request<T>(path: string, token?: string, body?: unknown): Promise<T> {
  const configured = process.env.EXPO_PUBLIC_TERA_API_URL?.trim();
  if (!configured) throw new Error("Set EXPO_PUBLIC_TERA_API_URL before starting the app.");
  const base = new URL(configured);
  const developmentLoopback = __DEV__ && ["localhost", "127.0.0.1", "10.0.2.2"].includes(base.hostname);
  if (base.protocol !== "https:" && !(developmentLoopback && base.protocol === "http:")) {
    throw new Error("Use an HTTPS TERA server.");
  }
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(base.origin + "/api/v1" + path, {
      method: body === undefined ? "GET" : "POST",
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: "Bearer " + token } : {}),
      },
      credentials: "omit",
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
