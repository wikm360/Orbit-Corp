/** Telegram-style recording bar that replaces the composer while recording:
 *  live waveform canvas (RTL: bars fill from the right), timer, drag-up lock hint,
 *  a cancel target that grows/reddens as the pointer approaches, and a send button
 *  at the left end of the bar. All motion uses the design-system tokens and
 *  collapses under prefers-reduced-motion. */

import { useEffect, useRef } from "react";

import { formatVoiceDuration } from "../lib/voiceAudio";
import { useVoiceRecorder, type RecordedVoice } from "../hooks/useVoiceRecorder";

const BAR_COUNT = 32;
const BAR_GAP = 3;

function LiveWaveform({ levelRef }: { levelRef: React.RefObject<number> }) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const barsRef = useRef<number[]>(new Array(BAR_COUNT).fill(0.05));
  const frameRef = useRef<number>(0);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context = canvas.getContext("2d");
    if (!context) return;

    const styles = getComputedStyle(document.documentElement);
    const accent = styles.getPropertyValue("--accent").trim() || "#2eacaa";

    const render = () => {
      const dpr = window.devicePixelRatio || 1;
      const width = canvas.clientWidth;
      const height = canvas.clientHeight;
      const pixelWidth = Math.round(width * dpr);
      const pixelHeight = Math.round(height * dpr);
      if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
        canvas.width = pixelWidth;
        canvas.height = pixelHeight;
      }
      context.setTransform(dpr, 0, 0, dpr, 0, 0);
      context.clearRect(0, 0, width, height);

      const bars = barsRef.current;
      const level = reduced ? 0.2 : Math.max(0.05, levelRef.current ?? 0);
      // RTL: new bars enter on the right and travel left, matching the reading direction.
      bars.pop();
      bars.unshift(level);
      const smoothed = bars.map((value, index) => value * 0.5 + (bars[Math.min(BAR_COUNT - 1, index + 1)] ?? 0) * 0.5);
      smoothed.forEach((value, index) => {
        const barHeight = Math.max(2, value * (height - 4));
        const x = width - (index + 1) * (6 + BAR_GAP);
        context.fillStyle = accent;
        context.globalAlpha = 0.35 + 0.65 * (1 - index / BAR_COUNT);
        context.beginPath();
        const radius = 2;
        context.roundRect(x, (height - barHeight) / 2, 6, barHeight, radius);
        context.fill();
      });
      context.globalAlpha = 1;
      frameRef.current = requestAnimationFrame(render);
    };
    frameRef.current = requestAnimationFrame(render);
    return () => cancelAnimationFrame(frameRef.current);
  }, [levelRef]);

  return <canvas ref={canvasRef} className="chat-recorder__wave" aria-hidden="true" />;
}

export function VoiceRecorderBar({
  recorder,
  mutedColor = "var(--text-muted)",
}: {
  recorder: ReturnType<typeof useVoiceRecorder>;
  mutedColor?: string;
}) {
  const { phase, elapsedMs, dragState, levelRef, cancelTargetRef, cancel, sendNow } = recorder;
  const locked = phase === "locked";
  const processing = phase === "processing";
  const seconds = elapsedMs / 1000;

  return (
    <div className="chat-recorder" data-locked={locked || undefined} data-processing={processing || undefined}>
      <button
        ref={cancelTargetRef}
        type="button"
        className={`chat-recorder__cancel${dragState.cancelActive ? " chat-recorder__cancel--hot" : ""}`}
        onClick={cancel}
        aria-label="لغو ضبط"
        title="برای لغو اینجا رها کنید"
      >
        <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <path strokeLinecap="round" strokeLinejoin="round" d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2m-9 0 1 12a1 1 0 0 0 1 .9h8a1 1 0 0 0 1-.9l1-12" />
        </svg>
      </button>

      <div className="chat-recorder__body">
        {processing ? (
          <span className="chat-recorder__hint hp-chat-composer__spinner h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
        ) : (
          <span className="chat-recorder__dot" aria-hidden="true" />
        )}
        <span className="chat-recorder__timer" role="status" aria-label="مدت ضبط">
          {formatVoiceDuration(seconds)}
        </span>
        <LiveWaveform levelRef={levelRef} />
        {!locked && !processing && (
          <span className="chat-recorder__hint" style={{ color: mutedColor }}>
            {dragState.lockProgress >= 0.5 ? "رها کنید تا قفل شود" : "برای ارسال رها کنید"}
          </span>
        )}
        {locked && !processing && <span className="chat-recorder__hint">ضبط قفل شد</span>}
        {processing && <span className="chat-recorder__hint">در حال آماده‌سازی…</span>}
      </div>

      {!processing && (phase === "recording" || locked) && (
        <div className="chat-recorder__locked-actions">
          <button type="button" className="chat-recorder__send" onClick={sendNow} aria-label="ارسال پیام صوتی" title="ارسال">
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-4 w-4">
              <path strokeLinecap="round" strokeLinejoin="round" d="m7 11 5-5 5 5M12 18V6" />
            </svg>
          </button>
        </div>
      )}

      <div
        className={`chat-recorder__lock-hint${dragState.lockProgress > 0 && !locked ? " chat-recorder__lock-hint--visible" : ""}`}
        aria-hidden="true"
        style={{ opacity: locked ? 0 : dragState.lockProgress, transform: `translateY(${(1 - dragState.lockProgress) * 10}px) scale(${0.8 + dragState.lockProgress * 0.35})` }}
      >
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" className="h-5 w-5">
          <path strokeLinecap="round" strokeLinejoin="round" d="M7 11V8a5 5 0 0 1 10 0v3M6 11h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1Z" />
        </svg>
      </div>
    </div>
  );
}

export type { RecordedVoice };
