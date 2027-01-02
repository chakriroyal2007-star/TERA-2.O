import { GuestCases, SaveGuestCase } from "./GuestCases";
import { TrackingSummaryVerification } from "./TrackingSummaryVerification";
import { PublishedTrackingUpdates } from "./DispatchTrackingUpdates";
import { PrivateTrackingAccess, TrackingRecoveryPanel, TrackingShareControls } from "./TrackingShare";
import { ReportingForField } from "./components/ReportingForField";
import { useState, useEffect, useRef } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import {
  ArrowUpRight,
  MapPin,
  ShieldCheck,
  Radio,
  Activity,
  HeartPulse,
  Truck,
  ChartNoAxesCombined,
  Users,
  LocateFixed,
  CheckCircle2,
  ArrowRight,
  Flame,
  AlertTriangle,
  ShieldAlert,
  Download,
  Upload,
  X,
  FileText,
  Navigation,
  Database,
  User,
  Phone,
} from "lucide-react";
import { api, apiUrl, date, label, requestId, submitEmergencyReport, uploadEmergencyEvidence, type ReporterMeetingLocation, type ReportingFor } from "./api";
import {
  PageHead,
  ErrorBox,
  Badge,
  Panel,
  DataForm,
  Loading,
} from "./components";
import { Map } from "./Map";
import { VoiceReporter } from "./VoiceRecorder";
import { loadGuidedDraft } from "./components/voice/guidedDraft";
import { EmergencyCompanion } from "./EmergencyCompanion";
import { acceptsPublicReports, IntakeFields, IntakeNotice, usePublicIntake } from "./PublicIntake";
import { LANGUAGES, SupportedLanguage, getPreferredLanguage, setPreferredLanguage, t } from "./i18n";

export function useLanguage() {
  const [lang, setLang] = useState<SupportedLanguage>(getPreferredLanguage());
  useEffect(() => {
    const handler = (e: any) => setLang(e.detail || getPreferredLanguage());
    window.addEventListener("tera:lang", handler);
    return () => window.removeEventListener("tera:lang", handler);
  }, []);
  const changeLang = (newLang: SupportedLanguage) => {
    setPreferredLanguage(newLang);
    setLang(newLang);
    window.dispatchEvent(new CustomEvent("tera:lang", { detail: newLang }));
  };
  return { lang, changeLang, t: (k: string) => t(k, lang) };
}

export function Brand() {
  return (
    <Link to="/" className="brand">
      <span className="brand-mark">
        <Activity size={22} />
      </span>
      <span>
        tera<span className="brand-dot">.</span>
      </span>
    </Link>
  );
}

export function PublicNav() {
  const { lang, changeLang, t } = useLanguage();
  return (
    <nav className="public-nav" aria-label="Public navigation">
      <Brand />
      <div style={{ display: "flex", alignItems: "center", gap: "1rem", flexWrap: "wrap" }}>
        <Link to="/report">{t("reportEmergency")}</Link>
        <Link to="/track">{t("trackReport")}</Link>
        <Link to="/awareness">Awareness</Link>
        <Link to="/game-studio">Game Studio</Link>
        <Link to="/hazards">Road hazards</Link>
        <Link to="/safety">Women’s Safety</Link>
        {import.meta.env.VITE_DEMO_MODE === "true" && (<Link
          to="/dbms"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "0.4rem",
            fontWeight: 700,
            color: "#34d399",
            background: "rgba(16, 185, 129, 0.14)",
            border: "1px solid rgba(16, 185, 129, 0.35)",
            padding: "0.35rem 0.85rem",
            borderRadius: "9999px",
            textDecoration: "none",
            boxShadow: "0 0 10px rgba(16, 185, 129, 0.15)",
          }}
        >
          <Database size={15} /> {t("dbmsStudio")}
        </Link>)}
        <select
          value={lang}
          onChange={(e) => changeLang(e.target.value as SupportedLanguage)}
          aria-label="Language selector"
          style={{
            width: "auto",
            maxWidth: "100%",
            background: "var(--surface, #1e293b)",
            border: "1px solid var(--border, #334155)",
            color: "var(--foreground, #f8fafc)",
            borderRadius: "6px",
            padding: "0.3rem 0.6rem",
            fontSize: "0.82rem",
            fontWeight: 600,
            cursor: "pointer",
          }}
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.flag} {l.nativeName} ({l.name})
            </option>
          ))}
        </select>
        <Link className="secondary" to="/login">
          {t("teamSignIn")} <ArrowUpRight size={16} />
        </Link>
      </div>
    </nav>
  );
}

export function PublicInformationLinks() {
  return (
    <nav aria-label="TERA information" style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
      <Link to="/how-it-works">How it works</Link>
      <Link to="/saathi">TERA Saathi</Link>
      <Link to="/partners">Partners</Link>
      <Link to="/support">Support</Link>
      <Link to="/privacy">Privacy</Link>
      <Link to="/terms">Pilot terms</Link>
    </nav>
  );
}

