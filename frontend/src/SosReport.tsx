import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { requestId, submitEmergencyReport, type ReportingFor } from "./api";
import { ErrorBox, PageHead, Panel } from "./components";
import { ReportingForField } from "./components/ReportingForField";
import { PublicNav } from "./Public";
import { acceptsPublicReports, IntakeNotice, usePublicIntake } from "./PublicIntake";

export function SosReport() {
  const intake = usePublicIntake();
  const intakeOpen = acceptsPublicReports(intake);
  const [key] = useState(requestId);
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

  const submission = useMutation({
    mutationFn: () => submitEmergencyReport<{ case_id: string; tracking_code: string; intake_coverage?: string }>("/public/incidents", {
      category,
      reporting_for: reportingFor,
      address: address.trim(),
      description: description.trim(),
      latitude: confirmed && reportingFor !== "elsewhere" ? fix?.latitude : undefined,
      longitude: confirmed && reportingFor !== "elsewhere" ? fix?.longitude : undefined,
      idempotency_key: key,
    }),
  });

  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="Emergency reporting" title="Quick SOS report">
          {intake === "open"
            ? <><a href="tel:112">Call 112</a> for immediate help. A submitted report confirms receipt by TERA.</>
            : <IntakeNotice state={intake} />}
        </PageHead>
        <Panel title={submission.data ? "Report received" : "Tell us where help is needed"}>
          {submission.data ? (
            <>
              <p>Case {submission.data.case_id}</p>
              {submission.data.intake_coverage === "outside" && (
                <p role="status">No staffed TERA coverage was found for this location and emergency type.</p>
              )}
              {submission.data.intake_coverage === "location_unknown" && (
                <p role="status">Staffed coverage could not be checked without a confirmed incident pin.</p>
              )}
              <Link to={"/track/" + encodeURIComponent(submission.data.tracking_code)}>Track this report</Link>
            </>
          ) : (
            <form className="data-form" onSubmit={(event) => {
              event.preventDefault();
              if (intakeOpen && !submission.isPending && address.trim().length >= 3 && description.trim().length >= 10) {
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
              {submission.isError && <p role="status">Delivery is unconfirmed. You can retry this report.</p>}
              {!intakeOpen && <p>You can edit this draft. Sending requires TERA intake to be available.</p>}
              <button className="primary" disabled={!intakeOpen || submission.isPending || address.trim().length < 3 || description.trim().length < 10}>
                {submission.isPending ? "Sending SOS…" : "Send SOS report"}
              </button>
              <Link to="/report/manual">Open the full report form</Link>
            </form>
          )}
        </Panel>
      </main>
    </>
  );
}
