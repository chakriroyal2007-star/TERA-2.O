import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./api";
import { ErrorBox, Panel } from "./components";

type DrillAlert = {
  id: string;
  status: "prepared" | "acknowledged" | "en_route";
  acknowledgement_id: string | null;
  payload: { case_id: string; address: string; latitude: number; longitude: number };
};

const path = "/operations/police-alert-drill";

function playSignal(audio: AudioContext) {
  const tone = audio.createOscillator();
  const volume = audio.createGain();
  const start = audio.currentTime;
  tone.connect(volume);
  volume.connect(audio.destination);
  volume.gain.setValueAtTime(0, start);
  for (let pulse = 0; pulse < 3; pulse++) {
    const time = start + pulse * 0.55;
    tone.frequency.setValueAtTime(650, time);
    tone.frequency.linearRampToValueAtTime(1050, time + 0.34);
    volume.gain.setValueAtTime(0, time);
    volume.gain.linearRampToValueAtTime(0.18, time + 0.05);
    volume.gain.linearRampToValueAtTime(0, time + 0.39);
  }
  tone.onended = () => { tone.disconnect(); volume.disconnect(); };
  tone.start(start);
  tone.stop(start + 1.6);
}

export function PoliceAlertDrill() {
  const [station, setStation] = useState("");
  const [armed, setArmed] = useState(false);
  const [audioError, setAudioError] = useState("");
  const audio = useRef<AudioContext | null>(null);
  const heard = useRef(new Set<string>());
  const { data, error, refetch } = useQuery({
    queryKey: [path, station],
    queryFn: () => api<{ stations: { id: string; name: string }[]; alerts: DrillAlert[] }>(
      station ? `${path}?station_id=${encodeURIComponent(station)}` : path,
    ),
    retry: false,
    refetchInterval: station ? 1500 : false,
  });
  const respond = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "accept" | "en_route" }) =>
      api(`${path}/${encodeURIComponent(id)}`, "POST", { station_id: station, action }),
    onSuccess: () => refetch(),
  });

  useEffect(() => () => { void audio.current?.close(); }, []);
  useEffect(() => {
    if (!armed || audio.current?.state !== "running") return;
    const unread = data?.alerts.filter((alert) => alert.status === "prepared" && !heard.current.has(alert.id));
    if (!unread?.length) return;
    unread.forEach((alert) => heard.current.add(alert.id));
    playSignal(audio.current);
  }, [armed, data]);

  async function arm() {
    try {
      if (!audio.current) audio.current = new AudioContext();
      await audio.current.resume();
      if (audio.current.state !== "running") throw new Error("Audio unavailable");
      setAudioError("");
      setArmed(true);
    } catch {
      setAudioError("Sound could not start. Check your browser and device settings.");
    }
  }

  return (
    <Panel title="Police alert drill">
      <p>Simulation only. Keep this page open in the foreground with sound enabled.</p>
      <ErrorBox error={error || respond.error} />
      {data && <>
        <label>Drill station
          <select value={station} onChange={(event) => setStation(event.target.value)} disabled={respond.isPending}>
            <option value="">Select a station</option>
            {data.stations.map(({ id, name }) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        {station && <>
          <button type="button" className="secondary" onClick={() => { void arm(); }}>
            {armed ? "Resume alert sound" : "Enable alert sound"}
          </button>
          {audioError && <p role="status">{audioError}</p>}
          {data.alerts.length === 0 && <p role="status">Waiting for a verified drill collision.</p>}
          <ul>
            {data.alerts.map((alert) => <li key={alert.id}>
              <h3>Drill collision · {alert.payload.case_id}</h3>
              <p>{alert.payload.address} ({alert.payload.latitude}, {alert.payload.longitude})</p>
              {alert.acknowledgement_id && <p>{alert.acknowledgement_id}</p>}
              {alert.status === "en_route" ? <p role="status">Drill unit en route</p> :
                <button type="button" className="primary" disabled={respond.isPending}
                  onClick={() => respond.mutate({ id: alert.id, action: alert.status === "prepared" ? "accept" : "en_route" })}>
                  {alert.status === "prepared" ? "Accept drill response" : "Mark drill unit en route"}
                </button>}
            </li>)}
          </ul>
        </>}
      </>}
    </Panel>
  );
}
