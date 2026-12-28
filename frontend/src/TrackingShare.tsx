import { useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ApiError, date, label, type EmergencyContact } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";
import { replaceSavedTrackingCode } from "./GuestCases";

type Share = { id: string; created_at: string; expires_at: string };

export function TrackingShareControls({ code, caseId }: { code: string; caseId?: string }) {
  const [open, setOpen] = useState(() => window.location.hash === "#inform-family");
  const [phone, setPhone] = useState("");
  const [copyStatus, setCopyStatus] = useState("");
  const [loadContacts, setLoadContacts] = useState(false);
  const client = useQueryClient();
  const path = "/public/track/" + encodeURIComponent(code) + "/shares";
  const queryKey = ["tracking-shares", code];
  const shares = useQuery({
    queryKey, queryFn: () => api<Share[]>(path), enabled: open, retry: false, gcTime: 0,
  });
  const refresh = () => client.invalidateQueries({ queryKey });
  const create = useMutation({
    mutationFn: () => api<Share & { token: string }>(path, "POST", {}),
    onSuccess: () => { setCopyStatus(""); void refresh(); },
  });
  const revoke = useMutation({
    mutationFn: (id: string) => api(path + "/" + encodeURIComponent(id), "DELETE"),
    onSuccess: (_, id) => {
      if (create.data?.id === id) create.reset();
      setCopyStatus("");
      void refresh();
    },
  });
  const savedContacts = useQuery({
    queryKey: ["family-alert-contacts", caseId],
    queryFn: () => api<{ available: EmergencyContact[] }>(
      `/account/tracking/${encodeURIComponent(caseId!)}/emergency-contacts`,
    ),
    enabled: Boolean(open && create.data && caseId && loadContacts),
    retry: false,
    gcTime: 0,
  });
  const shareUrl = create.data
    ? new URL("/track/shared#" + create.data.token, window.location.origin).href
    : "";

  const message = `An emergency report was filed in TERA. Follow its shared status: ${shareUrl}`;
  const recipient = phone.trim().replace(/[ ()-]/g, "");
  const smsLink = /^\+?[0-9]{7,15}$/.test(recipient)
    ? `sms:${recipient}${/iPhone|iPad|iPod/.test(navigator.userAgent) ? "&" : "?"}body=${encodeURIComponent(message)}`
    : "";

  return (
    <section id="inform-family"><Panel title="Inform family">
      <p>Create a status-only link for someone you trust. Anyone with the link can see the case number and status for up to 24 hours.</p>
      <button className="secondary" type="button" onClick={() => setOpen(!open)} aria-expanded={open}>
        {open ? "Hide share links" : "Manage share links"}
      </button>
      {open && (
        <div className="data-form">
          <button className="secondary" type="button" disabled={create.isPending || revoke.isPending}
            onClick={() => create.mutate()}>
            {create.isPending ? "Creating link…" : "Create status link"}
          </button>
          {shareUrl && (
            <>
              <label>
                Status link
                <input value={shareUrl} readOnly onFocus={(event) => event.currentTarget.select()} />
              </label>
              <button className="secondary" type="button" onClick={async () => {
                try {
                  await navigator.clipboard.writeText(shareUrl);
                  setCopyStatus("Status link copied.");
                } catch {
                  setCopyStatus("Select the status link to copy it.");
                }
              }}>Copy status link</button>
              {typeof navigator.share === "function" && <button className="secondary" type="button"
                onClick={() => { void navigator.share({ text: message }).catch((error: unknown) => {
                  if (!(error instanceof DOMException && error.name === "AbortError")) setCopyStatus("Copy the status link to share it.");
                }); }}>Share with a contact</button>}
              {caseId && !loadContacts && <button className="secondary" type="button" onClick={() => setLoadContacts(true)}>
                Choose a saved emergency contact
              </button>}
              {savedContacts.isLoading && <p role="status">Loading your saved contacts…</p>}
              {savedContacts.data && (savedContacts.data.available.length ? (
                <label>Saved emergency contact
                  <select value={phone} onChange={(event) => setPhone(event.target.value)}>
                    <option value="">Choose a saved contact</option>
                    {savedContacts.data.available.map(({ name, phone: number }, index) => (
                      <option key={`${name}-${index}`} value={number}>{name}</option>
                    ))}
                  </select>
                </label>
              ) : <p>No saved emergency contacts. You can enter a number below.</p>)}
              {savedContacts.isError && <p role="status">Saved contacts are available for cases saved to your verified account. You can enter a number below.</p>}
              <label>Family phone number
                <input type="tel" value={phone} maxLength={24} onChange={(event) => setPhone(event.target.value)}
                  placeholder="Enter a number you have permission to notify" />
              </label>
              {smsLink && <a className="secondary" href={smsLink}>Open SMS draft</a>}
              {phone && !smsLink && <p>Enter a valid number with the country code if needed.</p>}
              <p>Review the recipient, send the draft, and check delivery in your phone’s messaging app.</p>
              {copyStatus && <p role="status">{copyStatus}</p>}
            </>
          )}
          {shares.data?.map((share) => (
            <div key={share.id}>
              <p>Created {date(share.created_at)} · Expires {date(share.expires_at)}</p>
              <button className="secondary" type="button" disabled={revoke.isPending || create.isPending}
                aria-label={`Revoke link created ${date(share.created_at)} (${share.id.slice(0, 8)})`}
                onClick={() => revoke.mutate(share.id)}>Revoke link</button>
            </div>
          ))}
          <ErrorBox error={shares.error || create.error || revoke.error} />
        </div>
      )}
    </Panel></section>
  );
}

