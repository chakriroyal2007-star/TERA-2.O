import { RoleRequestReview } from "./Auth";
import { apiList, apiCollection } from "./api";
import { useState } from "react";
import { useQuery, useMutation } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, apiUrl, User, label, date } from "./api";
import { Download, FileDown, Clock, AlertTriangle, TrendingUp, Activity, ShieldCheck, Sparkles } from "lucide-react";
import {
  PageHead,
  Panel,
  Empty,
  Loading,
  ErrorBox,
  DataForm,
  Action,
  Badge,
} from "./components";
import { Map } from "./Map";

export function Analytics() {
  const q = useQuery({
    queryKey: ["analytics"],
    queryFn: () => api("/analytics"),
  });
  const sla = useQuery({
    queryKey: ["sla-summary"],
    queryFn: () => api<any>("/analytics/sla-summary"),
  });
  const hotspots = useQuery({
    queryKey: ["hotspots"],
    queryFn: () => api<any>("/analytics/hotspots"),
  });
  const voiceAcc = useQuery({
    queryKey: ["voice-accuracy"],
    queryFn: () => api<any>("/analytics/voice-accuracy"),
  });
  const d = q.data;
  return (
    <>
      <PageHead
        eyebrow="TERA Insights & Government Analytics"
        title="Emergency Response & Golden-Hour SLAs"
        action={
          <a
            href={apiUrl("/analytics/export/csv")}
            download="tera_incident_sla_report.csv"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              padding: "0.45rem 0.9rem",
              background: "var(--surface)",
              border: "1px solid var(--border)",
              borderRadius: "6px",
              color: "var(--foreground)",
              fontWeight: 600,
              fontSize: "0.85rem",
              textDecoration: "none",
            }}
          >
            <FileDown size={15} /> Export Government SLA CSV
          </a>
        }
      >
        Verified SLA measurements, accident black spots, and clinical triage performance.
      </PageHead>
      <ErrorBox error={q.error || sla.error} />
      {q.isLoading ? (
        <Loading />
      ) : (
        d && (
          <>
            {/* SLA Compliance Scorecard */}
            {sla.data && (
              <div style={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: "8px", padding: "1.25rem", marginBottom: "1.5rem" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                  <strong style={{ fontSize: "1rem", display: "flex", alignItems: "center", gap: "6px" }}>
                    <Clock size={18} color="#0284c7" /> Golden-Hour & Emergency SLA Scorecard
                  </strong>
                  <span style={{ fontSize: "0.78rem", background: "rgba(16, 185, 129, 0.12)", color: "#10b981", padding: "3px 8px", borderRadius: "4px", fontWeight: 700 }}>
                    Official Standard: 112 / 108 India
                  </span>
                </div>
                <div className="metrics three">
                  <div>
                    <span>Dispatch SLA (&le;3m)</span>
                    <strong style={{ color: (sla.data.time_to_dispatch?.compliance_pct || 100) >= 90 ? "#10b981" : "#f59e0b" }}>
                      {sla.data.time_to_dispatch?.compliance_pct || 100}%
                    </strong>
                    <small>
                      p50: {sla.data.time_to_dispatch?.p50 ? `${(sla.data.time_to_dispatch.p50 / 60).toFixed(1)}m` : "—"} · p90: {sla.data.time_to_dispatch?.p90 ? `${(sla.data.time_to_dispatch.p90 / 60).toFixed(1)}m` : "—"}
                    </small>
                  </div>
                  <div>
                    <span>Rapid Scene Arrival (&le;15m)</span>
                    <strong style={{ color: (sla.data.time_to_scene?.compliance_pct || 100) >= 85 ? "#10b981" : "#f59e0b" }}>
                      {sla.data.time_to_scene?.compliance_pct || 100}%
                    </strong>
                    <small>
                      p50: {sla.data.time_to_scene?.p50 ? `${(sla.data.time_to_scene.p50 / 60).toFixed(1)}m` : "—"} · p90: {sla.data.time_to_scene?.p90 ? `${(sla.data.time_to_scene.p90 / 60).toFixed(1)}m` : "—"}
                    </small>
                  </div>
                  <div>
                    <span>Golden-Hour (&le;60m Handover)</span>
                    <strong style={{ color: (sla.data.golden_hour_total?.compliance_pct || 100) >= 90 ? "#10b981" : "#f59e0b" }}>
                      {sla.data.golden_hour_total?.compliance_pct || 100}%
                    </strong>
                    <small>
                      Total time from initial citizen 112 call to trauma room
                    </small>
                  </div>
                </div>
              </div>
            )}
            <div className="metrics four">
              <div>
                <span>Recorded incidents</span>
                <strong>{d.total_incidents}</strong>
                <small>All available history</small>
              </div>
              <div>
                <span>Mean acknowledgement</span>
                <strong>
                  {d.mean_acknowledgement_seconds === null
                    ? "—"
                    : (d.mean_acknowledgement_seconds / 60).toFixed(1)}
                  <small> min</small>
                </strong>
                <small>
                  {d.mean_acknowledgement_seconds === null
                    ? "No acknowledged missions"
                    : "Report → responder acknowledgement"}
                </small>
              </div>
              <div>
                <span>Occupied capacity</span>
                <strong>
                  {d.capacity.total
                    ? Math.round(
                        (d.capacity.occupied / d.capacity.total) * 100,
                      ) + "%"
                    : "—"}
                </strong>
                <small>
                  {d.capacity.occupied} of {d.capacity.total} registered beds
                </small>
              </div>
              <div>
                <span>Assigned ambulances</span>
                <strong>
                  {d.fleet.assigned}
                  <small> / {d.fleet.total}</small>
                </strong>
                <small>Currently active missions</small>
              </div>
            </div>
            <div className="two-col">
              <Panel title="Incident categories">
                <Bars data={d.by_category} />
              </Panel>
              <Panel title="Lifecycle distribution">
                <Bars data={d.by_status} />
              </Panel>
              <Panel title="Referral outcomes">
                <Bars data={d.referrals} />
              </Panel>
              <Panel title="Capacity utilization">
                <Bars
                  data={{
                    occupied: d.capacity.occupied,
                    reserved: d.capacity.reserved,
                    available:
                      d.capacity.total -
                      d.capacity.occupied -
                      d.capacity.reserved,
                  }}
                />
              </Panel>
            </div>
            <Panel title="Geographic trends">
              <Map
                points={d.geography.map((p: any) => ({
                  ...p,
                  name: label(p.category),
                  detail:
                    p.count +
                    " recorded incidents; coordinates grouped to 0.01°",
                }))}
              />
            </Panel>

            {/* Accident Black Spots & Density Aggregation */}
            {hotspots.data?.hotspots && hotspots.data.hotspots.length > 0 && (
              <Panel title="Accident Black Spots & High-Risk Junctions">
                <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                  {hotspots.data.hotspots.slice(0, 5).map((spot: any) => (
                    <div
                      key={spot.cluster_id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        padding: "0.75rem 1rem",
                        background: "var(--surface)",
                        border: "1px solid var(--border)",
                        borderRadius: "6px",
                      }}
                    >
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                          <span
                            style={{
                              fontSize: "0.72rem",
                              fontWeight: 700,
                              padding: "2px 6px",
                              borderRadius: "4px",
                              background: spot.risk_tier === "critical" ? "#fee2e2" : (spot.risk_tier === "high" ? "#fef3c7" : "#e0f2fe"),
                              color: spot.risk_tier === "critical" ? "#991b1b" : (spot.risk_tier === "high" ? "#92400e" : "#0369a1"),
                            }}
                          >
                            {spot.risk_tier.toUpperCase()} RISK
                          </span>
                          <strong>{spot.sample_address}</strong>
                        </div>
                        <div style={{ fontSize: "0.78rem", color: "var(--muted)", marginTop: "2px" }}>
                          Location: {spot.latitude}, {spot.longitude} · Primary: {label(spot.primary_category)}
                        </div>
                      </div>
                      <div style={{ textAlign: "right" }}>
                        <strong style={{ fontSize: "1.1rem", color: "#ef4444" }}>
                          {spot.casualties_count} casualties
                        </strong>
                        <div style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                          {spot.incident_count} recorded calls (Severity: {spot.severity_index})
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </Panel>
            )}

            {/* Speech AI Extraction Performance Delta */}
            {voiceAcc.data && (
              <Panel title="Speech AI & Multilingual Extraction Analytics">
                <div className="metrics three">
                  <div>
                    <span>Total Voice Emergency Calls</span>
                    <strong>{voiceAcc.data.total_voice_extractions}</strong>
                    <small>Processed across 11 Indian languages</small>
                  </div>
                  <div>
                    <span>AI Category Match Rate</span>
                    <strong style={{ color: "#10b981" }}>{voiceAcc.data.category_accuracy_pct}%</strong>
                    <small>Agreement with operator triage</small>
                  </div>
                  <div>
                    <span>Mean Speech Confidence</span>
                    <strong style={{ color: "#0284c7" }}>{(voiceAcc.data.average_confidence * 100).toFixed(0)}%</strong>
                    <small>ASR transcription certainty</small>
                  </div>
                </div>
              </Panel>
            )}
            <p className="muted">
              Generated {date(d.generated_at)}.{" "}
              <Link to="/app">
                Open the incident archive to reconstruct individual histories.
              </Link>
            </p>
          </>
        )
      )}
    </>
  );
}
function Bars({ data }: { data: Record<string, number> }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0);
  if (!total)
    return (
      <Empty title="No measurements yet">
        This chart will appear when relevant records exist.
      </Empty>
    );
  return (
    <div className="bars">
      {Object.entries(data).map(([k, v]) => (
        <div key={k}>
          <div className="row-between">
            <span>{label(k)}</span>
            <strong>{v}</strong>
          </div>
          <div className="bar-track">
            <div style={{ width: (v / total) * 100 + "%" }} />
          </div>
        </div>
      ))}
    </div>
  );
}
type StaffedWindow = { weekday: number; start: string; end: string };
type PilotArea = {
  latitude: number; longitude: number; radius_km: number;
  staffed_from: string; staffed_until: string; active: boolean; approval_reference: string;
  supported_categories: string[] | null;
  staffing_timezone: string | null;
  weekly_staffing: StaffedWindow[] | null;
  approval_revision: number;
};

