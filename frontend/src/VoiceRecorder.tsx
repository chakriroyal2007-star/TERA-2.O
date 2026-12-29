import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, ApiError, ExtractedIncidentData, requestId, submitEmergencyReport, uploadEmergencyEvidence, type TranscriptRevision } from "./api";
import { acceptsPublicReports, usePublicIntake } from "./PublicIntake";
import {
  ProviderHealth,
  VoiceReporterProps,
} from "./components/voice/types";
import { useVoiceRecording } from "./components/voice/useVoiceRecording";
import { RecordingControls } from "./components/voice/RecordingControls";
import { clearGuidedDraft, loadGuidedDraft, saveGuidedDraft } from "./components/voice/guidedDraft";
import { TranscriptHistory } from "./components/voice/TranscriptHistory";
import { ReviewForm } from "./components/voice/ReviewForm";

export type { VoiceReporterProps } from "./components/voice/types";

export function VoiceReporter({
  onIncidentSubmitted,
  reportingFor,
  reporterMeetingLocation,
  invalidMeetingLocation,
  initialAddress = "",
  initialLat = "",
  initialLng = "",
  onLocationChange,
  onExtractionApplied,
  onAssistanceCountChange,
  onCoverageCategoryChange,
}: VoiceReporterProps) {
  const nav = useNavigate();
  const intakeOpen = acceptsPublicReports(usePublicIntake());
  const [language, setLanguage] = useState("auto");

  // Real-time provider health monitor
  const { data: healthData } = useQuery<ProviderHealth>({
    queryKey: ["speechHealth"],
    queryFn: () => api<ProviderHealth>("/speech/health"),
    staleTime: 30000,
    retry: 1,
  });

  const {
    stage,
    setStage,
    audioBlob,
    audioUrl,
    openingMicrophone,
    duration,
    error,
    setError,
    liveTranscriptRef,
    startRecording,
    pauseRecording,
    resumeRecording,
    stopRecording,
    resetRecording: hookResetRecording,
  } = useVoiceRecording(language, healthData?.status === "NOT_CONFIGURED" || healthData?.status === "OFFLINE");

  const [reporterName, setReporterName] = useState("");
  const [reporterPhone, setReporterPhone] = useState("");
  const [processingStatus, setProcessingStatus] = useState<string>("");

  // Extracted and editable fields
  const [typedText, setTypedText] = useState("");
  const [showTyped, setShowTyped] = useState(false);
  const [guidedSource, setGuidedSource] = useState<"typed" | "browser_speech">();
  const [guidedDraftReady, setGuidedDraftReady] = useState(false);
  const [restoredGuidedDraft, setRestoredGuidedDraft] = useState(false);
  const draftGeneration = useRef(0);
  const [extraction, setExtraction] = useState<ExtractedIncidentData | null>(null);
  const [followUp, setFollowUp] = useState("");
  const [followBusy, setFollowBusy] = useState(false);
  const [initialRequestId] = useState(requestId);
  const idempotencyKey = useRef(initialRequestId);
  const [recordingId, setRecordingId] = useState<string>("");
  const [originalTranscript, setOriginalTranscript] = useState<string>("");
  const [transcript, setTranscript] = useState<string>("");
  const [transcriptRevision, setTranscriptRevision] = useState(0);
  const [correctionHistory, setCorrectionHistory] = useState<TranscriptRevision[]>([]);
  const [, setConfidence] = useState<number | null>(null);
  const [, setProviderName] = useState<string>("");
  const [detectedLanguage, setDetectedLanguage] = useState<string>("en");
  const [englishTranslation, setEnglishTranslation] = useState<string>("");

  const [category, setCategory] = useState<
    "medical" | "road_collision" | "fire" | "disaster" | "other"
  >("medical");
  const [description, setDescription] = useState<string>("");
  const [address, setAddress] = useState<string>(initialAddress);
  const [latitude, setLatitude] = useState<string>(initialLat);
  const [longitude, setLongitude] = useState<string>(initialLng);
  const currentLocation = useRef({ latitude, longitude });
  useEffect(() => {
    setAddress(initialAddress);
    setLatitude(initialLat);
    setLongitude(initialLng);
    currentLocation.current = { latitude: initialLat, longitude: initialLng };
  }, [initialAddress, initialLat, initialLng]);

  const [severity, setSeverity] = useState<
    "low" | "medium" | "high" | "critical"
  >("medium");
  const [confirmedSeverity, setConfirmedSeverity] = useState(false);
  const [affectedPeople, setAffectedPeople] = useState<string>("");
  const [injuries, setInjuries] = useState<string>("");
  const [vehicles, setVehicles] = useState<string>("");
  const [hazards, setHazards] = useState<string>("");
  const [resources, setResources] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);

  // Evidence files
  const [evidenceList, setEvidenceList] = useState<
    { id: string; name: string; previewUrl: string }[]
  >([]);
  const [evidenceBusy, setEvidenceBusy] = useState(false);

  function resetRecording() {
    draftGeneration.current++;
    clearGuidedDraft();
    setRestoredGuidedDraft(false);
    try { localStorage.removeItem("tera-voice-draft"); } catch { /* Recording remains usable. */ }
    setExtraction(null);
    setGuidedSource(undefined);
    setTypedText("");
    setShowTyped(false);
    setRecordingId("");
    setOriginalTranscript("");
    setTranscriptRevision(0);
    setCorrectionHistory([]);
    setTranscript("");
    setDescription("");
    setAffectedPeople("");
    setInjuries("");
    setVehicles("");
    setHazards("");
    setResources([]);
    setEnglishTranslation("");
    setCategory("other");
    setSeverity("medium");
    setConfirmedSeverity(false);
    setReporterName("");
    setReporterPhone("");
    setAddress(initialAddress);
    setLatitude(initialLat);
    setLongitude(initialLng);
    idempotencyKey.current = requestId();
    hookResetRecording();
  }

  function applyExtraction(extData: ExtractedIncidentData, spokenText: string) {
    if (extData) {
      if (extData.category) setCategory(extData.category);
      if (extData.description) setDescription(extData.description);
      const point = currentLocation.current;
      if ((!point.latitude || !point.longitude) && extData.location_text &&
          extData.location_text !== "Location described in voice report") {
        setAddress(extData.location_text);
        onLocationChange?.(point.latitude, point.longitude, extData.location_text);
      }
      if (extData.severity) {
        setSeverity(extData.severity);
        setConfirmedSeverity(true);
      }
      setAffectedPeople(extData.affected_people != null ? String(extData.affected_people) : "");
      setExtraction(extData);
      setInjuries(extData.injuries ?? "");
      setVehicles(extData.vehicles ?? "");
      setHazards(extData.immediate_hazards ?? "");
      setResources(extData.requested_assistance ?? extData.required_resources ?? []);
      setEnglishTranslation(extData.english_translation ?? "");
      if ((extData as any).reporter_name && !reporterName) {
        setReporterName((extData as any).reporter_name);
      }
      if ((extData as any).reporter_phone && !reporterPhone) {
        setReporterPhone((extData as any).reporter_phone);
      }
      if ((extData as any).reporter_contact) {
        const contact = (extData as any).reporter_contact;
        const phoneM = contact.match(/(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}/);
        if (phoneM && !reporterPhone) setReporterPhone(phoneM[0]);
        const name = contact.split(" (Phone:")[0].trim();
        if (!reporterName && name && !name.startsWith("Phone:")) setReporterName(name);
      }
      if (onExtractionApplied) {
        onExtractionApplied(extData, spokenText);
      }
    }
  }

  useEffect(() => {
    const guidedDraft = loadGuidedDraft();
    setGuidedDraftReady(true);
    if (guidedDraft) {
      const place = initialAddress || (initialLat && initialLng)
        ? { address: initialAddress, latitude: initialLat, longitude: initialLng }
        : guidedDraft.location;
      setAddress(place.address);
      setLatitude(place.latitude);
      setLongitude(place.longitude);
      currentLocation.current = { latitude: place.latitude, longitude: place.longitude };
      onLocationChange?.(place.latitude, place.longitude, place.address);
      setRestoredGuidedDraft(true);
      if (guidedDraft.stage === "typing") {
        setTypedText(guidedDraft.text);
        setShowTyped(true);
      } else {
        idempotencyKey.current = guidedDraft.idempotencyKey;
        setGuidedSource(guidedDraft.source);
        setOriginalTranscript(guidedDraft.original);
        setTranscript(guidedDraft.transcript);
        setDescription(guidedDraft.description);
        setDetectedLanguage(guidedDraft.language);
        setCategory(guidedDraft.category);
        setSeverity(guidedDraft.severity);
        setConfirmedSeverity(guidedDraft.confirmedSeverity);
        setAffectedPeople(guidedDraft.affectedPeople);
        setInjuries(guidedDraft.injuries);
        setVehicles(guidedDraft.vehicles);
        setHazards(guidedDraft.hazards);
        setResources(guidedDraft.resources);
        setExtraction(guidedDraft.extraction);
        if (guidedDraft.extraction) onExtractionApplied?.(guidedDraft.extraction, guidedDraft.transcript);
        onAssistanceCountChange?.(guidedDraft.affectedPeople);
        setStage("review");
      }
      return;
    }
    let draft: string | null;
    try { draft = localStorage.getItem("tera-voice-draft"); } catch { return; }
    if (!draft) return;
    let active = true;
    const generation = draftGeneration.current;
    (async () => {
      const meta = await api<any>(`/speech/recordings/${draft}`);
      if (meta.incident_id) {
        localStorage.removeItem("tera-voice-draft");
        return;
      }
      const saved = await api<any>(`/speech/transcripts/${draft}`);
      if (!active || generation !== draftGeneration.current) return;
      if (saved.provider === "offline-test-speech") {
        localStorage.removeItem("tera-voice-draft");
        return;
      }
      setRecordingId(draft);
      setOriginalTranscript(saved.original_transcript);
      setTranscript(saved.corrected_transcript || saved.original_transcript);
      setTranscriptRevision(saved.transcript_revision ?? 0);
      setCorrectionHistory(saved.correction_history ?? []);
      setDetectedLanguage(saved.detected_language);
      setProviderName(saved.provider);
      if (saved.extraction) {
        applyExtraction(saved.extraction, saved.corrected_transcript || saved.original_transcript);
      }
      setStage("review");
    })().catch((error: unknown) => {
      if (!active || generation !== draftGeneration.current) return;
      if (error instanceof ApiError && error.status === 404) {
        localStorage.removeItem("tera-voice-draft");
        setError("This saved voice draft is unavailable or has expired. Record again or use the manual form.");
      } else {
        setError("The saved voice draft could not be loaded. You can record a new report.");
      }
    });
    return () => {
      active = false;
    };
  }, []);

  // Clean up object URLs on unmount
  useEffect(() => {
    return () => {
      evidenceList.forEach((e) => URL.revokeObjectURL(e.previewUrl));
    };
  }, []);

  const lastAutomaticallyTranscribed = useRef<Blob | null>(null);
  const transcriptionRequest = useRef<AbortController | null>(null);
  useEffect(() => () => transcriptionRequest.current?.abort(), []);
  const [autoSubmitLocation, setAutoSubmitLocation] = useState<string | null>(null);
  const autoSubmitRecording = useRef<string | null>(null);
  const locationKey = JSON.stringify([latitude, longitude, address.trim()]);
  const canAutoSubmit = latitude !== "" && longitude !== "" && address.trim().length >= 3;

  useEffect(() => {
    if (stage !== "review" || !recordingId || autoSubmitRecording.current !== recordingId) return;
    autoSubmitRecording.current = null;
    if (autoSubmitLocation === locationKey && canAutoSubmit && !extraction?.counts_unclear &&
        extraction?.safe_count_to_confirm == null && !invalidMeetingLocation) void submitIncident();
    setAutoSubmitLocation(null);
  }, [stage, recordingId]);

  useEffect(() => {
    if (!intakeOpen || stage !== "recorded" || !audioBlob || audioBlob.size < 300 || lastAutomaticallyTranscribed.current === audioBlob) return;
    lastAutomaticallyTranscribed.current = audioBlob;
    void processVoiceRecording();
  }, [intakeOpen, stage, audioBlob]);

  async function processVoiceRecording() {
    if (!intakeOpen) return;
    draftGeneration.current++;
    if (!audioBlob || audioBlob.size < 300) {
      setError(
        "Recording is empty. Please click 'Re-record', speak your emergency clearly into your microphone, and click Done."
      );
      return;
    }
    setError(null);
    setStage("processing");
    setProcessingStatus("Preparing recorded audio for transcription…");
    const request = new AbortController();
    transcriptionRequest.current = request;
    let timedOut = false;
    const timeout = window.setTimeout(() => {
      timedOut = true;
      request.abort();
    }, 75000);

    try {
      const cleanMime = audioBlob.type.split(";")[0];
      const ext = cleanMime.includes("mp4") ? "mp4" : cleanMime.includes("ogg") ? "ogg" : cleanMime.includes("wav") ? "wav" : "webm";
      const cleanAudioFile = new File([audioBlob], `recording-${Date.now()}.${ext}`, {
        type: cleanMime,
      });
      const formData = new FormData();
      formData.append("file", cleanAudioFile);
      formData.append("language", language);

      setProcessingStatus("Transcribing speech with multilingual emergency speech engine…");
      const resData = await api<{
        recording_id: string;
        transcript: string;
        detected_language: string;
        confidence: number | null;
        provider: string;
        extraction: ExtractedIncidentData;
      }>("/voice/transcribe", "POST", formData, true, request.signal);

      if (resData.provider === "offline-test-speech") {
        throw new Error("This server is using a voice test fixture. Switch to a real speech provider.");
      }
      if (!resData.transcript?.trim()) {
        throw new Error(
          "No speech was recognized. Speak closer to the microphone and try again, or use the text report.",
        );
      }

      clearGuidedDraft();
      setGuidedSource(undefined);
      setRestoredGuidedDraft(false);
      setTypedText("");
      setRecordingId(resData.recording_id);
      setOriginalTranscript(resData.transcript);
      setTranscriptRevision(0);
      setCorrectionHistory([]);
      setTranscript(resData.transcript);
      setConfidence(resData.confidence);
      setProviderName(resData.provider);
      setDetectedLanguage(resData.detected_language);

      applyExtraction(resData.extraction, resData.transcript);
      try { localStorage.setItem("tera-voice-draft", resData.recording_id); } catch { /* Review works without draft storage. */ }
      if (autoSubmitLocation && autoSubmitLocation === locationKey) autoSubmitRecording.current = resData.recording_id;
      setStage("review");
    } catch (err: any) {
      if (request.signal.aborted && !timedOut) return;
      const fallbackText = liveTranscriptRef.current?.trim();
      if (fallbackText && fallbackText.length >= 10) {
        await reviewText(fallbackText, "browser_speech");
        return;
      }
      if (fallbackText) setTypedText(fallbackText);
      setShowTyped(true);
      setError(
        timedOut ? "Transcription took too long. Retry the saved recording or type the report."
          : err.message || "Speech transcription failed. You can re-record or enter details manually.",
      );
      setStage("recorded");
    } finally {
      window.clearTimeout(timeout);
      if (transcriptionRequest.current === request) transcriptionRequest.current = null;
    }
  }

  async function reviewText(rawText: string, source: "typed" | "browser_speech") {
    const text = rawText.trim().slice(0, 5000);
    if (text.length < 10) return;
    draftGeneration.current++;
    setError(null);
    setStage("processing");
    setProcessingStatus("Preparing your report for review…");
    setRecordingId("");
    setTranscriptRevision(0);
    setCorrectionHistory([]);
    setGuidedSource(source);
    setTranscript(text);
    setOriginalTranscript(text);
    setDescription(text);
    setExtraction(null);
    setCategory("other");
    setSeverity("medium");
    setConfirmedSeverity(false);
    setAffectedPeople("");
    setInjuries("");
    setVehicles("");
    setHazards("");
    setResources([]);
    setEnglishTranslation("");
    setProviderName(source);
    setDetectedLanguage(language !== "auto" ? language : "");
    try {
      const extracted = await api<ExtractedIncidentData>("/voice/extract", "POST", {
        transcript: text,
        language: language === "auto" ? null : language,
      });
      setDetectedLanguage(extracted.detected_language || "");
      applyExtraction(extracted, text);
    } catch {
      setError("Auto-fill is unavailable. Your text is still here, and you can review and enter the details yourself.");
    } finally {
      setProcessingStatus("");
      setStage("review");
    }
  }

  async function updateVoiceDetails(correct = false, correctedText = transcript) {
    setFollowBusy(true);
    setError(null);
    try {
      if (!recordingId) {
        const text = correct ? correctedText : [transcript, followUp].filter(Boolean).join("\n");
        const extracted = await api<ExtractedIncidentData>("/voice/extract", "POST", {
          transcript: text,
          language: language === "auto" ? null : language,
        });
        setTranscript(text);
        applyExtraction(extracted, text);
        setFollowUp("");
        return;
      }
      const result = await api<{
        extraction: ExtractedIncidentData;
        transcript_revision?: number;
        correction_history?: TranscriptRevision[];
      }>(
        correct ? `/speech/transcripts/${recordingId}/correct` : `/voice/recordings/${recordingId}/follow-up`,
        "POST",
        correct ? { corrected_transcript: correctedText, expected_revision: transcriptRevision } : { message: followUp },
      );
      if (result.transcript_revision !== undefined) setTranscriptRevision(result.transcript_revision);
      if (result.correction_history) setCorrectionHistory(result.correction_history);
      if (correct) setTranscript(correctedText);
      applyExtraction(result.extraction, correct ? correctedText : transcript);
      setFollowUp("");
    } catch (e: any) {
      setError(e.message);
    } finally {
      setFollowBusy(false);
    }
  }

  async function handleEvidenceUpload(files: FileList | null) {
    if (!files || !files.length) return;
    setEvidenceBusy(true);
    try {
      for (let i = 0; i < files.length; i++) {
        const file = files[i];
        const fd = new FormData();
        fd.append("file", file);
        const res = await uploadEmergencyEvidence(fd);
        const previewUrl = URL.createObjectURL(file);
        setEvidenceList((prev) => [...prev, { id: res.id, name: file.name, previewUrl }]);
      }
    } catch (e: any) {
      setError(e.message || "Failed to upload photo evidence.");
    } finally {
      setEvidenceBusy(false);
    }
  }

  function removeEvidence(id: string) {
    setEvidenceList((prev) => {
      const target = prev.find((e) => e.id === id);
      if (target) URL.revokeObjectURL(target.previewUrl);
      return prev.filter((e) => e.id !== id);
    });
  }

  useEffect(() => {
    if (!guidedDraftReady) return;
    const location = { address, latitude, longitude };
    if (guidedSource && !recordingId && (stage === "review" || stage === "processing")) {
      saveGuidedDraft({
        stage: "review", source: guidedSource, original: originalTranscript, transcript,
        description, language: detectedLanguage, category, severity, confirmedSeverity,
        affectedPeople, injuries, vehicles, hazards, resources, extraction: extraction ? { ...extraction, reporter_contact: undefined } : null, location,
        idempotencyKey: idempotencyKey.current, reportingFor,
      });
    } else if (stage === "idle" || stage === "recorded") {
      if (typedText.trim()) saveGuidedDraft({ stage: "typing", text: typedText, location, reportingFor });
      else if (showTyped) clearGuidedDraft();
    }
  }, [guidedDraftReady, guidedSource, recordingId, stage, originalTranscript, transcript, description,
    detectedLanguage, category, severity, confirmedSeverity, affectedPeople, injuries, vehicles,
    hazards, resources, extraction, address, latitude, longitude, typedText, showTyped, reportingFor]);

  useEffect(() => {
    onCoverageCategoryChange?.(stage === "review" ? category : undefined);
  }, [stage, category, onCoverageCategoryChange]);

  function changeAssistanceCount(value: string) {
    setAffectedPeople(value);
    onAssistanceCountChange?.(value);
  }

  function updateReviewedCounts(next: ExtractedIncidentData) {
    const { total_people: total, safe_people: safe, injured_people: injured,
      missing_people: missing, unknown_condition_people: unknown } = next;
    const invalid = total != null && (
      [safe, injured, missing, unknown].some((count) => count != null && count > total)
      || (safe ?? 0) + (injured ?? 0) > total
    );
    const remaining = !invalid && total != null && safe != null && !missing && !unknown
      ? total - safe
      : null;
    const previousDerived = extraction?.total_people != null && extraction.safe_people != null
      && !extraction.missing_people && !extraction.unknown_condition_people
      && affectedPeople === String(extraction.total_people - extraction.safe_people);
    const canRecalculate = affectedPeople === "" || previousDerived;
    const nextCount = invalid || canRecalculate ? remaining : Number(affectedPeople);
    changeAssistanceCount(nextCount === null ? "" : String(nextCount));
    setExtraction({ ...next, affected_people: nextCount, assistance_needed: nextCount, counts_unclear: invalid });
  }

  async function submitIncident() {
    if (!intakeOpen || submitting || evidenceBusy) return;
    if (invalidMeetingLocation) {
      setError("Enter at least three characters for the meeting landmark, or clear it.");
      return;
    }
    if (!description.trim() || description.length < 10) {
      setError("Please ensure the description is at least 10 characters.");
      return;
    }
    if (!address.trim() || address.length < 3) {
      setError("Please provide an address or landmark.");
      return;
    }

    if (Boolean(latitude) !== Boolean(longitude) || (latitude && (
      !Number.isFinite(Number(latitude)) || Math.abs(Number(latitude)) > 90
      || !Number.isFinite(Number(longitude)) || Math.abs(Number(longitude)) > 180
    ))) {
      setError("Enter both coordinates within their valid ranges, or clear both values.");
      return;
    }

    const people = affectedPeople === "" ? null : Number(affectedPeople);
    if (people !== null && (!Number.isInteger(people) || people < 0 || people > 100000)) {
      setError("Enter a whole number from 0 to 100,000, or leave the count blank if unknown.");
      return;
    }
    if (people !== null && extraction?.total_people != null &&
        people > extraction.total_people - (extraction.safe_people ?? 0)) {
      setError("People needing assistance cannot exceed the total after subtracting people confirmed safe. Review the counts.");
      return;
    }
    setSubmitting(true);
    setError(null);

    try {
      const payload = {
        recording_id: recordingId || undefined,
        category,
        reporting_for: reportingFor,
        description,
        address,
        latitude: latitude ? Number(latitude) : null,
        longitude: longitude ? Number(longitude) : null,
        corrected_transcript: recordingId && transcript !== originalTranscript ? transcript : null,
        guided_text_source: !recordingId ? guidedSource : undefined,
        guided_source_text: !recordingId && guidedSource ? transcript : undefined,
        expected_transcript_revision: recordingId ? transcriptRevision : undefined,
        detected_language: detectedLanguage,
        english_translation: englishTranslation || null,
        casualties_count: people,
        injuries_description: injuries || null,
        severity: confirmedSeverity ? severity : undefined,
        vehicles_involved: vehicles || null,
        immediate_hazards: hazards || null,
        requested_assistance: resources.join(", ") || null,
        citizen_contact:
          reporterName && reporterPhone
            ? `${reporterName} (Phone: ${reporterPhone})`
            : reporterPhone
              ? `Phone: ${reporterPhone}`
              : reporterName || null,
        reporter_meeting_location: reporterMeetingLocation,
        evidence_ids: evidenceList.map((e) => e.id),
        idempotency_key: idempotencyKey.current,
        confirmed_extraction: extraction
          ? {
              ...extraction,
              assistance_needed: people,
              affected_people: people,
            }
          : {},
      };

      const res = await submitEmergencyReport<{
        id: string;
        case_id: string;
        tracking_code: string;
        status: string;
        pdf_url: string;
        intake_coverage?: string | null;
      }>("/incidents", payload);

      clearGuidedDraft();
      try { localStorage.removeItem("tera-voice-draft"); } catch { /* Receipt remains available. */ }
      if (onIncidentSubmitted) {
        onIncidentSubmitted({
          id: res.id,
          case_id: res.case_id,
          tracking_code: res.tracking_code,
          pdf_url: res.pdf_url,
          intake_coverage: res.intake_coverage,
          category,
          address,
          language: language === "auto" ? detectedLanguage : language,
        });
      } else {
        nav(`/track/${res.tracking_code}`);
      }
    } catch (err: any) {
      setError(err.message || "Delivery is unconfirmed. Retry this report when connected.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="voice-reporter">
      {restoredGuidedDraft && <p role="status">Your typed draft was restored. Review the details before submitting.</p>}
      {stage === "idle" && canAutoSubmit && <label className="voice-auto-submit">
        <input type="checkbox" checked={autoSubmitLocation === locationKey}
          disabled={openingMicrophone}
          onChange={(event) => setAutoSubmitLocation(event.target.checked ? locationKey : null)} />
        Submit after transcription using this exact location
      </label>}
      <RecordingControls
        stage={stage}
        healthData={healthData}
        language={language}
        setLanguage={setLanguage}
        latitude={latitude}
        longitude={longitude}
        address={address}
        error={error}
        duration={duration}
        openingMicrophone={openingMicrophone}
        audioBlob={audioBlob}
        audioUrl={audioUrl}
        processingStatus={processingStatus}
        startRecording={() => { draftGeneration.current++; void startRecording(); }}
        pauseRecording={pauseRecording}
        resumeRecording={resumeRecording}
        stopRecording={stopRecording}
        resetRecording={() => { setAutoSubmitLocation(null); resetRecording(); }}
        processVoiceRecording={processVoiceRecording}
      />

      {(stage === "idle" || stage === "recorded") && <details open={showTyped}
        onToggle={(event) => setShowTyped(event.currentTarget.open)}>
        <summary>Type or paste emergency details</summary>
        <form className="data-form" onSubmit={(event) => { event.preventDefault(); void reviewText(typedText, "typed"); }}>
          <label>Describe the emergency
            <textarea value={typedText} onChange={(event) => setTypedText(event.target.value)}
              maxLength={5000} minLength={10} rows={4} required />
          </label>
          <div><button type="submit" className="primary" disabled={typedText.trim().length < 10}>Review typed report</button></div>
        </form>
      </details>}
      {stage === "review" && <TranscriptHistory entries={correctionHistory} />}
      {stage === "review" && (
        <ReviewForm
          detectedLanguage={detectedLanguage}
          guidedSource={guidedSource}
          transcript={transcript}
          setTranscript={setTranscript}
          followBusy={followBusy}
          updateVoiceDetails={updateVoiceDetails}
          extraction={extraction}
          setExtraction={updateReviewedCounts}
          followUp={followUp}
          setFollowUp={setFollowUp}
          englishTranslation={englishTranslation}
          category={category}
          setCategory={setCategory}
          severity={severity}
          setSeverity={(value) => { setSeverity(value); setConfirmedSeverity(true); }}
          description={description}
          setDescription={setDescription}
          address={address}
          setAddress={setAddress}
          latitude={latitude}
          longitude={longitude}
          onLocationChange={onLocationChange}
          affectedPeople={affectedPeople}
          setAffectedPeople={changeAssistanceCount}
          injuries={injuries}
          setInjuries={setInjuries}
          vehicles={vehicles}
          setVehicles={setVehicles}
          hazards={hazards}
          setHazards={setHazards}
          resources={resources}
          setResources={setResources}
          reporterName={reporterName}
          setReporterName={setReporterName}
          reporterPhone={reporterPhone}
          setReporterPhone={setReporterPhone}
          evidenceList={evidenceList}
          evidenceBusy={evidenceBusy}
          handleEvidenceUpload={handleEvidenceUpload}
          removeEvidence={removeEvidence}
          resetRecording={() => { setAutoSubmitLocation(null); resetRecording(); }}
          submitIncident={submitIncident}
          submitting={submitting}
        />
      )}
    </div>
  );
}