function TrackingSignIn() {
  return <p><Link to="/login" target="_blank" rel="noopener noreferrer">Sign in in a new tab</Link> and return here to retry.</p>;
}

export function TrackingRecoveryPanel({ initiallyOpen = false, shareContacts = false }: { initiallyOpen?: boolean; shareContacts?: boolean } = {}) {
  const navigate = useNavigate();
  const [open, setOpen] = useState(initiallyOpen);
  const [caseId, setCaseId] = useState("");
  const saved = useQuery({
    queryKey: ["saved-tracking-cases"],
    queryFn: () => api<{ case_id: string; created_at: string }[]>("/account/tracking"),
    enabled: open,
    retry: false,
    gcTime: 0,
  });
  const recover = useMutation({
    mutationFn: () => api<{ tracking_code: string }>("/account/tracking/recover", "POST", { case_id: caseId.trim() }),
    onSuccess: (result) => {
      navigate("/track/" + encodeURIComponent(result.tracking_code), { replace: true });
    },
  });
  const error = recover.error || saved.error;
  const needsSignIn = error instanceof ApiError && error.status === 401;
  return (
    <Panel title="Recover private tracking">
      <p>Recover a case previously saved to your verified account.</p>
      {!open ? (
        <button type="button" className="secondary" onClick={() => setOpen(true)}>Find saved cases</button>
      ) : (
        <>
          {needsSignIn ? (
            <>
              <TrackingSignIn />
              <button type="button" className="secondary" onClick={() => { recover.reset(); void saved.refetch(); }}>Check signed-in account</button>
            </>
          ) : (
            <>
              <ErrorBox error={error} />
              {saved.isLoading && <Loading />}
              {saved.data && !saved.isError && (
                <form className="data-form" onSubmit={(event) => {
                  event.preventDefault();
                  if (!recover.isPending && caseId.trim().length >= 3) recover.mutate();
                }}>
                  {saved.data.length > 0 ? (
                    <label>
                      Choose a recent saved case
                      <select value={saved.data.some((entry) => entry.case_id === caseId) ? caseId : ""}
                        onChange={(event) => setCaseId(event.target.value)}>
                        <option value="">Select a case</option>
                        {saved.data.map((entry) => (
                          <option key={entry.case_id} value={entry.case_id}>{entry.case_id} · {date(entry.created_at)}</option>
                        ))}
                      </select>
                    </label>
                  ) : <p>No cases are saved to this account.</p>}
                  <label>
                    Saved case number
                    <input value={caseId} onChange={(event) => setCaseId(event.target.value)} maxLength={32} />
                  </label>
                  <button className="primary" disabled={recover.isPending || caseId.trim().length < 3}>
                    {recover.isPending ? "Recovering…" : "Recover tracking link"}
                  </button>
                  {shareContacts && caseId.trim().length >= 3 && (
                    <Link to={`/app/citizen/incidents/${encodeURIComponent(caseId.trim())}/contacts`}>Share emergency contacts for this case</Link>
                  )}
                </form>
              )}
            </>
          )}
        </>
      )}
    </Panel>
  );
}

