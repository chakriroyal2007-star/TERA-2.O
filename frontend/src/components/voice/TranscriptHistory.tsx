import { date, type TranscriptRevision } from "../../api";

export function TranscriptHistory({ entries }: { entries: TranscriptRevision[] }) {
  if (!entries.length) return null;
  return <details>
    <summary>Transcript correction history</summary>
    <ol>
      {entries.map((entry) => <li key={entry.revision}>
        <details>
          <summary>Revision {entry.revision} · {date(entry.created_at)}</summary>
          <p><strong>Previous text</strong> {entry.previous_text}</p>
          <p><strong>Corrected text</strong> {entry.corrected_text}</p>
        </details>
      </li>)}
    </ol>
  </details>;
}
