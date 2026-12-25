import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, date, queryClient } from "./api";
import { ErrorBox } from "./components";

export function ReservationControls({ id, expiresAt }: { id: string; expiresAt?: string | null }) {
  const [action, setAction] = useState<"renew" | "cancel">("renew");
  const [reason, setReason] = useState("");
  const [open, setOpen] = useState(false);
  const mutation = useMutation({
    mutationFn: () => api(`/referrals/${id}/reservation/${action}`, "POST", { reason: reason.trim() }),
    onSuccess: () => {
      setOpen(false);
      setReason("");
      void queryClient.invalidateQueries({ queryKey: ["referrals"] });
      void queryClient.invalidateQueries({ queryKey: ["hospital-profile"] });
    },
  });

  return <section>
    <p>{expiresAt ? `Reserved until ${date(expiresAt)}` : "No reservation deadline recorded."}</p>
    <button type="button" className="secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
      {open ? "Close reservation options" : "Manage reservation"}
    </button>
    {open && <form className="data-form" onSubmit={(event) => { event.preventDefault(); mutation.mutate(); }}>
      <label>Reservation action <select value={action} onChange={(event) => setAction(event.target.value as "renew" | "cancel")}>
        <option value="renew">Renew reservation</option>
        <option value="cancel">Release reservation</option>
      </select></label>
      <label>Reason <textarea value={reason} maxLength={255} onChange={(event) => setReason(event.target.value)} required /></label>
      <div><button type="submit" className="secondary" disabled={mutation.isPending || reason.trim().length < 3}>
        {action === "renew" ? "Confirm renewal" : "Release bed"}
      </button></div>
    </form>}
    <ErrorBox error={mutation.error} />
  </section>;
}
