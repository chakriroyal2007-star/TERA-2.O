import { useState } from "react";
import { Link } from "react-router-dom";
import { Panel } from "./components";

type GuestCase = { caseId: string; trackingCode: string };
const storageKey = "tera-guest-cases";

function readCases(): GuestCase[] {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(storageKey) ?? "[]");
    return Array.isArray(value) ? value.filter((entry) =>
      typeof entry?.caseId === "string" && typeof entry?.trackingCode === "string"
      && /^TRK-[A-Za-z0-9_-]+$/.test(entry.trackingCode),
    ) : [];
  } catch {
    return [];
  }
}

function writeCases(cases: GuestCase[]) {
  localStorage.setItem(storageKey, JSON.stringify(cases.slice(0, 30)));
}

export function replaceSavedTrackingCode(oldCode: string, newCode: string) {
  try {
    const cases = readCases();
    if (cases.some((entry) => entry.trackingCode === oldCode)) {
      writeCases(cases.map((entry) => entry.trackingCode === oldCode ? { ...entry, trackingCode: newCode } : entry));
    }
  } catch {
    // Rotation still succeeds when browser storage is unavailable.
  }
}

export function SaveGuestCase({ caseId, trackingCode }: GuestCase) {
  const [saved, setSaved] = useState(() => readCases().some((entry) => entry.trackingCode === trackingCode));
  const [failed, setFailed] = useState(false);
  return <div>
    {saved ? <p role="status">Saved in <Link to="/track#my-cases">My cases</Link> on this device.</p> : <>
      <button type="button" className="secondary" onClick={() => {
        try {
          writeCases([{ caseId, trackingCode }, ...readCases().filter((entry) => entry.caseId !== caseId)]);
          setSaved(true);
        } catch {
          setFailed(true);
        }
      }}>Save to My cases on this device</button>
      <p className="muted">Anyone using this browser can open the saved tracking link.</p>
    </>}
    {failed && !saved && <p role="alert">Browser storage is unavailable. Keep a copy of your private tracking link.</p>}
  </div>;
}

export function GuestCases() {
  const [cases, setCases] = useState(readCases);
  const [failed, setFailed] = useState(false);
  return <section id="my-cases">
    <Panel title="My cases on this device">
      {cases.length === 0 ? <p>Cases you choose to save from a report receipt appear here.</p> :
        <ul>{cases.map(({ caseId, trackingCode }) =>
          <li key={caseId}>
            <Link to={`/track/${encodeURIComponent(trackingCode)}`}>{caseId}</Link>{" "}
            <button type="button" className="secondary" aria-label={`Remove saved case ${caseId}`} onClick={() => {
              const remaining = readCases().filter((entry) => entry.caseId !== caseId);
              try {
                writeCases(remaining);
                setCases(remaining);
              } catch {
                setFailed(true);
              }
            }}>Remove</button>
          </li>
        )}</ul>}
      {failed && <p role="alert">The browser could not remove the saved case.</p>}
    </Panel>
  </section>;
}