export function Landing() {
  const intake = usePublicIntake();
  const categories = [
    {
      id: "medical",
      name: "Medical Emergency",
      desc: "Cardiac arrest, severe trauma, unconsciousness, stroke",
      icon: HeartPulse,
      color: "#ef4444",
    },
    {
      id: "road_collision",
      name: "Road Collision",
      desc: "Vehicle crashes, pile-ups, pedestrian collisions, trapped victims",
      icon: Truck,
      color: "#f97316",
    },
    {
      id: "fire",
      name: "Fire Outbreak",
      desc: "Structure fires, industrial blaze, chemical fire, smoke inhalation",
      icon: Flame,
      color: "#eab308",
    },
    {
      id: "disaster",
      name: "Structural Collapse / Disaster",
      desc: "Building collapse, floods, earthquakes, landslides, storm impact",
      icon: AlertTriangle,
      color: "#8b5cf6",
    },
    {
      id: "hazardous",
      name: "Hazardous Condition",
      desc: "Gas leaks, downed power lines, toxic spills, structural risks",
      icon: ShieldAlert,
      color: "#06b6d4",
    },
    {
      id: "other",
      name: "Other Emergency",
      desc: "Public safety hazards, missing persons, water emergencies",
      icon: Activity,
      color: "#10b981",
    },
  ];

  const roles = [
    {
      icon: Radio,
      name: "Control Operators",
      roleKey: "Operator",
      text: "Verify voice and text reports. Coordinate resources. Monitor dispatches.",
    },
    {
      icon: HeartPulse,
      name: "Hospital Coordinators",
      roleKey: "Hospital",
      text: "Keep department bed capacities current and prepare for incoming arrivals.",
    },
    {
      icon: Truck,
      name: "Field Responders",
      roleKey: "Responder",
      text: "Receive mission assignments, update en-route status, and complete handovers.",
    },
    {
      icon: ChartNoAxesCombined,
      name: "Operational Analysts",
      roleKey: "Analyst",
      text: "Audit response times, verify dispatch SLAs, and inspect performance trends.",
    },
    {
      icon: Users,
      name: "System Administrators",
      roleKey: "Admin",
      text: "Manage team credentials, hospital facilities, ambulances, and RBAC policies.",
    },
  ];

  return (
    <>
      <PublicNav />
      <main className="landing">
        <section className="hero">
          <div className="hero-copy">
            <div className="eyebrow light">
              <span className="tiny-line" /> Temporal Emergency Resource Allocation & Coordination Platform
            </div>
            <h1>
              Every second
              <br />
              needs a <em>response.</em>
            </h1>
            <p>
              From citizen voice report to hospital handover. TERA unites public callers,
              dispatch operators, rescue units, and emergency departments into one coordinated workflow.
            </p>
            <div className="hero-actions">
              {intake !== "workflow_demo" && <a className="primary bright" href="tel:112">Call 112</a>}
              <Link className="secondary" to="/report">
                {intake === "open" || intake === "workflow_demo" ? "Start emergency report" : "Open report form"} <ArrowUpRight size={19} />
              </Link>
              {(intake === "open" || intake === "workflow_demo") &&
                <Link className="text-link" to="/report/sos">Quick SOS</Link>}
              <Link className="text-link" to="/track">
                Track a Report <ArrowRight size={17} />
              </Link>
              {import.meta.env.VITE_DEMO_MODE === "true" && (<Link
                to="/dbms"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  padding: "0.65rem 1.25rem",
                  background: "rgba(16, 185, 129, 0.15)",
                  border: "1px solid rgba(16, 185, 129, 0.4)",
                  borderRadius: "8px",
                  color: "#34d399",
                  fontWeight: 700,
                  fontSize: "0.95rem",
                  textDecoration: "none",
                  transition: "all 0.2s ease",
                  boxShadow: "0 0 15px rgba(16, 185, 129, 0.15)",
                }}
              >
                <Database size={18} /> DBMS Studio ⚡
              </Link>)}
            </div>
            <div className="hero-note">
              {intake === "open" ? <><ShieldCheck size={17} /> TERA accepts reports in participating service areas. Dispatch requires operator confirmation.</>
                : <IntakeNotice state={intake} />}
            </div>
          </div>
          <div
            className="hero-visual"
            aria-label="Emergency coordination lifecycle"
          >
            <div className="orbit orbit-one" />
            <div className="orbit orbit-two" />
            <div className="orbit orbit-three" />
            <div className="visual-core">
              <Activity size={42} />
              <span>TERA</span>
              <small>LIVE RESPONSE</small>
            </div>
            <div className="orbit-card card-report">
              <span>01</span>
              <MapPin />
              <div>
                Report<small>Multilingual Voice & GPS</small>
              </div>
            </div>
            <div className="orbit-card card-dispatch">
              <span>02</span>
              <Radio />
              <div>
                Coordinate<small>Operator Dispatch Desk</small>
              </div>
            </div>
            <div className="orbit-card card-care">
              <span>03</span>
              <HeartPulse />
              <div>
                Care<small>Hospital Bed Handover</small>
              </div>
            </div>
          </div>
        </section>

        {/* 6 Supported Emergency Categories */}
        <section className="how" style={{ paddingTop: "2rem" }}>
          <div>
            <div className="eyebrow">Public Safety Dispatch</div>
            <h2>Supported Emergency Categories</h2>
          </div>
          <p>
            Citizens can report any critical situation using voice or the manual form.
            AI automatically extracts casualty numbers, location landmarks, and requested resources.
          </p>
        </section>

        <section
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
            gap: "1.25rem",
            maxWidth: "1200px",
            margin: "0 auto 3rem auto",
            padding: "0 1.5rem",
          }}
        >
          {categories.map((c) => (
            <Link
              to="/report"
              key={c.id}
              style={{
                background: "rgba(15, 23, 42, 0.75)",
                border: "1px solid rgba(51, 65, 85, 0.8)",
                borderRadius: "12px",
                padding: "1.5rem",
                color: "#f8fafc",
                textDecoration: "none",
                display: "flex",
                flexDirection: "column",
                gap: "0.75rem",
                transition: "all 0.2s ease",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = c.color;
                e.currentTarget.style.transform = "translateY(-3px)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = "rgba(51, 65, 85, 0.8)";
                e.currentTarget.style.transform = "translateY(0)";
              }}
            >
              <div
                style={{
                  width: "42px",
                  height: "42px",
                  borderRadius: "8px",
                  background: `${c.color}20`,
                  color: c.color,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <c.icon size={22} />
              </div>
              <h3 style={{ margin: 0, fontSize: "1.1rem" }}>{c.name}</h3>
              <p style={{ margin: 0, fontSize: "0.875rem", color: "#94a3b8", lineHeight: 1.5 }}>
                {c.desc}
              </p>
              <div style={{ marginTop: "auto", display: "flex", alignItems: "center", gap: "0.25rem", color: c.color, fontSize: "0.85rem", fontWeight: 600 }}>
                Report this emergency <ArrowUpRight size={14} />
              </div>
            </Link>
          ))}
        </section>

        {/* Operational Staff Access Distinction */}
        <section className="how">
          <div>
            <div className="eyebrow">Authorized Operations</div>
            <h2>Operational Access & Role Workflows</h2>
          </div>
          <p>
            Emergency responders, hospital triage coordinators, and dispatch operators require authenticated credentials to access live operational tools.
          </p>
        </section>

        <section className="role-grid">
          {roles.map((r) => (
            <Link
              className="role-card"
              key={r.name}
              to={`/login?role=${r.roleKey.toLowerCase()}`}
              style={{ cursor: "pointer", position: "relative" }}
            >
              <r.icon />
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <h3>{r.name}</h3>
                <span style={{ fontSize: "0.72rem", background: "rgba(16, 185, 129, 0.15)", color: "#10b981", padding: "2px 6px", borderRadius: "4px", fontWeight: 700 }}>
                  Sign in as {r.roleKey}
                </span>
              </div>
              <p>{r.text}</p>
              <ArrowUpRight className="role-arrow" size={18} />
            </Link>
          ))}
        </section>

        <div className="deployment-note">
          TERA records submitted reports for operator review. Dispatch depends on staffed coverage and operator confirmation.
        </div>
      </main>
      <footer>
        <Brand />
        <div style={{ display: "flex", flexDirection: "column", gap: "4px", fontSize: "0.78rem", color: "var(--muted)", maxWidth: "600px" }}>
          <span>Temporal Emergency Resource Allocation & Coordination (TERA)</span>
          <span style={{ fontSize: "0.74rem" }}>
            For immediate emergency assistance in India, <a href="tel:112">call 112</a>.
          </span>
        </div>
        <PublicInformationLinks />
      </footer>
    </>
  );
}

const reportSchema = z
  .object({
    category: z.enum([
      "medical",
      "road_collision",
      "fire",
      "disaster",
      "other",
    ]),
    description: z
      .string()
      .min(10, "Describe the situation in at least 10 characters")
      .max(5000),
    address: z.string().min(3, "Enter a location or landmark").max(240),
    building_access: z.string().max(100).optional(),
    pickup_access: z.string().max(100).optional(),
    latitude: z.union([
      z.literal(""),
      z.coerce.number<string | number>().min(-90).max(90),
    ]),
    longitude: z.union([
      z.literal(""),
      z.coerce.number<string | number>().min(-180).max(180),
    ]),
    casualties_count: z.union([z.literal(""), z.coerce.number().int().min(0).max(100000)]).optional(),
    severity: z.enum(["low", "medium", "high", "critical"]).optional(),
    reporter_name: z.string().max(100).optional(),
    reporter_phone: z.string().max(30).optional(),
  })
  .refine((v) => (v.latitude === "") === (v.longitude === ""), {
    message: "Enter both coordinates",
    path: ["longitude"],
  });

type ReportValues = z.infer<typeof reportSchema>;

