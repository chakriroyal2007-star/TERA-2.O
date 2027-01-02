import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, date, queryClient, requestId, type ExternalResponse, type Incident, type User } from "./api";
import { ErrorBox, Panel } from "./components";

const fallbackChannels = [
  ["supervisor", "Dispatch supervisor"],
  ["emergency_control_room", "Emergency control room"],
  ["crew_phone_or_radio", "Crew phone or radio"],
  ["hospital_phone", "Hospital phone"],
  ["police_control_room", "Police control room"],
];

function ConfirmLocation({ incidentId }: { incidentId: string }) {
  const save = useMutation({
    mutationFn: (data: { latitude: number; longitude: number; source: string }) =>
      api(`/incidents/${incidentId}/dispatch-ownership`, "POST", { action: "confirm_location", location: data }),
    onSuccess: () => Promise.all([
      queryClient.invalidateQueries({ queryKey: ["incident"] }),
      queryClient.invalidateQueries({ queryKey: ["incidents"] }),
      queryClient.invalidateQueries({ queryKey: ["acknowledgement-alerts"] }),
    ]),
  });
  return (
    <form className="stack" onSubmit={(event) => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      save.mutate({
        latitude: Number(form.get("latitude")),
        longitude: Number(form.get("longitude")),
        source: String(form.get("source")),
      });
    }}>
      <p>Confirm the incident pin with the caller or an approved pickup point.</p>
      <label>Latitude<input name="latitude" type="number" min="-90" max="90" step="any" required /></label>
      <label>Longitude<input name="longitude" type="number" min="-180" max="180" step="any" required /></label>
      <label>Confirmation source
        <select name="source" defaultValue="" required>
          <option value="" disabled>Select source</option>
          <option value="caller_confirmed">Confirmed with caller</option>
          <option value="verified_pickup_point">Verified pickup point</option>
        </select>
      </label>
      <button type="submit" className="secondary" disabled={save.isPending}>Confirm incident pin</button>
      <ErrorBox error={save.error} />
    </form>
  );
}

const externalChannels = { phone: "Phone", radio: "Radio", partner_console: "Partner console" };
const externalStates = {
  requested: "Awaiting partner confirmation",
  accepted: "Partner accepted the request",
  declined: "Partner declined the request",
  cancelled: "External request stood down",
  completed: "External outcome confirmed",
};
const externalActions = {
  requested: [["accepted", "Record acceptance"], ["declined", "Record decline"], ["cancelled", "Record stand-down"]],
  accepted: [["completed", "Record confirmed outcome"], ["cancelled", "Record stand-down"]],
} as const;

