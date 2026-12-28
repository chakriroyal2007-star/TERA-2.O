import { useEffect, useRef, useState } from "react";
import {
  AppState, Button, Linking, ScrollView, StyleSheet, Text, TextInput, View,
} from "react-native";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import * as Location from "expo-location";
import { backgroundMission, startBackgroundLocation, stopBackgroundLocation } from "./backgroundLocation";
import { PushPreferences } from "./PushPreferences";
import { ResponderInbox } from "./ResponderInbox";
import { MissionSupport } from "./MissionSupport";
import { ApiError, configuredServer, type Mission, request, saveServer, type Session } from "./api";
import {
  createQueuedProgress, nextOfflineStatus, type QueuedProgress, readQueue, saveQueue,
} from "./queue";

const onlineProgress: Record<string, string> = {
  on_scene: "transporting", transporting: "handover", handover: "completed",
};
const statusLabels: Record<string, string> = {
  assigned: "Assigned", acknowledged: "Accepted", en_route: "En route", on_scene: "On scene",
  transporting: "Transport started", handover: "At handover", completed: "Completed", cancelled: "Cancelled",
};
const actions: Record<string, string> = {
  acknowledged: "Accept mission", en_route: "Confirm departure", on_scene: "Confirm arrival on scene",
  transporting: "Confirm transport started", handover: "Confirm arrival for handover", completed: "Complete mission",
};
const errorText = (error: unknown) => error instanceof Error ? error.message : "The request could not be completed.";
const terminal = new Set(["completed", "cancelled"]);

function SignIn({ origin, onSignIn, onChangeServer }: {
  origin: string; onSignIn: (session: Session) => void; onChangeServer: () => void;
}) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn() {
    setBusy(true);
    setStatus("");
    try {
      await onSignIn(await request<Session>("/auth/responder/login", undefined, {
        email: email.trim(), password, mfa_code: code.trim() || null,
      }));
    } catch (error) {
      setStatus(errorText(error));
    } finally {
      setPassword("");
      setCode("");
      setBusy(false);
    }
  }

  return <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page}>
    <Text accessibilityRole="header" style={styles.title}>TERA Responder</Text>
    <Text style={styles.text}>Sign in with your assigned responder account.</Text>
    <Text style={styles.text}>{origin}</Text>
    <Button title="Change TERA server" disabled={busy} onPress={onChangeServer} />
    <TextInput style={styles.input} accessibilityLabel="Work email" placeholder="Work email"
      keyboardType="email-address" autoCapitalize="none" autoComplete="email" value={email} onChangeText={setEmail} />
    <TextInput style={styles.input} accessibilityLabel="Password" placeholder="Password"
      secureTextEntry autoComplete="current-password" value={password} onChangeText={setPassword} />
    <TextInput style={styles.input} accessibilityLabel="Authenticator code" placeholder="Authenticator code, if enrolled"
      keyboardType="number-pad" maxLength={6} value={code} onChangeText={setCode} />
    <Button title={busy ? "Signing in…" : "Sign in"} disabled={busy || !email.trim() || !password} onPress={signIn} />
    {!!status && <Text accessibilityRole="alert" style={styles.text}>{status}</Text>}
  </ScrollView>;
}

type ShiftState = {
  shift: { id: string; registration: string; started_at: string; ready_at: string | null; available: boolean } | null;
  vehicles: { id: string; registration: string }[];
};