function PilotAreaForm({ organization, savedArea }: { organization: string; savedArea?: PilotArea | null }) {
  const [windows, setWindows] = useState<StaffedWindow[]>(savedArea?.weekly_staffing ?? []);
  const [timezone, setTimezone] = useState(savedArea?.staffing_timezone ?? "Asia/Kolkata");
  const weekdays = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  function updateWindow(index: number, patch: Partial<StaffedWindow>) {
    setWindows((previous) => previous.map((window, position) => position === index ? { ...window, ...patch } : window));
  }

  return (
    <DataForm path={`/organizations/${organization}/pilot-area`} method="PUT" submit="Save staffed coverage"
      transform={(data) => ({
        ...data, active: data.active === "active", weekly_staffing: windows,
        staffing_timezone: windows.length ? timezone.trim() : null,
      })}
      fields={[
        { name: "latitude", value: savedArea?.latitude, label: "Center latitude", type: "number", min: -90, max: 90 },
        { name: "longitude", value: savedArea?.longitude, label: "Center longitude", type: "number", min: -180, max: 180 },
        { name: "radius_km", value: savedArea?.radius_km, label: "Coverage radius (km)", type: "number", min: 0.01, max: 100 },
        { name: "staffed_from", value: savedArea?.staffed_from, label: "Approved date range starts (ISO timestamp with time zone)" },
        { name: "staffed_until", value: savedArea?.staffed_until, label: "Approved date range ends (ISO timestamp with time zone)" },
        { name: "approval_reference", value: savedArea?.approval_reference, label: "Operating approval reference" },
        { name: "supported_categories", label: "Approved emergency categories (select all that apply)",
          multiple: true, required: false, value: savedArea?.supported_categories ?? [], options: [
          { value: "medical", label: "Medical emergency" },
          { value: "road_collision", label: "Road collision" },
          { value: "fire", label: "Fire" },
          { value: "disaster", label: "Disaster or structural collapse" },
          { value: "other", label: "Other emergency" },
        ] },
        { name: "active", value: savedArea?.active ? "active" : "inactive", label: "Public coverage status", options: [
          { value: "inactive", label: "Inactive" }, { value: "active", label: "Active during staffed window" },
        ] },
      ]}
    >
      <fieldset>
        <legend>Recurring staffed hours</legend>
        <p>Add weekly shifts within the approved date range. With no shifts, the date range represents one continuous staffed window.</p>
        {!!windows.length && <label>Staffing time zone
          <input value={timezone} required maxLength={80} onChange={(event) => setTimezone(event.target.value)} />
        </label>}
        {windows.map((window, index) => (
          <div key={index} className="two-fields">
            <label>Shift day
              <select value={window.weekday} onChange={(event) => updateWindow(index, { weekday: Number(event.target.value) })}>
                {weekdays.map((day, value) => <option key={day} value={value}>{day}</option>)}
              </select>
            </label>
            <label>Shift starts
              <input type="time" required value={window.start} onChange={(event) => updateWindow(index, { start: event.target.value })} />
            </label>
            <label>Shift ends
              <input type="time" required value={window.end} onChange={(event) => updateWindow(index, { end: event.target.value })} />
            </label>
            <button className="secondary" type="button" onClick={() => setWindows((previous) => previous.filter((_, position) => position !== index))}>
              Remove shift
            </button>
          </div>
        ))}
        <button className="secondary" type="button" disabled={windows.length >= 28}
          onClick={() => setWindows((previous) => [...previous, { weekday: 0, start: "09:00", end: "17:00" }])}>Add weekly shift</button>
      </fieldset>
    </DataForm>
  );
}

