import { useQuery } from "@tanstack/react-query";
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
