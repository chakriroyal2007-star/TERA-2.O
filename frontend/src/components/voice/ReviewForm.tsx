import React from "react";
import {
  ArrowUpRight,
  Upload,
  X,
  User,
  Phone,
} from "lucide-react";
import { Guidance, VoiceMessageInput } from "../../Guidance";
import { ExtractedIncidentData } from "../../api";

interface ReviewFormProps {
  detectedLanguage: string;
  guidedSource?: "typed" | "browser_speech";
  transcript: string;
  setTranscript: (t: string) => void;
  followBusy: boolean;
  updateVoiceDetails: (correct?: boolean, correctedText?: string) => void;
  extraction: ExtractedIncidentData | null;
  setExtraction: (extraction: ExtractedIncidentData) => void;
  followUp: string;
  setFollowUp: (val: string) => void;
  englishTranslation: string;
  category: "medical" | "road_collision" | "fire" | "disaster" | "other";
  setCategory: (c: "medical" | "road_collision" | "fire" | "disaster" | "other") => void;
  severity: "low" | "medium" | "high" | "critical";
  setSeverity: (s: "low" | "medium" | "high" | "critical") => void;
  description: string;
  setDescription: (d: string) => void;
  address: string;
  setAddress: (a: string) => void;
  latitude: string;
  longitude: string;
  onLocationChange?: (lat: string, lng: string, address: string) => void;
  affectedPeople: string;
  setAffectedPeople: (p: string) => void;
  injuries: string;
  setInjuries: (i: string) => void;
  vehicles: string;
  setVehicles: (v: string) => void;
  hazards: string;
  setHazards: (h: string) => void;
  resources: string[];
  setResources: (resources: string[]) => void;
  reporterName: string;
  setReporterName: (n: string) => void;
  reporterPhone: string;
  setReporterPhone: (p: string) => void;
  evidenceList: { id: string; name: string; previewUrl: string }[];
  evidenceBusy: boolean;
  handleEvidenceUpload: (files: FileList | null) => void;
  removeEvidence: (id: string) => void;
  resetRecording: () => void;
  submitIncident: () => void;
  submitting: boolean;
}

