import { useEffect, useRef } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ArrowUpRight, ChevronRight, X } from "lucide-react";

import { PlanStatusIcon } from "@/components/PlanStatusIcon";
import { getTopic, startTopicLesson } from "@/lib/api";
import { useModalFocus } from "@/lib/useModalFocus";
import { navigate } from "@/lib/navigation";

import type { TopicStripView } from "./types";

type TopicStripProps = {
  topic: TopicStripView;
  open: boolean;
  onClose: () => void;
};

export function TopicStrip({ topic, open, onClose }: TopicStripProps) {
  const dashboard = useQuery({
    queryKey: ["topic", topic.id],
    queryFn: () => getTopic(topic.id),
    enabled: open,
  });
  // UX.md §6 takes §5's rows, and §5 routes them both ways: has study -> open it, else -> start the
  // lesson. The flyout rendered the second case as a disabled button instead, so the majority state
  // of any plan was a dead control that also left the tab order. The capability was one call away --
  // the same one the topic dashboard makes.
  const launch = useMutation({
    mutationFn: (planItemId: string) => startTopicLesson(topic.id, planItemId, crypto.randomUUID()),
    onSuccess: (receipt) => navigate(receipt.route),
  });
  const plan = dashboard.data?.accepted_plan;
  const panel = useRef<HTMLElement>(null);

  useModalFocus(panel, open);

  useEffect(() => {
    if (!open) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  if (!open) {
    return null;
  }

  return (
    <div className="fixed inset-0 z-40">
      <div aria-hidden="true" className="absolute inset-0 bg-bg-deep/70" onClick={onClose} />
      <aside
        aria-label="Topic plan"
        aria-modal="true"
        className="absolute inset-y-0 right-0 flex w-full max-w-md flex-col border-l border-edge-faint bg-bg-elev shadow-lg"
        ref={panel}
        role="dialog"
      >
        <header className="flex items-start justify-between gap-4 border-b border-edge-faint px-6 py-5">
          <h2 className="serif text-xl text-fg">{topic.name}</h2>
          <button
            aria-label="Close topic plan"
            className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
            onClick={onClose}
            type="button"
          >
            <X aria-hidden="true" size={16} />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
          <button
            className="flex items-center gap-1.5 text-sm text-fg-secondary transition-colors hover:text-fg"
            onClick={() => navigate(`/topics/${topic.id}`)}
            type="button"
          >
            Open topic dashboard
            <ArrowUpRight aria-hidden="true" size={14} />
          </button>
          {dashboard.isLoading ? <p className="mt-5 text-sm text-fg-muted">Loading plan…</p> : null}
          {dashboard.isError ? <p className="mt-5 text-sm text-warning">The plan could not be loaded.</p> : null}
          {plan === null ? (
            <p className="mt-5 text-sm text-fg-muted">This topic has no accepted plan yet.</p>
          ) : null}
          {plan === undefined || plan === null ? null : (
            <ul className="mt-4 divide-y divide-edge-faint">
              {plan.items.map((item) => {
                // `current_plan_item_id` is this study's own item, so this tag is wayfinding, not a
                // recommendation: the topic dashboard's "Next" tag reads `next_plan_item_id`, and the
                // two are different rows for most of a plan's life.
                const isCurrent = item.id === topic.current_plan_item_id;
                const studyId = item.study_id;
                const starting = launch.isPending && launch.variables === item.id;
                return (
                  <li key={item.id}>
                    <button
                      className="group flex w-full items-center gap-3 py-3 text-left transition-colors disabled:cursor-default"
                      disabled={starting}
                      onClick={() =>
                        studyId === null ? launch.mutate(item.id) : navigate(`/studies/${studyId}`)
                      }
                      type="button"
                    >
                      {/* The verb the row needs and the visible text does not carry. An aria-label
                          would supply it by replacing everything else, including the state glyph's
                          own label and the tag beside the title. */}
                      <span className="sr-only">{studyId === null ? "Start lesson" : "Open study"}</span>
                      <PlanStatusIcon state={item.state} />
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2">
                          <span className="truncate text-sm text-fg">{item.title}</span>
                          {isCurrent ? (
                            <span className="shrink-0 rounded-full bg-surface-2 px-1.5 py-0.5 text-[11px] text-fg-muted">
                              You’re here
                            </span>
                          ) : null}
                        </span>
                        {starting ? (
                          <span className="mt-0.5 block text-[13px] text-fg-muted">Starting…</span>
                        ) : null}
                      </span>
                      <ChevronRight
                        aria-hidden="true"
                        className="shrink-0 text-fg-faint opacity-0 transition-opacity group-hover:opacity-100"
                        size={16}
                      />
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
          {launch.isError ? (
            <p className="mt-4 text-sm text-warning" role="alert">
              The lesson could not be started. Try again.
            </p>
          ) : null}
        </div>
      </aside>
    </div>
  );
}
