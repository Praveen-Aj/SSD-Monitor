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
      ? "bg-[#1ed085] text-white hover:bg-[#19b874] shadow-sm"
      : variant === "danger"
        ? "bg-[#ff5722] text-white hover:bg-[#e64a19] shadow-sm"
        : "bg-white text-[#15283c] border border-[#dce3ec] hover:bg-[#f1f5f9]";

  const iconCircleClasses =
    variant === "primary"
      ? "bg-white/20 text-white"
      : variant === "danger"
        ? "bg-white/20 text-white"
        : "bg-[#f1f5f9] text-[#15283c]";

  return (
    <button
      type="button"
      disabled={disabled}
      className={`group inline-flex items-center gap-2.5 rounded-[4px] py-2 px-4 text-xs font-medium tracking-normal transition-all duration-200 active:scale-[0.98] disabled:pointer-events-none disabled:opacity-45 ${variantClasses} ${className}`}
      {...props}
    >
      <span>{children}</span>
      {icon ? (
        <span
          className={`flex h-5 w-5 items-center justify-center rounded-full transition-transform duration-200 group-hover:scale-105 ${iconCircleClasses}`}
        >
          {icon}
        </span>
      ) : null}
    </button>
  );
}
