import type { ExtractedIncidentData, ReporterMeetingLocation, ReportingFor } from "../../api";

export interface ProviderHealth {
  status: "ONLINE" | "DEGRADED" | "NOT_CONFIGURED" | "OFFLINE";
  provider: string;
  message: string;
  audio_processing_ready: boolean;
  ffmpeg_available: boolean;
  supported_languages: string[];
}

export interface VoiceReporterProps {
  onIncidentSubmitted?: (result: {
    id: string;
    case_id: string;
    tracking_code: string;
    pdf_url: string;
    intake_coverage?: string | null;
    category: string;
    address: string;
    language?: string;
  }) => void;
  reportingFor?: ReportingFor;
  reporterMeetingLocation?: ReporterMeetingLocation;
  invalidMeetingLocation?: boolean;
  initialAddress?: string;
  initialLat?: string;
  initialLng?: string;
  onLocationChange?: (lat: string, lng: string, address: string) => void;
  onCoverageCategoryChange?: (category: ExtractedIncidentData["category"] | undefined) => void;
  onAssistanceCountChange?: (count: string) => void;
  onExtractionApplied?: (extraction: ExtractedIncidentData, transcript: string) => void;
}

export function detectSupportedAudioMime(): { mime: string; cleanMime: string; ext: string } {
  if (typeof window === "undefined" || !window.MediaRecorder) {
    return { mime: "audio/webm", cleanMime: "audio/webm", ext: "webm" };
  }
  const candidates = [
    { mime: "audio/webm;codecs=opus", cleanMime: "audio/webm", ext: "webm" },
    { mime: "audio/webm", cleanMime: "audio/webm", ext: "webm" },
    { mime: "audio/ogg;codecs=opus", cleanMime: "audio/ogg", ext: "ogg" },
    { mime: "audio/ogg", cleanMime: "audio/ogg", ext: "ogg" },
    { mime: "audio/mp4", cleanMime: "audio/mp4", ext: "mp4" },
    { mime: "audio/wav", cleanMime: "audio/wav", ext: "wav" },
  ];
  for (const c of candidates) {
    if (MediaRecorder.isTypeSupported(c.mime)) {
      return c;
    }
  }
  return { mime: "audio/webm", cleanMime: "audio/webm", ext: "webm" };
}

export function formatTime(secs: number): string {
  const m = Math.floor(secs / 60)
    .toString()
    .padStart(2, "0");
  const s = (secs % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}
