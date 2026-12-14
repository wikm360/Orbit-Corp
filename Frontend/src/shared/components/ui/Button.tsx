"use client";

import { Button as AntButton } from "antd";
import type { ButtonHTMLAttributes } from "react";
import type { ButtonProps as AntButtonProps } from "antd";
import { forwardRef } from "react";

import { cn } from "@/shared/lib/utils";

type Variant = "primary" | "secondary" | "danger" | "ghost";
type Size = "sm" | "md" | "lg";

interface ButtonProps extends Omit<AntButtonProps, "type" | "size" | "htmlType" | "loading" | "variant"> {
  type?: ButtonHTMLAttributes<HTMLButtonElement>["type"];
  variant?: Variant;
  size?: Size;
  isLoading?: boolean;
}

const antSize: Record<Size, NonNullable<AntButtonProps["size"]>> = {
  sm: "small",
  md: "middle",
  lg: "large",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = "primary", size = "md", isLoading, className, children, disabled, type = "button", ...props }, ref) => (
    <AntButton
      ref={ref}
      htmlType={type}
      type={variant === "ghost" ? "text" : variant === "secondary" ? "default" : "primary"}
      danger={variant === "danger"}
      size={antSize[size]}
      loading={isLoading}
      disabled={disabled || isLoading}
      className={cn("orbit-button", "orbit-button--" + variant, className)}
      {...props}
    >
      {children}
    </AntButton>
  )
);

Button.displayName = "Button";
