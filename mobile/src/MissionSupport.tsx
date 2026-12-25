import { useEffect, useState } from "react";
import { Button, Text, TextInput, View } from "react-native";
import { randomUUID } from "expo-crypto";
import { request } from "./api";

type Kind = "backup" | "delay" | "breakdown";
type Support = { id: string; kind: Kind; status: string; details: string; resolution?: string };
type Draft = { client_request_id: string; kind: Kind; details: string };

const labels: Record<Kind, string> = { backup: "Request backup", delay: "Report delay", breakdown: "Report breakdown" };

export function MissionSupport({ missionId, token, active }: { missionId: string; token: string; active: boolean }) {
  const [open, setOpen] = useState(false);
  const [kind, setKind] = useState<Kind>();
  const [details, setDetails] = useState("");
  const [draft, setDraft] = useState<Draft>();
  const [records, setRecords] = useState<Support[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const endpoint = `/missions/${missionId}/support`;

  useEffect(() => {
    if (!open) return;
    let showing = true;
    async function load() {
      try {
        const data = await request<Support[]>(endpoint, token);
        if (showing) setRecords(data);
      } catch {
        if (showing) setMessage("Could not check dispatch status. Refresh when connected.");
      }
    }
    void load();
    const poll = setInterval(() => { void load(); }, 10000);
    return () => { showing = false; clearInterval(poll); };
  }, [open, endpoint, token]);

  async function send() {
    if (!kind || busy) return;
    const clean = details.trim();
    if (clean.length < 3) return;
    const payload = draft?.kind === kind && draft.details === clean ? draft
      : { client_request_id: randomUUID(), kind, details: clean };
    setBusy(true);
    setDraft(payload);
    setMessage("");
    try {
      const created = await request<Support>(endpoint, token, payload);
      setRecords((current) => [created, ...current.filter((entry) => entry.id !== created.id)]);
      setDraft(undefined);
      setDetails("");
      setKind(undefined);
      setMessage("Request saved. Waiting for dispatch to acknowledge it.");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "No response from dispatch. Call if urgent.");
    } finally {
      setBusy(false);
    }
  }

  return <View style={{ gap: 8 }}>
    <Button title={open ? "Hide dispatch support" : "Dispatch support"} onPress={() => setOpen(!open)} />
    {open && <>
      {records.map((item) => <View key={item.id}>
        <Text>{labels[item.kind]} · {item.status}</Text>
        <Text>{item.details}</Text>
        {!!item.resolution && <Text>{item.resolution}</Text>}
      </View>)}
      {active && <>
        <Text>Call dispatch for immediate help or when disconnected.</Text>
        {(Object.keys(labels) as Kind[]).map((item) => <Button key={item} title={labels[item]} disabled={busy}
          accessibilityState={{ selected: kind === item }} onPress={() => setKind(item)} />)}
        {!!kind && <>
          <TextInput accessibilityLabel="Details for dispatch" placeholder="Details for dispatch"
            value={details} onChangeText={setDetails} maxLength={1000} editable={!busy}
            multiline style={{ borderWidth: 1, borderColor: "#94aaac", padding: 10 }} />
          <Button title="Send to dispatch" disabled={busy || details.trim().length < 3} onPress={() => void send()} />
        </>}
      </>}
      {!!message && <Text accessibilityLiveRegion="polite">{message}</Text>}
    </>}
  </View>;
}