async function reverseGeocode(lat: number, lng: number): Promise<string> {
  try {
    const res = await fetch(
      `https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}&zoom=18&addressdetails=1`,
      { headers: { "Accept-Language": "en" } }
    );
    if (res.ok) {
      const data = await res.json();
      if (data.display_name) {
        const parts = data.display_name.split(", ");
        return parts.slice(0, 3).join(", ");
      }
    }
  } catch {
    // ignore
  }
  return `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
}

export function ReportPage({ initialMode }: { initialMode?: "text" | "voice" } = {}) {
  const nav = useNavigate();
  const intake = usePublicIntake();
  const intakeOpen = acceptsPublicReports(intake);
  const submissionKey = useRef<string | null>(null);
  const [reportMode, setReportMode] = useState<"voice" | "text">(() => initialMode ?? (loadGuidedDraft() ? "voice" : "text"));
  const [reportingFor, setReportingFor] = useState<ReportingFor | undefined>(() =>
    initialMode === "text" ? undefined : loadGuidedDraft()?.reportingFor,
  );
  const [geoWarning, setGeoWarning] = useState<string>("");
  const [geoBusy, setGeoBusy] = useState(false);
  const [gpsCandidate, setGpsCandidate] = useState<GeolocationCoordinates | null>(null);
  const [pinAccuracy, setPinAccuracy] = useState<number | null>(null);
  const [meetingLandmark, setMeetingLandmark] = useState("");
  const [meetingGps, setMeetingGps] = useState<GeolocationCoordinates | null>(null);
  const trimmedLandmark = meetingLandmark.trim();
  const [crewEntrance, setCrewEntrance] = useState("");
  const invalidMeetingLocation = !crewEntrance && !meetingGps && trimmedLandmark.length > 0 && trimmedLandmark.length < 3;
  const reporterMeetingLocation: ReporterMeetingLocation | undefined = crewEntrance || meetingGps || trimmedLandmark.length >= 3
    ? { landmark: trimmedLandmark, latitude: meetingGps?.latitude ?? null, longitude: meetingGps?.longitude ?? null, entrance: crewEntrance || undefined }
    : undefined;
  const [address, setAddress] = useState("");
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [evidenceList, setEvidenceList] = useState<{ id: string; name: string; previewUrl: string }[]>([]);
  const [evidenceBusy, setEvidenceBusy] = useState(false);
  const [evidenceError, setEvidenceError] = useState("");

  const campusAccess = useQuery({
    queryKey: ["campus-access"],
    queryFn: () => api<{
      name: string;
      ambulance_entrance: string;
      latitude: number;
      longitude: number;
    }[]>("/public/campus-access"),
  });

  // Post-submission state
  const [submittedIncident, setSubmittedIncident] = useState<{
    id: string;
    case_id: string;
    tracking_code: string;
    pdf_url: string;
    category: string;
    address: string;
    language?: string;
    intake_coverage?: string | null;
  } | null>(null);

  const [companionOpen, setCompanionOpen] = useState(false);

  const form = useForm<z.input<typeof reportSchema>, unknown, ReportValues>({
    resolver: zodResolver(reportSchema),
    defaultValues: {
      category: "medical",
      description: "",
      address: "",
      latitude: "",
      longitude: "",
      reporter_name: "",
      reporter_phone: "",
    },
  });

  const [voiceCoverageCategory, setVoiceCoverageCategory] = useState<ReportValues["category"]>();
  const manualCategory = form.watch("category");
  const coverageCategory = reportMode === "voice" ? voiceCoverageCategory : manualCategory;
  const coverage = useQuery({
    queryKey: ["public-coverage", latitude, longitude, coverageCategory],
    queryFn: () => api<{ covered: boolean; organizations: string[] }>(
      "/public/coverage?" + new URLSearchParams({
        latitude, longitude, ...(coverageCategory ? { category: coverageCategory } : {}),
      }),
    ),
    enabled: intakeOpen && !!latitude && !!longitude && Math.abs(Number(latitude)) <= 90 && Math.abs(Number(longitude)) <= 180,
    retry: false,
    refetchInterval: 30000,
  });

  const m = useMutation({
    mutationFn: async (v: ReportValues) => {
      submissionKey.current ??= requestId();
      const reportAddress = [
        v.address,
        v.building_access?.trim() && `Building or floor: ${v.building_access.trim()}`,
        v.pickup_access?.trim() && `Gate or pickup point: ${v.pickup_access.trim()}`,
      ].filter(Boolean).join(" · ");
      const citizenContact =
        v.reporter_name && v.reporter_phone
          ? `${v.reporter_name} (Phone: ${v.reporter_phone})`
          : v.reporter_phone
            ? `Phone: ${v.reporter_phone}`
            : v.reporter_name || null;

        return await submitEmergencyReport<{
          id: string;
          case_id: string;
          tracking_code: string;
          status: string;
          pdf_url: string;
          intake_coverage?: string | null;
        }>("/incidents", {
          category: v.category,
          reporting_for: reportingFor,
          description: v.description,
          address: reportAddress,
          idempotency_key: submissionKey.current,
          latitude: v.latitude === "" ? null : Number(v.latitude),
          longitude: v.longitude === "" ? null : Number(v.longitude),
          casualties_count: typeof v.casualties_count === "number" ? v.casualties_count : null,
          severity: v.severity,
          citizen_contact: citizenContact,
          reporter_meeting_location: reporterMeetingLocation,
          evidence_ids: evidenceList.map((e) => e.id),
        });

    },
    onSuccess: (r, v) => {
      submissionKey.current = null;
      setSubmittedIncident({
        intake_coverage: r.intake_coverage,
        id: r.id,
        case_id: r.case_id,
        tracking_code: r.tracking_code,
        pdf_url: r.pdf_url,
        category: v.category,
        address: v.address,
      });
    },
  });

  // Keep form lat/lng in sync with component state
  useEffect(() => {
    form.setValue("latitude", latitude as any);
    form.setValue("longitude", longitude as any);
  }, [latitude, longitude]);

  useEffect(() => {
    form.setValue("address", address);
  }, [address]);

  const lastLocationRequest = useRef(0);
  const lastMapAddress = useRef("");

  function changeReportingFor(value: ReportingFor | undefined) {
    setReportingFor(value);
    if (value !== "elsewhere" || pinAccuracy === null) return;
    lastLocationRequest.current += 1;
    setPinAccuracy(null);
    setLatitude("");
    setLongitude("");
    const automaticAddress = lastMapAddress.current;
    setAddress((previous) => previous === automaticAddress ? "" : previous);
    lastMapAddress.current = "";
  }

  async function handleMapLocationSelect(lat: number, lng: number, accuracy: number | null = null) {
    setGpsCandidate(null);
    setPinAccuracy(accuracy);
    const requestId = ++lastLocationRequest.current;
    const latText = lat.toFixed(6);
    const lngText = lng.toFixed(6);
    const coordinates = `${latText}, ${lngText}`;
    setLatitude(latText);
    setLongitude(lngText);
    setGeoWarning("");
    const previousMapAddress = lastMapAddress.current;
    setAddress((previous) => previous && previous !== previousMapAddress ? previous : coordinates);
    lastMapAddress.current = coordinates;
    const resolved = await reverseGeocode(lat, lng);
    if (resolved && requestId === lastLocationRequest.current) {
      setAddress((previous) => previous === coordinates ? resolved : previous);
      lastMapAddress.current = resolved;
    }
  }

  function locate() {
    setGeoBusy(true);
    setGeoWarning("");
    setGpsCandidate(null);
    if (!navigator.geolocation) {
      setGeoBusy(false);
      setGeoWarning("Geolocation is not supported by your browser. You can enter an address or click on the map to set a pin.");
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        setGeoBusy(false);
        setGpsCandidate(p.coords);
      },
      (error) => {
        setGeoBusy(false);
        setGeoWarning(error.code === 1
          ? "Location permission was denied. Enter a landmark or place the incident pin on the map."
          : "Your GPS position is unavailable. Enter a landmark or place the incident pin on the map.");
      },
      { enableHighAccuracy: true, timeout: 15000 },
    );
  }

  async function handleEvidenceUpload(files: FileList | null) {
    if (!files || !files.length) return;
    setEvidenceBusy(true);
    setEvidenceError("");
    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const fd = new FormData();
        fd.append("file", file);
        const res = await uploadEmergencyEvidence(fd);
        const previewUrl = URL.createObjectURL(file);
        setEvidenceList((prev) => [...prev, { id: res.id, name: file.name, previewUrl }]);
      }
    } catch (e: any) {
      setEvidenceError(e.message || "Failed to upload photo evidence.");
    } finally {
      setEvidenceBusy(false);
    }
  }

  function removeEvidence(id: string) {
    setEvidenceList((prev) => {
      const target = prev.find((e) => e.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((e) => e.id !== id);
    });
  }

  // If incident was submitted, render Confirmation Screen
  if (submittedIncident) {
    return (
      <>
        <PublicNav />
        <main className="public-content narrow">
          <div
            style={{
              background: "rgba(15, 23, 42, 0.9)",
              border: "1px solid #10b981",
              borderRadius: "16px",
              padding: "2.5rem 2rem",
              textAlign: "center",
              color: "#f8fafc",
              boxShadow: "0 20px 40px rgba(0,0,0,0.5)",
              marginTop: "2rem",
            }}
          >
            <div
              style={{
                width: "64px",
                height: "64px",
                borderRadius: "50%",
                background: "rgba(16, 185, 129, 0.15)",
                color: "#10b981",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                margin: "0 auto 1.5rem auto",
              }}
            >
              <CheckCircle2 size={36} />
            </div>

            <h1 style={{ fontSize: "1.75rem", marginBottom: "0.5rem" }}>
              Emergency Report Submitted Successfully
            </h1>
            <p style={{ color: "#94a3b8", fontSize: "1rem", maxWidth: "540px", margin: "0 auto 1.5rem auto" }}>
              Your report is saved. Open tracking to see the current response status. For immediate emergency assistance in India, <a href="tel:112">call 112</a>.
            </p>
            {submittedIncident.intake_coverage === "outside" && (
              <p role="status">No staffed pilot coverage was found when the report was received. <a href="tel:112">Call 112</a> for immediate help.</p>
            )}
            {submittedIncident.intake_coverage === "location_unknown" && (
              <p role="status">Staffed coverage could not be checked without a confirmed incident pin.</p>
            )}

            <div
              style={{
                background: "rgba(30, 41, 59, 0.7)",
                border: "1px solid #334155",
                borderRadius: "10px",
                padding: "1.25rem",
                display: "inline-block",
                marginBottom: "2rem",
                textAlign: "left",
                minWidth: "320px",
              }}
            >
              <div style={{ fontSize: "0.85rem", color: "#94a3b8", marginBottom: "0.25rem" }}>
                TERA case ID
              </div>
              <div style={{ fontSize: "1.5rem", fontWeight: 700, color: "#38bdf8", letterSpacing: "1px" }}>
                {submittedIncident.case_id}
              </div>
              <div style={{ fontSize: "0.85rem", color: "#94a3b8", marginTop: "0.75rem", marginBottom: "0.25rem" }}>
                Private Tracking Code:
              </div>
              <code style={{ fontSize: "1rem", color: "#f8fafc", background: "#0f172a", padding: "2px 8px", borderRadius: "4px" }}>
                {submittedIncident.tracking_code}
              </code>
            </div>

            {/* AI Emergency First-Aid Companion Action Card */}
            <div
              style={{
                background: "linear-gradient(135deg, rgba(239, 68, 68, 0.15) 0%, rgba(30, 27, 75, 0.5) 100%)",
                border: "2px solid #ef4444",
                borderRadius: "14px",
                padding: "1.5rem",
                maxWidth: "600px",
                margin: "0 auto 2rem auto",
                textAlign: "left",
              }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.5rem" }}>
                <HeartPulse size={26} color="#ef4444" />
                <h3 style={{ margin: 0, fontSize: "1.2rem", color: "#ffffff" }}>
                  AI Emergency First-Aid Companion
                </h3>
                <span style={{ background: "#ef4444", color: "#fff", fontSize: "10px", fontWeight: 700, padding: "2px 6px", borderRadius: "4px" }}>
                  RECOMMENDED
                </span>
              </div>
              <p style={{ color: "#cbd5e1", fontSize: "0.95rem", lineHeight: "1.5", margin: "0 0 1rem 0" }}>
                Ask questions in <strong>Telugu, Hindi, English, Tamil, Kannada, or Malayalam</strong> and save updates with your case. Source-based safety guidance is available in English.
              </p>
              <button
                type="button"
                onClick={() => setCompanionOpen(true)}
                style={{
                  background: "linear-gradient(135deg, #ef4444 0%, #dc2626 100%)",
                  color: "#ffffff",
                  border: "none",
                  padding: "0.85rem 1.5rem",
                  fontSize: "1rem",
                  fontWeight: 700,
                  borderRadius: "8px",
                  cursor: "pointer",
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  width: "100%",
                  justifyContent: "center",
                }}
              >
                <HeartPulse size={18} /> Launch AI First-Aid Companion
              </button>
            </div>

            {/* Companion Modal */}
            {companionOpen && (
              <div
                style={{
                  position: "fixed",
                  top: 0,
                  left: 0,
                  right: 0,
                  bottom: 0,
                  background: "rgba(0, 0, 0, 0.85)",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  zIndex: 2000,
                  padding: "1rem",
                }}
              >
                <div style={{ maxWidth: "900px", width: "100%" }}>
                  <EmergencyCompanion
                    incidentId={submittedIncident.id}
                    trackingCode={submittedIncident.tracking_code}
                    initialCategory={submittedIncident.category}
                    initialLanguage={submittedIncident.language || getPreferredLanguage()}
                    onClose={() => setCompanionOpen(false)}
                  />
                </div>
              </div>
            )}

            <div style={{ display: "flex", gap: "1rem", justifyContent: "center", flexWrap: "wrap", marginBottom: "1.5rem" }}>
              <a
                href={
                  submittedIncident.pdf_url && submittedIncident.pdf_url !== "#"
                    ? apiUrl(submittedIncident.pdf_url + "?detail=reported")
                    : "#"
                }
                onClick={(e) => {
                  if (!submittedIncident.pdf_url || submittedIncident.pdf_url === "#") {
                    e.preventDefault();
                    window.print();
                  }
                }}
                target="_blank"
                rel="noopener noreferrer"
                className="primary bright"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  textDecoration: "none",
                  padding: "0.85rem 1.5rem",
                  borderRadius: "8px",
                  fontWeight: 600,
                  fontSize: "1rem",
                }}
              >
                <Download size={18} /> Download incident report PDF
              </a>
              <Link
                to={`/track/${submittedIncident.tracking_code}`}
                className="secondary"
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.5rem",
                  textDecoration: "none",
                  padding: "0.85rem 1.5rem",
                  borderRadius: "8px",
                  fontWeight: 600,
                  fontSize: "1rem",
                }}
              >
                <Navigation size={18} /> Track My Incident Status
              </Link>
            </div>
            <Link className="secondary" to={`/track/${encodeURIComponent(submittedIncident.tracking_code)}#inform-family`}>Inform family</Link>
            <SaveGuestCase caseId={submittedIncident.case_id} trackingCode={submittedIncident.tracking_code} />


            <div>
              <button
                type="button"
                onClick={() => {
                  setSubmittedIncident(null);
                  form.reset();
                  setAddress("");
                  setLatitude("");
                  setLongitude("");
                  setEvidenceList([]);
                }}
                style={{
                  background: "transparent",
                  border: "none",
                  color: "#94a3b8",
                  cursor: "pointer",
                  fontSize: "0.9rem",
                  textDecoration: "underline",
                }}
              >
                Submit another report
              </button>
            </div>
          </div>
        </main>
      </>
    );
  }

  return (
    <>
      <PublicNav />
      <main className="public-content">
        <PageHead
          eyebrow="TERA Emergency Assistance"
          title="Report an emergency."
        >
          {intake === "open"
            ? "Speak in your language or enter details below. After you submit a voice report, the AI Companion opens with your saved incident details."
            : <IntakeNotice state={intake} />}
        </PageHead>

        {/* National Emergency Hotline Direct Call Guidance */}
        <div
          style={{
            background: "linear-gradient(90deg, rgba(239, 68, 68, 0.15) 0%, rgba(185, 28, 28, 0.08) 100%)",
            border: "1px solid rgba(239, 68, 68, 0.35)",
            borderRadius: "10px",
            padding: "0.85rem 1.25rem",
            marginBottom: "1.5rem",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            flexWrap: "wrap",
            gap: "0.75rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
            <span style={{ fontSize: "1.4rem" }}>🚨</span>
            <div>
              <strong style={{ color: "#f87171", fontSize: "0.95rem", display: "block" }}>
                Need immediate emergency help in India?
              </strong>
              <span style={{ color: "#cbd5e1", fontSize: "0.82rem" }}>
                Call 112 now.{intake === "open" && " TERA forwards reports for review in participating service areas."}
              </span>
            </div>
          </div>
          <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
            <a
              href="tel:112"
              style={{
                background: "#dc2626",
                color: "#ffffff",
                padding: "8px 14px",
                borderRadius: "6px",
                textDecoration: "none",
                fontWeight: 700,
                fontSize: "0.85rem",
                display: "inline-flex",
                alignItems: "center",
                gap: "6px",
                boxShadow: "0 2px 8px rgba(220, 38, 38, 0.4)",
              }}
            >
              📞 Call 112
            </a>
          </div>
        </div>

        <div className="two-col">
          {/* Left Column: Form & Voice Studio */}
          <Panel
            title="Emergency report"
            aside={
              <div className="report-mode-tabs">
                <button
                  type="button"
                  className={reportMode === "voice" ? "active" : ""}
                  onClick={() => setReportMode("voice")}
                >
                  🎙️ Voice Report
                </button>
                <button
                  type="button"
                  className={reportMode === "text" ? "active" : ""}
                  onClick={() => setReportMode("text")}
                >
                  📝 Manual Form
                </button>
              </div>
            }
          >
            <IntakeFields open={intakeOpen || reportMode === "text"}>
            <div className="data-form">
              <ReportingForField value={reportingFor} onChange={changeReportingFor} />
              {reportingFor === "elsewhere" && <p>Enter the emergency address or place its pin on the map.</p>}
            </div>
            {reportMode === "voice" ? (
              <VoiceReporter
                reportingFor={reportingFor}
                onCoverageCategoryChange={setVoiceCoverageCategory}
                reporterMeetingLocation={reporterMeetingLocation}
                invalidMeetingLocation={invalidMeetingLocation}
                initialAddress={address}
                initialLat={latitude}
                initialLng={longitude}
                onLocationChange={(lat, lng, addr) => {
                  ++lastLocationRequest.current;
                  if (lat !== latitude || lng !== longitude) setPinAccuracy(null);
                  setLatitude(lat);
                  setLongitude(lng);
                  setAddress(addr);
                }}
                onAssistanceCountChange={(count) => form.setValue("casualties_count", count === "" ? "" : Number(count))}
                onExtractionApplied={(ext, tr) => {
                  if (ext.category) form.setValue("category", ext.category as any);
                  if (tr || ext.description) form.setValue("description", tr || ext.description);
                  form.setValue("casualties_count", ext.affected_people != null ? Number(ext.affected_people) : "");
                  if (ext.severity) form.setValue("severity", ext.severity as any);
                }}
                onIncidentSubmitted={(res) => {
                  setSubmittedIncident(res);
                  setCompanionOpen(true);
                }}
              />
            ) : (
              <form
                className="data-form"
                onSubmit={form.handleSubmit((v) => {
                  if (intakeOpen && !invalidMeetingLocation && !evidenceBusy && !m.isPending) m.mutate(v);
                })}
              >
                <div
                  style={{
                    background: "rgba(30, 41, 59, 0.5)",
                    border: "1px dashed #475569",
                    borderRadius: "8px",
                    padding: "0.6rem 0.85rem",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    marginBottom: "0.75rem",
                  }}
                >
                  <span style={{ fontSize: "0.85rem", color: "#cbd5e1" }}>
                    🎙️ Prefer speaking? Use AI Voice to auto-fill this form.
                  </span>
                  <button
                    type="button"
                    onClick={() => setReportMode("voice")}
                    disabled={!intakeOpen}
                    style={{
                      background: "#0284c7",
                      color: "#fff",
                      border: "none",
                      padding: "5px 12px",
                      borderRadius: "6px",
                      fontSize: "0.8rem",
                      fontWeight: 600,
                      cursor: "pointer",
                    }}
                  >
                    🎙️ Voice Dictation
                  </button>
                </div>

                <label>
                  Emergency Category
                  <select {...form.register("category")}>
                    <option value="medical">Medical emergency</option>
                    <option value="road_collision">Road collision</option>
                    <option value="fire">Fire outbreak</option>
                    <option value="disaster">Structural collapse / Disaster</option>
                    <option value="other">Other emergency</option>
                  </select>
                </label>

                <label>
                  What is happening?
                  <textarea
                    {...form.register("description")}
                    placeholder="Describe what you see. Mention vehicles involved, number of injured, and immediate hazards."
                    rows={4}
                  />
                </label>

                <label>
                  Address or nearby landmark
                  <input
                    {...form.register("address")}
                    value={address}
                    onChange={(e) => {
                      setAddress(e.target.value);
                      form.setValue("address", e.target.value, { shouldValidate: true });
                    }}
                    maxLength={240}
                    placeholder="Street, building, area or landmark (e.g. Near Bus Stand, Tirupati)"
                  />
                </label>

                <details>
                  <summary>{intake === "report_only" ? "Add access directions" : "Add directions for the ambulance"}</summary>
                  {!!campusAccess.data?.length && (
                    <label>
                      Campus pickup point
                      <select
                        defaultValue=""
                        onChange={(event) => {
                          const value = event.target.value;
                          const point = value ? campusAccess.data?.[Number(value)] : undefined;
                          setCrewEntrance(point ? `${point.name} · ${point.ambulance_entrance}` : "");
                        }}
                      >
                        <option value="">Choose a pickup point</option>
                        {campusAccess.data.map((point, index) => (
                          <option key={index} value={index}>{point.name} · {point.ambulance_entrance}</option>
                        ))}
                      </select>
                    </label>
                  )}
                  <label>
                    Building, floor or room
                    <input {...form.register("building_access")} maxLength={100} />
                  </label>
                  <label>
                    Gate, entrance or pickup point
                    <input {...form.register("pickup_access")} maxLength={100} />
                  </label>
                </details>

                <div className="two-fields">
                  <label>
                    Latitude (optional)
                    <input
                      type="number"
                      step="any"
                      value={latitude}
                      onChange={(e) => {
                        setPinAccuracy(null);
                        setLatitude(e.target.value);
                        form.setValue("latitude", e.target.value as any);
                      }}
                      placeholder="e.g. 13.6288"
                    />
                  </label>
                  <label>
                    Longitude (optional)
                    <input
                      type="number"
                      step="any"
                      value={longitude}
                      onChange={(e) => {
                        setPinAccuracy(null);
                        setLongitude(e.target.value);
                        form.setValue("longitude", e.target.value as any);
                      }}
                      placeholder="e.g. 79.4192"
                    />
                  </label>
                </div>

                <label>
                  People requiring assistance
                  <input
                    type="number"
                    min="0"
                    max="100000"
                    step="1"
                    placeholder="Leave blank if unknown"
                    {...form.register("casualties_count")}
                  />
                </label>

                {/* Caller / Reporter Information */}
                <div className="two-fields" style={{ margin: "0.75rem 0" }}>
                  <label>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.35rem", marginBottom: "0.25rem" }}>
                      <User size={14} color="#38bdf8" />
                      <span>Your Name (Caller / Witness)</span>
                    </div>
                    <input
                      type="text"
                      placeholder="e.g. Rahul Sharma"
                      {...form.register("reporter_name")}
                    />
                  </label>

                  <label>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.35rem", marginBottom: "0.25rem" }}>
                      <Phone size={14} color="#34d399" />
                      <span>Phone / Contact Number</span>
                    </div>
                    <input
                      type="tel"
                      placeholder="e.g. +91 98765 43210"
                      {...form.register("reporter_phone")}
                    />
                  </label>
                </div>

                {/* Evidence attachments for manual form */}
                <div style={{ margin: "1rem 0" }}>
                  <label style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "0.875rem", fontWeight: 600 }}>
                    <span>📸 Attach Photo / Audio Evidence (Optional)</span>
                    {evidenceError && <p role="alert">{evidenceError}</p>}
                    {evidenceBusy && <small style={{ color: "#38bdf8" }}>Uploading…</small>}
                  </label>
                  <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginTop: "0.5rem" }}>
                    {evidenceList.map((item) => (
                      <div
                        key={item.id}
                        style={{
                          position: "relative",
                          width: "60px",
                          height: "60px",
                          borderRadius: "6px",
                          overflow: "hidden",
                          border: "1px solid #334155",
                        }}
                      >
                        <img
                          src={item.previewUrl}
                          alt={item.name}
                          style={{ width: "100%", height: "100%", objectFit: "cover" }}
                        />
                        <button
                          type="button"
                          onClick={() => removeEvidence(item.id)}
                          style={{
                            position: "absolute",
                            top: 2,
                            right: 2,
                            background: "rgba(0,0,0,0.7)",
                            color: "#fff",
                            border: "none",
                            borderRadius: "50%",
                            width: "16px",
                            height: "16px",
                            cursor: "pointer",
                            padding: 0,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "center",
                          }}
                        >
                          <X size={10} />
                        </button>
                      </div>
                    ))}
                    <label
                      style={{
                        width: "60px",
                        height: "60px",
                        borderRadius: "6px",
                        border: "2px dashed #475569",
                        display: "flex",
                        flexDirection: "column",
                        alignItems: "center",
                        justifyContent: "center",
                        cursor: "pointer",
                        color: "#94a3b8",
                        fontSize: "10px",
                      }}
                    >
                      <Upload size={14} />
                      <span>Add</span>
                      <input
                        type="file"
                        multiple
                        disabled={!intakeOpen || evidenceBusy || m.isPending}
                        accept="image/jpeg,image/png,image/webp,audio/wav,audio/webm"
                        style={{ display: "none" }}
                        onChange={(e) => handleEvidenceUpload(e.target.files)}
                      />
                    </label>
                  </div>
                </div>

                {Object.values(form.formState.errors).map((e, i) => (
                  <ErrorBox key={i} error={e.message} />
                ))}
                {m.error && (
                  <div role="status">Delivery is unconfirmed. Retry this report when connected. If you need immediate help in India, <a href="tel:112">call 112</a>.</div>
                )}
                <ErrorBox error={m.error} />

                <p><a href="#reporter-meeting-point">Add a separate crew meeting point (optional)</a></p>
                {invalidMeetingLocation && <p role="alert">Enter at least three characters for the meeting landmark, or clear it.</p>}
                {!intakeOpen && <p>You can edit this draft. Sending requires TERA intake to be available.</p>}
                <button className="primary" disabled={!intakeOpen || m.isPending || evidenceBusy || invalidMeetingLocation} style={{ marginTop: "1rem" }}>
                  {m.isPending ? "Submitting report…" : "Submit emergency report"}
                  <ArrowUpRight size={18} />
                </button>
              </form>
            )}
            </IntakeFields>
          </Panel>

          {/* Right Column: Interactive Location Map & Status */}
          <div>
            <Panel title="Emergency Location Map">
              <IntakeFields open={intakeOpen}>
              <div id="incident-location-controls">
                <button type="button" className="secondary" onClick={locate} disabled={geoBusy}>
                  <LocateFixed size={16} />
                  {geoBusy ? "Detecting GPS…" : "Find my GPS position"}
                </button>
                {gpsCandidate && (
                  <div>
                    <p role="status">
                      GPS accuracy radius is about {Math.ceil(gpsCandidate.accuracy)} m.
                      {reportingFor !== "elsewhere" && " Use this position only if the emergency is here."}
                    </p>
                    {reportingFor !== "elsewhere" && (
                      <button type="button" className="secondary" onClick={() => {
                        void handleMapLocationSelect(gpsCandidate.latitude, gpsCandidate.longitude, gpsCandidate.accuracy);
                      }}>Use GPS as emergency location</button>
                    )}{" "}
                    <button type="button" className="secondary" onClick={() => {
                      setMeetingGps(gpsCandidate);
                      setGpsCandidate(null);
                    }}>Share GPS as a separate meeting point</button>{" "}
                    <button type="button" className="secondary" onClick={() => setGpsCandidate(null)}>Dismiss GPS position</button>
                  </div>
                )}
                {pinAccuracy !== null && <p role="status">Incident GPS accuracy radius is about {Math.ceil(pinAccuracy)} m. Refine the pin on the map if needed.</p>}
                {geoWarning && <p role="status">{geoWarning}</p>}
              </div>
              <div id="reporter-meeting-point" className="data-form">
                <label>
                  Crew meeting landmark (optional)
                  <input value={meetingLandmark} maxLength={240}
                    aria-invalid={invalidMeetingLocation}
                    onChange={(event) => setMeetingLandmark(event.target.value)} />
                </label>
                <p>{intake === "report_only"
                  ? "TERA saves this meeting point with the report."
                  : "The meeting point goes to dispatch when you submit."} Your incident pin identifies where help is needed.</p>
                {meetingGps && (
                  <p role="status">
                    GPS added as a separate meeting point. Estimated accuracy is {Math.ceil(meetingGps.accuracy)} m.{" "}
                    <button type="button" className="secondary" onClick={() => setMeetingGps(null)}>Remove meeting GPS</button>
                  </p>
                )}
              </div>
              <p role="status">
                {intake === "report_only"
                  ? "The location pin is saved with your report. Dispatch is unavailable."
                  : coverage.data?.covered
                  ? `Scheduled pilot coverage: ${coverage.data.organizations.join(", ")}. Dispatch requires operator confirmation.`
                  : coverage.data
                    ? "No staffed pilot coverage was found for this pin and emergency type."
                    : coverage.isError
                      ? "Pilot coverage could not be checked."
                      : "Select the incident location on the map to check pilot coverage."}
                {" "}<a href="tel:112">Call 112</a> for immediate help.
              </p>
              <Map
                points={
                  latitude !== "" && longitude !== ""
                    ? [
                        {
                          latitude: Number(latitude),
                          longitude: Number(longitude),
                          name: "Reported Incident Pin",
                          detail: address || "Emergency Location",
                        },
                      ]
                    : []
                }
                pinAccuracy={pinAccuracy}
                onLocationSelect={intakeOpen ? handleMapLocationSelect : undefined}
                showControls={false}
                interactive={true}
              />
              <div
                style={{
                  background: "rgba(15, 23, 42, 0.6)",
                  borderRadius: "8px",
                  padding: "0.75rem",
                  marginTop: "0.75rem",
                  border: "1px solid #334155",
                  fontSize: "0.85rem",
                  color: "#cbd5e1",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.25rem" }}>
                  <strong>Selected Coordinates:</strong>
                  <span>
                    {latitude && longitude ? `${Number(latitude).toFixed(6)}, ${Number(longitude).toFixed(6)}` : "None"}
                  </span>
                </div>
                <div style={{ display: "flex", justifyContent: "space-between" }}>
                  <strong>Resolved Address:</strong>
                  <span className="truncate" style={{ maxWidth: "220px" }}>
                    {address || "Click map to resolve"}
                  </span>
                </div>
              </div>
              </IntakeFields>
            </Panel>

            <div className="info-card" style={{ marginTop: "1rem" }}>
              <ShieldCheck />
              <h3>Your report stays traceable.</h3>
              <p>
                Every submission generates a human-readable case ID and private tracking code.
                Follow response milestones, download your incident report, and share updates.
              </p>
            </div>
          </div>
        </div>
      </main>
    </>
  );
}