function ShiftControls({ state, busy, perform }: {
  state: ShiftState | undefined; busy: boolean;
  perform: (action: "start" | "readiness" | "end", body: unknown) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const shift = state?.shift;
  return <View style={styles.card}>
    <Text accessibilityRole="header" style={styles.heading}>Shift and vehicle</Text>
    {!state && <Text style={styles.text}>Waiting for shift information from dispatch.</Text>}
    {state && !shift && <>
      <Text style={styles.text}>There is no open shift.</Text>
      <Button title={expanded ? "Hide vehicles" : "Choose a shift vehicle"} disabled={busy}
        onPress={() => setExpanded(!expanded)} />
      {expanded && !state.vehicles.length && <Text style={styles.text}>No vehicles are available to select.</Text>}
      {expanded && state.vehicles.map((vehicle) => <Button key={vehicle.id}
        title={`Start shift with ${vehicle.registration}`} disabled={busy}
        onPress={() => perform("start", { ambulance_id: vehicle.id })} />)}
    </>}
    {shift && <>
      <Text style={styles.text}>{shift.registration} · {shift.available ? "Available for dispatch" : "Unavailable for dispatch"}</Text>
      <Text style={styles.text}>{shift.ready_at ? "Vehicle readiness confirmed" : "Confirm vehicle readiness after your checks"}</Text>
      {shift.available ? <Button title="Go unavailable" disabled={busy}
        onPress={() => perform("readiness", { vehicle_ready: true, available: false })} />
        : <Button title={shift.ready_at ? "Go available" : "Confirm vehicle ready and go available"} disabled={busy}
          onPress={() => perform("readiness", { vehicle_ready: true, available: true })} />}
      {!!shift.ready_at && <Button title="Mark vehicle not ready" disabled={busy}
        onPress={() => perform("readiness", { vehicle_ready: false, available: false })} />}
      <Button title="End shift" disabled={busy} onPress={() => perform("end", {})} />
    </>}
  </View>;
}

function Workspace({ session, onSignOut }: { session: Session; onSignOut: () => void }) {
  const [missions, setMissions] = useState<Mission[]>([]);
  const [shift, setShift] = useState<ShiftState>();
  const [sharingMission, setSharingMission] = useState<string | null>(null);
  const [queue, setQueue] = useState<QueuedProgress[]>([]);
  const [lastSync, setLastSync] = useState<Date>();
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [declineId, setDeclineId] = useState<string>();
  const [reason, setReason] = useState("");
  const active = useRef(false);
  const locked = useRef(false);

  async function perform(work: () => Promise<void>, quiet = false) {
    if (locked.current) return;
    locked.current = true;
    if (!quiet) setBusy(true);
    try {
      await work();
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        await stopBackgroundLocation().catch(() => {});
        onSignOut();
      } else if (active.current) setStatus(errorText(error));
    } finally {
      locked.current = false;
      if (active.current) setBusy(false);
    }
  }

  async function fetchMissions() {
    const list = await request<Mission[]>("/missions", session.access_token);
    if (!active.current) return;
    const sharing = await backgroundMission().catch(() => null);
    if (!active.current) return;
    if (sharing && !list.some((mission) => mission.id === sharing && !terminal.has(mission.status))) {
      await stopBackgroundLocation();
      if (active.current) setSharingMission(null);
    } else {
      setSharingMission(sharing);
    }
    if (!active.current) return;
    setMissions(list);
    setLastSync(new Date());
  }

  async function syncQueue() {
    let saved = await readQueue(session.user.id);
    if (!active.current) return;
    setQueue(saved);
    for (const update of saved) {
      if (!active.current) return;
      if (update.conflict) continue;
      const { mission_id, conflict, ...payload } = update;
      try {
        const response = await request<{ update_receipt?: { client_update_id: string } }>(
          `/missions/${mission_id}/progress`, session.access_token, payload,
        );
        if (response.update_receipt?.client_update_id !== update.client_update_id) {
          throw new Error("TERA did not confirm the pending update.");
        }
        saved = saved.filter((item) => item.client_update_id !== update.client_update_id);
      } catch (error) {
        if (!(error instanceof ApiError) || ![403, 404, 409, 422].includes(error.status)) throw error;
        saved = saved.map((item) => item.client_update_id === update.client_update_id ? { ...item, conflict: true } : item);
      }
      await saveQueue(session.user.id, saved);
      if (active.current) setQueue(saved);
    }
  }

  async function refresh() {
    await syncQueue();
    await fetchMissions();
    const result = await request<ShiftState>("/responder/shift", session.access_token);
    if (active.current) {
      setShift(result);
      setStatus("");
    }
  }

  useEffect(() => {
    active.current = true;
    void perform(refresh);
    const timer = setInterval(() => {
      if (AppState.currentState === "active") void perform(refresh, true);
    }, 15000);
    const subscription = AppState.addEventListener("change", (state) => {
      if (state === "active") void perform(refresh, true);
    });
    return () => {
      active.current = false;
      clearInterval(timer);
      subscription.remove();
    };
  }, [session]);

  async function progress(mission: Mission, target: string) {
    const saved = await readQueue(session.user.id);
    if (saved.some((item) => item.mission_id === mission.id)) return;
    if (nextOfflineStatus[mission.status]) {
      if (saved.length >= 8) throw new Error("Sync or review existing updates before saving another.");
      const list = [...saved, createQueuedProgress(mission.id, mission.status)];
      await saveQueue(session.user.id, list);
      setQueue(list);
      await syncQueue();
    } else {
      await request(`/missions/${mission.id}/progress`, session.access_token, {
        status: target, expected_status: mission.status,
      });
    }
    await fetchMissions();
    if (active.current) setStatus("");
  }

  async function discard(update: QueuedProgress) {
    const saved = (await readQueue(session.user.id)).filter((item) => item.client_update_id !== update.client_update_id);
    await saveQueue(session.user.id, saved);
    setQueue(saved);
    await fetchMissions();
  }

  async function gps(mission: Mission) {
    const permission = await Location.requestForegroundPermissionsAsync();
    if (!permission.granted) throw new Error("Enable location permission to share your position.");
    const fix = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
    if (Date.now() - fix.timestamp > 30000) throw new Error("A recent GPS fix was unavailable. Try again.");
    const { latitude, longitude, accuracy, heading, speed } = fix.coords;
    await request(`/missions/${mission.id}/telemetry`, session.access_token, {
      latitude, longitude, accuracy, consent: true,
      heading: heading !== null && heading >= 0 ? heading : null,
      speed: speed !== null && speed >= 0 ? speed : null,
    });
    if (active.current) setStatus(accuracy === null ? "Location shared. Accuracy unavailable." :
      `Location shared. Reported accuracy ${Math.round(accuracy)} m.`);
  }

  function navigation(address: string) {
    void Linking.openURL("https://www.google.com/maps/dir/?api=1&destination=" + encodeURIComponent(address))
      .catch(() => setStatus("Navigation could not be opened."));
  }

  return <ScrollView contentContainerStyle={styles.page}>
    <Text accessibilityRole="header" style={styles.title}>Your missions</Text>
    <Text style={styles.text}>{session.user.name}</Text>
    <Text style={styles.text}>{lastSync ? `Last server sync ${lastSync.toLocaleTimeString()}` : "Waiting for confirmed assignments."}</Text>
    <View style={styles.controls}>
      <Button title="Sync now" onPress={() => void perform(refresh)} disabled={busy} />
      <Button title="Sign out" disabled={busy} onPress={() => void perform(async () => {
        await stopBackgroundLocation();
        try {
          await request("/auth/responder/logout", session.access_token, {});
        } finally {
          onSignOut();
        }
      })} />
    </View>
    <ResponderInbox token={session.access_token} />
    <PushPreferences token={session.access_token} />
    <ShiftControls state={shift} busy={busy} perform={(action, payload) => void perform(async () => {
      await request(`/responder/shift/${action}`, session.access_token, payload);
      const result = await request<ShiftState>("/responder/shift", session.access_token);
      if (active.current) {
        setShift(result);
        setStatus("");
      }
    })} />
    {!!status && <Text accessibilityLiveRegion="polite" style={styles.text}>{status}</Text>}
    {queue.filter((update) => !missions.some((mission) => mission.id === update.mission_id)).map((update) =>
      <View key={update.client_update_id} style={styles.card}>
        <Text style={styles.text}>{statusLabels[update.status]} pending for an assignment no longer shown.</Text>
        {update.conflict && <Button title="Discard pending update" disabled={busy} onPress={() => void perform(() => discard(update))} />}
      </View>
    )}
    {missions.map((mission) => {
      const pending = queue.find((update) => update.mission_id === mission.id);
      const target = nextOfflineStatus[mission.status] ?? onlineProgress[mission.status];
      const incidentTarget = mission.incident_latitude != null && mission.incident_longitude != null
        ? `${mission.incident_latitude},${mission.incident_longitude}` : mission.incident_address;
      return <View style={styles.card} key={mission.id}>
        <Text accessibilityRole="header" style={styles.heading}>{mission.case_id ?? "Assigned mission"}</Text>
        <Text style={styles.text}>Server status: {statusLabels[mission.status] ?? mission.status}</Text>
        <Text style={styles.text}>{[mission.incident_category, mission.ambulance_registration, mission.eta_label].filter(Boolean).join(" · ")}</Text>
        {!!mission.incident_address && <Text style={styles.text}>{mission.incident_address}</Text>}
        {mission.casualties_count != null && <Text style={styles.text}>Reported patients: {mission.casualties_count}</Text>}
        {!!mission.immediate_hazards && <Text style={styles.text}>Reported hazards: {mission.immediate_hazards}</Text>}
        {!!mission.crew_entrance_nav_url && <Button title={`Route to ${mission.crew_entrance ?? "crew entrance"}`}
          onPress={() => void Linking.openURL(mission.crew_entrance_nav_url!).catch(() => setStatus("Navigation could not be opened."))} />}
        {!!incidentTarget && <Button title="Navigate to incident" onPress={() => navigation(incidentTarget)} />}
        {mission.hospital_destinations?.map((destination) => <View key={destination.referral_id} style={styles.controls}>
          <Text style={styles.text}>{destination.patient_name && `${destination.patient_name} · `}{destination.hospital.name} · {destination.referral_status.replaceAll("_", " ")}</Text>
          {destination.reservation_deadline_passed && <Text style={styles.text}>Reservation deadline passed. Check with dispatch.</Text>}
          {!!destination.referral_notes && <Text style={styles.text}>{destination.referral_notes}</Text>}
          {!!destination.hospital.ambulance_access_instructions && <Text style={styles.text}>{destination.hospital.ambulance_access_instructions}</Text>}
          {!!destination.hospital_nav_url && <Button title={destination.hospital.entrance_latitude != null ? "Route to emergency entrance" : "Route to hospital"}
            onPress={() => void Linking.openURL(destination.hospital_nav_url!).catch(() => setStatus("Navigation could not be opened."))} />}
        </View>)}
        {pending && <Text accessibilityLiveRegion="polite" style={styles.text}>
          {pending.conflict ? "Could not confirm. Review the server status." : `${statusLabels[pending.status]} pending sync.`}
        </Text>}
        {pending?.conflict && <Button title="Discard pending update" disabled={busy} onPress={() => void perform(() => discard(pending))} />}
        {!pending && mission.can_complete_without_transport && <Button title="Complete without transport" disabled={busy} onPress={() => void perform(async () => {
          await request(`/missions/${mission.id}/complete-without-transport`, session.access_token, {});
          await fetchMissions();
        })} />}
        {!pending && !mission.can_complete_without_transport && target && <Button title={actions[target]} disabled={busy} onPress={() => void perform(() => progress(mission, target))} />}
        <MissionSupport missionId={mission.id} token={session.access_token} active={!terminal.has(mission.status)} />
        {mission.status !== "assigned" && !terminal.has(mission.status) &&
          <View style={styles.controls}>
            <Button title="Share current GPS position" disabled={busy} onPress={() => void perform(() => gps(mission))} />
            {sharingMission === mission.id
              ? <Button title="Stop background location sharing" disabled={busy} onPress={() => void perform(async () => {
                await stopBackgroundLocation();
                setSharingMission(null);
                setStatus("Background location sharing stopped.");
              })} />
              : <Button title="Share location in background" disabled={busy || !!sharingMission} onPress={() => void perform(async () => {
                await startBackgroundLocation(mission.id, session);
                setSharingMission(mission.id);
                setStatus("Background location sharing is enabled for this mission.");
              })} />}
          </View>}
        {!pending && mission.status === "assigned" && (declineId === mission.id ?
          <View style={styles.controls}>
            <TextInput style={styles.input} accessibilityLabel="Decline reason" placeholder="Reason for declining"
              value={reason} onChangeText={setReason} maxLength={500} />
            <Button title="Send decline" disabled={busy || reason.trim().length < 3} onPress={() => void perform(async () => {
              await request(`/missions/${mission.id}/cancel`, session.access_token, { reason: reason.trim() });
              setDeclineId(undefined);
              setReason("");
              await fetchMissions();
            })} />
          </View> : <Button title="Decline mission" onPress={() => { setDeclineId(mission.id); setReason(""); }} />)}
      </View>;
    })}
  </ScrollView>;
}

