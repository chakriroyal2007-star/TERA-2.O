import { Link } from "react-router-dom";
import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { ErrorBox, Panel } from "./components";

type Station = { id: string; name: string; phone?: string };
type Handoff = {
  status: "prepared" | "unconfirmed" | "acknowledged" | "en_route";
  acknowledgement_id: string | null;
  payload: {
    case_id: string | null; category: string; priority: string; reported_at: string;
    address: string; latitude: number; longitude: number; people_needing_assistance: number | null;
    drill?: boolean; verified_summary: string; station: Station | null;
  };
};
type HandoffView = {
  station: Station | null; candidates: Station[]; can_prepare: boolean; has_exact_pin: boolean;
  gateway_configured: boolean; drill_enabled?: boolean; handoff: Handoff | null;
};

export function PoliceHandoff({ incidentId }: { incidentId: string }) {
  const [open, setOpen] = useState(false);
  const [summary, setSummary] = useState("");
  const [recipientId, setRecipientId] = useState("");
  const [acknowledgement, setAcknowledgement] = useState("");
  const [copyStatus, setCopyStatus] = useState("");
  const path = `/incidents/${encodeURIComponent(incidentId)}/police-handoff`;
  const info = useQuery({ queryKey: [path], queryFn: () => api<HandoffView>(path), enabled: open, retry: false,
    refetchInterval: (query) => query.state.data?.drill_enabled ? 1500 : false });
  const submit = useMutation({ mutationFn: (body: object) => api<Handoff>(path, "POST", body),
    onSuccess: () => { void info.refetch(); } });
  const data = info.data;
  const handoff = data?.drill_enabled ? data.handoff : submit.data ?? data?.handoff;
  const station = handoff ? handoff.payload.station : data?.candidates.find(({ id }) => id === recipientId);
  const canSend = Boolean(station && data?.gateway_configured && data.candidates.some(({ id }) => id === station.id));
  const payload = handoff?.payload;

  return <Panel title="Police coordination">
    <button className="secondary" type="button" onClick={() => setOpen(!open)} aria-expanded={open}>
      {open ? "Hide police handoff" : "Open police handoff"}
    </button>
    {open && <div className="data-form">
      <ErrorBox error={info.error ?? submit.error} />
      {info.isPending && <p role="status">Checking verified police coverage…</p>}
      {data && <>
        {station ? <p>Selected station: <strong>{station.name}</strong>{" "}
          {station.phone && <a href={`tel:${station.phone}`}>{station.phone}</a>}</p> :
          <p>Use <a href="tel:112">112</a> to reach the control room if station jurisdiction is unclear.</p>}
        {!handoff && (!data.can_prepare || !data.has_exact_pin) && <p>Verify the case and confirm its exact pin first.</p>}
        {!handoff && data.can_prepare && data.has_exact_pin && <form className="data-form" onSubmit={(event) => {
          event.preventDefault();
          submit.mutate({ summary: summary.trim(), station_id: station?.id ?? null });
        }}>
          <label>Police recipient
            <select required value={recipientId} onChange={(event) => setRecipientId(event.target.value)}>
              <option value="">Choose a confirmed recipient</option>
              {data.candidates.map(({ id, name }, index) => <option key={id} value={id}>{name}{index === 0 ? " (nearest candidate)" : ""}</option>)}
              <option value=":control-room">Emergency control room by phone</option>
            </select>
          </label>
          <label>Verified details to share with police
            <textarea required minLength={10} maxLength={2000} value={summary}
              onChange={(event) => setSummary(event.target.value)} />
          </label>
          <button className="primary" type="submit" disabled={submit.isPending || !recipientId || summary.trim().length < 10}>
            {canSend ? "Send police handoff" : "Prepare police handoff"}
          </button>
        </form>}
        {handoff && payload?.drill && <>
          <p role="status">{handoff.status === "en_route" ? "Drill unit en route"
            : handoff.status === "acknowledged" ? `Drill accepted by ${handoff.acknowledgement_id}`
            : "Drill alert queued · Awaiting station acknowledgement"}</p>
          <Link to="/app/police-alert-drill">Open station drill receiver (test administrator)</Link>
        </>}
        {handoff && payload && !payload.drill && <>
          <p role="status">{handoff.status === "acknowledged"
            ? `Police acknowledgement recorded: ${handoff.acknowledgement_id}`
            : handoff.status === "unconfirmed" ? "Delivery unconfirmed. Call the verified station or 112."
            : "Handoff prepared for the operator to relay."}</p>
          <p>Case {payload.case_id ?? "unavailable"} · {payload.reported_at}</p>
          <p>{payload.address} · {payload.latitude}, {payload.longitude}</p>
          <p>{payload.verified_summary}</p>
          <button className="secondary" type="button" onClick={async () => {
            try {
              await navigator.clipboard.writeText([
                `Case ${payload.case_id}`, `Reported ${payload.reported_at}`, `Priority ${payload.priority}`,
                `Location: ${payload.address} (${payload.latitude}, ${payload.longitude})`,
                `People reported needing help: ${payload.people_needing_assistance ?? "unknown"}`,
                payload.verified_summary,
              ].join("\n"));
              setCopyStatus("Police handoff copied.");
            } catch {
              setCopyStatus("Select the handoff text to copy it.");
            }
          }}>Copy police handoff</button>
          {copyStatus && <p role="status">{copyStatus}</p>}
          {handoff.status !== "acknowledged" && <>
            {canSend && <button className="secondary" type="button" disabled={submit.isPending}
              onClick={() => submit.mutate({})}>Retry police delivery</button>}
            <form className="data-form" onSubmit={(event) => {
              event.preventDefault();
              submit.mutate({ acknowledgement_id: acknowledgement.trim() });
            }}>
              <label>Police acknowledgement reference or contact name
                <input required minLength={2} maxLength={160} value={acknowledgement}
                  onChange={(event) => setAcknowledgement(event.target.value)} />
              </label>
              <button className="secondary" type="submit" disabled={submit.isPending || acknowledgement.trim().length < 2}>
                Record police acknowledgement
              </button>
            </form>
          </>}
        </>}
      </>}
    </div>}
  </Panel>;
}
