import { useRef } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { ChevronRight } from "lucide-react";

import { PlanStatusIcon } from "@/components/PlanStatusIcon";
import { Button } from "@/components/ui/button";
import { createTopicStudy, getTopic, isRetriableFailure, startTopicLesson } from "@/lib/api";
import { navigate } from "@/lib/navigation";

import type { TopicPlanItem, TopicStudy } from "@/features/study/types";

type TopicPageProps = {
  topicId: string;
};

export function TopicPage({ topicId }: TopicPageProps) {
  const topic = useQuery({
    queryKey: ["topic", topicId],
    queryFn: () => getTopic(topicId),
    retry: (count, error) => isRetriableFailure(error) && count < 3,
  });
  const launchPending = useRef(false);
  const launchRequest = useRef<{ itemId: string; requestId: string } | null>(null);
  const launchLesson = useMutation({
    mutationFn: ({ itemId, requestId }: { itemId: string; requestId: string }) =>
      startTopicLesson(topicId, itemId, requestId),
    onSuccess: (launch) => {
      launchRequest.current = null;
      navigate(launch.route);
    },
    onError: () => nameTitleForMorph(null),
    onSettled: () => { launchPending.current = false; },
  });
  const createStudy = useMutation({
    mutationFn: () => createTopicStudy(topicId, crypto.randomUUID()),
    onSuccess: (receipt) => navigate(receipt.route),
  });

  if (topic.isLoading) {
    return (
      <main aria-label="Topic" className="min-h-full min-w-0 px-8 py-10 text-fg">
        <div className="mx-auto w-full min-w-0 max-w-5xl wrap-anywhere">
          <div className="h-9 w-64 animate-pulse rounded-md bg-surface-2" />
          <div className="mt-3 h-4 w-96 max-w-full animate-pulse rounded bg-surface-2" />
          <div className="mt-8 grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-[5fr_3fr]">
            <SkeletonCard />
            <SkeletonCard />
          </div>
        </div>
      </main>
    );
  }
  if (topic.data === undefined) {
    return (
      <main aria-label="Topic" className="min-h-full min-w-0 px-8 py-10">
        <div className="mx-auto w-full min-w-0 max-w-5xl wrap-anywhere">
          <p className="text-sm text-warning" role="alert">This topic could not be loaded.</p>
          <button
            className="mt-3 rounded-full border border-edge px-3.5 py-1.5 text-sm text-fg-secondary disabled:opacity-60"
            disabled={topic.isFetching}
            onClick={() => void topic.refetch()}
            type="button"
          >
            {topic.isFetching ? "Retrying…" : "Retry loading topic"}
          </button>
        </div>
      </main>
    );
  }

  const data = topic.data;
  const plan = data.accepted_plan;
  const nextItem = plan?.items.find((item) => item.id === data.next_plan_item_id) ?? null;
  const covered = plan?.items.filter((item) => item.state === "covered").length ?? 0;
  const total = plan?.items.length ?? 0;
  // Success leaves this page, so a launch keeps its label until the page is gone.
  const launching = launchLesson.isPending || launchLesson.isSuccess;
  const creating = createStudy.isPending || createStudy.isSuccess;
  const launchingId = launching ? launchLesson.variables?.itemId : undefined;

  const continueLesson = (item: TopicPlanItem) => {
    if (launchPending.current) return;
    // Covered items open their existing study even when its canvas is empty.
    if (item.study_id !== null && (item.has_canvas || item.state === "covered")) {
      navigate(`/studies/${item.study_id}`);
      return;
    }
    launchPending.current = true;
    if (launchRequest.current?.itemId !== item.id) {
      launchRequest.current = { itemId: item.id, requestId: crypto.randomUUID() };
    }
    launchLesson.mutate(launchRequest.current);
  };

  return (
    <main aria-label="Topic" className="min-h-full min-w-0 px-8 py-10 text-fg">
      <div className="mx-auto w-full min-w-0 max-w-5xl wrap-anywhere">
        <header className="flex flex-col items-start gap-5 xl:flex-row xl:flex-nowrap xl:justify-between">
          <div className="min-w-0 flex-1">
            <h1 className="serif text-[2rem] leading-tight tracking-tight sm:text-[2.125rem]">
              {data.name}
            </h1>
            <p className="mt-2 line-clamp-2 max-w-2xl text-fg-secondary">{data.goal}</p>
          </div>
          <div className="flex max-w-full shrink-0 flex-wrap items-center gap-2">
            <button
              className="rounded-full border border-edge px-3.5 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface hover:text-fg disabled:cursor-not-allowed disabled:opacity-60"
              disabled={creating}
              onClick={() => createStudy.mutate()}
              type="button"
            >
              New study in this topic
            </button>
            {nextItem === null ? null : (
              <Button
                aria-label={`${launchingId === nextItem.id ? "Starting" : "Continue"}: ${nextItem.title}`}
                disabled={launching}
                onClick={() => continueLesson(nextItem)}
              >
                {launchingId === nextItem.id ? "Starting…" : `Continue: ${truncate(nextItem.title, 28)}`}
              </Button>
            )}
          </div>
        </header>
        {createStudy.isError ? (
          <p className="mt-3 text-sm text-warning" role="alert">
            The study could not be created. Try again.
          </p>
        ) : null}

        {plan === null ? null : (
          <div className="mt-8">
            <div className="h-1 w-full overflow-hidden rounded-full bg-surface-3">
              <div className="motion-fill h-full bg-fg" style={{ width: `${total === 0 ? 0 : (covered / total) * 100}%` }} />
            </div>
            <p className="mt-2 text-right text-[13px] text-fg-muted">
              {covered} of {total} covered
            </p>
          </div>
        )}

        <div className="mt-8 grid min-w-0 grid-cols-1 gap-4 xl:grid-cols-[5fr_3fr]">
          <section className="min-w-0 rounded-xl border border-edge-faint bg-surface p-5">
            {plan === null ? (
              <div>
                <p className="text-sm font-medium text-fg">No plan yet</p>
                <p className="mt-1 text-[13px] text-fg-muted">
                  Start a study to shape this topic&rsquo;s learning path.
                </p>
                <button
                  className="mt-4 rounded-full border border-edge px-3.5 py-1.5 text-sm text-fg-secondary transition-colors hover:bg-surface-2 hover:text-fg disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={creating}
                  onClick={() => createStudy.mutate()}
                  type="button"
                >
                  Start a study
                </button>
              </div>
            ) : (
              <>
                <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-fg-faint">Learning plan</p>
                <p className="mt-1 text-sm font-medium text-fg">{plan.title}</p>
                <p className="mt-1 line-clamp-2 text-[13px] text-fg-muted">{plan.overview}</p>
                <ul className="mt-4 divide-y divide-edge-faint">
                  {plan.items.map((item) => (
                    <PlanRow
                      isNext={item.id === nextItem?.id}
                      item={item}
                      key={item.id}
                      onOpen={() => continueLesson(item)}
                      disabled={launching}
                      starting={launchingId === item.id}
                    />
                  ))}
                </ul>
                {launchLesson.isError ? (
                  <p className="mt-3 text-sm text-warning" role="alert">
                    The lesson could not be started. Try again.
                  </p>
                ) : null}
              </>
            )}
          </section>

          <section className="min-w-0 rounded-xl border border-edge-faint bg-surface p-5">
            <div className="flex items-baseline justify-between">
              <p className="text-[11px] font-medium uppercase tracking-[0.14em] text-fg-faint">Studies</p>
              <span className="text-[13px] text-fg-muted">{data.studies.length}</span>
            </div>
            {data.studies.length === 0 ? (
              <p className="mt-3 text-[13px] text-fg-muted">No studies yet.</p>
            ) : (
              <ul className="mt-2 divide-y divide-edge-faint">
                {data.studies.map((study) => (
                  <StudyRow key={study.id} study={study} />
                ))}
              </ul>
            )}
          </section>
        </div>
      </div>
    </main>
  );
}