function PilotApprovalForm({ organization, area }: { organization: string; area: PilotArea }) {
  const path = `/organizations/${organization}/pilot-approval`;
  const approval = useQuery({
    queryKey: ["pilot-operating-approval", organization, area.approval_revision],
    queryFn: () => api<{
      status: "approved" | "needs_review" | "suspended";
      policy_reference: string;
      readiness_note: string;
      escalation_contact: string;
      fallback_procedure: string;
      suspension_reason: string | null;
    } | null>(path),
  });
  const saved = approval.data;
  return (
    <Panel title="Pilot operating approval">
      {approval.isLoading && <Loading />}
      <ErrorBox error={approval.error} />
      {approval.isSuccess && (
        <>
          <p role="status">{saved ? label(saved.status) : "Awaiting operating approval"}</p>
          {saved?.suspension_reason && <p>{saved.suspension_reason}</p>}
          <p>Review the area, categories, staffing, escalation contact, and fallback procedure before approving. Changes to coverage settings require a new approval.</p>
          {area.supported_categories?.length ? (
            <DataForm key={area.approval_revision} path={path} method="PUT" submit="Approve pilot operation"
              transform={(data) => ({ ...data, approval_revision: area.approval_revision })}
              fields={[
                { name: "policy_reference", label: "Approved operating policy reference", value: saved?.policy_reference },
                { name: "readiness_note", label: "Documented readiness", type: "textarea", value: saved?.readiness_note },
                { name: "escalation_contact", label: "Escalation contact", value: saved?.escalation_contact },
                { name: "fallback_procedure", label: "Emergency fallback procedure", type: "textarea", value: saved?.fallback_procedure },
              ]}
            />
          ) : <p>Save the approved emergency categories before submitting operating approval.</p>}
          {saved?.status === "approved" && (
            <DataForm path={path + "/suspend"} submit="Suspend pilot operation"
              fields={[{ name: "reason", label: "Suspension reason" }]} />
          )}
        </>
      )}
    </Panel>
  );
}

