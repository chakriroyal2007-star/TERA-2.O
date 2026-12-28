import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, date, requestId } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";
import { PublicNav } from "./Public";

type Coordinates = { latitude: number; longitude: number };
type CheckIn = {
  id: string;
  recipient: string;
  status: "active" | "sending" | "retrying" | "submitted" | "failed" | "safe" | "cancelled";
  deadline: string;
  location_at: string | null;
  shared_until: string | null;
};

const states: Record<CheckIn["status"], string> = {
  active: "Check-in scheduled",
  sending: "Sending missed check-in email",
  retrying: "Email delivery unconfirmed. TERA will retry.",
  submitted: "Email accepted by the mail provider",
  failed: "Contact email could not be confirmed. Contact them directly.",
  safe: "Checked in safely",
  cancelled: "Cancelled",
};

export function SafetyCheckIns({ userId }: { userId: string }) {
  const [recipient, setRecipient] = useState("");
  const [minutes, setMinutes] = useState(30);
  const [fix, setFix] = useState<Coordinates>();
  const [locationStatus, setLocationStatus] = useState("");
  const [clock, setClock] = useState(Date.now());
  const attempt = useRef<{ payload: string; key: string }>();
  const q = useQuery({
    queryKey: ["safety-check-ins", userId],
    queryFn: () => api<{ enabled: boolean; check_ins: CheckIn[] }>("/account/safety-check-ins"),
    refetchInterval: 10000,
  });

  useEffect(() => {
    const interval = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(interval);
  }, []);

  const active = q.data?.check_ins.find((row) => row.status === "active");
  const remaining = active ? Math.max(0, Math.ceil((new Date(active.deadline).getTime() - clock) / 1000)) : 0;
  const create = useMutation({
    mutationFn: () => {
      const values = { recipient: recipient.trim(), minutes, ...fix };
      const payload = JSON.stringify(values);
      if (attempt.current?.payload !== payload) attempt.current = { payload, key: requestId() };
      return api("/account/safety-check-ins", "POST", { ...values, request_key: attempt.current.key });
    },
    onSuccess: () => {
      attempt.current = undefined;
      setFix(undefined);
      setRecipient("");
      setLocationStatus("");
      return q.refetch();
    },
  });
  const action = useMutation({
    mutationFn: ({ id, action, coordinates }: { id: string; action: string; coordinates?: Coordinates }) =>
      action === "location"
        ? api(`/account/safety-check-ins/${id}/location`, "PUT", coordinates ?? { latitude: null, longitude: null })
        : api(`/account/safety-check-ins/${id}/${action}`, "POST"),
    onSuccess: () => q.refetch(),
  });
  const capture = (callback: (coordinates: Coordinates) => void) => {
    if (!navigator.geolocation) {
      setLocationStatus("Location is unavailable on this device.");
      return;
    }
    setLocationStatus("Getting your location…");
    navigator.geolocation.getCurrentPosition(({ coords }) => {
      callback({ latitude: coords.latitude, longitude: coords.longitude });
      setLocationStatus("");
    }, () => setLocationStatus("Location unavailable. You can use a check-in without GPS."),
    { enableHighAccuracy: true, maximumAge: 0, timeout: 8000 });
  };

  return (
    <>
      <PageHead eyebrow="Women’s Safety" title="Get Home Safely">
        Set a deadline and choose someone you trust. TERA emails you a reminder and attempts to email your contact if you miss the deadline.
      </PageHead>
      <p><Link to="/safety">Open SOS</Link> · <a href="tel:112">Call 112</a></p>
      <ErrorBox error={q.error || create.error || action.error} />
      {q.isPending && <Loading />}
      {active && (
        <Panel title="Your active check-in">
          <p>Check in by {date(active.deadline)}. Trusted contact {active.recipient}.</p>
          <p>{remaining ? `${Math.floor(remaining / 60)}m ${remaining % 60}s remaining` : "Check-in overdue"}</p>
          {remaining > 0 && remaining <= 120 && <p role="status">Your check-in is due soon. Check in now if you are safe.</p>}
          {active.location_at && <p>Last location saved {date(active.location_at)}.</p>}
          <div className="data-form">
            <button className="primary" disabled={action.isPending} onClick={() => action.mutate({ id: active.id, action: "safe" })}>I’m safe</button>
            {remaining > 0 && <button className="secondary" disabled={action.isPending || !!locationStatus.startsWith("Getting")} onClick={() =>
              capture((coordinates) => action.mutate({ id: active.id, action: "location", coordinates }))}>Update optional GPS</button>}
            {remaining > 0 && active.location_at && <button className="secondary" disabled={action.isPending} onClick={() => action.mutate({ id: active.id, action: "location" })}>Remove GPS</button>}
            <button className="secondary" disabled={action.isPending} onClick={() => action.mutate({ id: active.id, action: "cancel" })}>Cancel check-in</button>
          </div>
        </Panel>
      )}
      {q.data && !q.data.enabled && <p role="status">Trusted-contact emailing is unavailable on this deployment.</p>}
      {q.data?.enabled && !active && (
        <Panel title="Start a timed check-in">
          <form className="data-form" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
            <label>Trusted contact email<input required type="email" maxLength={254} value={recipient} onChange={(event) => setRecipient(event.target.value)} /></label>
            <label>Check in within<select value={minutes} onChange={(event) => setMinutes(Number(event.target.value))}>
              {[5, 15, 30, 60, 120, 240, 480, 720].map((value) => <option key={value} value={value}>{value} minutes</option>)}
            </select></label>
            <p>The contact receives a private link if you miss the deadline. It expires two hours after the deadline. GPS is optional.</p>
            <button type="button" className="secondary" disabled={create.isPending || locationStatus.startsWith("Getting")} onClick={() => capture(setFix)}>Add current GPS</button>
            {fix && <button type="button" className="secondary" onClick={() => setFix(undefined)}>Remove saved GPS from this check-in</button>}
            <button className="primary" disabled={create.isPending || locationStatus.startsWith("Getting")}>Start check-in</button>
          </form>
        </Panel>
      )}
      {locationStatus && <p role="status">{locationStatus}</p>}
      {!!q.data?.check_ins.some((row) => row.status !== "active") && (
        <Panel title="Previous check-ins">
          <ul>{q.data.check_ins.filter((row) => row.status !== "active").map((row) => (
            <li key={row.id}>
              {date(row.deadline)} · {states[row.status]}
              {["submitted", "sending", "retrying"].includes(row.status) && (
                <button className="secondary" disabled={action.isPending} onClick={() => action.mutate({ id: row.id, action: "safe" })}>I’m safe · close this alert</button>
              )}
            </li>
          ))}</ul>
        </Panel>
      )}
    </>
  );
}

