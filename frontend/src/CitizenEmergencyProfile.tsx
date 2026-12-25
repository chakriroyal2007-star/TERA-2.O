import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";

type Contact = { name: string; phone: string; relationship: string };
type HealthDetails = {
  blood_group: string;
  preferred_language: string;
  allergies: string;
  conditions: string;
  medications: string;
  accessibility_needs: string;
};
type StoredHealth = Partial<HealthDetails> & { source: "self_reported"; consented_at: string };
type EmergencyProfile = { contacts: Contact[]; health: StoredHealth | null };
const emptyHealth: HealthDetails = {
  blood_group: "", preferred_language: "", allergies: "", conditions: "", medications: "", accessibility_needs: "",
};
const path = "/auth/emergency-profile";

export function CitizenEmergencyProfile({ userId, section }: { userId: string; section: "contacts" | "health" }) {
  const profile = useQuery({
    queryKey: ["citizen-emergency-profile", userId],
    queryFn: () => api<EmergencyProfile>(path),
    retry: false,
    gcTime: 0,
  });
  return (
    <>
      <PageHead eyebrow="Citizen workspace" title={section === "contacts" ? "Emergency contacts" : "Emergency health profile"}>
        These optional details are private to your account.
      </PageHead>
      {profile.isLoading && <Loading />}
      <ErrorBox error={profile.error} />
      {profile.data && !profile.isError && (section === "contacts"
        ? <ContactsForm initial={profile.data.contacts} />
        : <HealthForm initial={profile.data.health} />)}
    </>
  );
}

function ContactsForm({ initial }: { initial: Contact[] }) {
  const [contacts, setContacts] = useState(initial);
  const save = useMutation({
    mutationFn: () => api<{ contacts: Contact[] }>(path + "/contacts", "POST", {
      contacts: contacts.map((contact) => ({ ...contact, phone: contact.phone.replace(/[ ().-]/g, "") })),
    }),
    onSuccess: (result) => setContacts(result.contacts),
  });
  function update(index: number, field: keyof Contact, value: string) {
    setContacts((previous) => previous.map((contact, row) => row === index ? { ...contact, [field]: value } : contact));
    save.reset();
  }
  return (
    <Panel title="Saved contacts">
      <form className="data-form" onSubmit={(event) => {
        event.preventDefault();
        if (!save.isPending) save.mutate();
      }}>
        {contacts.map((contact, index) => (
          <fieldset key={index} disabled={save.isPending}>
            <legend>Contact {index + 1}</legend>
            <label>Contact name<input required minLength={2} maxLength={160} value={contact.name}
              onChange={(event) => update(index, "name", event.target.value)} /></label>
            <label>Contact phone<input type="tel" required maxLength={25} value={contact.phone}
              onChange={(event) => update(index, "phone", event.target.value)} /></label>
            <label>Relationship (optional)<input maxLength={80} value={contact.relationship}
              onChange={(event) => update(index, "relationship", event.target.value)} /></label>
            <button className="secondary" type="button" onClick={() => {
              save.reset();
              setContacts((previous) => previous.filter((_, row) => row !== index));
            }}>Remove contact</button>
          </fieldset>
        ))}
        <button className="secondary" type="button" disabled={contacts.length >= 5 || save.isPending} onClick={() => {
          save.reset();
          setContacts((previous) => [...previous, { name: "", phone: "", relationship: "" }]);
        }}>Add contact</button>
        <button className="primary" disabled={save.isPending}>Save contacts</button>
        {save.isSuccess && <p role="status">Contacts saved.</p>}
        <ErrorBox error={save.error} />
      </form>
    </Panel>
  );
}

function HealthForm({ initial }: { initial: StoredHealth | null }) {
  const [health, setHealth] = useState(initial);
  const [details, setDetails] = useState<HealthDetails>(() => ({
    blood_group: initial?.blood_group ?? "",
    preferred_language: initial?.preferred_language ?? "",
    allergies: initial?.allergies ?? "",
    conditions: initial?.conditions ?? "",
    medications: initial?.medications ?? "",
    accessibility_needs: initial?.accessibility_needs ?? "",
  }));
  const [consent, setConsent] = useState(false);
  const save = useMutation({
    mutationFn: () => api<{ health: StoredHealth }>(path + "/health", "POST", {
      ...details, blood_group: details.blood_group || null, preferred_language: details.preferred_language || null,
      consent_to_store: consent,
    }),
    onSuccess: (result) => { setHealth(result.health); setConsent(false); },
  });
  const remove = useMutation({
    mutationFn: () => api(path + "/health", "DELETE"),
    onSuccess: () => { setHealth(null); setDetails(emptyHealth); setConsent(false); save.reset(); },
  });
  const pending = save.isPending || remove.isPending;
  function update(field: keyof HealthDetails, value: string) {
    setDetails((previous) => ({ ...previous, [field]: value }));
    save.reset();
    remove.reset();
  }
  return (
    <Panel title="Self-reported details">
      <form className="data-form" onSubmit={(event) => {
        event.preventDefault();
        if (consent && !pending) save.mutate();
      }}>
        <fieldset disabled={pending}>
          <label>Blood group (optional)
            <select value={details.blood_group} onChange={(event) => update("blood_group", event.target.value)}>
              <option value="">Unspecified</option>
              {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((value) => <option key={value}>{value}</option>)}
            </select>
          </label>
          <label>Preferred language (optional)
            <select value={details.preferred_language} onChange={(event) => update("preferred_language", event.target.value)}>
              <option value="">Unspecified</option>
              {Object.entries({ en: "English", hi: "Hindi", te: "Telugu", ta: "Tamil", ml: "Malayalam", kn: "Kannada" })
                .map(([value, name]) => <option key={value} value={value}>{name}</option>)}
            </select>
          </label>
          {([["allergies", "Allergies"], ["conditions", "Medical conditions"], ["medications", "Current medications"],
            ["accessibility_needs", "Accessibility needs"]] as const).map(([key, label]) => (
            <label key={key}>{label} (optional)
              <textarea value={details[key]} rows={2} maxLength={500} onChange={(event) => update(key, event.target.value)} />
            </label>
          ))}
          <label><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} />
            I agree to store these self-reported health details in my account.
          </label>
        </fieldset>
        <button className="primary" disabled={!consent || pending}>Save health profile</button>
        {health && <button className="secondary" type="button" disabled={pending} onClick={() => {
          if (window.confirm("Remove the saved health profile from your account?")) remove.mutate();
        }}>Remove health profile</button>}
        {save.isSuccess && <p role="status">Self-reported health profile saved.</p>}
        {remove.isSuccess && <p role="status">Health profile removed.</p>}
        <ErrorBox error={save.error || remove.error} />
      </form>
    </Panel>
  );
}
