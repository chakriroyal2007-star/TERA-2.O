import { useRef, useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, date, type DispatchTrackingUpdate } from "./api";
import { ErrorBox, Panel } from "./components";

export function PublishedTrackingUpdates({ updates }: { updates: DispatchTrackingUpdate[] }) {
  return (
    <ul>
      {updates.map((update) => (
        <li className="record" key={update.id}>
          <p style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{update.message}</p>
          <small>{date(update.created_at)}</small>
        </li>
      ))}
    </ul>
  );
}

export function DispatchTrackingUpdates({ incidentId, updates, canPublish, refresh }: {
  incidentId: string;
  updates: DispatchTrackingUpdate[];
  canPublish: boolean;
  refresh: () => void;
}) {
  const [message, setMessage] = useState("");
  const attempt = useRef<{ message: string; key: string } | undefined>(undefined);
  const text = message.trim();
  const publish = useMutation({
    mutationFn: () => {
      if (attempt.current?.message !== text) {
        attempt.current = { message: text, key: crypto.randomUUID() };
      }
      return api<DispatchTrackingUpdate>("/incidents/" + encodeURIComponent(incidentId) + "/tracking-updates", "POST", {
        message: text,
        request_key: attempt.current.key,
      });
    },
    onSuccess: () => {
      setMessage("");
      attempt.current = undefined;
      refresh();
    },
  });
  return (
    <Panel title="Updates for the reporter">
      {canPublish && (
        <form className="data-form" onSubmit={(event) => {
          event.preventDefault();
          if (!publish.isPending && text.length >= 3) publish.mutate();
        }}>
          <label>
            Dispatch message
            <textarea value={message} rows={3} maxLength={1000} minLength={3} required
              disabled={publish.isPending} onChange={(event) => setMessage(event.target.value)} />
          </label>
          <p>Anyone with the full private tracking link can read this update.</p>
          <button className="primary" disabled={publish.isPending || text.length < 3}>
            {publish.isPending ? "Publishing…" : "Publish to private tracking"}
          </button>
          <ErrorBox error={publish.error} />
          {publish.isSuccess && <p role="status">Update published.</p>}
        </form>
      )}
      {!!updates.length && <PublishedTrackingUpdates updates={updates} />}
    </Panel>
  );
}
