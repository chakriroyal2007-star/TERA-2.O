import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, label } from "./api";
import { ErrorBox, Panel } from "./components";

type Support = {
  id: string;
  mission_id: string;
  kind: string;
  status: "pending" | "acknowledged" | "resolved";
  details: string;
  resolution?: string;
  case_id?: string;
};

const kinds = [["backup", "Request backup"], ["delay", "Report delay"], ["breakdown", "Report breakdown"]];
const supportKey = ["mission-support"];

export function ResponderMissionSupport({ missionId, active }: { missionId: string; active: boolean }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState("backup");
  const [details, setDetails] = useState("");
  const [attempt, setAttempt] = useState<{ client_request_id: string; kind: string; details: string }>();
  const cache = useQueryClient();
  const endpoint = `/missions/${missionId}/support`;
  const queue = useQuery({
    queryKey: [...supportKey, missionId], queryFn: () => api<Support[]>(endpoint), enabled: open, refetchInterval: 10000,
  });
  const send = useMutation({
    mutationFn: (data: NonNullable<typeof attempt>) => api<Support>(endpoint, "POST", data),
    onSuccess: () => { setAttempt(undefined); setDetails(""); void cache.invalidateQueries({ queryKey: supportKey }); },
  });

  return <details onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>Dispatch support</summary>
    <ErrorBox error={queue.error || send.error} />
    {queue.data?.map((request) => <article key={request.id}>
      <strong>{label(request.kind)} · {label(request.status)}</strong>
      <p>{request.details}</p>
      {request.resolution && <p>{request.resolution}</p>}
    </article>)}
    {active && <form className="data-form" onSubmit={(event) => {
      event.preventDefault();
      const clean = details.trim();
      const payload = attempt?.kind === kind && attempt.details === clean
        ? attempt : { client_request_id: crypto.randomUUID(), kind, details: clean };
      setAttempt(payload);
      send.mutate(payload);
    }}>
      <label>Request type <select value={kind} onChange={(event) => setKind(event.target.value)}>
        {kinds.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
      </select></label>
      <label>Details for dispatch <textarea value={details} onChange={(event) => setDetails(event.target.value)} maxLength={1000} required /></label>
      <div><button type="submit" className="primary" disabled={send.isPending || details.trim().length < 3}>Send to dispatch</button></div>
      <p>Call dispatch if you need immediate help or lose connectivity.</p>
    </form>}
  </details>;
}

function ReviewSupport({ request }: { request: Support }) {
  const [note, setNote] = useState("");
  const cache = useQueryClient();
  const review = useMutation({
    mutationFn: () => api(`/missions/${request.mission_id}/support/${request.id}/review`, "POST",
      request.status === "pending" ? { status: "acknowledged" } : { status: "resolved", resolution: note.trim() }),
    onSuccess: () => { void cache.invalidateQueries({ queryKey: supportKey }); },
  });
  return <form className="data-form" onSubmit={(event) => { event.preventDefault(); review.mutate(); }}>
    <div><strong>{request.case_id || "Mission"} · {label(request.kind)} · {label(request.status)}</strong><p>{request.details}</p></div>
    {request.status === "acknowledged" && <label>Resolution for the responder
      <textarea value={note} onChange={(event) => setNote(event.target.value)} maxLength={1000} required />
    </label>}
    <div><button type="submit" className="secondary" disabled={review.isPending || (request.status === "acknowledged" && note.trim().length < 3)}>
      {request.status === "pending" ? "Acknowledge" : "Mark resolved"}
    </button></div>
    <ErrorBox error={review.error} />
  </form>;
}

export function DispatchSupportQueue() {
  const queue = useQuery({
    queryKey: [...supportKey, "dispatch"], queryFn: () => api<Support[]>("/dispatch/mission-support"), refetchInterval: 5000,
  });
  return <Panel title="Responder support requests">
    <ErrorBox error={queue.error} />
    {queue.data?.length === 0 && <p>No open requests.</p>}
    {queue.data?.map((request) => <ReviewSupport key={request.id} request={request} />)}
  </Panel>;
}