const publicMilestones: Record<string, string> = {
  "incident.reported": "Report received",
  "incident.voice_reported": "Voice report received",
  "incident.acknowledged": "Operator acknowledged",
  "incident.verified": "Operator verified the report",
  "mission.assigned": "Crew assigned",
  "mission.acknowledged": "Crew accepted",
  "mission.en_route": "Crew travelling to the scene",
  "mission.on_scene": "Crew arrived at the scene",
  "mission.transporting": "Patient transport started",
  "mission.handover": "Crew began hospital handover",
  "mission.completed": "Crew completed the mission",
  "mission.cancelled": "Crew assignment cancelled",
  "mission.reassigned": "A replacement crew was assigned",
  "referral.accepted": "Hospital accepted the referral",
  "referral.arrived": "Hospital recorded arrival",
  "referral.handed_over": "Hospital confirmed handover",
  "incident.closed": "Incident closed",
  "incident.cancellation_requested": "Cancellation requested",
  "incident.cancellation_accepted": "Dispatch accepted cancellation",
  "incident.cancellation_declined": "Dispatch kept the report open",
};

const responseStages: Record<string, string> = {
  received: "Report saved · Awaiting operator review",
  dispatch_review: "Dispatch is reviewing your report",
  external_response_accepted: "An outside response desk accepted the request",
  external_response_completed: "Dispatch recorded the outside response outcome",
  assigned: "Crew assigned · Awaiting crew acceptance",
  acknowledged: "Crew accepted the assignment",
  en_route: "Crew travelling to the scene",
  on_scene: "Crew arrived at the scene",
  transporting: "Patient transport underway",
  handover: "Hospital handover underway",
  closed: "Incident closed",
  resolved: "Incident resolved",
  rejected: "Report closed without an active response",
  duplicate: "Report marked as duplicate",
};