function PlanRow({
  item,
  isNext,
  starting,
  disabled,
  onOpen,
}: {
  item: TopicPlanItem;
  isNext: boolean;
  starting: boolean;
  disabled: boolean;
  onOpen: () => void;
}) {
  return (
    <li>
      <button
        className="group flex w-full items-center gap-3 py-3 text-left transition-colors"
        disabled={disabled}
        onClick={(event) => {
          nameTitleForMorph(event.currentTarget);
          onOpen();
        }}
        type="button"
      >
        {/* Preserve the row contents in its accessible name. */}
        <span className="sr-only">{item.study_id !== null && (item.has_canvas || item.state === "covered") ? "Open study" : "Start lesson"}</span>
        <PlanStatusIcon state={item.state} />
        <span className="min-w-0 flex-1">
          <span className="flex items-center gap-2">
            <span className="truncate text-sm text-fg" data-morph-title>
              {item.title}
            </span>
            {isNext ? (
              <span className="shrink-0 rounded-full bg-surface-2 px-1.5 py-0.5 text-[11px] text-fg-muted">Next</span>
            ) : null}
          </span>
          <span className="mt-0.5 block truncate text-[13px] text-fg-muted">
            {starting ? "Starting…" : item.objective}
          </span>
        </span>
        <ChevronRight
          aria-hidden="true"
          className="shrink-0 text-fg-faint opacity-0 transition-opacity group-hover:opacity-100"
          size={16}
        />
      </button>
    </li>
  );
}

function StudyRow({ study }: { study: TopicStudy }) {
  return (
    <li>
      <button
        className="group flex w-full items-center gap-3 rounded-md px-1 py-3 text-left transition-colors hover:bg-surface-2"
        onClick={(event) => {
          nameTitleForMorph(event.currentTarget);
          navigate(`/studies/${study.id}`);
        }}
        type="button"
      >
        <span className="sr-only">Open study</span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm text-fg" data-morph-title>
            {study.title}
          </span>
          <span className="mt-0.5 block text-xs text-fg-muted">
            Last active {new Date(study.last_activity_at).toLocaleDateString()}
          </span>
        </span>
        <ChevronRight
          aria-hidden="true"
          className="shrink-0 text-fg-faint opacity-0 transition-opacity group-hover:opacity-100"
          size={16}
        />
      </button>
    </li>
  );
}

// The clicked title becomes the study's breadcrumb title across the route change; names must stay unique.
function nameTitleForMorph(row: HTMLElement | null) {
  for (const title of document.querySelectorAll<HTMLElement>("[data-morph-title]")) {
    title.style.viewTransitionName = "";
  }
  const title = row?.querySelector<HTMLElement>("[data-morph-title]") ?? null;
  if (title !== null) {
    title.style.viewTransitionName = "study-title";
  }
}

function SkeletonCard() {
  return (
    <div className="min-w-0 rounded-xl border border-edge-faint bg-surface p-5">
      <div className="h-3 w-24 animate-pulse rounded bg-surface-2" />
      <div className="mt-4 space-y-3">
        {[0, 1, 2].map((row) => (
          <div className="h-10 animate-pulse rounded-md bg-surface-2" key={row} />
        ))}
      </div>
    </div>
  );
}

function truncate(value: string, max: number): string {
  return value.length > max ? `${value.slice(0, max - 1).trimEnd()}…` : value;
}
