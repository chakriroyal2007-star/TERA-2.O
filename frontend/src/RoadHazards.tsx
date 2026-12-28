import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, apiUrl, date, requestId } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";
import { Map } from "./Map";
import { PublicNav } from "./Public";

const categories = {
  poor_lighting: "Poor lighting",
  damaged_signal: "Damaged traffic signal",
  flooding: "Flooding",
  road_damage: "Pothole or road damage",
  blocked_access: "Blocked entrance or road",
  other: "Other road hazard",
};

const awarenessTopics: Partial<Record<keyof typeof categories, string>> = {
  poor_lighting: "night-crossings",
  damaged_signal: "red-lights",
  flooding: "loss-of-control",
  road_damage: "loss-of-control",
  blocked_access: "trucks",
};

const statuses = {
  reported: "Reported",
  verified: "Verified",
  assigned: "Assigned",
  fixed: "Fixed",
  duplicate: "Grouped with another report",
};
type HazardStatus = keyof typeof statuses;
type History = { status: HazardStatus; at: string }[];
type Status = { category: keyof typeof categories; status: HazardStatus; history: History; grouped: boolean };
type Hazard = Omit<Status, "grouped"> & {
  id: string; description: string; latitude: number; longitude: number;
  organization_id: string | null; duplicate_of: string | null; has_photo: boolean;
};

function HazardHistory({ history }: { history: History }) {
  return <ol>{history.map(({ status, at }) => <li key={status}>{statuses[status]} · {date(at)}</li>)}</ol>;
}

export function ReportHazard() {
  const [latitude, setLatitude] = useState("");
  const [longitude, setLongitude] = useState("");
  const [locationError, setLocationError] = useState("");
  const key = useRef<string>();
  const report = useMutation({
    mutationFn: (data: FormData) => {
      key.current ??= requestId();
      data.set("request_key", key.current);
      if (!(data.get("photo") as File | null)?.size) data.delete("photo");
      return api("/public/hazards", "POST", data);
    },
  });
  const setPin = (lat: number, lon: number) => {
    setLatitude(lat.toFixed(6));
    setLongitude(lon.toFixed(6));
    setLocationError("");
  };
  const hasPin = latitude.trim() !== "" && longitude.trim() !== ""
    && Math.abs(Number(latitude)) <= 90 && Math.abs(Number(longitude)) <= 180;

  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="Road safety" title="Report a road hazard">
          Report a condition that needs fixing. For immediate danger in India, <a href="tel:112">call 112</a>.
        </PageHead>
        <p><Link to="/hazards/status">Track a previous report</Link> · <Link to="/awareness">Watch road safety videos</Link></p>
        {report.isSuccess ? (
          <Panel title="Hazard report received">
            <p>Save this private link to see when staff verify, assign, or fix the hazard.</p>
            <Link to={`/hazards/status#${key.current}`}>Track this hazard</Link>
          </Panel>
        ) : (
          <Panel title="Where is the hazard?">
            <form className="data-form" onSubmit={(event) => {
              event.preventDefault();
              if (!report.isPending && hasPin) report.mutate(new FormData(event.currentTarget));
            }}>
              <fieldset disabled={report.isPending} className="data-form">
                <label>Hazard type<select name="category">{Object.entries(categories).map(([value, title]) =>
                  <option key={value} value={value}>{title}</option>)}</select></label>
                <label>What needs fixing?<textarea name="description" required minLength={5} maxLength={1000} /></label>
                <Map height="270px" interactive onLocationSelect={setPin} points={hasPin ? [{ latitude: Number(latitude), longitude: Number(longitude), name: "Hazard pin" }] : []} />
                <button type="button" className="secondary" onClick={() => {
                  if (!navigator.geolocation) {
                    setLocationError("Location unavailable. Choose the hazard on the map or enter its coordinates.");
                    return;
                  }
                  navigator.geolocation.getCurrentPosition(({ coords }) => setPin(coords.latitude, coords.longitude),
                    () => setLocationError("Location unavailable. Choose the hazard on the map or enter its coordinates."), { timeout: 8000 });
                }}>Use my GPS for the pin</button>
                {locationError && <p role="status">{locationError}</p>}
                <label>Latitude<input type="number" step="any" min={-90} max={90} name="latitude" value={latitude} onChange={(event) => setLatitude(event.target.value)} required /></label>
                <label>Longitude<input type="number" step="any" min={-180} max={180} name="longitude" value={longitude} onChange={(event) => setLongitude(event.target.value)} required /></label>
                <label>Photo (optional, up to 4 MB)<input name="photo" type="file" accept="image/jpeg,image/png,image/webp" /></label>
                <ErrorBox error={report.error} />
                <button className="primary" disabled={!hasPin || report.isPending}>{report.isPending ? "Sending…" : "Send hazard report"}</button>
              </fieldset>
            </form>
          </Panel>
        )}
      </main>
    </>
  );
}

