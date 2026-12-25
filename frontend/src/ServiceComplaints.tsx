import { useRef, useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api, date, label, queryClient } from "./api";
import { ErrorBox, Loading, PageHead, Panel } from "./components";

type Status = "submitted" | "in_review" | "resolved";
type Complaint = {
  id: string;
  case_id: string | null;
  category: string;
  description: string;
  status: Status;
  reply: string | null;
  created_at: string;
};
type ComplaintPage = { items: Complaint[]; has_more: boolean };
const pageSize = 25;
const categories = ["reporting", "dispatch", "hospital", "accessibility", "other"];

function ComplaintDetails({ item }: { item: Complaint }) {
  return <>
    <p>{label(item.category)} · {label(item.status)} · {date(item.created_at)}</p>
    {item.case_id && <p>Saved case {item.case_id}</p>}
    <p style={{ whiteSpace: "pre-wrap" }}>{item.description}</p>
    {item.reply && <><h4>TERA response</h4><p style={{ whiteSpace: "pre-wrap" }}>{item.reply}</p></>}
  </>;
}

function Pages({ offset, hasMore, change }: { offset: number; hasMore: boolean; change: (offset: number) => void }) {
  return <div className="actions">
    {offset > 0 && <button type="button" className="secondary" onClick={() => change(offset - pageSize)}>Previous page</button>}
    {hasMore && <button type="button" className="secondary" onClick={() => change(offset + pageSize)}>Next page</button>}
  </div>;
}

export function CitizenComplaints({ userId }: { userId: string }) {
  const [category, setCategory] = useState("reporting");
  const [caseId, setCaseId] = useState("");
  const [description, setDescription] = useState("");
  const [offset, setOffset] = useState(0);
  const requestId = useRef<string>();
  const page = useQuery({
    queryKey: ["citizen-complaints", userId, offset],
    queryFn: () => api<ComplaintPage>(`/account/complaints?offset=${offset}&limit=${pageSize}`),
    gcTime: 0,
  });
  const saved = useQuery({
    queryKey: ["complaint-saved-cases", userId],
    queryFn: () => api<{ case_id: string }[]>("/account/tracking"),
    gcTime: 0,
  });
  const submit = useMutation({
    mutationFn: () => {
      requestId.current ??= crypto.randomUUID();
      return api<Complaint>("/account/complaints", "POST", {
        request_id: requestId.current, category, description, case_id: caseId || null,
      });
    },
    onSuccess: () => {
      requestId.current = undefined;
      setDescription("");
      setCaseId("");
      setOffset(0);
      void queryClient.invalidateQueries({ queryKey: ["citizen-complaints", userId] });
    },
  });
  function edit() {
    requestId.current = undefined;
    submit.reset();
  }
  return <>
    <PageHead eyebrow="Citizen workspace" title="Service complaints">
      Report a problem with TERA's service. <a href="/report">Report an active emergency</a>.
    </PageHead>
    <ErrorBox error={page.error} />
    {!page.isError && <Panel title="Submit a complaint">
      <form className="data-form" onSubmit={(event) => { event.preventDefault(); if (!submit.isPending) submit.mutate(); }}>
        <label>Category
          <select value={category} disabled={submit.isPending} onChange={(e) => { edit(); setCategory(e.target.value); }}>
            {categories.map((value) => <option key={value} value={value}>{label(value)}</option>)}
          </select>
        </label>
        <label>Saved case (optional)
          <select value={caseId} disabled={submit.isPending} onChange={(e) => { edit(); setCaseId(e.target.value); }}>
            <option value="">No case selected</option>
            {saved.data?.map(({ case_id }) => <option key={case_id} value={case_id}>{case_id}</option>)}
          </select>
        </label>
        <label>Describe the service issue
          <textarea required minLength={15} maxLength={2000} value={description} disabled={submit.isPending}
            onChange={(e) => { edit(); setDescription(e.target.value); }} />
        </label>
        <button className="primary" disabled={submit.isPending || description.trim().length < 15}>Submit complaint</button>
      </form>
      <ErrorBox error={submit.error} />
      {submit.isSuccess && <p role="status">Complaint received.</p>}
    </Panel>}
    <Panel title="Your complaints">
      {page.isLoading && <Loading />}
      {page.data?.items.length === 0 && <p>No complaints submitted.</p>}
      {page.data?.items.map((item) => <section key={item.id} className="panel"><ComplaintDetails item={item} /></section>)}
      <Pages offset={offset} hasMore={Boolean(page.data?.has_more)} change={setOffset} />
    </Panel>
  </>;
}

function ReviewComplaint({ item, onChange }: { item: Complaint; onChange: () => void }) {
  const [reply, setReply] = useState("");
  const reviewing = item.status === "in_review";
  const review = useMutation({
    mutationFn: () => api<Complaint>(`/admin/complaints/${item.id}/review`, "POST", {
      expected_status: item.status, status: reviewing ? "resolved" : "in_review",
      reply: reviewing ? reply.trim() : null,
    }),
    onSuccess: onChange,
  });
  return <section className="panel">
    <ComplaintDetails item={item} />
    {item.status !== "resolved" && <form className="data-form" onSubmit={(e) => {
      e.preventDefault();
      if (!review.isPending) review.mutate();
    }}>
      {reviewing && <label>Response to citizen
        <textarea required minLength={10} maxLength={1500} value={reply} disabled={review.isPending}
          onChange={(e) => setReply(e.target.value)} />
      </label>}
      <button className="primary" disabled={review.isPending || (reviewing && reply.trim().length < 10)}>
        {reviewing ? "Resolve complaint" : "Start review"}
      </button>
    </form>}
    <ErrorBox error={review.error} />
  </section>;
}

export function AdminComplaints({ userId }: { userId: string }) {
  const [status, setStatus] = useState<Status>("submitted");
  const [offset, setOffset] = useState(0);
  const page = useQuery({
    queryKey: ["admin-complaints", userId, status, offset],
    queryFn: () => api<ComplaintPage>(`/admin/complaints?status=${status}&offset=${offset}&limit=${pageSize}`),
    gcTime: 0,
  });
  return <>
    <PageHead eyebrow="Administration" title="Service complaint queue" />
    <Panel title="Review complaints">
      <label>Status
        <select value={status} onChange={(e) => { setStatus(e.target.value as Status); setOffset(0); }}>
          {["submitted", "in_review", "resolved"].map((value) => <option key={value} value={value}>{label(value)}</option>)}
        </select>
      </label>
      {page.isLoading && <Loading />}
      <ErrorBox error={page.error} />
      {page.data?.items.length === 0 && <p>No complaints in this queue.</p>}
      {page.data?.items.map((item) => <ReviewComplaint key={item.id} item={item}
        onChange={() => void queryClient.invalidateQueries({ queryKey: ["admin-complaints", userId] })} />)}
      <Pages offset={offset} hasMore={Boolean(page.data?.has_more)} change={setOffset} />
    </Panel>
  </>;
}