export function ReviewForm({
  detectedLanguage,
  guidedSource,
  transcript,
  setTranscript,
  followBusy,
  updateVoiceDetails,
  extraction,
  setExtraction,
  followUp,
  setFollowUp,
  englishTranslation,
  category,
  setCategory,
  severity,
  setSeverity,
  description,
  setDescription,
  address,
  setAddress,
  latitude,
  longitude,
  onLocationChange,
  affectedPeople,
  setAffectedPeople,
  injuries,
  setInjuries,
  vehicles,
  setVehicles,
  hazards,
  setHazards,
  resources,
  setResources,
  reporterName,
  setReporterName,
  reporterPhone,
  setReporterPhone,
  evidenceList,
  evidenceBusy,
  handleEvidenceUpload,
  removeEvidence,
  resetRecording,
  submitIncident,
  submitting,
}: ReviewFormProps) {
  return (
    <div className="voice-review-section">
      <div className="review-header">
        <h3>{guidedSource ? "Review emergency details" : "Review speech information"}</h3>
        {detectedLanguage && <span className="lang-pill">Language {detectedLanguage.toUpperCase()}</span>}
      </div>

      {guidedSource === "browser_speech" && <p role="status">The transcription service was unavailable. Review the words captured by your browser.</p>}
      <div className="transcript-box">
        <label className="section-label">
          {guidedSource === "typed" ? "Typed report (editable)" : guidedSource === "browser_speech" ? "Browser speech text (editable)" : "Spoken transcript (editable)"}
        </label>
        <textarea
          className="transcript-textarea"
          value={transcript}
          onChange={(e) => setTranscript(e.target.value)}
          rows={3}
        />
      </div>

      <button
        type="button"
        className="button secondary"
        disabled={followBusy}
        onClick={() => updateVoiceDetails(true)}
      >
        {guidedSource === "typed" ? "Update fields from edited text" : "Re-extract corrected transcript"}
      </button>

      {extraction && (
        <section className="panel" aria-label="Report clarification">
          <p>Review all details before submitting. Optional questions do not prevent submission.</p>
          {extraction.counts_unclear && <p role="status">Check the counts. The assistance total is left blank when the numbers conflict.</p>}
          {extraction.safe_count_to_confirm != null && extraction.safe_people == null && (
            <div>
              <button
                type="button"
                className="secondary"
                disabled={followBusy || submitting}
                onClick={() => updateVoiceDetails(
                  true,
                  `${transcript}\nCorrection: ${extraction.safe_count_to_confirm} people are safe.`,
                )}
              >
                Confirm {extraction.safe_count_to_confirm} {extraction.safe_count_to_confirm === 1 ? "person is" : "people are"} safe
              </button>
            </div>
          )}
          {extraction.follow_up_questions?.map((q, i) => (
            <p key={i}>{q}</p>
          ))}
          {extraction.priority_reasons?.map((q, i) => (
            <p key={i}>
              <strong>Priority:</strong> {q}
            </p>
          ))}
          <div className="form-grid">
            {(
              [
                ["total_people", "Total people involved"],
                ["safe_people", "Confirmed safe"],
                ["injured_people", "Injured people"],
                ["missing_people", "Missing people"],
                ["unknown_condition_people", "Condition unknown"],
              ] as const
            ).map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  type="number"
                  min="0"
                  max="100000"
                  value={extraction[key] ?? ""}
                  onChange={(e) =>
                    setExtraction({
                      ...extraction,
                      [key]: e.target.value === "" ? null : Number(e.target.value),
                    })
                  }
                />
              </label>
            ))}
          </div>
          {extraction.conversation?.map((m, i) => (
            <p key={i}>
              <strong>{m.speaker === "citizen" ? "You" : "Assistant"}:</strong> {m.content}
            </p>
          ))}
          <VoiceMessageInput language={detectedLanguage} onText={setFollowUp} />
          <label>
            Clarification or correction
            <textarea
              value={followUp}
              onChange={(e) => setFollowUp(e.target.value)}
              placeholder="For example: Two people are safe and do not need assistance."
            />
          </label>
          <button
            type="button"
            className="button secondary"
            disabled={followBusy || !followUp.trim()}
            onClick={() => updateVoiceDetails(false)}
          >
            {followBusy ? "Updating…" : "Update report with this information"}
          </button>
        </section>
      )}

      <Guidance topic={extraction?.guidance_topic} patientGroup={extraction?.patient_group} />

      {englishTranslation && detectedLanguage !== "en" && (
        <div
          className="transcript-box"
          style={{ background: "rgba(30, 41, 59, 0.4)", marginTop: "0.5rem" }}
        >
          <label className="section-label" style={{ color: "#38bdf8" }}>
            🌐 Operational English Translation (Automatic)
          </label>
          <p style={{ margin: 0, fontSize: "13px", color: "#e2e8f0" }}>{englishTranslation}</p>
        </div>
      )}

      <div className="form-grid">
        <label>
          Emergency Category
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value as any)}
          >
            <option value="medical">Medical emergency</option>
            <option value="road_collision">Road collision</option>
            <option value="fire">Fire outbreak</option>
            <option value="disaster">Structural collapse / Disaster</option>
            <option value="other">Other emergency</option>
          </select>
        </label>

        <label>
          Urgency / Severity
          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value as any)}
          >
            <option value="critical">Critical (Life-threatening)</option>
            <option value="high">High (Urgent care)</option>
            <option value="medium">Medium</option>
            <option value="low">Low (Stable)</option>
          </select>
        </label>
      </div>

      <label>
        What Happened (Incident Summary)
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          rows={3}
          required
        />
      </label>

      <div style={{ margin: "0.75rem 0" }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: "0.35rem",
          }}
        >
          <label style={{ margin: 0, fontWeight: 600 }}>Address or Nearby Landmark</label>
          <a href="#incident-location-controls">Emergency location map</a>
        </div>
        <input
          type="text"
          value={address}
          placeholder="e.g. Near Bus Stand, Tirupati"
          onChange={(e) => {
            setAddress(e.target.value);
            if (onLocationChange) onLocationChange(latitude, longitude, e.target.value);
          }}
          required
        />
        <div className="two-fields">
          <label>
            Latitude (optional)
            <input type="number" min="-90" max="90" step="any" value={latitude}
              onChange={(event) => onLocationChange?.(event.target.value, longitude, address)} />
          </label>
          <label>
            Longitude (optional)
            <input type="number" min="-180" max="180" step="any" value={longitude}
              onChange={(event) => onLocationChange?.(latitude, event.target.value, address)} />
          </label>
        </div>
      </div>

      <div className="two-fields">
        <label>
          People requiring assistance
          <input
            type="number"
            min="0"
            max="100000"
            step="1"
            placeholder="Leave blank if unknown"
            aria-label="People requiring assistance"
            value={affectedPeople}
            onChange={(e) => setAffectedPeople(e.target.value)}
          />
          {extraction?.total_people != null && extraction.safe_people != null &&
            !extraction.missing_people && !extraction.unknown_condition_people &&
            affectedPeople === String(extraction.total_people - extraction.safe_people) && (
              <small>{extraction.total_people} total − {extraction.safe_people} confirmed safe</small>
            )}
        </label>

        <label>
          Injuries Mentioned
          <input
            type="text"
            placeholder="e.g. Heavy bleeding, fractures"
            value={injuries}
            onChange={(e) => setInjuries(e.target.value)}
          />
        </label>
      </div>

      <label>
        Requested assistance
        <input
          type="text"
          key={resources.join(", ")}
          defaultValue={resources.join(", ")}
          onBlur={(event) => setResources(event.target.value.split(",").map((item) => item.trim()).filter(Boolean))}
        />
      </label>

      <div className="two-fields">
        <label>
          Vehicles Involved
          <input
            type="text"
            placeholder="e.g. 1 car, 1 motorcycle"
            value={vehicles}
            onChange={(e) => setVehicles(e.target.value)}
          />
        </label>

        <label>
          Immediate Hazards
          <input
            type="text"
            placeholder="e.g. Fire, traffic obstruction"
            value={hazards}
            onChange={(e) => setHazards(e.target.value)}
          />
        </label>
      </div>

      <div className="two-fields" style={{ marginTop: "0.5rem" }}>
        <label>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.35rem",
              marginBottom: "0.25rem",
            }}
          >
            <User size={14} color="#38bdf8" />
            <span>Your Name (Caller / Witness)</span>
          </div>
          <input
            type="text"
            placeholder="e.g. Rahul Sharma"
            value={reporterName}
            onChange={(e) => setReporterName(e.target.value)}
          />
        </label>

        <label>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.35rem",
              marginBottom: "0.25rem",
            }}
          >
            <Phone size={14} color="#34d399" />
            <span>Phone / Contact Number</span>
          </div>
          <input
            type="tel"
            placeholder="e.g. +91 98765 43210"
            value={reporterPhone}
            onChange={(e) => setReporterPhone(e.target.value)}
          />
        </label>
      </div>

      {/* Photo & Evidence Attachment */}
      <div className="evidence-section" style={{ marginTop: "1rem" }}>
        <label
          className="section-label"
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <span>📸 Attach Photos / Evidence (Optional)</span>
          {evidenceBusy && <small style={{ color: "#38bdf8" }}>Uploading…</small>}
        </label>
        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", margin: "0.5rem 0" }}>
          {evidenceList.map((item) => (
            <div
              key={item.id}
              style={{
                position: "relative",
                width: "70px",
                height: "70px",
                borderRadius: "6px",
                overflow: "hidden",
                border: "1px solid #334155",
              }}
            >
              <img
                src={item.previewUrl}
                alt={item.name}
                style={{ width: "100%", height: "100%", objectFit: "cover" }}
              />
              <button
                type="button"
                onClick={() => removeEvidence(item.id)}
                style={{
                  position: "absolute",
                  top: 2,
                  right: 2,
                  background: "rgba(0,0,0,0.7)",
                  color: "#fff",
                  border: "none",
                  borderRadius: "50%",
                  width: "18px",
                  height: "18px",
                  cursor: "pointer",
                  padding: 0,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                }}
              >
                <X size={12} />
              </button>
            </div>
          ))}
          <label
            style={{
              width: "70px",
              height: "70px",
              borderRadius: "6px",
              border: "2px dashed #475569",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              justifyContent: "center",
              cursor: "pointer",
              color: "#94a3b8",
              fontSize: "10px",
            }}
          >
            <Upload size={16} />
            <span>Add</span>
            <input
              type="file"
              multiple
              disabled={submitting || evidenceBusy}
              accept="image/jpeg,image/png,image/webp,audio/wav,audio/webm"
              style={{ display: "none" }}
              onChange={(e) => handleEvidenceUpload(e.target.files)}
            />
          </label>
        </div>
      </div>

      <div className="submit-action-row" style={{ marginTop: "1rem" }}>
        <button
          type="button"
          className="secondary"
          onClick={resetRecording}
          disabled={submitting}
        >
          Cancel & Start Over
        </button>
        <button
          type="button"
          className="primary large-submit-btn"
          onClick={submitIncident}
          disabled={submitting || evidenceBusy || followBusy}
        >
          {submitting ? "Submitting report…" : "Confirm & Submit Emergency Report"}
          <ArrowUpRight size={18} />
        </button>
      </div>
    </div>
  );
}
