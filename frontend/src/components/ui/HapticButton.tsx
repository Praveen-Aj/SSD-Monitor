import type { ButtonHTMLAttributes, ReactNode } from "react";

interface HapticButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  icon?: ReactNode;
  variant?: "primary" | "secondary" | "danger";
}

export function HapticButton({
  children,
  icon,
  variant = "primary",
  className = "",
  disabled,
  ...props
}: HapticButtonProps) {
  const variantClasses =
    variant === "primary"
      ? "bg-zinc-100 text-zinc-950 hover:bg-white shadow-[inset_0_1px_0_rgba(255,255,255,0.6)]"
      : variant === "danger"
        ? "bg-rose-500/15 text-rose-200 ring-1 ring-rose-500/30 hover:bg-rose-500/25"
        : "bg-white/[0.05] text-zinc-200 ring-1 ring-white/10 hover:bg-white/[0.09]";

  const iconCircleClasses =
    variant === "primary"
      ? "bg-zinc-950/10 text-zinc-950"
      : variant === "danger"
        ? "bg-rose-500/20 text-rose-200"
        : "bg-white/10 text-zinc-200";

  return (
    <button
      type="button"
      disabled={disabled}
      className={`group inline-flex items-center gap-3 rounded-full py-2 pl-5 pr-2 text-xs font-semibold tracking-tight transition-all duration-300 ease-[cubic-bezier(0.32,0.72,0,1)] active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45 ${variantClasses} ${className}`}
      {...props}
    >
      <span>{children}</span>
      {icon ? (
        <span
          className={`flex h-7 w-7 items-center justify-center rounded-full transition-transform duration-300 ease-[cubic-bezier(0.32,0.72,0,1)] group-hover:translate-x-0.5 group-hover:-translate-y-[1px] group-hover:scale-105 ${iconCircleClasses}`}
        >
          {icon}
        </span>
      ) : null}
    </button>
  );
}
