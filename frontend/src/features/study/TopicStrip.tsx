import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { getTopic } from "@/lib/api";
import { navigate } from "@/lib/navigation";

import type { TopicStripView } from "./types";

type TopicStripProps = {
  topic: TopicStripView;
};

export function TopicStrip({ topic }: TopicStripProps) {
  const [isOpen, setIsOpen] = useState(false);
  const dashboard = useQuery({
    queryKey: ["topic", topic.id],
    queryFn: () => getTopic(topic.id),
    enabled: isOpen,
  });
  const plan = dashboard.data?.accepted_plan;

  return (
    <>
      <button
        aria-expanded={isOpen}
        aria-label={`Open topic plan: ${topic.name}`}
        className="absolute inset-x-0 top-0 z-20 flex min-h-16 items-center justify-between gap-4 border-b border-edge bg-bg-elev px-6 text-left hover:bg-surface"
        onClick={() => setIsOpen(true)}
        type="button"
      >
        <span className="min-w-0">
          <span className="block truncate text-sm font-medium text-fg">{topic.name}</span>
          <span className="block truncate text-xs text-fg-muted">
            {topic.current_item_title ?? topic.goal}
          </span>
        </span>
        <span className="shrink-0 text-sm text-fg-secondary">
          {topic.covered_item_count}/{topic.plan_item_count} covered
        </span>
      </button>
      {isOpen ? (
        <aside
          aria-label="Topic plan"
          className="absolute inset-y-0 right-0 z-30 flex w-full max-w-md flex-col border-l border-edge bg-bg-elev shadow-2xl"
        >
          <header className="flex items-start justify-between gap-4 border-b border-edge px-6 py-5">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-brand">Topic</p>
              <h2 className="mt-1 font-heading text-2xl text-fg">{topic.name}</h2>
            </div>
            <button
              aria-label="Close topic plan"
              className="rounded-md px-2 py-1 text-fg-muted hover:bg-surface-2 hover:text-fg"
              onClick={() => setIsOpen(false)}
              type="button"
            >
              Close
            </button>
          </header>
          <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5">
            <button
              className="text-sm font-medium text-brand hover:text-brand-strong"
              onClick={() => navigate(`/topics/${topic.id}`)}
              type="button"
            >
              Open topic dashboard
            </button>
            {dashboard.isLoading ? <p className="mt-5 text-sm text-fg-muted">Loading plan…</p> : null}
            {dashboard.isError ? <p className="mt-5 text-sm text-warning">Plan unavailable.</p> : null}
            {plan === null ? (
              <p className="mt-5 text-sm text-fg-muted">This Topic does not have an accepted plan yet.</p>
            ) : null}
            {plan === undefined || plan === null ? null : (
              <ol className="mt-5 space-y-3">
                {plan.items.map((item) => {
                  const isCurrent = item.id === topic.current_plan_item_id;
                  return (
                    <li
                      className={`rounded-md px-3 py-3 ${isCurrent ? "bg-brand-soft" : "bg-surface"}`}
                      key={item.id}
                    >
                      <p className="text-sm font-medium text-fg">{item.title}</p>
                      <p className="mt-1 text-xs text-fg-muted">{stateLabel(item.state)}</p>
                      {item.study_id === null ? null : (
                        <button
                          className="mt-2 text-sm text-brand hover:text-brand-strong"
                          onClick={() => navigate(`/studies/${item.study_id}`)}
                          type="button"
                        >
                          Open study
                        </button>
                      )}
                    </li>
                  );
                })}
              </ol>
            )}
          </div>
        </aside>
      ) : null}
    </>
  );
}

function stateLabel(state: "not_started" | "in_progress" | "covered"): string {
  if (state === "covered") {
    return "Covered";
  }
  if (state === "in_progress") {
    return "In progress";
  }
  return "Not started";
}