export function TrackHazard() {
  const initial = window.location.hash.slice(1);
  const [reference, setReference] = useState(initial);
  const [code, setCode] = useState(initial);
  const q = useQuery({
    queryKey: ["hazard-status", code],
    queryFn: () => api<Status>("/public/hazards/status", "POST", { request_key: code }, false),
    enabled: !!code,
    retry: false,
    refetchInterval: 15000,
    gcTime: 0,
  });
  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="Road safety" title="Track a road hazard" />
        <form className="data-form" onSubmit={(event) => {
          event.preventDefault();
          setCode(reference.trim());
        }}>
          <label>Private report reference<input required maxLength={36} value={reference} onChange={(event) => setReference(event.target.value)} /></label>
          <button className="primary">Look up report</button>
        </form>
        <ErrorBox error={q.error} />
        {q.isFetching && !q.data && <Loading />}
        {q.data && (
          <Panel title={categories[q.data.category]}>
            {q.data.grouped && <p>Staff grouped this report with another report of the same hazard.</p>}
            <HazardHistory history={q.data.history} />
            {awarenessTopics[q.data.category] && <Link to={`/awareness?topic=${awarenessTopics[q.data.category]}`}>Watch a related safety video</Link>}
          </Panel>
        )}
      </main>
    </>
  );
}

function HazardActions({ item, candidates, organizations, admin, reload }: {
  item: Hazard; candidates: Hazard[]; organizations: { id: string; name: string }[]; admin: boolean;
  reload: () => unknown;
}) {
  const [organization, setOrganization] = useState("");
  const [duplicate, setDuplicate] = useState("");
  const update = useMutation({
    mutationFn: (action: string) => api(`/operations/hazards/${item.id}`, "POST", {
      action, organization_id: organization || undefined, duplicate_of: duplicate || undefined,
    }),
    onSuccess: async () => { await reload(); },
  });
  return (
    <div className="data-form">
      {item.status === "reported" && <button className="secondary" disabled={update.isPending} onClick={() => update.mutate("verified")}>Verify hazard</button>}
      {admin && item.status === "verified" && (
        <form className="data-form" onSubmit={(event) => { event.preventDefault(); update.mutate("assigned"); }}>
          <label>Responsible organization<select required value={organization} onChange={(event) => setOrganization(event.target.value)}>
            <option value="">Select a participating organization</option>
            {organizations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select></label>
          <button className="primary" disabled={!organization || update.isPending}>Assign hazard</button>
        </form>
      )}
      {item.status === "assigned" && <button className="primary" disabled={update.isPending} onClick={() => update.mutate("fixed")}>Mark fixed</button>}
      {["reported", "verified"].includes(item.status) && (
        <form className="data-form" onSubmit={(event) => { event.preventDefault(); update.mutate("duplicate"); }}>
          <label>Group with a verified nearby report
            <input list={`nearby-${item.id}`} value={duplicate} onChange={(event) => setDuplicate(event.target.value)} placeholder="Select or enter a report ID" />
            <datalist id={`nearby-${item.id}`}>{candidates.map((candidate) =>
              <option key={candidate.id} value={candidate.id}>{candidate.description}</option>)}</datalist>
          </label>
          <button className="secondary" disabled={!duplicate || update.isPending}>Group duplicate</button>
        </form>
      )}
      <ErrorBox error={update.error} />
    </div>
  );
}

export function HazardDesk({ userId, admin }: { userId: string; admin: boolean }) {
  const [offset, setOffset] = useState(0);
  const q = useQuery({
    queryKey: ["hazard-desk", userId, offset],
    queryFn: () => api<{ items: Hazard[]; has_more: boolean; organizations: { id: string; name: string }[] }>(
      `/operations/hazards?offset=${offset}`,
    ),
    refetchInterval: 15000,
  });
  return (
    <>
      <PageHead eyebrow="Road safety" title="Road hazard desk">
        Review reports, group reports of the same hazard, and track repairs.
      </PageHead>
      <ErrorBox error={q.error} />
      {q.isPending && <Loading />}
      {q.data && !q.data.items.length && <p>No hazard reports on this page.</p>}
      {q.data?.items.map((item) => {
        const candidates = q.data.items.filter((other) => {
          const lat = (other.latitude - item.latitude) * 111195;
          const longitudeGap = Math.abs(other.longitude - item.longitude);
          const lon = Math.min(longitudeGap, 360 - longitudeGap) * 111195 * Math.cos(item.latitude * Math.PI / 180);
          return other.id !== item.id && other.category === item.category
            && ["verified", "assigned", "fixed"].includes(other.status) && Math.hypot(lat, lon) <= 150;
        });
        return (
          <Panel key={item.id} title={`${categories[item.category]} · ${statuses[item.status]}`}>
            <p>{item.description}</p>
            <p><small>Report ID {item.id}</small></p>
            <p><a href={`https://www.google.com/maps/search/?api=1&query=${item.latitude},${item.longitude}`} target="_blank" rel="noreferrer">Open hazard pin</a>
              {item.has_photo && <> · <a href={apiUrl(`/operations/hazards/${item.id}/photo`)} target="_blank" rel="noreferrer">View photo</a></>}</p>
            <HazardHistory history={item.history} />
            <HazardActions item={item} candidates={candidates} organizations={q.data.organizations} admin={admin} reload={q.refetch} />
          </Panel>
        );
      })}
      <button className="secondary" disabled={!offset} onClick={() => setOffset((value) => value - 50)}>Previous reports</button>{" "}
      <button className="secondary" disabled={!q.data?.has_more} onClick={() => setOffset((value) => value + 50)}>Next reports</button>
    </>
  );
}
