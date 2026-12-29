import { FormEvent, useEffect, useRef, useState } from "react";
import { Bot, CircleAlert, Globe2, Mic, MicOff, PhoneCall, Play, RotateCcw, Send, Square, VolumeX, X } from "lucide-react";
import { api, apiUrl } from "./api";
import { useQuery } from "@tanstack/react-query";
import { ErrorBox } from "./components";

export interface CompanionProps { incidentId?: string; trackingCode?: string; initialCategory?: string; initialLanguage?: string; onClose?: () => void; }
export type Language = "en" | "te" | "hi" | "ta" | "kn" | "ml";
type ChatMessage = { id: string; speaker: "ai" | "citizen" | "system" | "operator"; content: string };
type CaseDetails = { location: string | null; assistance_needed: number | null; hazards: string | null };
type CompanionData = {
  session_id: string; incident: { case_id: string; category: string }; language: Language;
  status: string; urgency: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW" | null; messages: ChatMessage[];
  message: string; follow_up_question: string; case_details: CaseDetails; video: ReviewedVideo | null;
  guidance?: { title: string; steps: string[]; source_url: string; language: string } | null;
  audio_base64?: string | null;
};


const languages: Array<[Language, string]> = [["en", "English"], ["te", "తెలుగు"], ["hi", "हिन्दी"], ["ta", "தமிழ்"], ["kn", "ಕನ್ನಡ"], ["ml", "മലയാളം"]];
const priorityColor: Record<string, string> = { CRITICAL: "#ef4444", HIGH: "#f97316", MEDIUM: "#eab308", LOW: "#22c55e" };

type ReviewedVideo = {
  video_id: string;
  title: string;
  summary: string;
  watch_url: string;
  source_url: string;
  embed_url: string;
  language: Language;
  educational?: boolean;
};

export function ReviewedVideoLibrary({ language, onSelect }: { language: Language; onSelect?: (video: ReviewedVideo) => void }) {
  const [open, setOpen] = useState(false);
  const { data, error, isPending } = useQuery({
    queryKey: ["companion", "reviewed-videos", language],
    queryFn: () => api<{ videos: ReviewedVideo[] }>(`/companion/videos?language=${language}`),
    enabled: open,
  });

  return <details className="video-card" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>Reviewed educational videos</summary>
    {open && isPending && <p>Loading videos…</p>}
    <ErrorBox error={error}/>
    {data?.videos.length === 0 && <p>No reviewed videos are available in this language.</p>}
    {data?.videos.map((video) => <article key={video.video_id}>
      <h3>{video.title}</h3>
      <p>{video.summary}</p>
      <p>{onSelect ? <button type="button" onClick={() => onSelect(video)}>Play in panel</button> : <a href={video.watch_url} target="_blank" rel="noreferrer">Watch video</a>}
        {" · "}<a href={video.source_url} target="_blank" rel="noreferrer">Read source</a></p>
    </article>)}
  </details>;
}

export function OfflineGuideDownload() {
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  async function download() {
    setBusy(true);
    setStatus("");
    try {
      const response = await fetch(apiUrl("/companion/offline-guide"));
      if (response.status === 404) {
        setStatus("No reviewed guide is currently approved for download.");
        return;
      }
      if (!response.ok) throw new Error("Download failed");
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = "tera-saathi-offline-en.html";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setStatus("Open the saved HTML file for offline reading before the expiry shown inside.");
    } catch {
      setStatus("The offline guide could not be downloaded. Try again when connected.");
    } finally {
      setBusy(false);
    }
  }

  return <section className="video-card">
    <button className="secondary" onClick={download} disabled={busy}>
      {busy ? "Checking availability…" : "Download offline guide (English)"}
    </button>
    {status && <p role="status">{status}</p>}
  </section>;
}