export function PrivateTrackingAccess({ code, expiresAt }: { code: string; expiresAt?: string }) {
  const navigate = useNavigate();
  const [confirming, setConfirming] = useState(false);
  const requestKey = useRef<string | undefined>(undefined);
  const saveToAccount = useMutation({
    mutationFn: () => api<{ case_id: string }>("/public/track/" + encodeURIComponent(code) + "/save-to-account", "POST", {}),
  });
  const signInToSave = saveToAccount.error instanceof ApiError && saveToAccount.error.status === 401;
  const rotate = useMutation({
    mutationFn: () => {
      requestKey.current ??= crypto.randomUUID();
      return api<{ tracking_code: string }>("/public/track/" + encodeURIComponent(code) + "/rotate", "POST", {
        request_key: requestKey.current,
      });
    },
    onSuccess: (result) => {
      replaceSavedTrackingCode(code, result.tracking_code);
      navigate("/track/" + encodeURIComponent(result.tracking_code), { replace: true });
    },
  });

  return (
    <Panel title="Private tracking access">
      {expiresAt && <p>This link expires {date(expiresAt)}.</p>}
      {saveToAccount.data ? (
        <p role="status">Case {saveToAccount.data.case_id} is saved to your account.</p>
      ) : (
        <>
          <button className="secondary" type="button" disabled={saveToAccount.isPending || rotate.isPending}
            onClick={() => saveToAccount.mutate()}>
            {saveToAccount.isPending ? "Saving…" : "Save case to my account"}
          </button>
          {signInToSave ? <TrackingSignIn /> : <ErrorBox error={saveToAccount.error} />}
        </>
      )}
      {confirming ? (
        <>
          <p>Replacing this link immediately stops access through the current link. Save the new link after it opens.</p>
          <button className="secondary" type="button" disabled={rotate.isPending}
            onClick={() => rotate.mutate()}>
            {rotate.isPending ? "Replacing link…" : rotate.isError ? "Retry replacement" : "Confirm replacement"}
          </button>
          {!rotate.isPending && !rotate.isError && (
            <button className="secondary" type="button" onClick={() => setConfirming(false)}>Cancel</button>
          )}
          <ErrorBox error={rotate.error} />
        </>
      ) : (
        <button className="secondary" type="button" onClick={() => setConfirming(true)}>Replace private tracking link</button>
      )}
    </Panel>
  );
}

const statusLabels: Record<string, string> = {
  reported: "Report received",
  submitted: "Report received",
  pending_verification: "Awaiting verification",
  verified: "Verified by dispatch",
  dispatched: "Assistance assigned",
  en_route: "Responder travelling",
  on_scene: "Responder arrived",
};

export function SharedTrackingPage() {
  const token = useLocation().hash.slice(1);
  const validToken = /^[A-Za-z0-9_-]{43}$/.test(token);
  const status = useQuery({
    queryKey: ["shared-case-status", token],
    queryFn: () => api<{ case_id: string; status: string }>("/public/shared-tracking", "POST", { token }),
    enabled: validToken,
    retry: false,
    gcTime: 0,
    refetchInterval: (query) => query.state.status === "error" ? false : 15000,
  });

  return (
    <main className="public-content narrow">
      <PageHead eyebrow="TERA" title="Shared case status" />
      <Panel title={status.data && !status.isError ? `Case ${status.data.case_id}` : "Case status"}>
        {!validToken ? <p>This status link is unavailable.</p>
          : status.isError ? <ErrorBox error={status.error} />
          : status.isLoading ? <Loading />
          : status.data ? <p role="status">{statusLabels[status.data.status] ?? label(status.data.status)}</p>
          : null}
      </Panel>
    </main>
  );
}
