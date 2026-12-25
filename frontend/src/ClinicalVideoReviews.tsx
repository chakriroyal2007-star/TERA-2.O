import { type FormEvent, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, label } from "./api";
import { ErrorBox, Loading } from "./components";

type State = "draft" | "approved" | "rejected" | "retired";
type Decision = Exclude<State, "draft">;
type ReviewRecord = {
  id: string;
  slug: string;
  version: number;
  language: string;
  title: string;
  summary: string;
  youtube_id: string;
  source_url: string;
  author_id: string;
  reviewer_id: string | null;
  reviewer_qualification: string | null;
  reviewed_at: string | null;
  review_due_at: string | null;
  approval_state: State;
};

const endpoint = "/companion/video-reviews";
const reviewsKey = ["companion", "video-reviews"];
const languages = [
  ["en", "English"], ["te", "Telugu"], ["hi", "Hindi"],
  ["ta", "Tamil"], ["kn", "Kannada"], ["ml", "Malayalam"],
];
const reviewLabels = { approved: "Approve", rejected: "Reject", retired: "Retire" };

export function ClinicalVideoReviews({ userId }: { userId: string }) {
  const cache = useQueryClient();
  const [draftOpen, setDraftOpen] = useState(false);
  const [activeReview, setActiveReview] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const reviews = useQuery({
    queryKey: reviewsKey,
    queryFn: () => api<ReviewRecord[]>(endpoint),
  });
  const refresh = () => Promise.all([
    cache.invalidateQueries({ queryKey: reviewsKey }),
    cache.invalidateQueries({ queryKey: ["companion", "reviewed-videos"] }),
  ]);
  const create = useMutation({
    mutationFn: (fields: FormData) => api<ReviewRecord>(endpoint, "POST", {
      ...Object.fromEntries(fields),
      version: Number(fields.get("version")),
    }),
    onSuccess: async () => {
      setDraftOpen(false);
      setNotice("Draft saved for independent review.");
      await refresh();
    },
  });
  const review = useMutation({
    mutationFn: ({ videoId, decision, qualification, due }: {
      videoId: string; decision: Decision; qualification: string; due: string;
    }) => api<ReviewRecord>(`${endpoint}/${videoId}`, "POST", {
      decision,
      qualification,
      review_due_at: decision === "approved" && due ? new Date(due).toISOString() : null,
    }),
    onSuccess: async (record) => {
      setActiveReview(null);
      setNotice(`Version ${record.version} of ${record.title} was ${record.approval_state}.`);
      await refresh();
    },
  });

  function draftSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice("");
    create.mutate(new FormData(event.currentTarget));
  }

  function reviewSubmit(event: FormEvent<HTMLFormElement>, videoId: string) {
    event.preventDefault();
    setNotice("");
    const form = new FormData(event.currentTarget);
    review.mutate({
      videoId,
      decision: form.get("decision") as Decision,
      qualification: String(form.get("qualification")),
      due: String(form.get("due") ?? ""),
    });
  }

  return <>
    <div className="page-head">
      <div><h1>Saathi video reviews</h1><p>Manage which educational videos citizens can access in Saathi.</p></div>
      <button className="button secondary" type="button" aria-expanded={draftOpen} onClick={() => {
        setDraftOpen(!draftOpen);
        create.reset();
      }}>{draftOpen ? "Close draft form" : "New video draft"}</button>
    </div>
    {notice && <p role="status">{notice}</p>}
    {draftOpen && <section className="panel">
      <h2>New video draft</h2>
      <form className="data-form" onSubmit={draftSubmit}>
        <label>Video name <input name="slug" placeholder="e.g. road-collision" pattern="[a-z0-9]+(?:-[a-z0-9]+)*" maxLength={100} required/><small>Use medical, road-collision, fire, disaster, or other to match reports of that category automatically.</small></label>
        <label>Version <input name="version" type="number" min={1} max={2147483647} step={1} defaultValue={1} required/></label>
        <label>Language <select name="language">{languages.map(([code, name]) => <option key={code} value={code}>{name}</option>)}</select></label>
        <label>Title <input name="title" maxLength={200} required/></label>
        <label>Summary <textarea name="summary" maxLength={4000} required/></label>
        <label>YouTube video ID <input name="youtube_id" pattern="[A-Za-z0-9_\-]{11}" minLength={11} maxLength={11} required/></label>
        <label>Source URL <input name="source_url" type="url" placeholder="https://" required/></label>
        <div><button className="button primary" disabled={create.isPending}>Save draft</button></div>
        <ErrorBox error={create.error}/>
      </form>
    </section>}
    <ErrorBox error={reviews.error}/>
    {reviews.isPending && <Loading/>}
    {reviews.data?.length === 0 && <p>No video versions have been submitted.</p>}
    {reviews.data?.map((record) => {
      const decisions: Decision[] = record.approval_state === "draft" ? ["approved", "rejected"] :
        record.approval_state === "approved" ? ["retired"] : [];
      const canReview = decisions.length > 0 && record.author_id !== userId;
      const displayState = record.approval_state === "approved" && record.review_due_at &&
        Date.parse(record.review_due_at) <= Date.now() ? "Review expired" : label(record.approval_state);
      return <article className="panel" key={record.id}>
        <h2>{record.title}</h2>
        <p>{languages.find(([code]) => code === record.language)?.[1] ?? record.language} · Version {record.version} · {displayState}</p>
        <p>{record.summary}</p>
        <p>
          <a href={`https://www.youtube.com/watch?v=${record.youtube_id}`} target="_blank" rel="noreferrer">Watch video</a>
          {" · "}<a href={record.source_url} target="_blank" rel="noreferrer">Read source</a>
        </p>
        {record.reviewed_at && <p>Reviewed {new Date(record.reviewed_at).toLocaleDateString()} · {record.reviewer_qualification}</p>}
        {record.review_due_at && <p>Next review {new Date(record.review_due_at).toLocaleString()}</p>}
        {record.approval_state === "draft" && !canReview && <p>Awaiting a different administrator’s review.</p>}
        {canReview && <button className="button secondary" type="button" aria-expanded={activeReview === record.id}
          disabled={review.isPending} onClick={() => {
            setActiveReview(activeReview === record.id ? null : record.id);
            review.reset();
          }}>{activeReview === record.id ? "Close review" : "Record decision"}</button>}
        {canReview && activeReview === record.id && <VideoDecisionForm decisions={decisions} busy={review.isPending}
          error={review.error} onSubmit={(event) => reviewSubmit(event, record.id)}/>}
      </article>;
    })}
  </>;
}

function VideoDecisionForm({ decisions, busy, error, onSubmit }: {
  decisions: Decision[]; busy: boolean; error: unknown; onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  const [decision, setDecision] = useState<Decision>(decisions[0]);
  return <form className="data-form" onSubmit={onSubmit}>
    <label>Decision <select name="decision" value={decision} onChange={(event) => setDecision(event.target.value as Decision)}>
      {decisions.map((item) => <option key={item} value={item}>{reviewLabels[item]}</option>)}
    </select></label>
    <label>Reviewer qualification <input name="qualification" maxLength={200} required/></label>
    {decision === "approved" && <label>Next review date and time (local) <input name="due" type="datetime-local" required/></label>}
    <div><button className="button primary" disabled={busy}>Save decision</button></div>
    <ErrorBox error={error}/>
  </form>;
}
