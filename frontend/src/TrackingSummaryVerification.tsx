import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, date } from "./api";
import { ErrorBox } from "./components";

export function TrackingSummaryVerification({ code }: { code: string }) {
  const [file, setFile] = useState<File>();
  const check = useMutation({
    mutationFn: async (document: File) => {
      if (document.size > 10 * 1024 * 1024) throw new Error("Choose a PDF smaller than 10 MB.");
      const digest = await crypto.subtle.digest("SHA-256", await document.arrayBuffer());
      const checksum = Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
      return api<{ matches: boolean; issued_at: string | null }>(
        "/public/track/" + encodeURIComponent(code) + "/report/verify", "POST", { sha256: checksum },
      );
    },
  });
  return (
    <details>
      <summary>Verify an incident summary PDF</summary>
      <form className="data-form" onSubmit={(event) => {
        event.preventDefault();
        if (file && !check.isPending) check.mutate(file);
      }}>
        <label>
          Choose the downloaded PDF
          <input type="file" accept="application/pdf,.pdf" disabled={check.isPending}
            onChange={(event) => { setFile(event.currentTarget.files?.[0]); check.reset(); }} />
        </label>
        <p>TERA compares a fingerprint of the file. The PDF stays on your device.</p>
        <button type="submit" className="secondary" disabled={!file || check.isPending}>
          {check.isPending ? "Checking…" : "Verify PDF"}
        </button>
        {check.data && <p role="status">{check.data.matches
          ? `This file matches a summary TERA issued for this case on ${date(check.data.issued_at)}.`
          : "This file does not match a recorded summary for this case."}</p>}
        <ErrorBox error={check.error} />
      </form>
    </details>
  );
}
