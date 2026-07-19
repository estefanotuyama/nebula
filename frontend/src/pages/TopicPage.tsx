import { useMutation, useQuery } from "@tanstack/react-query";

import { createTopicStudy, getTopic, startTopicLesson } from "@/lib/api";
import { navigate } from "@/lib/navigation";

type TopicPageProps = {
  topicId: string;
};

export function TopicPage({ topicId }: TopicPageProps) {
  const topic = useQuery({ queryKey: ["topic", topicId], queryFn: () => getTopic(topicId) });
  const launchLesson = useMutation({
    mutationFn: (planItemId: string | null) => startTopicLesson(topicId, planItemId, crypto.randomUUID()),
    onSuccess: (launch) => navigate(launch.route),
  });
  const createStudy = useMutation({
    mutationFn: () => createTopicStudy(topicId, crypto.randomUUID()),
    onSuccess: (receipt) => navigate(receipt.route),
  });

  if (topic.isLoading) {
    return <main aria-label="Topic" className="min-h-dvh bg-bg px-6 py-12 text-fg-muted">Loading topic…</main>;
  }
  if (topic.isError || topic.data === undefined) {
    return <main aria-label="Topic" className="min-h-dvh bg-bg px-6 py-12 text-warning">Topic unavailable.</main>;
  }

  const plan = topic.data.accepted_plan;
  const nextItem = plan?.items.find((item) => item.id === topic.data.next_plan_item_id) ?? null;
  const openItem = (planItemId: string, studyId: string | null) => {
    if (studyId !== null) {
      navigate(`/studies/${studyId}`);
      return;
    }
    launchLesson.mutate(planItemId);
  };

  return (
    <main aria-label="Topic" className="min-h-dvh bg-bg px-6 py-12 text-fg">
      <section className="mx-auto max-w-4xl">
        <button className="text-sm font-medium text-brand hover:text-brand-strong" onClick={() => navigate("/")} type="button">
          Home
        </button>
        <div className="mt-5 flex flex-wrap items-start justify-between gap-5">
          <div>
            <p className="text-xs font-medium uppercase tracking-[0.18em] text-brand">Topic</p>
            <h1 className="mt-2 font-heading text-5xl tracking-tight">{topic.data.name}</h1>
            <p className="mt-3 max-w-2xl text-fg-secondary">{topic.data.goal}</p>
          </div>
          <button
            className="rounded-md border border-edge bg-surface px-4 py-2 text-sm font-medium text-fg hover:bg-surface-2 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={createStudy.isPending}
            onClick={() => createStudy.mutate()}
            type="button"
          >
            {createStudy.isPending ? "Creating…" : "+ New study"}
          </button>
        </div>
        {createStudy.isError ? <p className="mt-3 text-sm text-warning" role="alert">Couldn’t create the study. Please try again.</p> : null}
        {plan === null ? (
          <section className="mt-10 rounded-lg bg-surface px-5 py-5">
            <h2 className="font-heading text-2xl">No plan yet</h2>
            <p className="mt-2 text-fg-secondary">Start a Study to shape this Topic’s learning path.</p>
          </section>
        ) : (
          <section className="mt-10 rounded-lg bg-surface px-5 py-5">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-brand">Learning plan</p>
                <h2 className="mt-1 font-heading text-3xl">{plan.title}</h2>
                <p className="mt-2 max-w-2xl text-fg-secondary">{plan.overview}</p>
              </div>
              {nextItem === null ? null : (
                <button
                  className="rounded-md bg-brand px-4 py-2 text-sm font-medium text-bg-deep disabled:cursor-not-allowed disabled:opacity-60"
                  disabled={launchLesson.isPending}
                  onClick={() => openItem(nextItem.id, nextItem.study_id)}
                  type="button"
                >
                  {launchLesson.isPending ? "Starting…" : `Continue: ${nextItem.title}`}
                </button>
              )}
            </div>
            {launchLesson.isError ? <p className="mt-3 text-sm text-warning" role="alert">Couldn’t start the lesson. Please try again.</p> : null}
            <ol className="mt-7 space-y-3">
              {plan.items.map((item) => (
                <li className="rounded-md bg-bg px-4 py-4" key={item.id}>
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="font-medium text-fg">{item.title}</p>
                      <p className="mt-1 text-sm text-fg-secondary">{item.objective}</p>
                    </div>
                    <span className="text-sm text-fg-muted">{stateLabel(item.state, item.id === nextItem?.id)}</span>
                  </div>
                  <button
                    className="mt-3 text-sm font-medium text-brand hover:text-brand-strong"
                    disabled={launchLesson.isPending}
                    onClick={() => openItem(item.id, item.study_id)}
                    type="button"
                  >
                    {item.study_id === null ? "Start this lesson" : "Open study"}
                  </button>
                </li>
              ))}
            </ol>
          </section>
        )}
        <section className="mt-10">
          <h2 className="font-heading text-2xl">Studies</h2>
          {topic.data.studies.length === 0 ? <p className="mt-3 text-fg-muted">No Studies yet.</p> : null}
          <ul className="mt-3 space-y-2">
            {topic.data.studies.map((study) => (
              <li key={study.id}>
                <button
                  className="w-full rounded-md bg-surface px-4 py-3 text-left hover:bg-surface-2"
                  onClick={() => navigate(`/studies/${study.id}`)}
                  type="button"
                >
                  <p>{study.title}</p>
                  <p className="mt-1 text-sm text-fg-muted">Last active {new Date(study.last_activity_at).toLocaleDateString()}</p>
                </button>
              </li>
            ))}
          </ul>
        </section>
      </section>
    </main>
  );
}

function stateLabel(state: "not_started" | "in_progress" | "covered", isNext: boolean): string {
  if (state === "covered") {
    return "Covered";
  }
  if (state === "in_progress") {
    return "In progress";
  }
  return isNext ? "Next" : "Not started";
}
