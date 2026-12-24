/** Telegram-style voice recording: hold the mic to record (live levels for the waveform),
 *  drag up to lock (hands-free), drag onto the cancel target to discard, release to send.
 *
 *  The hook owns only the state machine + media plumbing; rendering lives in VoiceRecorderBar
 *  and the composer wiring in ChatWindow. */

import { useCallback, useEffect, useRef, useState } from "react";

import { computePeaks, decodeAudio, encodeWav16kMono } from "../lib/voiceAudio";

export type RecordingPhase = "idle" | "requesting" | "recording" | "locked" | "processing";

export interface RecordedVoice {
  wav: Blob;
  durationSeconds: number;
  peaks: number[];
  localUrl: string;
}

const LEVEL_INTERVAL_MS = 50;
const LOCK_DRAG_DISTANCE_PX = 56;
const CANCEL_OVERLAP_PX = 28;
const MAX_RECORDING_MS = 5 * 60 * 1000;

/** Mirrors useSendFlight's reduced-motion check: animations must degrade, not break. */
export function prefersReducedMotion(): boolean {
  return typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function useVoiceRecorder(onSend: (voice: RecordedVoice) => void, onError: (message: string) => void) {
  const [phase, setPhase] = useState<RecordingPhase>("idle");
  const [elapsedMs, setElapsedMs] = useState(0);
  const [dragState, setDragState] = useState<{ lockProgress: number; cancelActive: boolean }>({
    lockProgress: 0,
    cancelActive: false,
  });
  /** Latest analyser RMS (0..1), sampled while recording; the waveform canvas renders it. */
  const levelRef = useRef(0);

  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const startedAtRef = useRef(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const levelTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const phaseRef = useRef<RecordingPhase>("idle");
  const cancelledRef = useRef(false);
  const cancelTargetRef = useRef<HTMLButtonElement | null>(null);
  const pointerIdRef = useRef<number | null>(null);
  const activeRef = useRef(false);

  const setPhaseSafe = useCallback((next: RecordingPhase) => {
    phaseRef.current = next;
    setPhase(next);
  }, []);

  const clearTimers = useCallback(() => {
    if (timerRef.current) clearInterval(timerRef.current);
    if (levelTimerRef.current) clearInterval(levelTimerRef.current);
    timerRef.current = null;
    levelTimerRef.current = null;
  }, []);

  const teardownMedia = useCallback(() => {
    clearTimers();
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    void audioContextRef.current?.close().catch(() => {});
    audioContextRef.current = null;
    analyserRef.current = null;
    recorderRef.current = null;
    levelRef.current = 0;
  }, [clearTimers]);

  const finish = useCallback(
    async (mode: "send" | "cancel") => {
      const recorder = recorderRef.current;
      cancelledRef.current = mode === "cancel";
      setDragState({ lockProgress: 0, cancelActive: false });

      if (!recorder || recorder.state === "inactive") {
        teardownMedia();
        activeRef.current = false;
        setPhaseSafe("idle");
        return;
      }

      if (mode === "cancel") {
        // Stop tracks first so no ondataavailable fires after we bail out.
        streamRef.current?.getTracks().forEach((track) => track.stop());
        recorder.stop();
        teardownMedia();
        activeRef.current = false;
        setPhaseSafe("idle");
        return;
      }

      setPhaseSafe("processing");
      // onstop finalises the blob; process there to keep blob/metadata consistent.
      const onstop = async () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        teardownMedia();
        chunksRef.current = [];
        activeRef.current = false;
        try {
          const buffer = await decodeAudio(blob);
          const wav = await encodeWav16kMono(buffer);
          const peaks = computePeaks(buffer);
          const localUrl = URL.createObjectURL(wav);
          onSend({ wav, durationSeconds: buffer.duration || (Date.now() - startedAtRef.current) / 1000, peaks, localUrl });
        } catch {
          onError("پردازش ضبط صوتی ناموفق بود. دوباره تلاش کنید.");
        }
        setPhaseSafe("idle");
        setElapsedMs(0);
      };
      recorder.addEventListener("stop", onstop, { once: true });
      recorder.stop();
    },
    [onError, onSend, setPhaseSafe, teardownMedia],
  );

  const start = useCallback(async () => {
    if (activeRef.current) return;
    activeRef.current = true;
    cancelledRef.current = false;
    setElapsedMs(0);
    setDragState({ lockProgress: 0, cancelActive: false });
    setPhaseSafe("requesting");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true },
      });
      if (!activeRef.current) {
        // Released before the permission prompt resolved.
        stream.getTracks().forEach((track) => track.stop());
        activeRef.current = false;
        setPhaseSafe("idle");
        return;
      }
      streamRef.current = stream;
      chunksRef.current = [];

      const AudioCtor = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const context = new AudioCtor();
      audioContextRef.current = context;
      const source = context.createMediaStreamSource(stream);
      const analyser = context.createAnalyser();
      analyser.fftSize = 512;
      source.connect(analyser);
      analyserRef.current = analyser;

      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : MediaRecorder.isTypeSupported("audio/mp4")
          ? "audio/mp4"
          : "";
      const recorder = mimeType ? new MediaRecorder(stream, { mimeType }) : new MediaRecorder(stream);
      recorderRef.current = recorder;
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.start(250);

      startedAtRef.current = Date.now();
      timerRef.current = setInterval(() => {
        const elapsed = Date.now() - startedAtRef.current;
        setElapsedMs(elapsed);
        if (elapsed >= MAX_RECORDING_MS) void finish("send");
      }, 200);
      const analyserBuffer = new Float32Array(analyser.fftSize);
      levelTimerRef.current = setInterval(() => {
        if (!analyserRef.current) return;
        analyserRef.current.getFloatTimeDomainData(analyserBuffer);
        let sum = 0;
        for (let i = 0; i < analyserBuffer.length; i++) sum += (analyserBuffer[i] ?? 0) * (analyserBuffer[i] ?? 0);
        levelRef.current = Math.min(1, Math.sqrt(sum / analyserBuffer.length) * 6);
      }, LEVEL_INTERVAL_MS);

      setPhaseSafe("recording");
    } catch (error) {
      teardownMedia();
      activeRef.current = false;
      setPhaseSafe("idle");
      const denied = error instanceof DOMException && (error.name === "NotAllowedError" || error.name === "SecurityError");
      onError(denied ? "دسترسی به میکروفون داده نشد. از تنظیمات مرورگر اجازه دهید." : "شروع ضبط صوتی ناموفق بود.");
    }
  }, [finish, onError, setPhaseSafe, teardownMedia]);

  /** Click-to-start recording that is already locked (hands-free): for long dictation where holding a button is impractical
   *  (the daily-expenses screen). Stop/send with `sendNow`, discard with `cancel`. */
  const startHandsFree = useCallback(async () => {
    await start();
    if (phaseRef.current === "recording") setPhaseSafe("locked");
  }, [setPhaseSafe, start]);

  /** Pointer tracking for the hold/drag gestures; returns handlers for the mic button. */
  const pointerHandlers = {
    onPointerDown: (event: React.PointerEvent<HTMLElement>) => {
      if (phaseRef.current !== "idle") return;
      event.preventDefault();
      event.currentTarget.setPointerCapture(event.pointerId);
      pointerIdRef.current = event.pointerId;
      void start();
    },
    onPointerMove: (event: React.PointerEvent<HTMLElement>) => {
      if (pointerIdRef.current !== event.pointerId || phaseRef.current !== "recording") return;
      const dy = event.currentTarget.getBoundingClientRect().bottom - event.clientY;
      const lockProgress = Math.max(0, Math.min(1, dy / LOCK_DRAG_DISTANCE_PX));
      const cancelRect = cancelTargetRef.current?.getBoundingClientRect();
      const cancelActive = Boolean(
        cancelRect &&
          event.clientX >= cancelRect.left - CANCEL_OVERLAP_PX &&
          event.clientX <= cancelRect.right + CANCEL_OVERLAP_PX &&
          event.clientY >= cancelRect.top - CANCEL_OVERLAP_PX &&
          event.clientY <= cancelRect.bottom + CANCEL_OVERLAP_PX,
      );
      setDragState({ lockProgress, cancelActive });
    },
    onPointerUp: (event: React.PointerEvent<HTMLElement>) => {
      if (pointerIdRef.current !== event.pointerId) return;
      pointerIdRef.current = null;
      if (phaseRef.current !== "recording") return;
      if (dragState.cancelActive) {
        void finish("cancel");
      } else if (dragState.lockProgress >= 1) {
        setPhaseSafe("locked");
        setDragState({ lockProgress: 0, cancelActive: false });
      } else {
        void finish("send");
      }
    },
    onPointerCancel: () => {
      pointerIdRef.current = null;
      if (phaseRef.current === "recording") void finish("send");
    },
  };

  const cancel = useCallback(() => {
    if (phaseRef.current === "recording" || phaseRef.current === "locked") void finish("cancel");
  }, [finish]);

  const sendNow = useCallback(() => {
    if (phaseRef.current === "recording" || phaseRef.current === "locked") void finish("send");
  }, [finish]);

  useEffect(
    () => () => {
      // Unmount (conversation switch): discard any live recording.
      activeRef.current = false;
      cancelledRef.current = true;
      try {
        recorderRef.current?.stop();
      } catch {
        /* already inactive */
      }
      teardownMedia();
    },
    [teardownMedia],
  );

  return {
    phase,
    elapsedMs,
    dragState,
    levelRef,
    cancelTargetRef,
    pointerHandlers,
    startHandsFree,
    cancel,
    sendNow,
    isRecording: phase === "recording" || phase === "locked",
    isBusy: phase !== "idle",
  };
}
