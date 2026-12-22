import { useEffect, useRef, type ReactNode } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AnimatePresence, motion, useIsPresent } from "framer-motion";
import { ArrowUpRight, ChevronRight, X } from "lucide-react";

import { PlanStatusIcon } from "@/components/PlanStatusIcon";
import { getTopic, isRetriableFailure, startTopicLesson } from "@/lib/api";
import { useModalFocus } from "@/lib/useModalFocus";
import { navigate } from "@/lib/navigation";

import type { TopicStripView } from "./types";

const ENTER_EASE = [0.22, 1, 0.36, 1] as const;
const EXIT_EASE = [0.4, 0, 1, 1] as const;
const ROW_STAGGER_MS = 40;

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
    retry: (count, error) => isRetriableFailure(error) && count < 3,
  });
  const launchPending = useRef(false);
  const launchRequest = useRef<{ itemId: string; requestId: string } | null>(null);
  const launch = useMutation({
    mutationFn: ({ itemId, requestId }: { itemId: string; requestId: string }) =>
      startTopicLesson(topic.id, itemId, requestId),
    onSuccess: (receipt) => {
      launchRequest.current = null;
      if (receipt.route === window.location.pathname) {
        launch.reset();
        return;
      }
      navigate(receipt.route);
    },
    onSettled: () => { launchPending.current = false; },
  });
  // Success leaves this Study, so a launch keeps its label until the page is gone.
  const launching = launch.isPending || launch.isSuccess;
  const plan = dashboard.data?.accepted_plan;
  const panel = useRef<HTMLElement>(null);

  const startLesson = (itemId: string) => {
    if (launchPending.current) return;
    launchPending.current = true;
    if (launchRequest.current?.itemId !== itemId) {
      launchRequest.current = { itemId, requestId: crypto.randomUUID() };
    }
    launch.mutate(launchRequest.current);
  };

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

  return (
    <AnimatePresence>
      {open ? (
        <FlyoutLayer key="topic-flyout">
          <motion.div
            animate={{ opacity: 1 }}
            aria-hidden="true"
            className="absolute inset-0 bg-bg-deep/70"
            exit={{ opacity: 0, transition: { duration: 0.2, ease: EXIT_EASE } }}
            initial={{ opacity: 0 }}
            onClick={onClose}
            transition={{ duration: 0.24, ease: ENTER_EASE }}
          />
          <motion.aside
            animate={{ opacity: 1, x: 0 }}
            aria-label="Topic plan"
            aria-modal="true"
            className="absolute inset-y-0 right-0 flex w-full max-w-md flex-col border-l border-edge-faint bg-bg-elev shadow-lg"
            exit={{ opacity: 0, x: 24, transition: { duration: 0.22, ease: EXIT_EASE } }}
            initial={{ opacity: 0, x: 24 }}
            ref={panel}
            role="dialog"
            transition={{ duration: 0.38, ease: ENTER_EASE }}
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
              {dashboard.isError ? (
                <div className="mt-5">
                  <p className="text-sm text-warning" role="alert">The plan could not be loaded.</p>
                  <button
                    className="mt-3 rounded-full border border-edge px-3.5 py-1.5 text-sm text-fg-secondary disabled:opacity-60"
                    disabled={dashboard.isFetching}
                    onClick={() => void dashboard.refetch()}
                    type="button"
                  >
                    {dashboard.isFetching ? "Retrying…" : "Retry loading plan"}
                  </button>
                </div>
              ) : null}
              {plan === null ? (
                <p className="mt-5 text-sm text-fg-muted">This topic has no accepted plan yet.</p>
              ) : null}
              {plan === undefined || plan === null ? null : (
                <ul className="mt-4 divide-y divide-edge-faint">
                  {plan.items.map((item, index) => {
                    // This study's plan item is wayfinding, not the topic's next recommendation.
                    const isCurrent = item.id === topic.current_plan_item_id;
                    const studyId = item.study_id !== null && (item.has_canvas || item.state === "covered") ? item.study_id : null;
                    const starting = launching && launch.variables?.itemId === item.id;
                    return (
                      <li
                        className="motion-roll-in"
                        key={item.id}
                        style={{ animationDelay: `${index * ROW_STAGGER_MS}ms` }}
                      >
                        <button
                          className="group flex w-full items-center gap-3 py-3 text-left transition-colors disabled:cursor-default"
                          disabled={launching}
                          onClick={() => {
                            if (launchPending.current) return;
                            if (studyId === null) startLesson(item.id);
                            else navigate(`/studies/${studyId}`);
                          }}
                          type="button"
                        >
                          {/* Add the action verb without replacing the row's other accessible content. */}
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
          </motion.aside>
        </FlyoutLayer>
      ) : null}
    </AnimatePresence>
  );
}

// An exiting flyout stays mounted for its exit animation; inert stops it taking clicks or acting as a modal meanwhile.
function FlyoutLayer({ children }: { children: ReactNode }) {
  const present = useIsPresent();
  return (
    <div className="fixed inset-0 z-40" inert={!present}>
      {children}
    </div>
  );
}