export function EmergencyCompanion({ incidentId, trackingCode, initialLanguage = "en", onClose }: CompanionProps) {
  const [selectedVideo, setSelectedVideo] = useState<ReviewedVideo | null>(null);
  const [playingVideoId, setPlayingVideoId] = useState<string | null>(null);
  const [language, setLanguage] = useState<Language>(() =>
    languages.find(([code]) => code === initialLanguage.toLowerCase().split(/[-_]/)[0])?.[0] ?? "en",
  );
  const [data, setData] = useState<CompanionData | null>(null);
  const [text, setText] = useState("");
  const [phase, setPhase] = useState<"connecting" | "listening" | "thinking" | "speaking" | "waiting">("connecting");
  const [busy, setBusy] = useState(false); const [muted, setMuted] = useState(false);
  const [error, setError] = useState<unknown>(null); const [recording, setRecording] = useState(false);
  const [liveTranscript, setLiveTranscript] = useState(""); const [showEscalated, setShowEscalated] = useState(false);
  const audioRef = useRef<HTMLAudioElement | null>(null); const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null); const transcriptEnd = useRef<HTMLDivElement | null>(null);

  const stopAudio = () => {
    audioRef.current?.pause();
    window.speechSynthesis?.cancel();
    setPhase("waiting");
  };

  const playAudio = (audio?: string | null, message = "", selectedLanguage = language, manual = false) => {
    if (muted) return;
    stopAudio();

    const speakLocally = () => {
      const voice = window.speechSynthesis?.getVoices().find(
        (candidate) => candidate.localService && candidate.lang.split("-")[0] === selectedLanguage,
      );
      if (!voice || !message) {
        if (manual) setError(new Error("Audio playback is unavailable in this language. The reply is shown in the conversation."));
        return;
      }
      const utterance = new SpeechSynthesisUtterance(message);
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.onstart = () => setPhase("speaking");
      utterance.onend = () => setPhase("waiting");
      utterance.onerror = () => setPhase("waiting");
      window.speechSynthesis.speak(utterance);
    };

    if (!audio) {
      speakLocally();
      return;
    }
    const bytes = Uint8Array.from(atob(audio), (character) => character.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
    const player = new Audio(url);
    audioRef.current = player;
    const release = () => {
      URL.revokeObjectURL(url);
      setPhase("waiting");
    };
    player.onplay = () => setPhase("speaking");
    player.onended = release;
    player.onpause = release;
    player.play().catch(() => {
      release();
      speakLocally();
    });
  };
  const start = async (selectedLanguage = language) => {
    if (!incidentId && !trackingCode) { setError(new Error("Launch the AI Companion from a submitted emergency report so it can use the real incident details.")); return; }
    setBusy(true); setError(null); setPhase("connecting");
    try {
      const result = await api<CompanionData>("/companion/start", "POST", { incident_id: incidentId, tracking_code: trackingCode, language: selectedLanguage });
      setSelectedVideo(null); setPlayingVideoId(null); setData(result); setShowEscalated(["escalation_required", "human_assistance_pending"].includes(result.status)); setPhase("waiting");
    } catch (err) { setError(err); setPhase("waiting"); } finally { setBusy(false); }
  };
  useEffect(() => {
    start();
    return () => {
      audioRef.current?.pause();
      window.speechSynthesis?.cancel();
      const recorder = recorderRef.current;
      if (recorder && recorder.state !== "inactive") {
        recorder.onstop = null;
        recorder.stop();
      }
      streamRef.current?.getTracks().forEach((track) => track.stop());
    };
  }, []);
  useEffect(() => { transcriptEnd.current?.scrollIntoView({ behavior: "smooth" }); }, [data?.messages.length, data?.follow_up_question, phase]);

  const send = async (message = text) => {
    const clean = message.trim(); if (!clean || !data || busy) return;
    stopAudio(); setBusy(true); setError(null); setPhase("thinking"); const citizen: ChatMessage = { id: `local-${Date.now()}`, speaker: "citizen", content: clean };
    setData((previous) => previous ? { ...previous, messages: [...previous.messages, citizen] } : previous); setText("");
    try {
      const result = await api<Omit<CompanionData, "messages">>("/companion/chat", "POST", { session_id: data.session_id, message: clean, language });
      setData((previous) => previous ? { ...previous, ...result, messages: [...previous.messages, { id: `ai-${Date.now()}`, speaker: "ai", content: result.message }] } : previous);
      playAudio(result.audio_base64, [result.message, result.follow_up_question].filter(Boolean).join(" "));
    } catch (err) {
      setData((previous) => previous ? { ...previous, messages: previous.messages.filter((item) => item.id !== citizen.id) } : previous);
      setText(clean);
      setError(err);
      setPhase("waiting");
    } finally { setBusy(false); }
  };

  const toggleRecording = async () => {
    if (!data || busy) return;
    if (recording) { recorderRef.current?.stop(); return; }
    stopAudio(); setError(null); setLiveTranscript("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true }); streamRef.current = stream; const recorder = new MediaRecorder(stream); const chunks: Blob[] = [];
      recorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      recorder.onstop = async () => { setRecording(false); stream.getTracks().forEach((track) => track.stop()); setPhase("thinking"); setBusy(true);
        try { const form = new FormData(); form.append("file", new Blob(chunks, { type: recorder.mimeType || "audio/webm" }), "emergency-response.webm"); form.append("language", language); const response = await api<{ transcript: string; error?: string }>("/companion/transcribe", "POST", form); if (response.error || !response.transcript) throw new Error(response.error || "We could not understand that recording. Please try again or type your response."); setLiveTranscript(response.transcript); await send(response.transcript); }
        catch (err) { setError(err); setPhase("waiting"); } finally { setBusy(false); } };
      recorder.start(); recorderRef.current = recorder; setRecording(true); setPhase("listening");
    } catch { streamRef.current?.getTracks().forEach((track) => track.stop()); setError(new Error("Could not start the microphone. Check browser access or type your update.")); setPhase("waiting"); }
  };
  const requestHuman = async () => {
    if (!data) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/companion/sessions/${data.session_id}/escalate`, "POST", {});
      setShowEscalated(true);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  };
  const replay = async () => {
    if (!data) return;
    const reply = [data.message, data.follow_up_question].filter(Boolean).join(" ");
    setError(null);
    const localVoice = window.speechSynthesis?.getVoices().some(
      (voice) => voice.localService && voice.lang.split("-")[0] === language,
    );
    if (localVoice) {
      playAudio(null, reply, language, true);
      return;
    }
    const result = await api<{ audio_base64?: string | null }>("/companion/speech", "POST", { text: reply.slice(0, 2000), language }).catch(() => null);
    playAudio(result?.audio_base64, reply, language, true);
  };
  const video = selectedVideo ?? data?.video ?? null;
  const phaseText = { connecting: "Connecting to secure emergency guidance…", listening: "Listening — speak clearly", thinking: "Assessing the situation…", speaking: "Speaking guidance…", waiting: "Waiting for your update" }[phase];

  return <div className="companion-shell" role="dialog" aria-modal="true" aria-label="TERA AI Emergency Companion">
    <header className="companion-header"><div><div className="companion-brand"><Bot size={22} /> TERA <span>AI Emergency Companion</span></div><small>{data ? `${data.incident.case_id} · ${data.incident.category.replaceAll("_", " ")}` : "Loading incident details"}</small></div><div className="companion-header-actions">{data?.urgency && <span className="priority-pill" style={{ background: priorityColor[data.urgency] }}>{data.urgency}</span>}<label className="language-select"><Globe2 size={15} /><select aria-label="Companion language" disabled={busy || recording} value={language} onChange={(event) => { const next = event.target.value as Language; setLanguage(next); if (data) { stopAudio(); start(next); } }}>{languages.map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label><button className="icon-button" onClick={onClose} aria-label="End companion conversation"><X size={20} /></button></div></header>
    <div className="companion-grid"><main className="companion-conversation"><div className="companion-status" data-phase={phase}><span className="pulse-dot" /> {phaseText}<span className="wave-bars" aria-hidden="true"><i/><i/><i/><i/><i/></span></div><div className="companion-safety"><PhoneCall size={18}/><div><strong><a href="tel:112">Call 112</a> for immediate danger.</strong><br/><small>TERA assists while you wait; it cannot confirm dispatch or replace emergency services.</small></div><button onClick={requestHuman} disabled={busy || !data}>Request operator</button></div>{showEscalated && <div className="companion-escalated"><CircleAlert size={18}/><span>An escalation was recorded on this case. Operator acknowledgement is pending.</span></div>}<ErrorBox error={error}/>{!data && error ? <button onClick={() => start()} disabled={busy}>Retry connection</button> : null}<section className="message-history" aria-live="polite">{(data?.messages || []).map((message) => <article className={`companion-message ${message.speaker}`} key={message.id}><strong>{message.speaker === "citizen" ? "You" : message.speaker === "operator" ? "Operator" : "TERA AI"}</strong><p>{message.content}</p></article>)}{data && data.messages.length === 0 && <p lang={language}>{data.message}</p>}{data?.follow_up_question && <p className="companion-message" lang={language}>{data.follow_up_question}</p>}<div ref={transcriptEnd}/></section>{liveTranscript && <div className="live-transcript"><Mic size={15}/> Heard: {liveTranscript}</div>}<div className="companion-controls"><button className={`mic-button ${recording ? "recording" : ""}`} onClick={toggleRecording} disabled={busy || !data} aria-label={recording ? "Stop recording" : "Start voice response"}>{recording ? <Square size={21}/> : <Mic size={23}/>}</button><form onSubmit={(event: FormEvent) => { event.preventDefault(); send(); }}><input value={text} onChange={(event) => setText(event.target.value)} disabled={busy || !data || recording} placeholder="Type an update or answer…" maxLength={5000}/><button type="submit" disabled={busy || !data || recording || !text.trim()} aria-label="Send message"><Send size={18}/></button></form><button className="icon-button" onClick={() => { setMuted(!muted); stopAudio(); }} aria-label={muted ? "Unmute" : "Mute"}>{muted ? <VolumeX size={19}/> : <MicOff size={19}/>}</button><button className="icon-button" onClick={replay} disabled={busy || !data || muted} aria-label="Replay last response"><RotateCcw size={19}/></button></div></main>
    <aside className="companion-guidance">
      <section className="video-card">
        <div className="side-label">{video?.educational ? "Training video" : "Reviewed video guidance"}</div>
        {video ? <>
          {playingVideoId === video.video_id ? (
            <div className="video-frame">
              <iframe key={video.video_id} src={`${video.embed_url}&autoplay=1`} title={video.title}
                allow="autoplay; encrypted-media; picture-in-picture" referrerPolicy="strict-origin-when-cross-origin" allowFullScreen />
            </div>
          ) : (
            <button type="button" className="secondary" onClick={() => setPlayingVideoId(video.video_id)}>
              <Play size={16} /> Play recommended video
            </button>
          )}
          <h3 lang={video.language}>{video.title}</h3>
          {video.language !== language && <small>Audio in English</small>}
          <p lang={video.language}>{video.summary}</p>
          <a className="video-watch-link" href={video.watch_url} target="_blank" rel="noreferrer">Open video in YouTube</a>
          {" · "}<a href={video.source_url} target="_blank" rel="noreferrer">Read source</a>
        </> : <div className="video-empty"><Play size={30}/><p>A video will appear when one matches the topic and age group. You can also browse the reviewed library below.</p></div>}
      </section>
      <ReviewedVideoLibrary language={language} onSelect={(next) => {
        setSelectedVideo(next);
        setPlayingVideoId(next.video_id);
      }}/>
      {data?.guidance && <section className="checklist-card" lang={data.guidance.language}>
        <div className="side-label">Source-based guidance in English</div>
        <h3>{data.guidance.title}</h3>
        <ul>{data.guidance.steps.map((step) => <li key={step}>{step}</li>)}</ul>
        <a href={data.guidance.source_url} target="_blank" rel="noreferrer">Read the guidance source</a>
      </section>}
      <OfflineGuideDownload/>
      {data && <section className="checklist-card"><div className="side-label">Case details</div>
        <dl>
          <dt>Location</dt><dd>{data.case_details.location ?? "Unknown"}</dd>
          <dt>People needing help</dt><dd>{data.case_details.assistance_needed ?? "Unknown"}</dd>
          <dt>Reported hazards</dt><dd>{data.case_details.hazards ?? "Unknown"}</dd>
        </dl>
      </section>}
</aside></div>
  </div>;
}
