"use client";

import { App } from "antd";

/** Thin wrapper over AntD's `message` so every action reports its outcome the same way. */
export function useToast() {
  const { message } = App.useApp();
  return {
    success: (text: string) => void message.success(text),
    error: (caught: unknown, fallback: string) => void message.error(caught instanceof Error && caught.message ? caught.message : fallback),
    info: (text: string) => void message.info(text),
    loading: (text: string) => message.loading(text, 0),
  };
}
