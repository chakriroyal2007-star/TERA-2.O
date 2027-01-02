import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { api } from "./api";

type IntakeState = "open" | "report_only" | "workflow_demo" | "preview" | "unstaffed" | "unavailable";

export function acceptsPublicReports(state: IntakeState | "checking") {
  return state === "open" || state === "report_only" || state === "workflow_demo";
}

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
    : state === "report_only" ? "Emergency dispatch is unavailable. TERA can save a report for tracking."
    : state === "workflow_demo" ? "Use fictional people and incidents in this workflow demo."
    : state === "unstaffed" ? "No TERA dispatch desk is currently checked in."
    : state === "checking" ? "Checking whether TERA can accept reports."
    : "TERA cannot confirm that it can receive new emergency reports.";

  if (state === "workflow_demo") return <span role="status">{message}</span>;
  return <span role="status">For immediate help in India, <a href="tel:112">call 112</a>. {message}</span>;
}

export function IntakeFields({ open, children }: { open: boolean; children: ReactNode }) {
  return (
    <fieldset disabled={!open} style={{ border: 0, margin: 0, padding: 0, minInlineSize: 0 }}>
      {children}
    </fieldset>
  );
}
