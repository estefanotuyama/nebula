import type { CSSProperties } from "react";

// Looping run states, plus one-shot entrances (assemble, boot) and accents (settle, burst, greet).
export type MarkMode =
  | "still"
  | "thinking"
  | "tool"
  | "composing"
  | "assemble"
  | "settle"
  | "burst"
  | "boot"
  | "greet";

type Dot = { cx: number; cy: number; r: number; style: CSSProperties };

// Organic, non-repeating breath: each dot keeps its own period.
const BREATH_SECONDS = [
  1.7, 2.3, 1.9, 2.9, 2.1, 2.6, 1.8, 2.4, 3.1, 2.0, 2.7, 2.2,
];

function ring(
  count: number,
  radius: number,
  rStart: number,
  rStep: number,
): Dot[] {
  return Array.from({ length: count }, (_, index) => {
    const angle = (index * 2 * Math.PI) / count;
    const ux = Math.cos(angle);
    const uy = Math.sin(angle);
    const period = BREATH_SECONDS[index];
    // Boot starts each dot on a wider swirl, a quarter turn ahead of its resting place.
    const swirl = angle + (95 * Math.PI) / 180;
    const swirlRadius = 30 + ((index * 7) % 20);
    return {
      cx: 24 + radius * ux,
      cy: 24 + radius * uy,
      r: rStart + rStep * index,
      style: {
        "--mark-i": index,
        "--mark-ux": ux.toFixed(3),
        "--mark-uy": uy.toFixed(3),
        "--mark-period": `${period}s`,
        "--mark-delay": `${((index * 0.37) % period).toFixed(2)}s`,
        // The swell travels once around the ring per 1.8s cycle, whatever the dot count.
        "--mark-step": `${(1.8 / count).toFixed(3)}s`,
        "--mark-sx": `${(swirlRadius * Math.cos(swirl) - radius * ux).toFixed(1)}px`,
        "--mark-sy": `${(swirlRadius * Math.sin(swirl) - radius * uy).toFixed(1)}px`,
      } as CSSProperties,
    };
  });
}

// The full mark has twelve dots; at 24px and below the eight-dot cut stays legible.
const FULL = { dots: ring(12, 17, 1, 0.2), core: 4.2 };
const SMALL = { dots: ring(8, 16, 1.7, 0.26), core: 5 };

export function NebulaMark({
  size = 16,
  mode = "still",
  className,
}: {
  size?: number;
  mode?: MarkMode;
  className?: string;
}) {
  const cut = size <= 24 ? SMALL : FULL;
  return (
    <svg
      aria-hidden="true"
      className={className ? `nebula-mark ${className}` : "nebula-mark"}
      data-mode={mode}
      height={size}
      viewBox="0 0 48 48"
      width={size}
    >
      {cut.dots.map((dot, index) => (
        <circle
          className="nebula-mark-dot"
          cx={dot.cx}
          cy={dot.cy}
          fill="currentColor"
          key={index}
          r={dot.r}
          style={dot.style}
        />
      ))}
      <circle
        className="nebula-mark-core"
        cx={24}
        cy={24}
        fill="currentColor"
        r={cut.core}
      />
    </svg>
  );
}
