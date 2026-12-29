import { useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { MapPin, Phone, ShieldAlert } from "lucide-react";
import { api, requestId } from "./api";
import { ErrorBox, PageHead, Panel } from "./components";
import { PublicNav } from "./Public";
import { acceptsPublicReports, IntakeFields, IntakeNotice, usePublicIntake } from "./PublicIntake";

type Coordinates = Pick<GeolocationCoordinates, "latitude" | "longitude">;
type SafetyLocation = { address: string; coordinates?: Coordinates };

function currentLocation(): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(new Error("Location unavailable"));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true, timeout: 8000, maximumAge: 0,
    });
  });
}

export function WomensSafety() {
  const intake = usePublicIntake();
  const key = useRef<string>();
  const sending = useRef(false);
  const [phase, setPhase] = useState<"ready" | "confirm" | "locating" | "landmark">("ready");
  const [address, setAddress] = useState("");
  const [lastLocation, setLastLocation] = useState<SafetyLocation>();
  const [shareStatus, setShareStatus] = useState("");
  const submission = useMutation({
    mutationFn: async ({ address, coordinates }: SafetyLocation) => {
      key.current ??= requestId();
      const controller = new AbortController();
      const timeout = window.setTimeout(() => controller.abort(), 12000);
      try {
        return await api<{ case_id: string; tracking_code: string; intake_coverage?: string }>("/public/incidents", "POST", {
          category: "other",
          reporting_for: "self",
          description: "Women's Safety SOS. The person reporting says they are in trouble and requests urgent help.",
          requested_assistance: "Police assistance requested",
          severity: "high",
          address,
          latitude: coordinates?.latitude,
          longitude: coordinates?.longitude,
          idempotency_key: key.current,
        }, false, controller.signal);
      } finally {
        window.clearTimeout(timeout);
      }
    },
  });

  const send = async (location: SafetyLocation) => {
    setLastLocation(location);
    try {
      await submission.mutateAsync(location);
    } catch {
      // The same location and request ID remain available for retry.
    } finally {
      sending.current = false;
    }
  };

  const confirm = async () => {
    if (sending.current) return;
    sending.current = true;
    setPhase("locating");
    try {
      const { coords } = await currentLocation();
      await send({
        address: `GPS location (accuracy about ${Math.ceil(coords.accuracy)} m)`,
        coordinates: coords,
      });
    } catch {
      sending.current = false;
      setPhase("landmark");
    }
  };

  const canShare = typeof navigator.share === "function";
  const shareText = lastLocation?.coordinates
    ? `I need help. My location: https://maps.google.com/?q=${lastLocation.coordinates.latitude},${lastLocation.coordinates.longitude}`
    : lastLocation && `I need help. I am near: ${lastLocation.address}`;

  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="TERA Safety" title="Women’s Safety SOS">
          If you are in immediate danger in India, call 112.
        </PageHead>
        <a className="primary" href="tel:112"><Phone size={18} /> Call 112</a>
        <div style={{ marginTop: "1.25rem" }}>
          <Panel title={submission.data ? "TERA received your SOS" : phase === "confirm" ? "Are you in trouble?" : "Send an SOS to TERA"}>
            {intake !== "open" && !submission.data && <IntakeNotice state={intake} />}
            <IntakeFields open={acceptsPublicReports(intake) || !!submission.data}>
            <div className="data-form">
              {submission.data ? (
                <>
                  <p role="status">Case {submission.data.case_id}. {submission.data.intake_coverage === "outside"
                    ? "TERA saved your report. Emergency dispatch is unavailable."
                    : "TERA received your report for operator review. Police dispatch is unconfirmed."}</p>
                  <Link to={`/track/${encodeURIComponent(submission.data.tracking_code)}`}>Track case or attach photo or audio evidence</Link>
                </>
              ) : submission.isError && lastLocation ? (
                <>
                  <p role="alert">TERA receipt is unconfirmed. Call 112 for immediate help or retry sending your SOS.</p>
                  <ErrorBox error={submission.error} />
                  <button className="primary" onClick={() => {
                    if (sending.current) return;
                    sending.current = true;
                    void send(lastLocation);
                  }}>Retry SOS</button>
                </>
              ) : submission.isPending || phase === "locating" ? (
                <p role="status">{submission.isPending ? "Sending your SOS to TERA…" : "Getting your location. Allow location access if prompted."}</p>
              ) : phase === "confirm" ? (
                <>
                  <p>{intake === "report_only"
                    ? "Confirm to include your current location in the saved report."
                    : "Confirm to share your current location with TERA’s operator desk."} If GPS is unavailable, you can enter a landmark.</p>
                  <button className="primary" onClick={() => void confirm()}><MapPin size={18} /> Yes, send my SOS</button>
                  <button className="secondary" onClick={() => setPhase("ready")}>Cancel</button>
                </>
              ) : phase === "landmark" ? (
                <form className="data-form" onSubmit={(event) => {
                  event.preventDefault();
                  if (sending.current || address.trim().length < 3) return;
                  sending.current = true;
                  void send({ address: address.trim() });
                }}>
                  <p role="status">GPS was unavailable. Enter a place, street, or landmark that can help someone find you.</p>
                  <label>Location or nearby landmark
                    <input autoFocus required minLength={3} maxLength={500} value={address} onChange={(event) => setAddress(event.target.value)} />
                  </label>
                  <button className="primary" disabled={address.trim().length < 3}>Send SOS with landmark</button>
                  <button type="button" className="secondary" onClick={() => setPhase("ready")}>Cancel</button>
                </form>
              ) : (
                <>
                  {intake === "open" && <p>Send your location and a request for help to the TERA operator desk. Response depends on staffed pilot coverage.</p>}
                  <button className="primary" onClick={() => setPhase("confirm")}><ShieldAlert size={18} /> Start SOS</button>
                </>
              )}
              {shareText && (submission.data || submission.isError) && (
                <>
                  <button className="secondary" onClick={async () => {
                    setShareStatus("");
                    try {
                      if (canShare) await navigator.share({ text: shareText });
                      else {
                        await navigator.clipboard.writeText(shareText);
                        setShareStatus("Message copied. Paste it into a message to someone you trust.");
                      }
                    } catch (error) {
                      if (!(error instanceof DOMException && error.name === "AbortError")) {
                        setShareStatus("Sharing was unavailable. Select and copy the message below.");
                      }
                    }
                  }}>{canShare ? "Share with someone you trust" : "Copy message for a trusted contact"}</button>
                  {shareStatus && <p role="status">{shareStatus}</p>}
                  {shareStatus.startsWith("Sharing") && <textarea readOnly aria-label="Message for a trusted contact" value={shareText} />}
                </>
              )}
            </div>
            </IntakeFields>
          </Panel>
          <Panel title="Get Home Safely">
            <p>Set a check-in deadline and choose a trusted contact who can be emailed if you miss it.</p>
            <Link to="/app/citizen/check-ins">Open safety check-ins</Link>
          </Panel>
          <Panel title="Emergency SOS from your phone">
            <p>Use your device’s built-in Emergency SOS when the phone is locked. In India, Apple documents three quick side-button presses. Check the Emergency SOS settings on your phone for the shortcut it supports.</p>
            <p>India’s official 112 India app has a SHOUT feature for women and children that can alert registered volunteers nearby.</p>
            <p><a href="https://support.apple.com/guide/iphone/contact-emergency-services-iph3c99374c/ios">Apple Emergency SOS instructions</a> · <a href="https://www.police.sikkim.gov.in/visitor/erss">112 India emergency options</a></p>
          </Panel>
        </div>
      </main>
    </>
  );
}
