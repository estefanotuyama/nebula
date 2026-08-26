import { ArrowDown } from "lucide-react";

type JumpToLatestProps = {
  show: boolean;
  onClick: () => void;
};

// The live region stays mounted so the control's arrival is itself the announcement: a pane that
// grew past the fold has to say so to a learner who cannot see a scrollbar move either. Nothing
// fades in — the button rests at full opacity, because a pane that grew is not news that can wait
// on an animation frame.
export function JumpToLatest({ show, onClick }: JumpToLatestProps) {
  return (
    <div
      aria-live="polite"
      className="pointer-events-none absolute inset-x-0 bottom-4 flex justify-center"
    >
      {!show ? null : (
        <button
          className="pointer-events-auto flex items-center gap-1.5 rounded-full border border-edge bg-surface-2 px-3 py-1.5 text-[13px] text-fg-secondary shadow-lg transition-colors hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={onClick}
          type="button"
        >
          <ArrowDown aria-hidden="true" size={14} />
          Jump to latest
        </button>
      )}
    </div>
  );
}
