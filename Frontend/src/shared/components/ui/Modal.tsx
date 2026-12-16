"use client";

import { Modal as AntModal } from "antd";
import type { ReactNode } from "react";

interface ModalProps {
  isOpen: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  maxWidthClassName?: string;
}

const widths: Record<string, number> = {
  "max-w-sm": 384,
  "max-w-md": 448,
  "max-w-lg": 512,
  "max-w-xl": 576,
  "max-w-2xl": 672,
  "max-w-3xl": 768,
  "max-w-4xl": 896,
  "max-w-5xl": 1024,
};

export function Modal({ isOpen, onClose, title, children, maxWidthClassName = "max-w-md" }: ModalProps) {
  return (
    <AntModal
      open={isOpen}
      onCancel={onClose}
      title={title}
      footer={null}
      centered
      width={widths[maxWidthClassName] ?? 448}
      className="orbit-modal"
      destroyOnHidden={false}
    >
      {children}
    </AntModal>
  );
}
