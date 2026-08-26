import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes } from "react";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center rounded-md text-sm font-medium transition-colors duration-150 ease-out disabled:cursor-not-allowed",
  {
    variants: {
      variant: {
        primary: "bg-fg text-bg-deep hover:bg-brand-strong active:bg-fg-secondary",
      },
      size: {
        default: "h-8 px-3",
        icon: "size-7",
      },
      // UX.md 1.3: chrome disabled swaps the fill; canvas disabled keeps it at opacity-60.
      surface: {
        chrome: "disabled:bg-surface-3 disabled:text-fg-faint disabled:hover:bg-surface-3",
        canvas: "disabled:opacity-60 disabled:hover:bg-fg",
      },
      busy: {
        true: "animate-pulse",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
      surface: "chrome",
    },
  },
);

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> &
  VariantProps<typeof buttonVariants>;

export function Button({
  className,
  variant,
  size,
  surface,
  busy,
  disabled,
  type = "button",
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(buttonVariants({ variant, size, surface, busy }), className)}
      disabled={disabled || busy === true}
      type={type}
      {...props}
    />
  );
}