type PublicHospitalCoordination = {
  destinations: { name: string; city?: string | null; status: "accepted" | "arrived" | "handed_over" }[];
  awaiting_response: boolean;
  needs_confirmation: boolean;
};

function HospitalCoordination({ coordination }: { coordination?: PublicHospitalCoordination }) {
  if (!coordination || !(coordination.destinations.length || coordination.awaiting_response || coordination.needs_confirmation)) {
    return null;
  }
  const statusLabels = { accepted: "Referral accepted", arrived: "Arrival recorded", handed_over: "Handover confirmed" };
  return (
    <Panel title="Hospital coordination">
      {!!coordination.destinations.length && (
        <ul>
          {coordination.destinations.map(({ name, city, status }, index) => (
            <li key={`${name}-${city}-${status}-${index}`}>
              <strong>{name}</strong>{city && ` · ${city}`} · {statusLabels[status]}
            </li>
          ))}
        </ul>
      )}
      {coordination.awaiting_response && <p role="status">Awaiting a hospital response.</p>}
      {coordination.needs_confirmation && <p role="status">A hospital destination needs confirmation from dispatch.</p>}
    </Panel>
  );
}

export function TrackPage() {
  const { code } = useParams();
  const nav = useNavigate();
  const { lang, t } = useLanguage();
  const [input, setInput] = useState("");
  const [uploadError, setUploadError] = useState<unknown>(null);
  const [uploaded, setUploaded] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [companionOpen, setCompanionOpen] = useState(false);
  const [locationNote, setLocationNote] = useState("");
  const [locationEntrance, setLocationEntrance] = useState("");
  const entrances = useQuery({
    queryKey: ["campus-access"],
    queryFn: () => api<{ name: string; ambulance_entrance: string }[]>("/public/campus-access"),
    enabled: !!code,
  });
  const [locationFix, setLocationFix] = useState<{ latitude: number; longitude: number } | null>(null);
  const [locationError, setLocationError] = useState("");
  const locationAttempt = useRef<{ key: string; payload: string } | undefined>(undefined);
  const locationUpdate = useMutation({
    mutationFn: () => {
      const location = {
        landmark: locationNote.trim(),
        ...(locationEntrance && { entrance: locationEntrance }),
        latitude: locationFix?.latitude ?? null,
        longitude: locationFix?.longitude ?? null,
      };
      const payload = JSON.stringify([code, location]);
      if (locationAttempt.current?.payload !== payload) {
        locationAttempt.current = { key: requestId(), payload };
      }
      return api("/public/track/" + encodeURIComponent(code!) + "/meeting-location", "POST", {
        ...location,
        request_key: locationAttempt.current.key,
      });
    },
    onSuccess: () => {
      locationAttempt.current = undefined;
      setLocationNote("");
      setLocationFix(null);
      setLocationEntrance("");
      void q.refetch();
    },
  });
  const q = useQuery({
    queryKey: ["tracking", code],
    queryFn: () => api("/public/track/" + encodeURIComponent(code!)),
    enabled: !!code,
    refetchInterval: 5000,
  });

  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="TERA Citizen Portal" title="Follow your report.">
          Real-time milestones from the dispatch and hospital coordination teams.
        </PageHead>
        <Panel title="Incident Tracking & Verification">
          <form
            className="inline-form"
            onSubmit={(e) => {
              e.preventDefault();
              nav("/track/" + encodeURIComponent(input.trim()));
            }}
          >
            <label className="grow">
              <span className="sr-only">Private tracking code</span>
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Enter TRK-…"
                required
              />
            </label>
            <button className="primary">
              Track <ArrowRight size={16} />
            </button>
          </form>
          {code && (
            <div className="tracking-code">
              <small>{q.data?.case_id ? `Case ${q.data.case_id} · Tracking reference` : "Tracking reference"}</small>
              <code>{code}</code>
            </div>
          )}
          {q.data?.response_attention === "acknowledgement_overdue" && (
            <p role="status">An acknowledgement is overdue. For immediate help in India, <a href="tel:112">call 112</a>.</p>
          )}
          {q.data?.response_attention === "outside_coverage" && (
            <p role="status">This report was received outside staffed TERA coverage. <a href="tel:112">Call 112 for immediate help</a>.</p>
          )}
          {q.data?.response_stage && responseStages[q.data.response_stage] && (
            <p role="status">{q.isError && "Last confirmed status · "}{responseStages[q.data.response_stage]}</p>
          )}
          {code && (!q.data || !["closed", "resolved", "rejected", "duplicate"].includes(q.data.status)) && (
            <p>For immediate emergency assistance in India, <a href="tel:112">call 112</a>.</p>
          )}
        </Panel>

        <ErrorBox error={q.error} />
        {q.isLoading && code && <Loading />}
        {!code && <GuestCases />}
        {(!code || q.isError) && <TrackingRecoveryPanel />}
        {code && q.data && <PrivateTrackingAccess key={code} code={code} expiresAt={q.data.tracking_expires_at} />}

        {q.data && !q.isError && (
          <>
            {code && <TrackingShareControls key={code} code={code} caseId={q.data.case_id} />}
            <HospitalCoordination coordination={q.data.hospital_coordination} />
            {!!q.data.tracking_updates?.length && (
              <Panel title="Updates from dispatch">
                <PublishedTrackingUpdates updates={q.data.tracking_updates} />
              </Panel>
            )}
            {q.data.eta_label && (
              <div
                style={{
                  background: "linear-gradient(135deg, rgba(14, 165, 233, 0.12) 0%, rgba(30, 41, 59, 0.4) 100%)",
                  border: "1px solid rgba(14, 165, 233, 0.3)",
                  borderRadius: "10px",
                  padding: "1rem 1.25rem",
                  marginBottom: "1rem",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: "0.75rem",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                  <div
                    style={{
                      background: "#0284c7",
                      color: "#fff",
                      borderRadius: "50%",
                      width: "38px",
                      height: "38px",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      flexShrink: 0,
                    }}
                  >
                    <Navigation size={18} />
                  </div>
                  <div>
                    <div style={{ fontSize: "0.75rem", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--muted)" }}>
                      Estimated response time
                    </div>
                    <div style={{ fontSize: "1.25rem", fontWeight: 700, color: "var(--foreground)" }}>
                      {q.data.eta_label}
                    </div>
                  </div>
                </div>
                {q.data.distance_meters != null && (
                  <div style={{ fontSize: "0.85rem", color: "var(--muted)" }}>
                    {q.data.eta_source === "live_road" ? "Road distance to incident:" : "Straight-line distance to incident:"} {(q.data.distance_meters / 1000).toFixed(1)} km
                  </div>
                )}
              </div>
            )}

            {/* Assigned Ambulance and Driver Details Card */}
            {q.data.responder && (
              <div
                style={{
                  background: "var(--surface, #ffffff)",
                  border: "1px solid var(--border, #e2e8f0)",
                  borderRadius: "10px",
                  padding: "1.1rem 1.25rem",
                  marginBottom: "1rem",
                  boxShadow: "0 2px 8px rgba(0,0,0,0.04)",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem" }}>
                  <div style={{ display: "flex", alignItems: "center", gap: "0.85rem" }}>
                    <div
                      style={{
                        background: "rgba(239, 68, 68, 0.12)",
                        border: "1px solid rgba(239, 68, 68, 0.25)",
                        color: "#ef4444",
                        borderRadius: "50%",
                        width: "44px",
                        height: "44px",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        fontSize: "22px",
                        flexShrink: 0,
                      }}
                    >
                      🚑
                    </div>
                    <div>
                      <div style={{ fontSize: "0.78rem", textTransform: "uppercase", letterSpacing: "0.05em", color: "var(--muted)" }}>
                        Assigned Emergency Ambulance
                      </div>
                      <div style={{ fontSize: "1.15rem", fontWeight: 700, color: "var(--foreground)" }}>
                        {q.data.responder.ambulance_registration}
                        <span style={{ fontSize: "0.8rem", fontWeight: 500, color: "var(--muted)", marginLeft: "0.5rem" }}>
                          {q.data.responder.vehicle_type}
                        </span>
                      </div>
                      <div style={{ fontSize: "0.88rem", color: "var(--foreground)", marginTop: "2px" }}>
                        Pilot / Driver: <strong>{q.data.responder.driver_name}</strong>
                      </div>
                    </div>
                  </div>

                  {q.data.responder.driver_phone && (
                    <a
                      href={`tel:${q.data.responder.driver_phone.replace(/[\s-]/g, "")}`}
                      style={{
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "6px",
                        background: "#10b981",
                        color: "#ffffff",
                        padding: "0.6rem 1.1rem",
                        borderRadius: "8px",
                        fontWeight: 700,
                        fontSize: "0.92rem",
                        textDecoration: "none",
                        boxShadow: "0 2px 6px rgba(16, 185, 129, 0.3)",
                      }}
                    >
                      <Phone size={16} /> Call Driver ({q.data.responder.driver_phone})
                    </a>
                  )}
                </div>
              </div>
            )}

            {/* Live Interactive Map with Moving Ambulance and Incident Beacon */}
            {(q.data.route_polyline?.length > 0 || q.data.ambulance_location || q.data.incident_location) && (
              <Panel
                title="Ambulance location"
              >
                <div style={{ height: "420px", borderRadius: "8px", overflow: "hidden", marginBottom: "0.5rem" }}>
                  <Map
                    routes={
                      q.data.route_polyline && q.data.route_polyline.length > 1
                        ? [
                            {
                              coordinates: q.data.route_polyline,
                              color: "#0284c7",
                              weight: 5,
                              label: q.data.eta_source === "live_road" ? "Road route from recent GPS" : "Route planned at dispatch",
                            },
                          ]
                        : []
                    }
                    ambulance={
                      q.data.ambulance_location
                        ? {
                            latitude: q.data.ambulance_location.latitude,
                            longitude: q.data.ambulance_location.longitude,
                            registration: q.data.responder?.ambulance_registration,
                            driverName: q.data.responder?.driver_name,
                            driverPhone: q.data.responder?.driver_phone,
                            stale: q.data.ambulance_location.stale,
                            ageSeconds: q.data.ambulance_location.age_seconds,
                          }
                        : null
                    }
                    incident={
                      q.data.incident_location
                        ? {
                            latitude: q.data.incident_location.latitude,
                            longitude: q.data.incident_location.longitude,
                            label: "Your Emergency Location",
                            address: q.data.incident_location.address,
                          }
                        : null
                    }
                    showControls={false}
                    interactive={false}
                  />
                </div>
                {q.data.ambulance_location?.stale && (
                  <div style={{ background: "#fef3c7", border: "1px solid #fde68a", color: "#92400e", padding: "6px 12px", borderRadius: "6px", fontSize: "0.82rem", marginBottom: "0.5rem", display: "flex", alignItems: "center", gap: "6px" }}>
                    <span>⚠️</span>
                    <span role="status">Ambulance GPS is delayed. Showing the last known location.</span>
                  </div>
                )}
                {q.data.ambulance_location && (
                  <div style={{ fontSize: "0.78rem", color: "var(--muted)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span>Last GPS update {date(q.data.ambulance_location.location_at)}</span>
                    {q.data.ambulance_location.accuracy_meters != null && (
                      <span>Estimated accuracy {Math.ceil(q.data.ambulance_location.accuracy_meters)} m</span>
                    )}
                  </div>
                )}
              </Panel>
            )}

            <Panel
              title="Report Progress & Status"
              aside={
                <div style={{ display: "flex", gap: "0.5rem", alignItems: "center" }}>
                  <button
                    type="button"
                    onClick={() => setCompanionOpen(true)}
                    style={{
                      background: "linear-gradient(135deg, #ef4444 0%, #b91c1c 100%)",
                      color: "#ffffff",
                      border: "none",
                      padding: "4px 10px",
                      fontSize: "12px",
                      fontWeight: 700,
                      borderRadius: "6px",
                      cursor: "pointer",
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "4px",
                    }}
                  >
                    <HeartPulse size={14} /> AI First-Aid Companion
                  </button>
                  <Badge value={q.data.status === "rejected" && q.data.timeline.some((event: { kind: string }) => event.kind === "incident.cancellation_accepted") ? "cancelled" : q.data.status} />
                  <a
                    href={apiUrl("/public/track/" + encodeURIComponent(code!) + "/report?detail=reported")}
                    className="secondary"
                    style={{
                      padding: "4px 8px",
                      fontSize: "12px",
                      display: "inline-flex",
                      alignItems: "center",
                      gap: "4px",
                      textDecoration: "none",
                      borderRadius: "6px",
                    }}
                  >
                    <Download size={14} /> Download incident report
                  </a>
                  <a href={apiUrl("/public/track/" + encodeURIComponent(code!) + "/report")} className="secondary">
                    Download incident summary
                  </a>
                </div>
              }
            >
              {companionOpen && (
                <div
                  style={{
                    position: "fixed",
                    top: 0,
                    left: 0,
                    right: 0,
                    bottom: 0,
                    background: "rgba(0, 0, 0, 0.85)",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    zIndex: 2000,
                    padding: "1rem",
                  }}
                >
                  <div style={{ maxWidth: "900px", width: "100%" }}>
                    <EmergencyCompanion
                      trackingCode={code}
                      initialCategory={q.data?.category || "medical"}
                      initialLanguage={lang}
                      onClose={() => setCompanionOpen(false)}
                    />
                  </div>
                </div>
              )}
              {code && <TrackingSummaryVerification key={code} code={code} />}
              {!["closed", "resolved", "rejected", "duplicate"].includes(q.data.status) &&
                ([...q.data.timeline].reverse().find((event: { kind: string }) => event.kind.startsWith("incident.cancellation_"))?.kind === "incident.cancellation_requested"
                  ? <p role="status">Cancellation requested. Dispatch will review the request.</p>
                  : <details>
                      <summary>Request cancellation</summary>
                      <DataForm
                        path={`/public/track/${encodeURIComponent(code ?? "")}/cancellation-request`}
                        submit="Send cancellation request"
                        fields={[{ name: "text", label: "Why is help no longer needed?", type: "textarea" }]}
                        onSuccess={() => { void q.refetch(); }}
                      />
                    </details>)}
              <ol className="timeline">
                {q.data.timeline.map((e: any, i: number) => (
                  <li key={i}>
                    <span className="timeline-dot">
                      <CheckCircle2 size={15} />
                    </span>
                    <div>
                      <strong>{publicMilestones[e.kind] ?? label(e.kind)}</strong>
                      <small>{date(e.at)}</small>
                    </div>
                  </li>
                ))}
              </ol>
            </Panel>

            {/* Clinical First-Aid Protocols v2 (AHA / NDMA Aligned) */}
            <Panel title={`🩺 ${t("firstAidTitle")}`}>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: "0.75rem", fontSize: "0.84rem" }}>
                <div style={{ background: "rgba(239, 68, 68, 0.08)", border: "1px solid rgba(239, 68, 68, 0.25)", borderRadius: "8px", padding: "0.75rem" }}>
                  <strong style={{ color: "#ef4444", display: "block", marginBottom: "4px" }}>❤️ Adult CPR Protocol (100-120 BPM)</strong>
                  {t("cprGuidance")}
                </div>
                <div style={{ background: "rgba(249, 115, 22, 0.08)", border: "1px solid rgba(249, 115, 22, 0.25)", borderRadius: "8px", padding: "0.75rem" }}>
                  <strong style={{ color: "#f97316", display: "block", marginBottom: "4px" }}>🩸 Severe Bleeding & Hemorrhage</strong>
                  {t("bleedingGuidance")}
                </div>
                <div style={{ background: "rgba(16, 185, 129, 0.08)", border: "1px solid rgba(16, 185, 129, 0.25)", borderRadius: "8px", padding: "0.75rem" }}>
                  <strong style={{ color: "#10b981", display: "block", marginBottom: "4px" }}>🐍 Snakebite Protocol (India NDMA Standard)</strong>
                  {t("snakebiteGuidance")}
                </div>
                <div style={{ background: "rgba(2, 132, 199, 0.08)", border: "1px solid rgba(2, 132, 199, 0.25)", borderRadius: "8px", padding: "0.75rem" }}>
                  <strong style={{ color: "#0284c7", display: "block", marginBottom: "4px" }}>🔥 Thermal & Chemical Burns</strong>
                  {t("burnsGuidance")}
                </div>
                <div style={{ background: "rgba(168, 85, 247, 0.08)", border: "1px solid rgba(168, 85, 247, 0.25)", borderRadius: "8px", padding: "0.75rem" }}>
                  <strong style={{ color: "#a855f7", display: "block", marginBottom: "4px" }}>🫁 Choking (Heimlich Maneuver)</strong>
                  {t("chokingGuidance")}
                </div>
                <div style={{ background: "rgba(234, 179, 8, 0.08)", border: "1px solid rgba(234, 179, 8, 0.25)", borderRadius: "8px", padding: "0.75rem" }}>
                  <strong style={{ color: "#ca8a04", display: "block", marginBottom: "4px" }}>⚡ Seizure & Airway Management</strong>
                  {t("seizureGuidance")}
                </div>
              </div>
            </Panel>

            {!["closed", "resolved", "duplicate", "rejected"].includes(q.data.status) && (
              <>
                <Panel title="Add Information or Updates">
                  <DataForm
                    path={"/public/track/" + code + "/notes"}
                    fields={[
                      {
                        name: "text",
                        label: "Additional details from caller",
                        type: "textarea",
                      },
                    ]}
                    submit="Send update"
                  />
                </Panel>
                <Panel title="Confirm where the crew should meet you">
                  {q.data.response_locations && (
                    <dl>
                      <dt>Where help is needed</dt>
                      <dd>{q.data.incident_location
                        ? `${q.data.incident_location.latitude.toFixed(5)}, ${q.data.incident_location.longitude.toFixed(5)}`
                        : "No incident pin available"}</dd>
                      <dt>Caller location shared with dispatch</dt>
                      <dd>{q.data.response_locations.caller_gps_received
                        ? "Dispatch received a separate GPS position"
                        : q.data.response_locations.landmark_received ? "Dispatch received a landmark" : "No separate caller location shared"}</dd>
                      <dt>Crew entrance</dt>
                      <dd>{q.data.response_locations.crew_entrance || "No verified entrance selected"}</dd>
                    </dl>
                  )}
                  <p>Share a separate meeting point with the dispatch team. The incident pin stays in place.</p>
                  <form
                    className="data-form"
                    onSubmit={(event) => {
                      event.preventDefault();
                      if (!locationUpdate.isPending && (locationFix || locationEntrance || locationNote.trim().length >= 3)) locationUpdate.mutate();
                    }}
                  >
                    <label>
                      Landmark or entrance
                      <input disabled={locationUpdate.isPending} maxLength={240} value={locationNote} onChange={(event) => setLocationNote(event.target.value)} />
                    </label>
                    {!!entrances.data?.length && (
                      <label>Verified crew entrance
                        <select disabled={locationUpdate.isPending} value={locationEntrance} onChange={(event) => setLocationEntrance(event.target.value)}>
                          <option value="">Choose an entrance</option>
                          {entrances.data.map((point) => {
                            const entrance = `${point.name} · ${point.ambulance_entrance}`;
                            return <option key={entrance} value={entrance}>{entrance}</option>;
                          })}
                        </select>
                      </label>
                    )}
                    {navigator.geolocation && (
                      <button
                        type="button"
                        className="secondary"
                        disabled={locationUpdate.isPending}
                        onClick={() => {
                          setLocationError("");
                          navigator.geolocation.getCurrentPosition(
                            ({ coords }) => setLocationFix({ latitude: coords.latitude, longitude: coords.longitude }),
                            () => setLocationError("Could not find your location. Enter a landmark or entrance."),
                            { enableHighAccuracy: true, timeout: 10000 },
                          );
                        }}
                      >
                        Use my GPS
                      </button>
                    )}
                    {locationFix && (
                      <p role="status">
                        GPS to share: {locationFix.latitude.toFixed(5)}, {locationFix.longitude.toFixed(5)}{" "}
                        <button type="button" className="secondary" disabled={locationUpdate.isPending} onClick={() => setLocationFix(null)}>Remove</button>
                      </p>
                    )}
                    <ErrorBox error={locationError || locationUpdate.error} />
                    {locationUpdate.isSuccess && <p role="status">Location update sent for dispatch review.</p>}
                    <button className="primary" disabled={locationUpdate.isPending || (!locationFix && !locationEntrance && locationNote.trim().length < 3)}>
                      Send location update
                    </button>
                  </form>
                </Panel>
                <Panel title="Attach Photo or Audio Evidence">
                  <p className="muted">
                    JPEG, PNG, WebP, WAV or WebM (Maximum 10 MB). Evidence is securely stored and accessible to dispatch operators.
                  </p>
                  <label className="upload">
                    {uploading ? "Uploading…" : "Choose evidence file"}
                    <input
                      disabled={uploading}
                      type="file"
                      accept="image/jpeg,image/png,image/webp,audio/wav,audio/webm"
                      onChange={async (e) => {
                        const file = e.target.files?.[0];
                        if (!file) return;
                        setUploadError(null);
                        setUploaded(false);
                        setUploading(true);
                        const data = new FormData();
                        data.append("file", file);
                        try {
                          await api(
                            "/public/track/" + code + "/evidence",
                            "POST",
                            data,
                          );
                          setUploaded(true);
                        } catch (error) {
                          setUploadError(error);
                        } finally {
                          setUploading(false);
                        }
                      }}
                    />
                  </label>
                  <ErrorBox error={uploadError} />
                  {uploaded && (
                    <p role="status" className="success" style={{ color: "#10b981", marginTop: "0.5rem" }}>
                      ✓ Evidence uploaded and attached to case.
                    </p>
                  )}
                </Panel>
              </>
            )}
          </>
        )}
      </main>
    </>
  );
}
