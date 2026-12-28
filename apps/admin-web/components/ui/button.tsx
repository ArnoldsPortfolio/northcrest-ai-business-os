import { cn } from "@/lib/utils";
import { Slot } from "@radix-ui/react-slot";
import { type VariantProps, cva } from "class-variance-authority";
import * as React from "react";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-2xl text-sm font-medium transition-all duration-200 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "bg-accent-strong text-white shadow-[inset_0_1px_0_rgb(var(--bg)/0.35),0_2px_6px_rgb(0_0_0/0.35)] hover:-translate-y-px hover:shadow-[inset_0_1px_0_rgb(var(--bg)/0.35),0_6px_14px_rgb(0_0_0/0.4)] active:translate-y-0 active:shadow-none",
        ghost: "text-muted hover:bg-ink/5 hover:text-ink",
        outline:
          "border border-line bg-ink/[0.03] text-ink shadow-[inset_0_1px_0_rgb(var(--fg)/0.08),0_1px_2px_rgb(0_0_0/0.2)] hover:bg-ink/[0.07] active:shadow-none",
      },
      size: { default: "h-10 px-4 sm:h-9", sm: "h-10 px-3 text-xs sm:h-8", icon: "h-10 w-10 sm:h-9 sm:w-9" },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild = false, ...props }, ref) => {
  const Comp = asChild ? Slot : "button";
  return <Comp ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...props} />;
});
Button.displayName = "Button";
