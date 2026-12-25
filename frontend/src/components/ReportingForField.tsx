import type { ReportingFor } from "../api";

export const reportingForLabels = {
  self: "Myself",
  nearby: "Someone nearby",
  elsewhere: "Someone at another location",
} satisfies Record<ReportingFor, string>;

export function ReportingForField({ value, onChange }: {
  value: ReportingFor | undefined;
  onChange: (value: ReportingFor | undefined) => void;
}) {
  return (
    <label>
      Who are you reporting for? (optional)
      <select value={value ?? ""} onChange={(event) => {
        const selected = event.target.value;
        onChange(selected === "self" || selected === "nearby" || selected === "elsewhere" ? selected : undefined);
      }}>
        <option value="">Choose an option</option>
        <option value="self">{reportingForLabels.self}</option>
        <option value="nearby">{reportingForLabels.nearby}</option>
        <option value="elsewhere">{reportingForLabels.elsewhere}</option>
      </select>
    </label>
  );
}