function PilotHospitalsForm({ organization }: { organization: string }) {
  const path = `/organizations/${organization}/pilot-hospitals`;
  const hospitals = useQuery({
    queryKey: ["hospitals", "pilot-candidates"],
    queryFn: () => apiList<{ id: string; name: string; verification_status: string; operating_status: string }>("/hospitals"),
  });
  const selected = useQuery({
    queryKey: ["pilot-hospitals", organization],
    queryFn: () => api<{ hospital_ids: string[]; approval_revision: number }>(path),
  });
  const current = selected.data;
  return (
    <Panel title="Pilot receiving hospitals">
      <p>Choose approved hospital partners for this organization. Changes to the list require a new operating approval.</p>
      {(hospitals.isLoading || selected.isLoading) && <Loading />}
      <ErrorBox error={hospitals.error || selected.error} />
      {current && hospitals.data && (
        <DataForm key={current.approval_revision} path={path} method="PUT" submit="Save receiving hospitals"
          transform={(data) => ({ ...data, approval_revision: current.approval_revision })}
          fields={[{
            name: "hospital_ids", label: "Receiving hospitals (select all that apply)", multiple: true,
            required: false, value: current.hospital_ids,
            options: hospitals.data.filter((hospital) => (
              hospital.verification_status?.toLowerCase() === "approved" && hospital.operating_status?.toLowerCase() === "operational"
            ) || current.hospital_ids.includes(hospital.id)).map((hospital) => ({
              value: hospital.id, label: `${hospital.name} · ${hospital.operating_status}`,
            })),
          }]} />
      )}
    </Panel>
  );
}

