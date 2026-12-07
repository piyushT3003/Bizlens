import React from "react";
import { cn } from "@/lib/utils";

export interface GlassCardProps extends React.HTMLAttributes<HTMLDivElement> {
  variant?: "default" | "showcase" | "interactive";
  glow?: boolean;
  hoverLift?: boolean;
  slide?: "up" | "down" | "left" | "right" | "scale" | "none";
  stagger?: 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8;
  tilt?: boolean;
  hoverGlow?: boolean;
  shimmer?: boolean;
  entrance?: "reveal-up" | "fade" | "none";
}

export const GlassCard: React.FC<GlassCardProps> = ({
  className,
  variant = "default",
  glow = false,
  hoverLift = false,
  slide = "none",
  stagger,
  tilt,
  hoverGlow = false,
  shimmer = true,
  entrance = "none",
  children,
  onMouseMove,
  onMouseLeave,
  style,
  ...props
}) => {
  const cardRef = React.useRef<HTMLDivElement | null>(null);
  // Tilt and pointer light are driven globally by lib/pointerLight (one listener for
  // every card); interactive cards opt into the 3D lift with `slab-raise`.
  const enableTilt = tilt ?? (hoverLift || variant === "showcase" || variant === "interactive");
  void shimmer;

  const slideClass =
    slide === "up"
      ? "animate-slide-up"
      : slide === "down"
      ? "animate-slide-down"
      : slide === "left"
      ? "animate-slide-left"
      : slide === "right"
      ? "animate-slide-right"
      : slide === "scale"
      ? "animate-slide-scale"
      : "";

  const entranceClass =
    entrance === "reveal-up"
      ? "animate-entrance-reveal"
      : entrance === "fade"
      ? "animate-entrance-fade"
      : "";

  const staggerClass = stagger ? `stagger-${stagger}` : "";

  return (
    <div
      ref={cardRef}
      onMouseMove={onMouseMove}
      onMouseLeave={onMouseLeave}
      style={style}
      className={cn(
        "slab relative rounded-2xl border overflow-hidden transition-[border-color,box-shadow] duration-300 ease-out",
        "border-surface-border text-text-main",
        enableTilt && "slab-raise",
        (glow || hoverGlow) && "hover:border-brand-orange/40",
        glow && "shadow-glowSm",
        hoverLift && "cursor-pointer active:translate-y-[1px]",
        variant === "showcase" &&
          "border-brand-orange/35 bg-gradient-to-b from-brand-orange/[0.10] to-transparent",
        variant === "interactive" && "cursor-pointer hover:border-brand-orange/50",
        slideClass,
        entranceClass,
        staggerClass,
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
};
