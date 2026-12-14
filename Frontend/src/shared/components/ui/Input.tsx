"use client";

import { Input as AntInput } from "antd";
import type { InputRef } from "antd";
import type { InputHTMLAttributes, ReactNode } from "react";
import { forwardRef, useCallback, useId } from "react";

import { cn } from "@/shared/lib/utils";

interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "size"> {
  label?: string;
  error?: string;
  hint?: string;
  size?: number;
  /** Icon rendered at the start (right side in RTL) of the field. */
  startIcon?: ReactNode;
  /** Interactive element rendered at the end (left side in RTL), e.g. a show-password toggle. */
  endSlot?: ReactNode;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ label, error, hint, startIcon, endSlot, className, id, type, size, ...props }, ref) => {
    const generatedId = useId();
    const inputId = id ?? generatedId;
    const setRef = useCallback((instance: InputRef | null) => {
      const input = instance?.input ?? null;
      if (typeof ref === "function") ref(input);
      else if (ref) ref.current = input;
    }, [ref]);

    const inputProps = {
      id: inputId,
      htmlSize: size,
      prefix: startIcon,
      suffix: endSlot,
      status: error ? "error" as const : undefined,
      className: cn("orbit-input", className),
      "aria-invalid": error ? true : undefined,
      ...props,
    };

    return (
      <div className="orbit-input-field">
        {label && <label htmlFor={inputId} className="orbit-input-field__label">{label}</label>}
        {type === "password"
          ? <AntInput.Password ref={setRef} type="password" visibilityToggle={false} {...inputProps} />
          : <AntInput ref={setRef} type={type} {...inputProps} />}
        {error
          ? <span className="orbit-input-field__error">{error}</span>
          : hint
            ? <span className="orbit-input-field__hint">{hint}</span>
            : null}
      </div>
    );
  }
);

Input.displayName = "Input";
