import { useEffect, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { ApiError, api, label, Mission } from "./api";
import { ErrorBox } from "./components";

interface ProgressUpdate {
  status: string;
  expected_status: string;
  note: string;
  client_update_id?: string;
}

const offlineStatuses = new Set(["acknowledged", "en_route", "on_scene"]);

function loadQueuedUpdate(key: string): ProgressUpdate | null {
  try {
    const saved = JSON.parse(localStorage.getItem(key) ?? "null") as ProgressUpdate | null;
    return saved?.client_update_id && offlineStatuses.has(saved.status) ? saved : null;
  } catch {
    return null;
  }
}

export function MissionProgressForm({
  mission,
  nextStatus,
  responderId,
  onSync,
}: {
  mission: Mission;
  nextStatus: string;
  responderId: string;
  onSync: () => void;
}) {
  const storageKey = `tera:mission-progress:${responderId}:${mission.id}`;
  const [note, setNote] = useState("");
  const [pending, setPending] = useState<ProgressUpdate | null>(() => loadQueuedUpdate(storageKey));
  const [conflict, setConflict] = useState(false);
  const [localError, setLocalError] = useState<unknown>(null);
  const mutation = useMutation({
    networkMode: "always",
    mutationFn: (update: ProgressUpdate) =>
      api<Mission>("/missions/" + mission.id + "/progress", "POST", update),
    onSuccess: (_data, update) => {
      if (update.client_update_id && update.client_update_id === loadQueuedUpdate(storageKey)?.client_update_id) {
        try { localStorage.removeItem(storageKey); } catch { /* Retry remains safe. */ }
      }
      setPending(null);
      setNote("");
      onSync();
    },
    onError: (error, update) => {
      if (error instanceof ApiError && error.status < 500 && error.status !== 429) {
        if (update.client_update_id) setConflict(true);
        else setPending(null);
        onSync();
      }
    },
  });

  const { mutate, isPending, reset } = mutation;
  useEffect(() => {
    const sync = () => {
      if (pending?.client_update_id && navigator.onLine && !isPending && !conflict) mutate(pending);
    };
    window.addEventListener("online", sync);
    if (pending?.client_update_id && !mutation.error) sync();
    const retry = window.setInterval(sync, 15000);
    return () => {
      window.removeEventListener("online", sync);
      window.clearInterval(retry);
    };
  }, [pending, mutate, isPending, conflict, mutation.error]);

  function discard() {
    try {
      localStorage.removeItem(storageKey);
      setPending(null);
      setConflict(false);
      reset();
      onSync();
    } catch {
      setLocalError(new Error("The browser could not remove the saved update."));
    }
  }

  return (
    <form className="data-form" onSubmit={(event) => {
      event.preventDefault();
      if (isPending || conflict) return;
      setLocalError(null);
      const queued = pending ?? loadQueuedUpdate(storageKey);
      if (queued) {
        setPending(queued);
        if (navigator.onLine) mutate(queued);
        return;
      }
      const update = { status: nextStatus, expected_status: mission.status, note };
      if (!note && offlineStatuses.has(nextStatus)) {
        try {
          const queuedUpdate = { ...update, client_update_id: crypto.randomUUID() };
          localStorage.setItem(storageKey, JSON.stringify(queuedUpdate));
          setPending(queuedUpdate);
          reset();
        } catch {
          if (navigator.onLine) mutate(update);
          else setLocalError(new Error("This browser could not save the update. Retry when connected."));
        }
      } else if (navigator.onLine) {
        setPending(update);
        mutate(update);
      } else {
        setLocalError(new Error("Connect to send this step or any update with notes."));
      }
    }}>
      <label>
        Progress notes (online only)
        <textarea maxLength={1000} value={note} disabled={!!pending} onChange={(event) => setNote(event.target.value)} />
      </label>
      <ErrorBox error={localError || mutation.error} />
      {pending && <p className="notice" role="status">
        {conflict ? "Dispatch could not confirm this update. Check the current mission before discarding it."
          : isPending ? "Sending update to dispatch…"
            : `${label(pending.status)} is pending. The mission shows the last status confirmed by dispatch.`}
      </p>}
      {conflict
        ? <button className="secondary" type="button" onClick={discard}>Discard unsent update</button>
        : <button className="primary" disabled={isPending}>{pending ? "Retry update" : "Confirm " + label(nextStatus)}</button>}
    </form>
  );
}
