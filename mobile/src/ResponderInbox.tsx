import { useEffect, useState } from "react";
import { AppState, Button, Text, View } from "react-native";
import { request } from "./api";

const endpoint = "/responder/notifications";
const titles = {
  assignment: "Mission assigned", replacement_assignment: "Replacement mission assigned",
  reassigned: "Mission reassigned", cancelled: "Mission cancelled",
};

type Inbox = {
  unread_count: number;
  items: { id: string; kind: keyof typeof titles; case_id: string | null; mission_status: string;
    created_at: string; read_at: string | null }[];
};

export function ResponderInbox({ token }: { token: string }) {
  const [inbox, setInbox] = useState<Inbox>();
  const [error, setError] = useState("");
  const [open, setOpen] = useState(false);
  const [reading, setReading] = useState(false);

  useEffect(() => {
    let visible = true;
    async function load() {
      try {
        const result = await request<Inbox>(endpoint, token);
        if (visible) { setInbox(result); setError(""); }
      } catch {
        if (visible) setError("Inbox could not sync. Reconnect to check assignment updates.");
      }
    }
    void load();
    const timer = setInterval(() => { if (AppState.currentState === "active") void load(); }, 15000);
    const appState = AppState.addEventListener("change", (state) => { if (state === "active") void load(); });
    return () => { visible = false; clearInterval(timer); appState.remove(); };
  }, [token]);

  async function markRead(id: string) {
    setReading(true);
    try {
      await request(`${endpoint}/${id}/read`, token, {});
      setInbox(await request<Inbox>(endpoint, token));
      setError("");
    } catch {
      setError("Could not confirm that the notification was read. Try again when connected.");
    } finally {
      setReading(false);
    }
  }

  return <View style={{ gap: 8 }}>
    <Button title={open ? "Hide mission inbox" : `Mission inbox${inbox ? ` (${inbox.unread_count} unread)` : ""}`}
      onPress={() => setOpen(!open)} />
    {open && <>
      {!!error && <Text accessibilityLiveRegion="polite">{error}</Text>}
      {inbox?.items.length === 0 && <Text>No mission notifications yet.</Text>}
      {inbox?.items.map((item) => <View key={item.id} style={{ gap: 6, padding: 12, backgroundColor: "#fff" }}>
        <Text>{titles[item.kind]}{item.case_id ? ` · ${item.case_id}` : ""}</Text>
        <Text>Current mission status: {item.mission_status.replaceAll("_", " ")}</Text>
        <Text>{new Date(item.created_at).toLocaleString()}</Text>
        {!item.read_at && <Button title="Mark as read" disabled={reading} onPress={() => void markRead(item.id)} />}
      </View>)}
    </>}
  </View>;
}
