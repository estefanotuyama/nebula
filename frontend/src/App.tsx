import { useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { MotionConfig } from "framer-motion";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { AppShell, type AppRoute } from "@/components/AppShell";
import { getStudyRestore } from "@/lib/api";
import { HomePage } from "@/pages/HomePage";
import { StudyPage } from "@/pages/StudyPage";
import { TopicPage } from "@/pages/TopicPage";

function routeFor(pathname: string): AppRoute {
  const study = pathname.match(/^\/studies\/([^/]+)$/);
  if (study !== null) {
    return { name: "study", studyId: study[1] };
  }
  const topic = pathname.match(/^\/topics\/([^/]+)$/);
  return topic === null
    ? { name: "home" }
    : { name: "topic", topicId: topic[1] };
}

const PREFETCH_CAP_MS = 350;

function hasBootstrap(state: unknown): boolean {
  return typeof state === "object" && state !== null && "bootstrap" in state;
}

export default function App() {
  const [queryClient] = useState(() => new QueryClient());
  const [route, setRoute] = useState(() => routeFor(window.location.pathname));

  useEffect(() => {
    let latest = 0;
    const updateRoute = async () => {
      const token = ++latest;
      const next = routeFor(window.location.pathname);
      // Elements that persist across routes share view-transition names and morph (globals.css).
      if (
        typeof document.startViewTransition !== "function" ||
        document.visibilityState !== "visible" ||
        window.matchMedia("(prefers-reduced-motion: reduce)").matches
      ) {
        setRoute(next);
        return;
      }
      // A study that still has to load would morph into its skeleton, so give its restore a moment.
      if (next.name === "study" && !hasBootstrap(window.history.state)) {
        await Promise.race([
          queryClient
            .ensureQueryData({ queryKey: ["study", next.studyId], queryFn: () => getStudyRestore(next.studyId) })
            .catch(() => undefined),
          new Promise((resolve) => window.setTimeout(resolve, PREFETCH_CAP_MS)),
        ]);
        if (token !== latest) {
          return;
        }
      }
      // An aborted transition still applies the route; only the morph is lost.
      document
        .startViewTransition(() => flushSync(() => setRoute(next)))
        .ready.catch(() => undefined);
    };
    const onPopState = () => void updateRoute();
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [queryClient]);

  return (
    <QueryClientProvider client={queryClient}>
      <MotionConfig reducedMotion="user">
        <AppShell route={route}>
          {route.name === "study" ? (
            <StudyPage key={route.studyId} studyId={route.studyId} />
          ) : null}
          {route.name === "topic" ? (
            <TopicPage topicId={route.topicId} />
          ) : null}
          {route.name === "home" ? <HomePage /> : null}
        </AppShell>
      </MotionConfig>
    </QueryClientProvider>
  );
}
