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
  accentRing = "border-[#e6ebf1]",
}: BezelCardProps) {
  return (
    <div
      className={`rounded-[6px] bg-white shadow-[0_5px_20px_rgba(21,40,60,0.06)] transition-shadow duration-200 ${className}`}
    >
      <div className={`h-full rounded-[6px] border ${accentRing} bg-white ${innerClassName}`}>
        {children}
      </div>
    </div>
  );
}
