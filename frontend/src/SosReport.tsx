import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { recoverEmergencyReceipt, requestId, submitEmergencyReport, type ReportingFor } from "./api";
import { ErrorBox, PageHead, Panel } from "./components";
import { ReportingForField } from "./components/ReportingForField";
import { PublicNav } from "./Public";
import { acceptsPublicReports, IntakeNotice, usePublicIntake } from "./PublicIntake";

const pendingReceiptKey = "tera.sos.pending-receipt";
type Receipt = { case_id: string; tracking_code: string; intake_coverage?: string };

function readPendingReceipt() {
  try {
    return window.sessionStorage.getItem(pendingReceiptKey);
  } catch {
    return null;
  }
}

export function SosReport() {
  const intake = usePublicIntake();
  const intakeOpen = acceptsPublicReports(intake);
  const [pendingKey, setPendingKey] = useState(readPendingReceipt);
  const [key, setKey] = useState(() => pendingKey ?? requestId());
  const [savedReference, setSavedReference] = useState("");
  const [reportingFor, setReportingFor] = useState<ReportingFor>();
  const [category, setCategory] = useState("other");
  const [address, setAddress] = useState("");
  const [description, setDescription] = useState("");
  const [fix, setFix] = useState<GeolocationCoordinates>();
  const [confirmed, setConfirmed] = useState(false);
  const [locating, setLocating] = useState(false);
  const [locationError, setLocationError] = useState("");
  const locationCall = useRef(0);

  function changeReportingFor(value: ReportingFor | undefined) {
    setReportingFor(value);
    if (value === "elsewhere") {
      locationCall.current++;
      setFix(undefined);
      setConfirmed(false);
      setLocating(false);
      setLocationError("");
    }
  }

  function findPosition() {
    setLocationError("");
    setConfirmed(false);
    setFix(undefined);
    if (!navigator.geolocation) {
      setLocationError("GPS is unavailable. You can report using the address or landmark.");
      return;
    }
    const call = ++locationCall.current;
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (call !== locationCall.current) return;
        setFix(coords);
        setLocating(false);
      },
      () => {
        if (call !== locationCall.current) return;
        setLocationError("GPS is unavailable. You can report using the address or landmark.");
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 8_000, maximumAge: 0 },
    );
  }

  function clearPendingReceipt() {
    setPendingKey(null);
    try {
      window.sessionStorage.removeItem(pendingReceiptKey);
    } catch {
      // The in-memory receipt remains usable when session storage is disabled.
    }
  }

  const submission = useMutation({
    mutationFn: () => submitEmergencyReport<Receipt>("/public/incidents", {
      category,
      reporting_for: reportingFor,
      address: address.trim(),
      description: description.trim(),
      latitude: confirmed && reportingFor !== "elsewhere" ? fix?.latitude : undefined,
      longitude: confirmed && reportingFor !== "elsewhere" ? fix?.longitude : undefined,
      idempotency_key: key,
    }),
    onSuccess: clearPendingReceipt,
  });
  const recovery = useMutation({
    mutationFn: (reference: string) => recoverEmergencyReceipt<Receipt>(reference),
    onSuccess: (_receipt, reference) => {
      if (reference === pendingKey) clearPendingReceipt();
    },
  });
  const receipt = submission.data ?? recovery.data;
  const busy = submission.isPending || recovery.isPending;

  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="Emergency reporting" title="Quick SOS report">
          {intake === "open"
            ? <><a href="tel:112">Call 112</a> for immediate help. A submitted report confirms receipt by TERA.</>
            : <IntakeNotice state={intake} />}
        </PageHead>
        <Panel title={receipt ? "Report received" : "Tell us where help is needed"}>
          {receipt ? (
            <>
              <p>Case {receipt.case_id}</p>
              {receipt.intake_coverage === "outside" && (
                <p role="status">No staffed TERA coverage was found for this location and emergency type.</p>
              )}
              {receipt.intake_coverage === "location_unknown" && (
                <p role="status">Staffed coverage could not be checked without a confirmed incident pin.</p>
              )}
              <Link to={"/track/" + encodeURIComponent(receipt.tracking_code)}>Track this report</Link>
            </>
          ) : (
            <form className="data-form" onSubmit={(event) => {
              event.preventDefault();
              if (intakeOpen && !busy && address.trim().length >= 3 && description.trim().length >= 10) {
                setPendingKey(key);
                try {
                  window.sessionStorage.setItem(pendingReceiptKey, key);
                } catch {
                  // The request can still be retried while this page stays open.
                }
                recovery.reset();
                submission.mutate();
              }
            }}>
              <ReportingForField value={reportingFor} onChange={changeReportingFor} />
              <label>
                Emergency category
                <select value={category} onChange={(event) => setCategory(event.target.value)}>
                  <option value="other">Other or unsure</option>
                  <option value="medical">Medical</option>
                  <option value="road_collision">Road collision</option>
                  <option value="fire">Fire</option>
                  <option value="disaster">Disaster</option>
                </select>
              </label>
              <label>
                Emergency address or landmark
                <input required minLength={3} maxLength={500} value={address}
                  onChange={(event) => setAddress(event.target.value)} />
              </label>
              <label>
                What happened?
                <textarea required minLength={10} maxLength={5000} value={description}
                  onChange={(event) => setDescription(event.target.value)} />
              </label>
              {reportingFor !== "elsewhere" && (
                <div>
                  <button type="button" className="secondary"
                    disabled={!intakeOpen || locating || submission.isPending} onClick={findPosition}>
                    {locating ? "Finding your GPS position…" : "Find my GPS position"}
                  </button>
                  {fix && (
                    <label className="checkbox-row">
                      <input type="checkbox" checked={confirmed} onChange={(event) => setConfirmed(event.target.checked)} />
                      Use this GPS position as the emergency location (about {Math.ceil(fix.accuracy)} m accuracy)
                    </label>
                  )}
                  {locationError && <p role="status">{locationError}</p>}
                </div>
              )}
              <ErrorBox error={submission.error} />
              {pendingKey && !submission.isPending && (
                <>
                  <p role="status">Receipt for the last SOS is unconfirmed. Check before resending. To retry, enter the same report details.</p>
                  <button type="button" className="secondary" disabled={busy} onClick={() => {
                    submission.reset();
                    recovery.mutate(pendingKey);
                  }}>
                    {recovery.isPending ? "Checking SOS receipt…" : "Check last SOS receipt"}
                  </button>

                  <button type="button" className="secondary" disabled={busy} onClick={() => {
                    if (!window.confirm("Starting a different SOS clears receipt recovery for the last attempt in this tab. Continue?")) return;
                    clearPendingReceipt();
                    setKey(requestId());
                    submission.reset();
                    recovery.reset();
                    locationCall.current++;
                    setFix(undefined);
                    setConfirmed(false);
                    setLocating(false);
                    setLocationError("");
                    setReportingFor(undefined);
                    setCategory("other");
                    setAddress("");
                    setDescription("");
                  }}>
                    Start a different SOS
                  </button>
                </>
              )}
              {!intakeOpen && <p>You can edit this draft. Sending requires TERA intake to be available.</p>}
              <button className="primary" disabled={!intakeOpen || busy || address.trim().length < 3 || description.trim().length < 10}>
                {submission.isPending ? "Sending SOS…" : intake === "report_only" ? "Save report" : "Send SOS report"}
              </button>
              <details>
                <summary>Recover a receipt after closing this tab</summary>
                <p>Save this private reference before sending if you need to check the receipt later. Anyone with the reference can access the receipt.</p>
                <label>Reference for this SOS<input readOnly value={key} /></label>
                <label>Previously saved reference
                  <input value={savedReference} maxLength={36}
                    onChange={(event) => setSavedReference(event.target.value)} autoComplete="off" spellCheck={false} />
                </label>
                <button type="button" className="secondary"
                  disabled={busy || !/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/i.test(savedReference.trim())}
                  onClick={() => {
                    submission.reset();
                    recovery.mutate(savedReference.trim().toLowerCase());
                  }}>
                  Check saved reference
                </button>
              </details>
              <ErrorBox error={recovery.error} />
              <Link to="/report/manual">Open the full report form</Link>
            </form>
          )}
        </Panel>
      </main>
    </>
  );
}
