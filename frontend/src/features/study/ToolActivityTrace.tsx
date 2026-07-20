import { useEffect, useId, useRef, useState } from "react";
import {
  Blocks,
  BookOpen,
  ChartNoAxesColumn,
  ChevronDown,
  CircleEllipsis,
  FolderOpen,
  GraduationCap,
  ListChecks,
  NotebookPen,
  type LucideIcon,
} from "lucide-react";

import type { ToolActivityStep } from "@/features/study/types";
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
  remember_note: { kind: "memory", active: "Noting what helps you", completed: "Noted what helps you" },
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

export function ToolActivityTrace({
  steps,
  active,
}: {
  steps: ToolActivityStep[];
  active: boolean;
}) {
  const expandable = steps.length > 1;
  const [open, setOpen] = useState(active && expandable);
  const userToggled = useRef(false);
  const contentId = useId();

  useEffect(() => {
    if (!userToggled.current) {
      setOpen(active && expandable);
    }
  }, [active, expandable]);

  if (steps.length === 0) {
    return null;
  }

  const single = steps.length === 1 ? steps[0] : null;
  const title = single
    ? activityLabel(single, active)
    : `${steps.length} steps`;
  const accessibleLabel = `${title} ${active ? "in progress" : "completed"}`;
  const header = (
    <>
      {active ? (
        <span
          aria-hidden="true"
          className="mr-0.5 size-2.5 shrink-0 animate-spin rounded-full border border-edge border-t-fg-secondary"
        />
      ) : null}
      <span>{title}</span>
      {expandable ? (
        <ChevronDown
          aria-hidden="true"
          className={cn("size-3.5 transition-transform duration-150", !open && "-rotate-90")}
        />
      ) : null}
    </>
  );

  return (
    <section className="text-[13px] text-fg-muted">
      {expandable ? (
        <button
          type="button"
          aria-controls={contentId}
          aria-expanded={open}
          aria-label={accessibleLabel}
          className="inline-flex min-h-7 max-w-full items-center gap-1.5 bg-transparent py-0.5 text-left transition-colors duration-150 hover:text-fg focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-edge-strong"
          onClick={() => {
            userToggled.current = true;
            setOpen((value) => !value);
          }}
        >
          {header}
        </button>
      ) : (
        <div className="inline-flex min-h-7 items-center gap-1.5 py-0.5" role={active ? "status" : undefined}>
          {header}
        </div>
      )}

      {expandable && open ? (
        <div id={contentId} className="ml-1 border-l border-edge-faint py-1 pl-3">
          <ol className="flex flex-col gap-2">
            {steps.map((step, index) => (
              <ActivityStep
                key={step.event_seq}
                step={step}
                active={active && index === steps.length - 1}
              />
            ))}
          </ol>
        </div>
      ) : null}
    </section>
  );
}

function ActivityStep({ step, active }: { step: ToolActivityStep; active: boolean }) {
  const definition = TOOL_ACTIVITY[step.tool_name];
  const Icon = definition ? ACTIVITY_KIND_ICONS[definition.kind] : CircleEllipsis;
  return (
    <li className="flex items-start gap-2">
      <Icon
        aria-hidden="true"
        className={cn(
          "mt-0.5 size-3.5 shrink-0 text-fg-muted",
          active && "animate-thinking-dot-pulse text-fg-secondary",
        )}
      />
      <span className="leading-5">{activityLabel(step, active)}</span>
    </li>
  );
}

function activityLabel(step: ToolActivityStep, active: boolean): string {
  const definition = TOOL_ACTIVITY[step.tool_name];
  if (definition) {
    return active ? definition.active : definition.completed;
  }
  return active ? FALLBACK_ACTIVITY.active : FALLBACK_ACTIVITY.completed;
}

export function ThinkingIndicator() {
  return (
    <div className="inline-flex min-h-7 items-center gap-2 text-[13px] text-fg-muted" role="status">
      <span aria-hidden="true" className="size-1.5 rounded-full bg-fg-muted animate-thinking-dot-pulse" />
      <span>Thinking</span>
    </div>
  );
}

export function AwaitingIndicator() {
  return (
    <div
      aria-label="Waiting for tutor"
      className="inline-flex min-h-7 items-center gap-1"
      role="status"
    >
      {[0, 150, 300].map((delay) => (
        <span
          key={delay}
          aria-hidden="true"
          className="size-1 rounded-full bg-fg-muted animate-thinking-dot-pulse"
          style={{ animationDelay: `${delay}ms` }}
        />
      ))}
    </div>
  );
}
