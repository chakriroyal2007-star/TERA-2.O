import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, date, label } from "./api";
import { ErrorBox, Panel } from "./components";

const endpoint = "/responder/notifications";
const key = ["responder-inbox"];
const titles = {
  assignment: "Mission assigned", replacement_assignment: "Replacement mission assigned",
  reassigned: "Mission reassigned", cancelled: "Mission cancelled",
};

interface Inbox {
  unread_count: number;
  items: { id: string; case_id: string | null; kind: keyof typeof titles; mission_status: string;
    created_at: string; read_at: string | null }[];
}

export function ResponderInbox({ userId }: { userId: string }) {
  const cache = useQueryClient();
  const inbox = useQuery({
    queryKey: [...key, userId],
    queryFn: () => api<Inbox>(endpoint),
    refetchInterval: 10000,
  });
  const mark = useMutation({
    mutationFn: (id: string) => api(`${endpoint}/${id}/read`, "POST", {}),
    onSuccess: () => { void cache.invalidateQueries({ queryKey: [...key, userId] }); },
  });

  return <Panel title="Mission inbox" aside={inbox.data ? <span>{inbox.data.unread_count} unread</span> : undefined}>
    <ErrorBox error={inbox.error || mark.error} />
    {inbox.isPending && <p>Checking for assignment updates…</p>}
    {inbox.data?.items.length === 0 && <p>No mission notifications yet.</p>}
    {inbox.data?.items.length ? <ul>
      {inbox.data.items.map((item) => <li key={item.id}>
        <strong>{titles[item.kind]}{item.case_id ? ` · ${item.case_id}` : ""}</strong>
        <p>{date(item.created_at)} · Current mission status {label(item.mission_status)}</p>
        {!item.read_at && <button className="secondary" type="button" disabled={mark.isPending}
          onClick={() => mark.mutate(item.id)}>Mark as read</button>}
      </li>)}
    </ul> : null}
  </Panel>;
}
