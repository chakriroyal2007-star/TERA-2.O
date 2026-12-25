import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type EmergencyContact, type IncidentContactShare } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";

type CaseContacts = { available: EmergencyContact[]; shared: IncidentContactShare | null; can_share: boolean };
const contactKey = (contact: EmergencyContact) => JSON.stringify([contact.name, contact.phone]);

export function CaseEmergencyContacts({ userId }: { userId: string }) {
  const { caseId } = useParams();
  const client = useQueryClient();
  const path = "/account/tracking/" + encodeURIComponent(caseId ?? "") + "/emergency-contacts";
  const queryKey = ["case-emergency-contacts", userId, caseId];
  const result = useQuery({
    queryKey, queryFn: () => api<CaseContacts>(path), enabled: !!caseId, retry: false, gcTime: 0,
  });
  return (
    <>
      <PageHead eyebrow="Citizen workspace" title="Share emergency contacts">
        <Link to="/app/citizen/incidents">Back to saved cases</Link> · Case {caseId}
      </PageHead>
      {result.isLoading && <Loading />}
      <ErrorBox error={result.error} />
      {result.data && !result.isError && <SharingForm key={caseId} settings={result.data} path={path} refresh={() => {
        void client.invalidateQueries({ queryKey });
      }} />}
    </>
  );
}

function SharingForm({ settings, path, refresh }: { settings: CaseContacts; path: string; refresh: () => void }) {
  const [selected, setSelected] = useState<string[]>([]);
  const [consent, setConsent] = useState(false);
  const publish = useMutation({
    mutationFn: () => api<IncidentContactShare>(path, "PUT", {
      contacts: settings.available.filter((contact) => selected.includes(contactKey(contact)))
        .map(({ name, phone }) => [name, phone]),
      consent_to_share: consent,
    }),
    onSuccess: () => { setSelected([]); setConsent(false); refresh(); },
  });
  const revoke = useMutation({
    mutationFn: () => api(path, "DELETE"),
    onSuccess: () => { publish.reset(); refresh(); },
  });
  const pending = publish.isPending || revoke.isPending;
  return (
    <Panel title="Contacts for this incident">
      <p>Selected contacts are visible to authorized dispatch staff for this case. TERA does not notify them.</p>
      {settings.shared && (
        <>
          <p>{settings.can_share ? "Currently shared" : "Previously shared"}</p>
          <ul>{settings.shared.contacts.map((contact) => (
            <li key={contactKey(contact)}>{contact.name} · {contact.phone}</li>
          ))}</ul>
          <button className="secondary" type="button" disabled={pending} onClick={() => revoke.mutate()}>Withdraw shared contacts</button>
        </>
      )}
      {settings.can_share && (settings.available.length ? (
        <form className="data-form" onSubmit={(event) => {
          event.preventDefault();
          if (!pending && consent && selected.length) publish.mutate();
        }}>
          <fieldset disabled={pending}>
            <legend>Select contacts</legend>
            {Array.from(new Map(settings.available.map((contact) => [contactKey(contact), contact]))).map(([key, contact]) => (
              <label key={key}>
                <input type="checkbox" checked={selected.includes(key)} onChange={(event) => {
                  const checked = event.target.checked;
                  setSelected((previous) => checked ? [...previous, key] : previous.filter((item) => item !== key));
                }} />
                {contact.name} · {contact.phone}
              </label>
            ))}
          </fieldset>
          <label><input type="checkbox" checked={consent} disabled={pending} onChange={(event) => setConsent(event.target.checked)} />
            I agree to share the selected contacts with dispatch for this case.
          </label>
          <button className="primary" disabled={pending || !consent || !selected.length}>Share selected contacts</button>
        </form>
      ) : <p><Link to="/app/citizen/emergency-contacts">Add an emergency contact</Link> to share one.</p>)}
      {publish.isSuccess && <p role="status">Contacts shared with dispatch.</p>}
      {revoke.isSuccess && <p role="status">Contact sharing withdrawn.</p>}
      <ErrorBox error={publish.error || revoke.error} />
    </Panel>
  );
}
