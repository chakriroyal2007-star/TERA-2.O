import { useEffect, useRef } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import { ErrorBox } from "./components";

type DeskDuty = { active: boolean; expires_at: string | null };
type DutyAction = "start" | "heartbeat" | "stop";
const path = "/operations/desk-duty";

export function OperatorDeskDuty({ userId }: { userId: string }) {
  const client = useQueryClient();
  const queryKey = ["operator-desk-duty", userId];
  const busy = useRef(false);
  const duty = useQuery({
    queryKey,
    queryFn: () => api<DeskDuty>(path),
    retry: false,
    gcTime: 0,
    refetchInterval: 30000,
  });
  const change = useMutation({
    mutationFn: async (action: DutyAction) => {
      if (busy.current) return;
      busy.current = true;
      try {
        return await api<DeskDuty>(path, "POST", { action });
      } finally {
        busy.current = false;
      }
    },
    onSuccess: (value) => { if (value) client.setQueryData(queryKey, value); },
    onError: () => { void duty.refetch(); },
  });
  const update = change.mutate;
  const ready = !!duty.data?.active && !duty.isError;
  useEffect(() => {
    if (!ready) return;
    const timer = window.setInterval(() => {
      if (!busy.current && document.visibilityState === "visible") update("heartbeat");
    }, 30000);
    return () => window.clearInterval(timer);
  }, [ready, update]);

  return (
    <section aria-label="Dispatch desk duty" className="deployment-note">
      <span role="status">{duty.isLoading ? "Checking desk duty…" : ready ? "Checked in for dispatch" : "Off dispatch duty"}</span>{" "}
      <button type="button" className="secondary" disabled={change.isPending || duty.isLoading || duty.isError}
        onClick={() => update(ready ? "stop" : "start")}>
        {ready ? "End dispatch duty" : "Start dispatch duty"}
      </button>
      {ready && <small> · Keep a dispatch workspace tab visible to stay checked in.</small>}
      <ErrorBox error={change.error || duty.error} />
    </section>
  );
}
