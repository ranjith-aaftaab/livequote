import { cva, type VariantProps } from "class-variance-authority";
import { forwardRef, type ButtonHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

const button = cva(
  "inline-flex items-center justify-center gap-2 rounded-input text-body font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50 min-h-[40px]",
  {
    variants: {
      variant: {
        primary: "bg-amber text-ink hover:bg-amber/90",
        secondary: "border border-border bg-surface text-fg hover:bg-canvas",
        ghost: "text-fg hover:bg-canvas",
        danger: "border border-danger/40 bg-surface text-danger hover:bg-danger/5",
      },
      size: { md: "px-4 py-2", sm: "px-3 py-1 text-caption min-h-[32px]", lg: "px-5 py-3" },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

type Props = ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof button>;

export const Button = forwardRef<HTMLButtonElement, Props>(function Button(
  { className, variant, size, type = "button", ...props },
  ref,
) {
  return (
    <button ref={ref} type={type} className={cn(button({ variant, size }), className)} {...props} />
  );
});
