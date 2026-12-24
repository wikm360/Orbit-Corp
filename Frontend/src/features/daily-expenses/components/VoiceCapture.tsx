"use client";

/** ضبط صدای هزینه‌ها: یک کلیک شروع (بدون نگه‌داشتن دکمه، چون گفتار چند دقیقه است)، سپس «ارسال» یا «لغو».
 *  همان ضبط‌کنندهٔ پیام صوتی چت: خروجی WAV ۱۶kHz تک‌کاناله، سقف ۵ دقیقه؛ ضبط طولانی‌تر را در چند کلیپ بگویید. */

import { useCallback } from "react";

import { VoiceRecorderBar } from "@/features/chat/components/VoiceRecorderBar";
import { useVoiceRecorder, type RecordedVoice } from "@/features/chat/hooks/useVoiceRecorder";
import { Button } from "@/shared/components/ui/Button";

export function VoiceCapture({
  onClip,
  onError,
  uploading,
  disabled,
}: {
  onClip: (voice: RecordedVoice) => void;
  onError: (message: string) => void;
  uploading: boolean;
  disabled: boolean;
}) {
  const handleSend = useCallback(
    (voice: RecordedVoice) => {
      URL.revokeObjectURL(voice.localUrl); // پخش محلی لازم نیست؛ فقط ارسال به سرور
      onClip(voice);
    },
    [onClip],
  );
  const recorder = useVoiceRecorder(handleSend, onError);

  if (recorder.isBusy) return <VoiceRecorderBar recorder={recorder} />;
  return (
    <Button variant="secondary" size="sm" onClick={() => void recorder.startHandsFree()} disabled={disabled || uploading} isLoading={uploading}>
      {uploading ? "در حال تبدیل صدا به متن…" : "🎙 ضبط صدا"}
    </Button>
  );
}
