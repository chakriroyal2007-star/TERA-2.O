import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api, date } from "./api";
import { ErrorBox, Panel } from "./components";
import { Map } from "./Map";

interface HospitalAccess {
  id: string;
  latitude?: number | null;
  longitude?: number | null;
  entrance_latitude?: number | null;
  entrance_longitude?: number | null;
  ambulance_access_instructions?: string | null;
  emergency_access_verified_at?: string | null;
}

export function HospitalEmergencyAccess({ hospital }: { hospital: HospitalAccess }) {
  const [latitude, setLatitude] = useState(hospital.entrance_latitude?.toString() ?? "");
  const [longitude, setLongitude] = useState(hospital.entrance_longitude?.toString() ?? "");
  const [instructions, setInstructions] = useState(hospital.ambulance_access_instructions ?? "");
  const [edit, setEdit] = useState(false);
  const cache = useQueryClient();
  const pair = (latitude.trim() === "") === (longitude.trim() === "");
  const save = useMutation({
    mutationFn: () => api(`/hospitals/${hospital.id}/emergency-access`, "PUT", {
      entrance_latitude: latitude.trim() === "" ? null : Number(latitude),
      entrance_longitude: longitude.trim() === "" ? null : Number(longitude),
      ambulance_access_instructions: instructions,
    }),
    onSuccess: () => { setEdit(false); void cache.invalidateQueries({ queryKey: ["hospital-profile"] }); },
  });
  return <Panel title="Emergency entrance and ambulance access">
    <p>{hospital.emergency_access_verified_at ? `Last confirmed ${date(hospital.emergency_access_verified_at)}` : "No access confirmation recorded."}</p>
    {hospital.entrance_latitude != null && <p>{hospital.entrance_latitude}, {hospital.entrance_longitude}</p>}
    {hospital.ambulance_access_instructions && <p>{hospital.ambulance_access_instructions}</p>}
    <button type="button" className="secondary" aria-expanded={edit} onClick={() => setEdit(!edit)}>
      {edit ? "Close editor" : "Edit emergency access"}
    </button>
    {edit && <form className="data-form" onSubmit={(event) => { event.preventDefault(); if (pair) save.mutate(); }}>
      <Map height="300px" points={[
        ...(latitude !== "" && longitude !== "" && Number.isFinite(Number(latitude)) && Number.isFinite(Number(longitude))
          ? [{ name: "Emergency entrance", latitude: Number(latitude), longitude: Number(longitude) }] : []),
        ...(hospital.latitude != null && hospital.longitude != null
          ? [{ name: "Hospital", latitude: hospital.latitude, longitude: hospital.longitude }] : []),
      ]} onLocationSelect={(lat, lng) => {
        setLatitude(lat.toFixed(6));
        setLongitude(lng.toFixed(6));
      }} />
      <label>Entrance latitude <input type="number" step="any" min={-90} max={90} value={latitude} onChange={(event) => setLatitude(event.target.value)} /></label>
      <label>Entrance longitude <input type="number" step="any" min={-180} max={180} value={longitude} onChange={(event) => setLongitude(event.target.value)} /></label>
      <label>Ambulance access instructions <textarea maxLength={1000} value={instructions} onChange={(event) => setInstructions(event.target.value)} /></label>
      {!pair && <p role="status">Enter both coordinates, or clear both to remove the pin.</p>}
      <div><button type="submit" className="primary" disabled={!pair || save.isPending}>Confirm emergency access</button></div>
    </form>}
    <ErrorBox error={save.error} />
  </Panel>;
}
