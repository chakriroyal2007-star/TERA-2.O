import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { api, type ReportingFor } from "./api";
import { ErrorBox, PageHead, Panel } from "./components";
import { ReportingForField } from "./components/ReportingForField";
import { PublicNav } from "./Public";

export function SosReport() {
  const key = useRef(crypto.randomUUID());
  const [reportingFor, setReportingFor] = useState<ReportingFor>();
  const [address, setAddress] = useState("");
  const [description, setDescription] = useState("");
  const submission = useMutation({
    mutationFn: () => api<{ case_id: string; tracking_code: string }>("/public/incidents", "POST", {
      category: "other",
      reporting_for: reportingFor,
      address: address.trim(),
      description: description.trim(),
      idempotency_key: key.current,
    }),
  });

  return (
    <>
      <PublicNav />
      <main className="public-content narrow">
        <PageHead eyebrow="Emergency reporting" title="Quick SOS report">
          <a href="tel:112">Call 112</a> for immediate help. A submitted report confirms receipt by TERA.
        </PageHead>
        <Panel title={submission.data ? "Report received" : "Tell us where help is needed"}>
          {submission.data ? (
            <>
              <p>Case {submission.data.case_id}</p>
              <Link to={"/track/" + encodeURIComponent(submission.data.tracking_code)}>Track this report</Link>
            </>
          ) : (
            <form className="data-form" onSubmit={(event) => {
              event.preventDefault();
              if (!submission.isPending && address.trim().length >= 3 && description.trim().length >= 10) {
                submission.mutate();
              }
            }}>
              <ReportingForField value={reportingFor} onChange={setReportingFor} />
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
              <ErrorBox error={submission.error} />
              {submission.isError && <p role="status">Delivery is unconfirmed. You can retry this report.</p>}
              <button className="primary" disabled={submission.isPending || address.trim().length < 3 || description.trim().length < 10}>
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