function ExternalResponsePanel({ incidentId, current, canEdit }: {
  incidentId: string;
  current?: ExternalResponse | null;
  canEdit: boolean;
}) {
  const [newRequestId] = useState(requestId);
  const [decision, setDecision] = useState("");
  const actions = current?.state === "requested" || current?.state === "accepted" ? externalActions[current.state] : null;
  const needsConfirmation = decision === "accepted" || decision === "completed" ||
    (decision === "cancelled" && current?.state === "accepted");
  const save = useMutation({
    mutationFn: (data: Record<string, string | number>) =>
      api(`/incidents/${incidentId}/dispatch-ownership`, "POST", { action: "external_response", external_response: data }),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["incident"] }),
        queryClient.invalidateQueries({ queryKey: ["acknowledgement-alerts"] }),
      ]);
    },
  });
  return (
    <Panel title="External response">
      {current && (
        <>
          <p role="status"><strong>{externalStates[current.state]}</strong> · {current.provider} · {externalChannels[current.channel]} · {date(current.updated_at)}</p>
          {current.confirmation && <p>Partner confirmation {current.confirmation}</p>}
          <p>{current.note}</p>
        </>
      )}
      {canEdit && (
        <details open={actions ? true : undefined}>
          <summary>{actions ? "Update partner response" : "Record a partner request"}</summary>
          <p>Use the agreed partner contact channel. Record the contact here so the dispatch desk can follow up.</p>
          <form className="stack" onSubmit={(event) => {
            event.preventDefault();
            const form = new FormData(event.currentTarget);
            const note = String(form.get("note")).trim();
            if (actions && current) {
              save.mutate({
                request_id: current.request_id, state: decision, version: current.version, note,
                ...(needsConfirmation ? { confirmation: String(form.get("confirmation")).trim() } : {}),
              });
              return;
            }
            save.mutate({
              request_id: newRequestId, state: "requested", note,
              provider: String(form.get("provider")).trim(), channel: String(form.get("channel")),
            });
          }}>
            {actions ? (
              <>
                <label>Partner response
                  <select required value={decision} onChange={(event) => setDecision(event.target.value)}>
                    <option value="">Select outcome</option>
                    {actions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </label>
                {needsConfirmation && <label>Partner reference or duty staff name<input name="confirmation" required minLength={2} maxLength={120} /></label>}
              </>
            ) : (
              <>
                <label>Partner desk<input name="provider" required minLength={2} maxLength={120} /></label>
                <label>External contact channel
                  <select name="channel" required defaultValue="">
                    <option value="" disabled>Select channel</option>
                    {Object.entries(externalChannels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                  </select>
                </label>
              </>
            )}
            <label>{actions ? "Confirmed outcome or follow-up" : "Assistance requested"}
              <textarea name="note" required minLength={3} maxLength={500} />
            </label>
            <button type="submit" className="secondary" disabled={save.isPending || Boolean(actions && !decision)}>
              {actions ? "Save partner response" : "Save request record"}
            </button>
            <ErrorBox error={save.error} />
          </form>
        </details>
      )}
    </Panel>
  );
}

export function DispatchOwnershipPanel({ incident, user }: { incident: Incident; user: User }) {
  const [recipient, setRecipient] = useState("");
  const [channel, setChannel] = useState("");
  const [note, setNote] = useState("");
  const [takeoverReason, setTakeoverReason] = useState("");
  const ownership = incident.dispatch_ownership;
  const ownCase = ownership?.owner?.id === user.id;
  const sameDesk = !incident.organization_id || incident.organization_id === user.organization_id;
  const active = !["closed", "resolved", "rejected", "duplicate"].includes(incident.status);
  const canAct = sameDesk && active;
  const update = useMutation({
    mutationFn: ({ action, ...data }: { action: string; recipient_id?: string; channel?: string; reason?: string }) =>
      action === "claim"
        ? api(`/incidents/${incident.id}/acknowledge`, "POST")
        : api(`/incidents/${incident.id}/dispatch-ownership`, "POST", { action, ...data }),
    onSuccess: async (_, { action }) => {
      if (action === "log_fallback") setNote("");
      if (action === "request_handoff") setRecipient("");
      if (action === "supervisor_takeover") setTakeoverReason("");
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ["incident"] }),
        queryClient.invalidateQueries({ queryKey: ["incidents"] }),
        queryClient.invalidateQueries({ queryKey: ["acknowledgement-alerts"] }),
      ]);
    },
  });

  if (!ownership) return null;
  return (
    <Panel title="Dispatch ownership">
      <p>
        {ownership.owner ? <><strong>{ownership.owner.name}</strong>{ownCase && " (you)"}{ownership.owner_since && ` · since ${date(ownership.owner_since)}`}</> : "Awaiting a case owner"}
      </p>
      {ownership.handoff_recipient && active && (
        <p role="status">Awaiting handoff acceptance from <strong>{ownership.handoff_recipient.name}</strong>. The current owner stays responsible.</p>
      )}
      <ErrorBox error={update.error} />
      {canAct && ownCase && incident.intake_coverage === "location_unknown" &&
        ["reported", "submitted", "pending_verification", "verified"].includes(incident.status) &&
        <ConfirmLocation key={incident.id} incidentId={incident.id} />}
      {canAct && !ownership.owner && (
        <button type="button" className="primary" disabled={update.isPending} onClick={() => update.mutate({ action: "claim" })}>
          Acknowledge and take ownership
        </button>
      )}
      {canAct && ownership.handoff_recipient?.id === user.id && (
        <button type="button" className="primary" disabled={update.isPending} onClick={() => update.mutate({ action: "accept_handoff" })}>
          Accept case handoff
        </button>
      )}
      {canAct && ownCase && ownership.handoff_recipient && (
        <button type="button" className="secondary" disabled={update.isPending} onClick={() => update.mutate({ action: "cancel_handoff" })}>
          Cancel handoff request
        </button>
      )}
      {canAct && ownCase && ownership.handoff_candidates.length > 0 && (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); update.mutate({ action: "request_handoff", recipient_id: recipient }); }}>
          <label>Handoff recipient
            <select required value={recipient} onChange={(e) => setRecipient(e.target.value)}>
              <option value="">Choose dispatch staff</option>
              {ownership.handoff_candidates.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
          <button className="secondary" disabled={update.isPending || !recipient}>Request handoff</button>
        </form>
      )}
      {canAct && user.role === "admin" && ownership.owner && !ownCase && (
        <form className="stack" onSubmit={(e) => { e.preventDefault(); update.mutate({ action: "supervisor_takeover", reason: takeoverReason }); }}>
          <label>Reason for taking over<input required maxLength={500} value={takeoverReason} onChange={(e) => setTakeoverReason(e.target.value)} /></label>
          <button className="secondary" disabled={update.isPending || !takeoverReason.trim()}>Take over as supervisor</button>
        </form>
      )}
      {canAct && ownership.owner && (ownCase || user.role === "admin") && (
        <details>
          <summary>Record a fallback contact</summary>
          <form className="stack" onSubmit={(e) => { e.preventDefault(); update.mutate({ action: "log_fallback", channel, reason: note }); }}>
            <label>Who you contacted
              <select required value={channel} onChange={(e) => setChannel(e.target.value)}>
                <option value="">Choose contact channel</option>
                {fallbackChannels.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label>Outcome<textarea required maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} /></label>
            <button className="secondary" disabled={update.isPending || !channel || !note.trim()}>Save contact outcome</button>
          </form>
        </details>
      )}
      {(ownCase && canAct || ownership.external_response) && (
        <ExternalResponsePanel key={ownership.external_response?.version ?? incident.id}
          incidentId={incident.id} current={ownership.external_response} canEdit={Boolean(ownCase && canAct)} />
      )}
      {update.isSuccess && <p role="status">Dispatch record updated.</p>}
    </Panel>
  );
}
