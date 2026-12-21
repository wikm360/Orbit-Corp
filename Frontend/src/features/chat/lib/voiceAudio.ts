/** Voice recording utilities: resample to 16 kHz mono WAV (what the STT service expects),
 *  waveform peaks for the bubble, and Persian duration formatting. */

import { toFaDigits } from "@/shared/lib/utils";

const TARGET_SAMPLE_RATE = 16000;
const PEAK_COUNT = 48;

/** Decodes any browser-recorded blob (webm/opus, mp4/aac…) into an AudioBuffer. */
export async function decodeAudio(blob: Blob): Promise<AudioBuffer> {
  const AudioCtor = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const context = new AudioCtor();
  try {
    return await context.decodeAudioData(await blob.arrayBuffer());
  } finally {
    void context.close();
  }
}

/** Mixes to mono and resamples to 16 kHz with the browser's anti-aliased resampler
 *  (OfflineAudioContext), then encodes a 16-bit PCM WAV. Naive linear interpolation would
 *  alias every frequency above 8 kHz back into the band — harsh, metallic playback. */
export async function encodeWav16kMono(buffer: AudioBuffer): Promise<Blob> {
  let samples: Float32Array;
  try {
    const frames = Math.max(1, Math.round(buffer.duration * TARGET_SAMPLE_RATE));
    const offline = new OfflineAudioContext(1, frames, TARGET_SAMPLE_RATE);
    const source = offline.createBufferSource();
    source.buffer = buffer;
    source.connect(offline.destination);
    source.start();
    samples = (await offline.startRendering()).getChannelData(0);
  } catch {
    // Very old Safari without OfflineAudioContext: fall back to plain decimation.
    const ratio = buffer.sampleRate / TARGET_SAMPLE_RATE;
    const length = Math.max(1, Math.floor(buffer.length / ratio));
    samples = new Float32Array(length);
    const channels = buffer.numberOfChannels;
    for (let i = 0; i < length; i++) {
      const sourceIndex = Math.min(buffer.length - 1, Math.floor(i * ratio));
      let sample = 0;
      for (let channel = 0; channel < channels; channel++) sample += buffer.getChannelData(channel)[sourceIndex] ?? 0;
      samples[i] = sample / channels;
    }
  }

  const pcm = new Int16Array(samples.length);
  for (let i = 0; i < samples.length; i++) {
    const sample = Math.max(-1, Math.min(1, samples[i] ?? 0));
    pcm[i] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }

  const bytes = new ArrayBuffer(44 + pcm.length * 2);
  const view = new DataView(bytes);
  const writeString = (offset: number, text: string) => {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  };
  writeString(0, "RIFF");
  view.setUint32(4, 36 + pcm.length * 2, true);
  writeString(8, "WAVE");
  writeString(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, TARGET_SAMPLE_RATE, true);
  view.setUint32(28, TARGET_SAMPLE_RATE * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  writeString(36, "data");
  view.setUint32(40, pcm.length * 2, true);
  new Int16Array(view.buffer, 44).set(pcm);
  return new Blob([view.buffer], { type: "audio/wav" });
}

/** Normalised RMS peaks for the bubble waveform (always PEAK_COUNT values, quiet clips included). */
export function computePeaks(buffer: AudioBuffer): number[] {
  const data = buffer.getChannelData(0);
  const bucketSize = Math.max(1, Math.floor(data.length / PEAK_COUNT));
  const peaks: number[] = [];
  let maxPeak = 0.0001;
  for (let bucket = 0; bucket < PEAK_COUNT; bucket++) {
    let sum = 0;
    const start = bucket * bucketSize;
    const end = Math.min(data.length, start + bucketSize);
    for (let i = start; i < end; i++) sum += (data[i] ?? 0) * (data[i] ?? 0);
    const rms = Math.sqrt(sum / Math.max(1, end - start));
    peaks.push(rms);
    if (rms > maxPeak) maxPeak = rms;
  }
  return peaks.map((peak) => Math.min(1, peak / maxPeak));
}

/** «۰:۴۲» — m:ss with Persian digits, matching the app's Persian-number convention. */
export function formatVoiceDuration(totalSeconds: number): string {
  const safe = Number.isFinite(totalSeconds) ? Math.max(0, Math.floor(totalSeconds)) : 0;
  const minutes = Math.floor(safe / 60);
  const seconds = safe % 60;
  return `${toFaDigits(minutes)}:${toFaDigits(String(seconds).padStart(2, "0"))}`;
}
