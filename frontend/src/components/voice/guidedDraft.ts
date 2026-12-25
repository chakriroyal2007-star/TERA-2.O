import { z } from "zod";
import type { ExtractedIncidentData } from "../../api";

const key = "tera-guided-report-draft";
const maxAgeMs = 2 * 60 * 60 * 1000;
const location = z.object({
  address: z.string().max(500),
  latitude: z.string().max(30),
  longitude: z.string().max(30),
});
const reportingFor = z.enum(["self", "nearby", "elsewhere"]).optional();
const draftSchema = z.discriminatedUnion("stage", [
  z.object({ stage: z.literal("typing"), text: z.string().max(5000), location, reportingFor }),
  z.object({
    stage: z.literal("review"),
    source: z.enum(["typed", "browser_speech"]),
    original: z.string().max(10000),
    transcript: z.string().max(10000),
    description: z.string().max(10000),
    language: z.string().max(10),
    category: z.enum(["medical", "road_collision", "fire", "disaster", "other"]),
    severity: z.enum(["low", "medium", "high", "critical"]),
    confirmedSeverity: z.boolean(),
    affectedPeople: z.string().max(10),
    injuries: z.string().max(10000),
    vehicles: z.string().max(10000),
    hazards: z.string().max(10000),
    resources: z.array(z.string().max(500)).max(50),
    extraction: z.custom<ExtractedIncidentData>((value) =>
      typeof value === "object" && value !== null && "category" in value &&
      "description" in value && typeof value.description === "string",
    ).nullable(),
    idempotencyKey: z.uuid(),
    location,
    reportingFor,
  }),
]);
const envelope = z.object({ savedAt: z.number(), draft: draftSchema });
export type GuidedDraft = z.infer<typeof draftSchema>;

export function clearGuidedDraft() {
  try {
    sessionStorage.removeItem(key);
  } catch {
    // Browsers can disable storage. The current form still works.
  }
}

export function loadGuidedDraft(): GuidedDraft | null {
  try {
    const payload = envelope.safeParse(JSON.parse(sessionStorage.getItem(key) ?? "null"));
    const current = Date.now();
    if (!payload.success || payload.data.savedAt > current || current - payload.data.savedAt >= maxAgeMs) {
      clearGuidedDraft();
      return null;
    }
    return payload.data.draft;
  } catch {
    clearGuidedDraft();
    return null;
  }
}

export function saveGuidedDraft(draft: GuidedDraft) {
  try {
    const previous = loadGuidedDraft();
    if (previous && JSON.stringify(previous) === JSON.stringify(draft)) return;
    sessionStorage.setItem(key, JSON.stringify({ savedAt: Date.now(), draft }));
  } catch {
    // Browsers can reject a write. Keep the current form usable.
  }
}