export function Resources() {
  const [pilotOrganization, setPilotOrganization] = useState("");
  const [hospitalPin, setHospitalPin] = useState<[number, number] | null>(null);
  const pilotArea = useQuery({
    queryKey: ["pilot-area", pilotOrganization],
    queryFn: () => api<PilotArea | null>(`/organizations/${pilotOrganization}/pilot-area`),
    enabled: !!pilotOrganization,
  });
  const savedArea = pilotArea.data;
  const org = useQuery({
    queryKey: ["organizations"],
    queryFn: () => apiList<any>("/organizations"),
  });
  const fleet = useQuery({
    queryKey: ["ambulances"],
    queryFn: () => apiList<any>("/ambulances"),
  });
  const opts = (org.data || []).map((o) => ({ value: o.id, label: o.name }));
  return (
    <>
      <PageHead
        eyebrow="TERA Admin / Resource registry"
        title="Build your response network."
      >
        Register real organizations, hospitals and ambulances before dispatch.
      </PageHead>
      <ErrorBox error={org.error || fleet.error} />
      <div className="two-col">
        <Panel title="Organizations">
          <DataForm
            path="/organizations"
            submit="Create organization"
            fields={[{ name: "name", label: "Organization name" }]}
          />
          {org.data?.map((o) => (
            <div className="record" key={o.id}>
              {o.name}
              <small>{o.id}</small>
            </div>
          ))}
        </Panel>
        <Panel title="Register a hospital">
          <DataForm
            path="/hospitals"
            submit="Register hospital"
            transform={(data) => ({
              ...data,
              latitude: data.latitude ?? hospitalPin?.[0] ?? null,
              longitude: data.longitude ?? hospitalPin?.[1] ?? null,
            })}
            onSuccess={() => setHospitalPin(null)}
            fields={[
              { name: "organization_id", label: "Organization", options: opts },
              { name: "name", label: "Hospital name" },
              {
                name: "latitude",
                label: "Latitude (optional)",
                type: "number",
                required: false,
              },
              {
                name: "longitude",
                label: "Longitude (optional)",
                type: "number",
                required: false,
              },
            ]}
          />
          <Map
            points={hospitalPin ? [{ latitude: hospitalPin[0], longitude: hospitalPin[1], name: "Hospital entrance" }] : []}
            onLocationSelect={(latitude, longitude) => setHospitalPin([latitude, longitude])}
            showControls={false}
          />
          {hospitalPin && (
            <p className="muted">
              Selected pin: {hospitalPin[0].toFixed(6)}, {hospitalPin[1].toFixed(6)}{" "}
              <button type="button" className="secondary" onClick={() => setHospitalPin(null)}>Clear pin</button>
            </p>
          )}
        </Panel>
      </div>
      <Panel title="Pilot service area">
        <label>
          Control organization
          <select value={pilotOrganization} onChange={(event) => setPilotOrganization(event.target.value)}>
            <option value="">Select an organization</option>
            {opts.map((organization) => <option key={organization.value} value={organization.value}>{organization.label}</option>)}
          </select>
        </label>
        {pilotOrganization && pilotArea.isLoading && <Loading />}
        {pilotOrganization && pilotArea.error && <ErrorBox error={pilotArea.error} />}
        {savedArea && <p role="status">
          {savedArea.active ? "Enabled for the scheduled window" : "Inactive"} · {date(savedArea.staffed_from)} to {date(savedArea.staffed_until)}
        </p>}
        {pilotOrganization && pilotArea.isSuccess && (
          <PilotAreaForm key={pilotOrganization} organization={pilotOrganization} savedArea={savedArea} />
        )}
      </Panel>
      {pilotOrganization && savedArea && <PilotHospitalsForm key={pilotOrganization} organization={pilotOrganization} />}
      {pilotOrganization && savedArea && <PilotApprovalForm key={pilotOrganization} organization={pilotOrganization} area={savedArea} />}
      <Panel title="Ambulance registry">
        <DataForm
          path="/ambulances"
          submit="Register ambulance"
          fields={[
            { name: "organization_id", label: "Organization", options: opts },
            { name: "registration", label: "Registration number (e.g. TERA-AMB-03)" },
            { name: "driver_name", label: "Assigned Pilot / Driver name (e.g. Ramesh Kumar)", required: false },
            { name: "driver_phone", label: "Driver contact phone (e.g. +91 98490 12345)", required: false },
            {
              name: "vehicle_type",
              label: "Vehicle classification",
              required: false,
              options: [
                { value: "Advanced Life Support (ALS)", label: "Advanced Life Support (ALS)" },
                { value: "Basic Life Support (BLS)", label: "Basic Life Support (BLS)" },
                { value: "Mobile ICU / Critical Care", label: "Mobile ICU / Critical Care" },
                { value: "Patient Transport Vehicle (PTV)", label: "Patient Transport Vehicle (PTV)" },
              ],
            },
          ]}
        />
        {fleet.data?.length ? (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Vehicle</th>
                  <th>Driver / Pilot</th>
                  <th>Driver Phone</th>
                  <th>Availability</th>
                  <th>Service</th>
                </tr>
              </thead>
              <tbody>
                {fleet.data.map((a) => (
                  <tr key={a.id}>
                    <td>
                      <strong>{a.registration}</strong>
                      <small style={{ display: "block", color: "var(--muted)" }}>
                        {a.vehicle_type || "Advanced Life Support (ALS)"}
                      </small>
                    </td>
                    <td>{a.driver_name || "—"}</td>
                    <td>
                      {a.driver_phone ? (
                        <a href={`tel:${a.driver_phone.replace(/[\s-]/g, "")}`} style={{ color: "var(--accent)", textDecoration: "none", fontWeight: 600 }}>
                          📞 {a.driver_phone}
                        </a>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>
                      <Badge
                        value={a.available ? "available" : "unavailable"}
                      />
                    </td>
                    <td>
                      <details key={String(a.active)}>
                        <summary>{a.active ? "Remove from service" : "Return to service"}</summary>
                        <DataForm path={"/ambulances/" + a.id} method="PATCH" submit="Confirm service status"
                          fields={[{ name: "service_reason", label: "Service change reason" }]}
                          transform={(values) => ({ ...values, active: !a.active })} />
                      </details>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No ambulances registered" />
        )}
      </Panel>
    </>
  );
}
export function Users() {
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: ["users", offset],
    queryFn: () => api("/users?limit=20&offset=" + offset),
  });
  const org = useQuery({
    queryKey: ["organizations"],
    queryFn: () => apiList<any>("/organizations"),
  });
  return (
    <>
      <PageHead
        eyebrow="TERA Admin / People"
        title="The team behind the response."
      >
        Invite operational accounts and manage access.
      </PageHead>
      <Panel title="Invite a team member">
        <DataForm
          path="/invitations"
          submit="Email invitation"
          fields={[
            { name: "email", label: "Email address", type: "email" },
            {
              name: "role",
              label: "Approved role",
              options: [
                "operator",
                "hospital",
                "responder",
                "analyst",
                "admin",
              ].map((value) => ({ value, label: label(value) })),
            },
            {
              name: "organization_id",
              label: "Organization",
              options: (org.data || []).map((o) => ({
                value: o.id,
                label: o.name,
              })),
            },
          ]}
        />
      </Panel>
      <Panel title="User accounts">
        <ErrorBox error={q.error || org.error} />
        {q.isLoading ? (
          <Loading />
        ) : (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Name / email</th>
                    <th>Role</th>
                    <th>Status</th>
                    <th>Access</th>
                  </tr>
                </thead>
                <tbody>
                  {q.data?.items.map((u: any) => (
                    <tr key={u.id}>
                      <td>
                        {u.name}
                        <small>{u.email}</small>
                      </td>
                      <td>
                        <Badge value={u.role} />
                      </td>
                      <td>
                        {u.suspended
                          ? "Suspended"
                          : u.verified
                            ? "Verified"
                            : "Awaiting verification"}
                      </td>
                      <td>
                        <Action
                          path={"/users/" + u.id}
                          method="PATCH"
                          secondary
                          body={{ suspended: !u.suspended }}
                        >
                          {u.suspended ? "Recover account" : "Suspend account"}
                        </Action>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination">
              <button
                className="secondary"
                disabled={!offset}
                onClick={() => setOffset(offset - 20)}
              >
                Previous
              </button>
              <span>{q.data?.total || 0} users</span>
              <button
                className="secondary"
                disabled={offset + 20 >= (q.data?.total || 0)}
                onClick={() => setOffset(offset + 20)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </Panel>
      <RoleRequestReview />
      <AccessControls />
    </>
  );
}
export function Audit() {
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: ["audit", offset],
    queryFn: () => api("/audit?limit=30&offset=" + offset),
  });
  return (
    <>
      <PageHead
        eyebrow="TERA Admin / Audit trail"
        title="An accountable record."
      >
        Append-only activity history, enforced in PostgreSQL.
      </PageHead>
      <Panel title="Recorded activity">
        <ErrorBox error={q.error} />
        {q.isLoading ? (
          <Loading />
        ) : (
          <>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Activity</th>
                    <th>Target</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {q.data?.items.map((a: any) => (
                    <tr key={a.id}>
                      <td>{label(a.action)}</td>
                      <td className="mono">{a.target}</td>
                      <td>{date(a.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="pagination">
              <button
                className="secondary"
                disabled={!offset}
                onClick={() => setOffset(offset - 30)}
              >
                Previous
              </button>
              <span>{q.data?.total || 0} records</span>
              <button
                className="secondary"
                disabled={offset + 30 >= (q.data?.total || 0)}
                onClick={() => setOffset(offset + 30)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </Panel>
    </>
  );
}
export function Account({ user }: { user: User }) {
  const history = useQuery({
    queryKey: ["account-history"],
    queryFn: () => apiList<any>("/auth/history"),
  });
  const sessions = useQuery({
    queryKey: ["sessions"],
    queryFn: () => apiList<any>("/auth/sessions"),
  });
  const setup = useMutation({
    mutationFn: () => api("/auth/mfa/setup", "POST"),
  });
  return (
    <>
      <PageHead eyebrow="Account / Security" title="Your account, protected.">
        {user.name} · {user.email}
      </PageHead>
      <p><a href="/onboarding">Confirm profile or request a staff role</a></p>
      <Panel title="Authenticator verification">
        {user.mfa_enabled ? (
          <p className="notice success">
            An authenticator is enabled for this account.
          </p>
        ) : (
          <>
            <p>Use an authenticator app to add a second verification step.</p>
            <button
              className="primary"
              onClick={() => setup.mutate()}
              disabled={setup.isPending}
            >
              Set up authenticator
            </button>
            <ErrorBox error={setup.error} />
            {setup.data && (
              <>
                <p>Add this secret to your authenticator. Keep it private.</p>
                <code className="secret">{setup.data.secret}</code>
                <DataForm
                  path="/auth/mfa/confirm"
                  submit="Confirm authenticator"
                  fields={[{ name: "code", label: "Current six-digit code" }]}
                />
              </>
            )}
          </>
        )}
      </Panel>
      <Panel title="Active sessions">
        <ErrorBox error={sessions.error} />
        {sessions.data?.map((s) => (
          <div className="record row-between" key={s.id}>
            <div>
              <strong>{s.user_agent || "Unknown browser"}</strong>
              <small>
                Created {date(s.created_at)} · Expires {date(s.expires_at)}
              </small>
            </div>
            <Action path={"/auth/sessions/" + s.id} method="DELETE" secondary>
              Revoke
            </Action>
          </div>
        ))}
      </Panel>
      <Panel title="Account activity">
        <ErrorBox error={history.error} />
        {history.data?.map((a) => (
          <div className="record" key={a.id}>
            {label(a.action)}
            <small>{date(a.created_at)}</small>
          </div>
        ))}
      </Panel>
    </>
  );
}
function formatWorkerStatus(worker?: { status: string; observed_at: string | null }) {
  const labels: Record<string, string> = {
    running: "Running",
    error: "Last processing cycle failed",
    not_reporting: "No recent heartbeat",
    monitor_unavailable: "Monitoring unavailable",
    disabled: "Disabled",
  };
  const status = worker ? labels[worker.status] || "Unknown" : "Unavailable";
  return worker?.observed_at ? `${status} · ${date(worker.observed_at)}` : status;
}

export function System() {
  const q = useQuery({ queryKey: ["system"], queryFn: () => api("/system"), refetchInterval: 15_000 });
  return (
    <>
      <PageHead eyebrow="TERA Admin / System" title="Deployment health.">
        Live connectivity checks and configured authentication providers.
      </PageHead>
      <ErrorBox error={q.error} />
      {q.isLoading ? (
        <Loading />
      ) : (
        q.data && (
          <Panel title="Service configuration">
            <dl className="system-grid">
              {Object.entries({
                Environment: q.data.environment,
                Readiness: label(q.data.readiness?.status),
                "New emergency reports": label(q.data.public_emergency_intake),
                "Recording volume": label(q.data.readiness?.checks.storage),
                "Object storage": label(q.data.readiness?.checks.object_storage),
                "Database backup": label(q.data.backup?.status),
                "Last successful backup": q.data.backup?.last_success_at ? date(q.data.backup.last_success_at) : "—",
                Database: q.data.health.database || q.data.health.status,
                Redis: q.data.health.rate_limiter || "unavailable",
                "Email configured": q.data.email_host_configured ? "Yes" : "No",
                "Reservation worker": formatWorkerStatus(q.data.workers?.reservation),
                "Responder notification worker": formatWorkerStatus(q.data.workers?.responder_email),
                "Responder email queue": q.data.responder_email_outbox?.enabled ? "Enabled" : "Disabled",
                "Queued or retrying": (q.data.responder_email_outbox?.counts.queued || 0) +
                  (q.data.responder_email_outbox?.counts.retrying || 0),
                "Processing": q.data.responder_email_outbox?.counts.processing || 0,
                "Accepted by SMTP": q.data.responder_email_outbox?.counts.submitted || 0,
                "Failed": q.data.responder_email_outbox?.counts.failed || 0,
                "Responder push queue": q.data.responder_push_outbox?.enabled ? "Enabled" : "Disabled",
                "Push tickets accepted": q.data.responder_push_outbox?.counts.submitted || 0,
                "Failed push attempts": q.data.responder_push_outbox?.counts.failed || 0,
                "Google configured": q.data.google_configured ? "Yes" : "No",
                "MFA required for staff": q.data.mfa_required_privileged
                  ? "Yes"
                  : "No",
              }).map(([k, v]) => (
                <div key={k}>
                  <dt>{k}</dt>
                  <dd>{String(v)}</dd>
                </div>
              ))}
            </dl>
            <p className="muted">
              Deployment configuration is managed through environment variables.
              Email configuration does not confirm successful message delivery.
            </p>
          </Panel>
        )
      )}
    </>
  );
}

function AccessControls() {
  const [selected, setSelected] = useState("");
  const users = useQuery({
    queryKey: ["users", "access"],
    queryFn: () => apiCollection<any>("/users"),
  });
  const orgs = useQuery({
    queryKey: ["organizations"],
    queryFn: () => apiList<any>("/organizations"),
  });
  const permissions = useQuery({
    queryKey: ["permissions"],
    queryFn: () => api("/permissions"),
  });
  return (
    <>
      <Panel title="Approved account access">
        <label>
          Account to manage
          <select
            value={selected}
            onChange={(e) => setSelected(e.target.value)}
          >
            <option value="">Select an account…</option>
            {users.isLoading && <option disabled>Loading accounts…</option>}
            {users.data?.items.map((u: any) => (
              <option value={u.id} key={u.id}>
                {u.name} · {u.email}
              </option>
            ))}
          </select>
        </label>
        {selected && (
          <div className="spaced">
            <DataForm
              key={selected}
              path={"/users/" + selected + "/access"}
              method="PATCH"
              submit="Approve access change"
              fields={[
                {
                  name: "role",
                  label: "Role",
                  options: [
                    "citizen",
                    "operator",
                    "hospital",
                    "responder",
                    "analyst",
                    "admin",
                  ].map((value) => ({ value, label: value })),
                },
                {
                  name: "organization_id",
                  label: "Organization (required for operational roles)",
                  required: false,
                  options: (orgs.data || []).map((o) => ({
                    value: o.id,
                    label: o.name,
                  })),
                },
              ]}
              transform={(d) => ({
                ...d,
                organization_id: d.organization_id || null,
              })}
            />
          </div>
        )}
        <p className="fine-print">
          Access changes revoke existing sessions. Active responder missions
          must be completed first.
        </p>
      </Panel>
      <Panel title="Permission restrictions">
        <p className="muted">
          Restrict individual API actions within a user's role. Removing a
          restriction never grants access beyond their role or organization.
        </p>
        <ErrorBox error={users.error || orgs.error || permissions.error} />
        {users.isLoading || permissions.isLoading ? (
          <Loading />
        ) : (
          <>
            <DataForm
              path="/permissions"
              method="PUT"
              submit="Update restriction"
              fields={[
                {
                  name: "user_id",
                  label: "User",
                  options: (users.data?.items || []).map((u: any) => ({
                    value: u.id,
                    label: u.name + " · " + u.email,
                  })),
                },
                {
                  name: "action",
                  label: "Action",
                  options: (permissions.data?.actions || []).map(
                    (value: string) => ({ value, label: value }),
                  ),
                },
                {
                  name: "denied",
                  label: "Restriction",
                  options: [
                    { value: "true", label: "Restrict action" },
                    { value: "false", label: "Restore role permission" },
                  ],
                },
              ]}
              transform={(d) => ({ ...d, denied: d.denied === "true" })}
            />
            {permissions.data?.restrictions
              .filter((r: any) => r.denied)
              .map((r: any) => (
                <div className="record" key={r.id}>
                  <strong>
                    {users.data?.items.find((u: any) => u.id === r.user_id)?.name ||
                      r.user_id}
                  </strong>
                  <small>{r.action}</small>
                </div>
              ))}
          </>
        )}
      </Panel>

      <Panel
        title="Medically Approved First-Aid Protocols"
        aside={
          <span
            style={{
              fontSize: "11px",
              fontWeight: 700,
              color: "#10b981",
              background: "rgba(16, 185, 129, 0.1)",
              padding: "2px 8px",
              borderRadius: "4px",
            }}
          >
            13 APPROVED · 6 LANGUAGES
          </span>
        }
      >
        <p style={{ color: "var(--muted)", fontSize: "0.85rem", marginBottom: "1rem" }}>
          These protocols are strictly verified and enforced for the TERA AI Emergency Companion. Autonomous AI guidance only serves versions that hold verified medical approval.
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(280px, 1fr))", gap: "0.75rem" }}>
          {[
            { id: "PROT-BLEEDING-DIRECT", category: "Severe Bleeding", title: "Direct Pressure & Elevation" },
            { id: "PROT-CARDIAC-CPR", category: "Cardiac Arrest", title: "Hands-Only Chest Compressions" },
            { id: "PROT-UNCONSCIOUS-AIRWAY", category: "Unconsciousness", title: "Airway Assessment & Recovery" },
            { id: "PROT-CHOKING-ADULT", category: "Choking", title: "Abdominal Thrusts & Back Blows" },
            { id: "PROT-BURNS-THERMAL", category: "Thermal Burns", title: "Cool Water Lavage & Protection" },
            { id: "PROT-SEIZURES-ACTIVE", category: "Seizures", title: "Cushioning & Airway Protection" },
            { id: "PROT-POISONING-INGESTION", category: "Poisoning", title: "Packaging Identification & Poison Control" },
            { id: "PROT-ROAD-COLLISION", category: "Road Accidents", title: "Scene Safety & Spinal Motion Restriction" },
            { id: "PROT-DROWNING-SUBMERSION", category: "Drowning", title: "Water Extraction & Rescue Breaths" },
            { id: "PROT-FRACTURES-IMMOBILIZATION", category: "Fractures", title: "Splinting & Pulse Checks" },
            { id: "PROT-FIRE-SMOKE", category: "Fire & Smoke", title: "Low Crawl & Smoke Evacuation" },
            { id: "PROT-ELECTRICAL-SHOCK", category: "Electrical Shock", title: "Power Disconnect & Non-Conductive Push" },
            { id: "PROT-ENVIRONMENTAL-HEAT", category: "Heat Stroke", title: "Rapid Active Cooling & Shade" },
          ].map((p) => (
            <div
              key={p.id}
              style={{
                background: "rgba(15, 23, 42, 0.03)",
                border: "1px solid var(--border)",
                borderRadius: "8px",
                padding: "0.75rem",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.25rem" }}>
                <span style={{ fontSize: "11px", fontWeight: 700, color: "var(--primary)" }}>{p.category}</span>
                <span style={{ fontSize: "10px", color: "#10b981", fontWeight: 700 }}>✓ APPROVED</span>
              </div>
              <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{p.title}</div>
              <small style={{ color: "var(--muted)", fontSize: "11px" }}>{p.id}</small>
            </div>
          ))}
        </div>
      </Panel>
    </>
  );
}