export function SafetyContact() {
  const [id, token] = window.location.hash.slice(1).split(".");
  const q = useQuery({
    queryKey: ["safety-contact", id, token],
    queryFn: () => api<Coordinates & { name: string; deadline: string; location_at: string | null }>(
      "/public/safety-contact", "POST", { id, token }, false,
    ),
    enabled: !!id && !!token,
    retry: false,
    gcTime: 0,
    refetchInterval: 10000,
  });
  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="Trusted contact" title="Missed safety check-in">
          Try contacting the person who chose you directly. If you believe they are in immediate danger in India, <a href="tel:112">call 112</a>.
        </PageHead>
        {(!id || !token || q.isError) && <p role="status">This private link is unavailable or has expired.</p>}
        {q.isFetching && !q.data && <Loading />}
        {q.data && !q.isError && (
          <Panel title="Last shared information">
            <p>{q.data.name} was due to check in at {date(q.data.deadline)}.</p>
            {q.data.location_at ? <>
              <p>Location saved {date(q.data.location_at)}. Their current location may have changed.</p>
              <a href={`https://www.google.com/maps/search/?api=1&query=${q.data.latitude},${q.data.longitude}`} target="_blank" rel="noreferrer">Open last shared location</a>
            </> : <p>No location was shared.</p>}
          </Panel>
        )}
      </main>
    </>
  );
}