function ServerSetup({ previous, onSave, onCancel }: {
  previous?: string; onSave: (origin: string) => void; onCancel: () => void;
}) {
  const [address, setAddress] = useState(previous ?? "");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function connect() {
    setBusy(true);
    setStatus("");
    try {
      await stopBackgroundLocation();
      onSave(await saveServer(address));
    } catch (error) {
      setStatus(errorText(error));
    } finally {
      setBusy(false);
    }
  }

  return <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.page}>
    <Text accessibilityRole="header" style={styles.title}>Connect to TERA</Text>
    <Text style={styles.text}>Enter the HTTPS server link provided by your dispatch team.</Text>
    <TextInput style={styles.input} accessibilityLabel="TERA server address" placeholder="https://"
      autoCapitalize="none" autoCorrect={false} keyboardType="url"
      value={address} onChangeText={setAddress} editable={!busy} />
    <Button title={busy ? "Connecting…" : "Connect"} disabled={busy || !address.trim()} onPress={connect} />
    {previous && <Button title="Cancel" disabled={busy} onPress={onCancel} />}
    {!!status && <Text accessibilityRole="alert" style={styles.text}>{status}</Text>}
  </ScrollView>;
}

export default function App() {
  const [session, setSession] = useState<Session>();
  const [origin, setOrigin] = useState<string>();
  const [loading, setLoading] = useState(true);
  const [editingServer, setEditingServer] = useState(false);

  useEffect(() => {
    let mounted = true;
    void stopBackgroundLocation().catch(() => {});
    void configuredServer().then((value) => {
      if (mounted) setOrigin(value);
    }).catch(() => {}).finally(() => {
      if (mounted) setLoading(false);
    });
    return () => { mounted = false; };
  }, []);

  return <SafeAreaProvider><SafeAreaView style={styles.screen}>
    {loading ? <View style={styles.page}><Text style={styles.text}>Loading TERA…</Text></View>
      : session ? <Workspace session={session} onSignOut={() => setSession(undefined)} />
      : !origin || editingServer ? <ServerSetup previous={origin} onCancel={() => setEditingServer(false)}
        onSave={(value) => { setOrigin(value); setEditingServer(false); }} />
      : <SignIn origin={origin} onSignIn={setSession} onChangeServer={() => setEditingServer(true)} />}
  </SafeAreaView></SafeAreaProvider>;
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: "#ecf3f3" },
  page: { padding: 20, gap: 14 },
  title: { fontSize: 30, fontWeight: "700", color: "#112e35" },
  heading: { fontSize: 21, fontWeight: "700", color: "#112e35" },
  text: { fontSize: 16, color: "#19363b" },
  input: { minHeight: 48, backgroundColor: "#fff", borderColor: "#94aaac", borderWidth: 1, borderRadius: 8, padding: 12 },
  card: { padding: 16, gap: 10, backgroundColor: "#fff", borderRadius: 12 },
  controls: { gap: 10 },
});
