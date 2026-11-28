import type { ReactNode } from "react";

interface BezelCardProps {
  children: ReactNode;
  className?: string;
  innerClassName?: string;
  accentRing?: string;
}

export function BezelCard({
  children,
  className = "",
  innerClassName = "",
  accentRing = "ring-white/10",
}: BezelCardProps) {
  return (
    <div
      className={`rounded-[1.75rem] bg-white/[0.025] p-1.5 ring-1 ${accentRing} transition-all duration-500 ease-[cubic-bezier(0.32,0.72,0,1)] ${className}`}
    >
      <div
        className={`h-full rounded-[calc(1.75rem-0.375rem)] border border-white/[0.06] bg-[#09090B] shadow-[inset_0_1px_1px_rgba(255,255,255,0.09)] ${innerClassName}`}
      >
        {children}
      </div>
    </div>
  );
}
