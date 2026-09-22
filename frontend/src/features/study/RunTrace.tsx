import { useEffect, useId, useRef, useState } from "react";
import {
  Blocks,
  BookOpen,
  ChartNoAxesColumn,
  Check,
  ChevronDown,
  CircleEllipsis,
  FolderOpen,
  GraduationCap,
  ListChecks,
  NotebookPen,
  TriangleAlert,
  X,
  type LucideIcon,
} from "lucide-react";

import type { RunError, RunPhase, ToolActivityStep } from "@/features/study/types";
import { cn } from "@/lib/utils";

type ActivityKind = "compose" | "plan" | "memory" | "progress" | "topic" | "lesson" | "source";

type ActivityDefinition = {
  kind: ActivityKind;
  active: string;
  completed: string;
};

const ACTIVITY_KIND_ICONS: Record<ActivityKind, LucideIcon> = {
  compose: Blocks,
  plan: ListChecks,
  memory: NotebookPen,
  progress: ChartNoAxesColumn,
  topic: FolderOpen,
  lesson: GraduationCap,
  source: BookOpen,
};

const TOOL_ACTIVITY: Record<string, ActivityDefinition> = {
  compose_canvas: { kind: "compose", active: "Building the canvas", completed: "Built the canvas" },
  revise_canvas: { kind: "compose", active: "Revising the canvas", completed: "Revised the canvas" },
  quick_block: { kind: "compose", active: "Adding to the canvas", completed: "Added to the canvas" },
  draft_plan: { kind: "plan", active: "Drafting a plan", completed: "Drafted a plan" },
  revise_plan: { kind: "plan", active: "Revising the plan", completed: "Revised the plan" },
  remember_note: { kind: "memory", active: "Saving a memory", completed: "Saved a memory" },
  resolve_note: { kind: "memory", active: "Updating its notes", completed: "Updated its notes" },
  mark_coverage: { kind: "progress", active: "Tracking progress", completed: "Tracked progress" },
  create_topic: { kind: "topic", active: "Creating the topic", completed: "Created the topic" },
  adopt_plan: { kind: "topic", active: "Setting up your topic", completed: "Set up your topic" },
  start_lesson: { kind: "lesson", active: "Starting the lesson", completed: "Started the lesson" },
  read_source_pages: { kind: "source", active: "Reading your source", completed: "Read your source" },
  attach_source_to_topic: {
    kind: "source",
    active: "Attaching the source",
    completed: "Attached the source",
  },
};

const FALLBACK_ACTIVITY = {
  active: "Working on the request",
  completed: "Completed a step",
} as const;

// Reduce clock updates once sub-second precision stops helping the learner.
const PRECISE_ELAPSED_MS = 5_000;

const LOADER_DELAYS = [0, 1, 2, 3, 4, 5, 6, 7, 8].map(
  (index) => (Math.floor(index / 3) + (index % 3)) * 110,
);

type StepState = "done" | "running" | "failed";

export type RunTraceProps = {
  steps: ToolActivityStep[];
  phase: RunPhase | null;
  failure: RunError | null;
  startedMs: number | null;
  endedMs: number | null;
};

export function RunTrace({ steps, phase, failure, startedMs, endedMs }: RunTraceProps) {
  const failed = failure !== null;
  const live = !failed && phase !== null;
  const expandable = failed ? steps.length > 0 : steps.length > 1;
  const [open, setOpen] = useState(live || failed);
  const userToggled = useRef(false);
  const contentId = useId();
  const elapsedMs = useElapsed(startedMs, endedMs, live);

  useEffect(() => {
    if (!userToggled.current) {
      // Keep failure detail open so the failed step remains visible.
      setOpen(live || failed);
    }
  }, [failed, live]);

  if (!live && !failed && steps.length === 0) {
    return null;
  }

  const lastStep = steps.length > 0 ? steps[steps.length - 1] : null;
  const label = headerLabel(phase, lastStep, failed);
  const countLabel = !live && steps.length > 1 ? `${steps.length} steps` : null;
  const elapsedLabel = elapsedMs === null ? null : formatElapsed(elapsedMs, live);
  const accessibleLabel = [label, countLabel, runStateLabel(live, failed)]
    .filter((part) => part !== null)
    .join(", ");

  const header = (
    <>
      {live ? <RunLoader /> : null}
      {failed ? (
        <TriangleAlert aria-hidden="true" className="size-3.5 shrink-0 text-warning" />
      ) : null}
      <span
        className={cn(
          "truncate",
          live && "text-fg",
          live && phase !== "responding" && "run-label-live",
        )}
      >
        {label}
      </span>
      {countLabel === null ? null : (
        <>
          <Separator />
          <span className="shrink-0 whitespace-nowrap">{countLabel}</span>
        </>
      )}
      {elapsedLabel === null ? null : (
        <>
          <Separator />
          {/* Announce duration only after the clock settles. */}
          <span
            aria-hidden={live ? "true" : undefined}
            className="shrink-0 whitespace-nowrap tabular-nums"
          >
            {elapsedLabel}
          </span>
        </>
      )}
      {expandable ? (
        <ChevronDown
          aria-hidden="true"
          className={cn(
            "size-3.5 shrink-0 transition-transform duration-150",
            !open && "-rotate-90",
          )}
        />
      ) : null}
    </>
  );

  return (
    <section
      className={cn("text-[13px]", failed ? "text-fg-secondary" : "text-fg-muted")}
      role={failed ? "alert" : undefined}
    >
      {expandable ? (
        <button
          type="button"
          aria-controls={contentId}
          aria-expanded={open}
          aria-label={accessibleLabel}
          className="inline-flex min-h-7 max-w-full items-center gap-1.5 bg-transparent py-0.5 text-left transition-colors duration-150 hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          onClick={() => {
            userToggled.current = true;
            setOpen((value) => !value);
          }}
        >
          {header}
        </button>
      ) : (
        <div
          className="inline-flex min-h-7 max-w-full items-center gap-1.5 py-0.5"
          role={live ? "status" : undefined}
        >
          {header}
        </div>
      )}

      {expandable && open ? (
        <div className="ml-1 border-l border-edge-faint py-1 pl-3" id={contentId}>
          <ol className="flex flex-col gap-2">
            {steps.map((step, index) => (
              <ActivityStep
                key={step.event_seq}
                state={stepState(index, steps.length, phase, failed)}
                step={step}
              />
            ))}
          </ol>
        </div>
      ) : null}

      {failure === null ? null : (
        <div className="mt-1.5 space-y-0.5 pl-1">
          <p className="text-warning">{failure.message}</p>
          <p className="font-mono text-[11px] text-fg-muted">{failure.code}</p>
        </div>
      )}
    </section>
  );
}

