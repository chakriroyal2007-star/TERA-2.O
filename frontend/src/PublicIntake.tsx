import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { api } from "./api";

type IntakeState = "open" | "preview" | "unstaffed" | "unavailable";

export function usePublicIntake() {
  const { data, isError } = useQuery({
    queryKey: ["public-intake-status"],
    queryFn: async () => {
      const request = new AbortController();
      const timer = setTimeout(() => request.abort(), 5000);
      try {
        return await api<{ state: IntakeState }>("/public/intake-status", "GET", undefined, false, request.signal);
      } finally {
        clearTimeout(timer);
      }
    },
    retry: false,
    staleTime: 5000,
    refetchInterval: 15000,
  });
  return isError ? "unavailable" : data?.state ?? "checking";
}

export function IntakeNotice({ state }: { state: IntakeState | "checking" }) {
  const message = state === "preview" ? "TERA is in preview. New emergency reports are closed."
    : state === "unstaffed" ? "No TERA dispatch desk is currently checked in."
    : state === "checking" ? "Checking whether TERA can accept reports."
    : "TERA cannot confirm that it can receive new emergency reports.";

  return <p role="status">{message} For immediate help in India, <a href="tel:112">call 112</a>.</p>;
}

export function PracticeReport() {
  const { pathname } = useLocation();
  const mode = pathname.endsWith("/voice") ? "voice" : pathname.endsWith("/sos") ? "sos" : "manual";
  const [locationConfirmed, setLocationConfirmed] = useState(false);
  const [submitted, setSubmitted] = useState(false);

  return (
    <div className="info-card">
      <h2>Practice reporting</h2>
      <p>This demo uses a fictional incident. It runs in your browser and sends no alerts.</p>
      <nav aria-label="Practice report type" className="hero-actions">
        <Link to="/report/manual" aria-current={mode === "manual" ? "page" : undefined}>Manual</Link>
        <Link to="/report/voice" aria-current={mode === "voice" ? "page" : undefined}>Voice</Link>
        <Link to="/report/sos" aria-current={mode === "sos" ? "page" : undefined}>Quick SOS</Link>
      </nav>
      {submitted ? (
        <div className="data-form">
          <div role="status"><h3>Practice report complete</h3></div>
          <p>No operator was contacted. In a live pilot, the report would wait for the dispatch desk to acknowledge it.</p>
          <button type="button" className="secondary" onClick={() => {
            setSubmitted(false);
            setLocationConfirmed(false);
          }}>Start over</button>
        </div>
      ) : (
        <form className="data-form" onSubmit={(event) => {
          event.preventDefault();
          if (locationConfirmed) setSubmitted(true);
        }}>
          <h3>{mode === "voice" ? "Sample voice transcript" : mode === "sos" ? "Sample SOS" : "Sample incident"}</h3>
          <p>Two cars collided at the fictional Training Road junction. One person in each car needs help.</p>
          {mode === "voice" && <p>The sample transcript is prefilled. This demo leaves your microphone off.</p>}
          <label>
            <input
              type="checkbox"
              checked={locationConfirmed}
              onChange={(event) => setLocationConfirmed(event.target.checked)}
            /> Confirm the sample location
          </label>
          <button type="submit" className="primary" disabled={!locationConfirmed}>Submit practice report</button>
        </form>
      )}
    </div>
  );
}
