/** Voice message content: play/pause, waveform with RTL progress fill, Persian duration,
 *  and the transcript underneath — shimmer while converting, fade-up when ready, retry on failure. */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { formatVoiceDuration } from "../lib/voiceAudio";
import { ChatMessage } from "../types";

const DEFAULT_PEAKS = Array.from({ length: 48 }, (_, i) => 0.25 + 0.35 * Math.abs(Math.sin(i * 0.55)));

export function VoiceMessage({
  message,
  getAudioUrl,
  onRetry,
}: {
  message: ChatMessage;
  /** Resolves a playable URL for the clip (local blob while optimistic, cached fetch afterwards). */
  getAudioUrl: (message: ChatMessage) => Promise<string>;
  onRetry: (message: ChatMessage) => void;
}) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [fetchedUrl, setFetchedUrl] = useState("");
  const audioUrl = message.localAudioUrl || fetchedUrl;
  const [isPlaying, setIsPlaying] = useState(false);
  const [progress, setProgress] = useState(0); // 0..1
  const [error, setError] = useState(false);
  // Derived: the clip is being fetched until a URL (local blob or cached fetch) is available.
  const loading = !audioUrl && !error;

  const peaks = useMemo(
    () => (message.audio_peaks && message.audio_peaks.length > 0 ? message.audio_peaks : DEFAULT_PEAKS),
    [message.audio_peaks],
  );
  const duration = message.audio_duration_seconds ?? 0;
  const transcriptReady = message.transcription_status === "completed" || Boolean(message.content);
  const transcriptFailed = message.transcription_status === "failed" && !message.content;
  const isTranscribing = Boolean(message.isTranscribing) && !transcriptReady && !transcriptFailed;

  useEffect(() => {
    if (message.localAudioUrl || fetchedUrl) return;
    let alive = true;
    getAudioUrl(message)
      .then((url) => {
        if (alive) setFetchedUrl(url);
      })
      .catch(() => {
        if (alive) setError(true);
      });
    return () => {
      alive = false;
    };
  }, [fetchedUrl, getAudioUrl, message]);

  const togglePlay = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (isPlaying) {
      audio.pause();
      return;
    }
    try {
      await audio.play();
    } catch {
      setError(true);
    }
  }, [isPlaying]);

  const seekFromWaveform = useCallback(
    (event: React.MouseEvent<HTMLDivElement>) => {
      const audio = audioRef.current;
      if (!audio || !duration) return;
      const rect = event.currentTarget.getBoundingClientRect();
      // RTL waveform: progress fills from the right edge.
      const fraction = Math.max(0, Math.min(1, (rect.right - event.clientX) / rect.width));
      audio.currentTime = fraction * (audio.duration || duration);
    },
    [duration],
  );

  return (
    <div className="chat-voice">
      <div className="chat-voice__row">
        <button
          type="button"
          className="chat-voice__play"
          onClick={togglePlay}
          disabled={!audioUrl || loading || error}
          aria-label={isPlaying ? "توقف پخش" : "پخش پیام صوتی"}
          title={isPlaying ? "توقف پخش" : "پخش"}
        >
          {loading ? (
            <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" />
          ) : isPlaying ? (
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4">
              <rect x="7" y="5" width="3.5" height="14" rx="1" />
              <rect x="13.5" y="5" width="3.5" height="14" rx="1" />
            </svg>
          ) : (
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="currentColor" className="h-4 w-4">
              <path d="M8 5.5v13a1 1 0 0 0 1.53.85l10-6.5a1 1 0 0 0 0-1.7l-10-6.5A1 1 0 0 0 8 5.5Z" />
            </svg>
          )}
        </button>

        <div className="chat-voice__wave" onClick={seekFromWaveform} role="img" aria-label={error ? "پخش ضبط صوتی ناموفق بود" : `موج صوت، مدت ${formatVoiceDuration(duration)}`}>
          {peaks.map((peak, index) => {
            // RTL: index 0 is the right-most bar; played bars are the ones before the progress point.
            const played = 1 - progress <= index / peaks.length + 0.02;
            return (
              <span
                key={index}
                className={`chat-voice__bar${played ? " chat-voice__bar--played" : ""}`}
                style={{ height: `${Math.max(12, Math.round(peak * 100))}%` }}
              />
            );
          })}
        </div>

        <span className="chat-voice__duration">{formatVoiceDuration(duration)}</span>
        {error && <span className="chat-voice__error" role="alert">✕</span>}
      </div>

      <div className="chat-voice__transcript" data-state={isTranscribing ? "loading" : transcriptFailed ? "failed" : "ready"}>
        {isTranscribing && (
          <div className="chat-voice__skeleton" aria-label="در حال تبدیل گفتار به متن">
            <span className="hp-skeleton chat-voice__skeleton-line chat-voice__skeleton-line--wide" />
            <span className="hp-skeleton chat-voice__skeleton-line" />
            <span className="chat-voice__skeleton-label hp-skeleton">در حال تبدیل گفتار به متن…</span>
          </div>
        )}
        {transcriptFailed && (
          <div className="chat-voice__failed">
            <span role="alert">تبدیل گفتار به متن ناموفق بود.</span>
            <button type="button" className="chat-voice__retry" onClick={() => onRetry(message)}>
              تلاش مجدد
            </button>
          </div>
        )}
        {transcriptReady && message.content && (
          <p className="chat-voice__text">{message.content}</p>
        )}
      </div>

      {audioUrl && (
        <audio
          ref={audioRef}
          src={audioUrl}
          preload="metadata"
          onPlay={() => setIsPlaying(true)}
          onPause={() => setIsPlaying(false)}
          onEnded={() => {
            setIsPlaying(false);
            setProgress(0);
          }}
          onTimeUpdate={(event) => {
            const audio = event.currentTarget;
            const total = audio.duration || duration || 1;
            setProgress(Math.min(1, audio.currentTime / total));
          }}
          onError={() => setError(true)}
        />
      )}
    </div>
  );
}

/** Sidebar previews / send-flight fallback text for a voice message. */
export function voiceTranscriptPreview(message: ChatMessage): string {
  if (message.isTranscribing && !message.content) return "پیام صوتی";
  return message.content || "پیام صوتی";
}