function Separator() {
  return (
    <span aria-hidden="true" className="shrink-0 text-fg-faint">
      ·
    </span>
  );
}

// Resting cells remain visible when animation is suspended or disabled.
function RunLoader() {
  return (
    <span aria-hidden="true" className="grid shrink-0 grid-cols-3 gap-px">
      {LOADER_DELAYS.map((delay, index) => (
        <span
          className="run-loader-cell size-1 rounded-[1px] bg-fg-secondary"
          key={index}
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </span>
  );
}

function ActivityStep({ step, state }: { step: ToolActivityStep; state: StepState }) {
  const definition = TOOL_ACTIVITY[step.tool_name];
  const KindIcon = definition ? ACTIVITY_KIND_ICONS[definition.kind] : CircleEllipsis;
  const Icon = state === "done" ? Check : state === "failed" ? X : KindIcon;
  return (
    <li className="flex items-start gap-2">
      <Icon
        aria-hidden="true"
        className={cn(
          "mt-0.5 size-3.5 shrink-0",
          state === "done" && "text-fg-muted",
          state === "running" && "text-fg-secondary",
          state === "failed" && "text-warning",
        )}
      />
      <span className={cn("min-w-0 flex-1 leading-5", state !== "done" && "text-fg-secondary")}>
        {activityLabel(step, state !== "done")}
      </span>
      {state === "failed" ? (
        <span className="shrink-0 leading-5 text-warning">Failed here</span>
      ) : null}
    </li>
  );
}

function stepState(
  index: number,
  total: number,
  phase: RunPhase | null,
  failed: boolean,
): StepState {
  if (index < total - 1) {
    return "done";
  }
  if (failed) {
    return "failed";
  }
  return phase === "tool" ? "running" : "done";
}

function headerLabel(
  phase: RunPhase | null,
  lastStep: ToolActivityStep | null,
  failed: boolean,
): string {
  if (failed) {
    return "This turn failed";
  }
  if (phase === "awaiting" || phase === "thinking") {
    return "Thinking";
  }
  if (phase === "tool") {
    return lastStep === null ? FALLBACK_ACTIVITY.active : activityLabel(lastStep, true);
  }
  if (lastStep === null) {
    return phase === "responding" ? "Responding" : FALLBACK_ACTIVITY.completed;
  }
  return activityLabel(lastStep, false);
}

function runStateLabel(live: boolean, failed: boolean): string | null {
  if (failed) {
    return null;
  }
  return live ? "in progress" : "completed";
}

function activityLabel(step: ToolActivityStep, active: boolean): string {
  const definition = TOOL_ACTIVITY[step.tool_name];
  if (definition) {
    return active ? definition.active : definition.completed;
  }
  return active ? FALLBACK_ACTIVITY.active : FALLBACK_ACTIVITY.completed;
}

function useElapsed(
  startedMs: number | null,
  endedMs: number | null,
  live: boolean,
): number | null {
  const [now, setNow] = useState(() => Date.now());
  const running = live && startedMs !== null && endedMs === null;
  const elapsed = startedMs === null ? null : (endedMs ?? now) - startedMs;
  const precise = elapsed !== null && elapsed < PRECISE_ELAPSED_MS;

  useEffect(() => {
    if (!running) {
      return;
    }
    const timer = window.setInterval(() => setNow(Date.now()), precise ? 100 : 1000);
    return () => window.clearInterval(timer);
  }, [precise, running]);

  return elapsed;
}

function formatElapsed(ms: number, live: boolean): string {
  const seconds = Math.max(ms, 0) / 1000;
  if (seconds >= 60) {
    const wholeSeconds = Math.floor(seconds);
    return `${Math.floor(wholeSeconds / 60)}m ${wholeSeconds % 60}s`;
  }
  return !live || ms < PRECISE_ELAPSED_MS
    ? `${seconds.toFixed(1)}s`
    : `${Math.min(Math.round(seconds), 59)}s`;
}
