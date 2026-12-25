import { useState, useRef, useEffect, useCallback } from "react";
import { detectSupportedAudioMime } from "./types";

export type RecordingStage = "idle" | "recording" | "paused" | "recorded" | "processing" | "review";

export function useVoiceRecording(language: string = "auto", browserRecognition = true) {
  const [stage, setStage] = useState<RecordingStage>("idle");
  const streamRef = useRef<MediaStream | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [audioUrl, setAudioUrl] = useState<string | null>(null);

  const openingRef = useRef(false);
  const mountedRef = useRef(false);
  const [openingMicrophone, setOpeningMicrophone] = useState(false);

  const [duration, setDuration] = useState(0);
  const timerRef = useRef<number | null>(null);
  const startTimeRef = useRef<number>(0);
  const recognitionRef = useRef<any>(null);
  const liveTranscriptRef = useRef<string>("");

  const [error, setError] = useState<string | null>(null);

  // Keep the current recording alive across renders.
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (timerRef.current) clearInterval(timerRef.current);
      const recorder = mediaRecorderRef.current;
      if (recorder) {
        recorder.onstop = null;
        if (recorder.state !== "inactive") recorder.stop();
      }
      streamRef.current?.getTracks().forEach((track) => track.stop());
      recognitionRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    return () => {
      if (audioUrl) URL.revokeObjectURL(audioUrl);
    };
  }, [audioUrl]);

  const startRecording = useCallback(async () => {
    if (openingRef.current || (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive")) return;
    setError(null);
    if (typeof MediaRecorder === "undefined" || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setError(
        "Microphone access is not supported by this browser. Use the standard form below.",
      );
      return;
    }

    openingRef.current = true;
    setOpeningMicrophone(true);
    try {
      const audioStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      if (!mountedRef.current) {
        audioStream.getTracks().forEach((track) => track.stop());
        return;
      }
      streamRef.current = audioStream;
      const { mime } = detectSupportedAudioMime();
      const recorder = new MediaRecorder(audioStream, MediaRecorder.isTypeSupported(mime) ? { mimeType: mime } : undefined);
      chunksRef.current = [];

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) {
          chunksRef.current.push(e.data);
        }
      };

      recorder.onstop = () => {
        const elapsedSecs = Math.max(1, Math.round((Date.now() - (startTimeRef.current || Date.now())) / 1000));
        setDuration(elapsedSecs);
        const finalBlob = new Blob(chunksRef.current, { type: recorder.mimeType || chunksRef.current[0]?.type || mime });
        setAudioBlob(finalBlob);
        const url = URL.createObjectURL(finalBlob);
        setAudioUrl(url);
        audioStream.getTracks().forEach((track) => track.stop());
        streamRef.current = null;
        if (timerRef.current) clearInterval(timerRef.current);
        setStage("recorded");
      };

      mediaRecorderRef.current = recorder;
      recorder.start(500); // 500ms chunks
      startTimeRef.current = Date.now();
      liveTranscriptRef.current = "";
      setDuration(0);
      setStage("recording");

      const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
      if (browserRecognition && SpeechRecognition) {
        try {
          const recognition = new SpeechRecognition();
          recognition.continuous = true;
          recognition.interimResults = true;
          recognition.lang =
            language === "auto"
              ? "en-IN"
              : language === "te"
                ? "te-IN"
                : language === "hi"
                  ? "hi-IN"
                  : `${language}-IN`;
          recognition.onresult = (event: any) => {
            let full = "";
            for (let i = 0; i < event.results.length; i++) {
              full += event.results[i][0].transcript + " ";
            }
            if (full.trim()) {
              liveTranscriptRef.current = full.trim();
            }
          };
          recognition.start();
          recognitionRef.current = recognition;
        } catch (_) {}
      }

      timerRef.current = window.setInterval(() => {
        setDuration((prev) => prev + 1);
      }, 1000);
    } catch (err: any) {
      streamRef.current?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      if (
        err.name === "NotAllowedError" ||
        err.name === "PermissionDeniedError"
      ) {
        setError(
          "Microphone permission was denied. Please allow microphone access in your browser to speak your report.",
        );
      } else if (
        err.name === "NotFoundError" ||
        err.name === "DevicesNotFoundError"
      ) {
        setError(
          "No microphone device was detected on your computer or phone.",
        );
      } else {
        setError(`Unable to record audio: ${err.message || err.toString()}`);
      }
    } finally {
      openingRef.current = false;
      if (mountedRef.current) setOpeningMicrophone(false);
    }
  }, [language, browserRecognition]);

  const pauseRecording = useCallback(() => {
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state === "recording"
    ) {
      mediaRecorderRef.current.pause();
      if (timerRef.current) clearInterval(timerRef.current);
      setStage("paused");
    }
  }, []);

  const resumeRecording = useCallback(() => {
    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state === "paused"
    ) {
      mediaRecorderRef.current.resume();
      timerRef.current = window.setInterval(() => {
        setDuration((prev) => prev + 1);
      }, 1000);
      setStage("recording");
    }
  }, []);

  const stopRecording = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch (_) {}
    }
    if (timerRef.current) clearInterval(timerRef.current);

    if (
      mediaRecorderRef.current &&
      mediaRecorderRef.current.state !== "inactive"
    ) {
      try {
        if (typeof mediaRecorderRef.current.requestData === "function") {
          mediaRecorderRef.current.requestData();
        }
      } catch (_) {}
      mediaRecorderRef.current.stop();
    } else {
      setStage("recorded");
    }
  }, []);

  const resetRecording = useCallback(() => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch (_) {}
    }
    liveTranscriptRef.current = "";
    if (timerRef.current) clearInterval(timerRef.current);
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    setAudioBlob(null);
    setAudioUrl(null);
    setDuration(0);
    setStage("idle");
    setError(null);
  }, []);

  return {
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
    resetRecording,
  };
}
