import { QueryClient } from "@tanstack/react-query";
export const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, staleTime: 15000 } },
});
export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
export const apiUrl = (path: string) => {
  if (!path || path === "#") return "#";
  if (
    path.startsWith("http://") ||
    path.startsWith("https://") ||
    path.startsWith("data:") ||
    path.startsWith("blob:")
  )
    return path;
  const clean = path.startsWith("/api/v1") ? path : `/api/v1${path.startsWith("/") ? "" : "/"}${path}`;
  return `${API_BASE}${clean}`;
};

export function requestId(): string {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}
export function csrf() {
  return (
    document.cookie
      .split("; ")
      .find((c) => c.startsWith("tera_csrf="))
      ?.split("=")[1] || ""
  );
}
let refreshing: Promise<boolean> | null = null;
async function doRefresh(): Promise<boolean> {
  try {
    const res = await fetch(apiUrl("/auth/refresh"), {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRF-Token": csrf() },
    });
    return res.ok;
  } catch {
    return false;
  }
}

export async function api<T = any>(
  path: string,
  method = "GET",
  body?: unknown,
  retry = true,
  signal?: AbortSignal,
): Promise<T> {
  const res = await fetch(apiUrl(path), {
    method,
    signal,
    credentials: "include",
    headers: {
      ...(body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      "X-CSRF-Token": csrf(),
    },
    body:
      body === undefined
        ? undefined
        : body instanceof FormData
          ? body
          : JSON.stringify(body),
  });
  if (
    res.status === 401 &&
    retry &&
    (!path.startsWith("/auth/") || path === "/auth/me")
  ) {
    refreshing = refreshing || doRefresh().finally(() => {
      refreshing = null;
    });
    const refreshed = await refreshing;
    if (refreshed) return api<T>(path, method, body, false, signal);
  }
  if (!res.ok) {
    const data = await res
      .json()
      .catch(() => ({ detail: "Service unavailable" }));
    throw new ApiError(
      res.status,
      typeof data.detail === "string"
        ? data.detail
        : "Please check the form fields",
    );
  }
  return res.json();
}

async function sendEmergencyRequest<T>(path: string, body: unknown, timeout: number, timeoutMessage: string): Promise<T> {
  const request = new AbortController();
  const timer = setTimeout(() => request.abort(), timeout);
  try {
    return await api<T>(path, "POST", body, false, request.signal);
  } catch (error) {
    if (request.signal.aborted) {
      throw new Error(timeoutMessage);
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export function submitEmergencyReport<T>(path: "/incidents" | "/public/incidents", body: unknown): Promise<T> {
  return sendEmergencyRequest(path, body, 15_000, "TERA did not confirm receipt in time. Retry this report when connected.");
}

export function recoverEmergencyReceipt<T>(key: string): Promise<T> {
  return sendEmergencyRequest("/public/incident-receipts", { idempotency_key: key }, 10_000,
    "TERA did not confirm receipt in time. Check again when connected.");
}

export function uploadEmergencyEvidence(body: FormData): Promise<{ id: string }> {
  return sendEmergencyRequest("/public/evidence", body, 25_000, "The attachment timed out. Retry it or submit the report without it.");
}
export interface User {
  id: string;
  email: string;
  name: string;
  role: string;
  organization_id: string | null;
  hospital_id?: string | null;
  hospital_name?: string | null;
  mfa_enabled: boolean;
}
export interface ReporterMeetingLocation {
  entrance?: string | null;
  entrance_latitude?: number | null;
  entrance_longitude?: number | null;
  landmark: string;
  latitude: number | null;
  longitude: number | null;
}

export type ReportingFor = "self" | "nearby" | "elsewhere";

export interface EmergencyContact {
  name: string;
  phone: string;
  relationship: string;
}
export interface IncidentContactShare {
  contacts: EmergencyContact[];
  shared_at: string;
}

export interface DispatchTrackingUpdate {
  id: string;
  message: string;
  created_at: string;
}

export interface ExternalResponse {
  request_id: string;
  state: "requested" | "accepted" | "declined" | "cancelled" | "completed";
  provider: string;
  channel: "phone" | "radio" | "partner_console";
  note: string;
  confirmation: string | null;
  version: number;
  updated_at: string;
}

export interface DispatchOwnership {
  external_response?: ExternalResponse | null;
  can_close_external_only?: boolean;
  owner: { id: string; name: string } | null;
  owner_since: string | null;
  handoff_recipient: { id: string; name: string } | null;
  handoff_since: string | null;
  handoff_candidates: { id: string; name: string }[];
}

export interface Incident {
  dispatch_ownership?: DispatchOwnership | null;
  organization_id?: string | null;
  tracking_updates?: DispatchTrackingUpdate[];
  reporting_for?: ReportingFor | null;
  intake_coverage?: "covered" | "outside" | "location_unknown" | null;
  id: string;
  case_id?: string;
  hospital_id?: string | null;
  hospital_name?: string | null;
  category: string;
  description: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  status: string;
  priority: string;
  priority_score?: number | null;
  priority_breakdown?: any;
  detected_language?: string;
  english_translation?: string;
  casualties_count?: number | null;
  injuries_description?: string;
  vehicles_involved?: string;
  immediate_hazards?: string;
  requested_assistance?: string;
  citizen_contact?: string | null;
  pdf_path?: string;
  created_at: string;
  events?: any[];
  reports?: any[];
  shared_emergency_contacts?: IncidentContactShare | null;
  reporter_meeting_location?: (ReporterMeetingLocation & { created_at: string }) | null;
  dispatch_history?: {
    id: string;
    registration: string;
    status: string;
    dispatched_at: string;
    cancelled_at: string | null;
    cancel_reason: string | null;
  }[];
  active_missions?: Mission[];
  mission?: Mission | null;
  referral?: {
    id: string;
    hospital_name?: string | null;
    hospital_address?: string | null;
    hospital_phone?: string | null;
    hospital_type?: string | null;
    hospital_latitude?: number | null;
    hospital_longitude?: number | null;
    status: string;
    eta_minutes?: number | null;
    decision_eta_seconds?: number | null;
    decision_distance_meters?: number | null;
    decision_route_polyline?: [number, number][];
    eta_label?: string | null;
  } | null;
}
export interface VoiceRecordingData {
  id: string;
  duration: number;
  mime_type: string;
  file_size: number;
  checksum: string;
  created_at: string;
  audio_url: string;
}
export interface TranscriptRevision {
  revision: number;
  created_at: string;
  previous_text: string;
  corrected_text: string;
  source: "review" | "submission";
}

export interface VoiceTranscriptData {
  correction_history?: TranscriptRevision[];
  original: string;
  corrected: string | null;
  language: string;
  confidence: number | null;
  provider: string;
}
export interface ExtractedIncidentData {
  title?: string;
  category: "medical" | "road_collision" | "fire" | "disaster" | "other";
  description: string;
  location_text: string;
  landmark?: string;
  affected_people?: number | string | null;
  total_people?: number | null;
  safe_people?: number | null;
  safe_count_to_confirm?: number | null;
  injured_people?: number | null;
  assistance_needed?: number | null;
  missing_people?: number | null;
  unknown_condition_people?: number | null;
  counts_unclear?: boolean;
  guidance_topic?: string;
  patient_group?: string;
  follow_up_questions?: string[];
  priority_reasons?: string[];
  extraction_status?: string;
  conversation?: {speaker: string; content: string}[];
  injuries?: string;
  severity: "low" | "medium" | "high" | "critical";
  vehicles?: string;
  immediate_hazards?: string;
  required_resources: string[];
  requested_assistance?: string[];
  detected_language?: string;
  english_translation?: string;
  immediate_safety_concerns?: string;
  reporter_contact?: string;
}
export interface IncidentVoiceDetails {
  has_voice: boolean;
  guided_intake?: {
    source: "typed" | "browser_speech"; text: string;
    total_people?: number | null; safe_people?: number | null; assistance_needed?: number | null;
  };
  recording?: VoiceRecordingData;
  transcript?: VoiceTranscriptData;
  extraction?: ExtractedIncidentData;
  user_confirmed?: boolean;
}
export interface MissionHospital {
  id: string;
  name: string;
  hospital_type?: string;
  address?: string;
  city?: string;
  emergency_phone?: string;
  latitude?: number | null;
  longitude?: number | null;
  operating_status?: string;
  department_name?: string;
  entrance_latitude?: number | null;
  entrance_longitude?: number | null;
  ambulance_access_instructions?: string | null;
}

export interface MissionDestination {
  referral_id: string;
  patient_id: string | null;
  patient_name?: string | null;
  referral_notes?: string | null;
  reservation_deadline_passed?: boolean;
  referral_status: string;
  hospital_nav_url: string | null;
  hospital: MissionHospital;
}

export interface Mission {
  can_complete_without_transport?: boolean;
  hospital_destinations?: MissionDestination[];
  id: string;
  incident_id: string;
  ambulance_id: string;
  responder_id: string;
  status: string;
  latitude: number | null;
  longitude: number | null;
  location_at: string | null;
  gps_status?: "unavailable" | "stale" | "recent";
  created_at?: string;
  // Enriched incident details
  case_id?: string;
  incident_category?: string;
  incident_priority?: string;
  incident_description?: string;
  incident_address?: string;
  incident_latitude?: number | null;
  incident_longitude?: number | null;
  incident_status?: string;
  caller_name?: string;
  caller_phone?: string;
  citizen_contact?: string;
  casualties_count?: number;
  injuries_description?: string;
  immediate_hazards?: string;
  ambulance_registration?: string;
  driver_name?: string | null;
  driver_phone?: string | null;
  vehicle_type?: string | null;
  responder_name?: string;
  responder_email?: string;
  responder_phone?: string | null;
  // Hospital and routing details
  hospital?: MissionHospital | null;
  hospital_nav_url?: string | null;
  incident_nav_url?: string | null;
  crew_entrance?: string;
  crew_entrance_nav_url?: string;
  referral_id?: string | null;
  referral_status?: string | null;
  referral_priority?: string | null;
  referral_eta_minutes?: number | null;
  referral_notes?: string | null;
  decision_eta_seconds?: number | null;
  decision_distance_meters?: number | null;
  decision_route_polyline?: [number, number][];
  decision_routing_provider?: string | null;
  dispatched_at?: string | null;
  arrived_at?: string | null;
  eta_label?: string | null;
}
export const label = (s: string | null | undefined) =>
  s ? String(s).replaceAll("_", " ").replaceAll(".", " · ") : "—";

export const date = (s: string | null | undefined) => {
  if (!s) return "—";
  try {
    let str = String(s).trim();
    if (str.includes(" ") && !str.includes("T")) {
      str = str.replace(" ", "T");
    }
    // If no timezone offset is present, treat as UTC because all backend records are stored in UTC
    if (!str.endsWith("Z") && !/[+-]\d{2}(:\d{2})?$/.test(str)) {
      str = str + "Z";
    }
    const d = new Date(str);
    if (isNaN(d.getTime())) return String(s);
    return d.toLocaleString(undefined, {
      dateStyle: "medium",
      timeStyle: "short",
    });
  } catch {
    return String(s);
  }
};

export const timeAgo = (s: string | null | undefined) => {
  if (!s) return "";
  try {
    let str = String(s).trim();
    if (str.includes(" ") && !str.includes("T")) str = str.replace(" ", "T");
    if (!str.endsWith("Z") && !/[+-]\d{2}(:\d{2})?$/.test(str)) str = str + "Z";
    const d = new Date(str);
    const diffSec = Math.floor((Date.now() - d.getTime()) / 1000);
    if (diffSec < 60) return "Just now";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    return "";
  } catch {
    return "";
  }
};

// Resource selectors load paginated registries rather than silently truncating them.
export async function apiList<T>(path: string): Promise<T[]> {
  const result: T[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await api<T[]>(
      path + (path.includes("?") ? "&" : "?") + "limit=100&offset=" + offset,
    );
    if (!Array.isArray(page)) throw new Error("Invalid resource list response");
    result.push(...page);
    if (page.length < 100) return result;
  }
}

export async function apiCollection<T>(
  path: string,
): Promise<{ items: T[]; total: number }> {
  const items: T[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await api<{ items: T[]; total: number }>(
      path + (path.includes("?") ? "&" : "?") + "limit=100&offset=" + offset,
    );
    items.push(...page.items);
    if (items.length >= page.total || page.items.length < 100)
      return { items, total: page.total };
  }
}
