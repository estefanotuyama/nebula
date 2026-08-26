import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { AppShell, type AppRoute } from "@/components/AppShell";
import { HomePage } from "@/pages/HomePage";
import { StudyPage } from "@/pages/StudyPage";
import { TopicPage } from "@/pages/TopicPage";

function routeFor(pathname: string): AppRoute {
  const study = pathname.match(/^\/studies\/([^/]+)$/);
  if (study !== null) {
    return { name: "study", studyId: study[1] };
  }
  const topic = pathname.match(/^\/topics\/([^/]+)$/);
  return topic === null ? { name: "home" } : { name: "topic", topicId: topic[1] };
}

export default function App() {
  const [queryClient] = useState(() => new QueryClient());
  const [route, setRoute] = useState(() => routeFor(window.location.pathname));

  useEffect(() => {
    const updateRoute = () => setRoute(routeFor(window.location.pathname));
    window.addEventListener("popstate", updateRoute);
    return () => window.removeEventListener("popstate", updateRoute);
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <AppShell route={route}>
        {route.name === "study" ? <StudyPage key={route.studyId} studyId={route.studyId} /> : null}
        {route.name === "topic" ? <TopicPage topicId={route.topicId} /> : null}
        {route.name === "home" ? <HomePage /> : null}
      </AppShell>
    </QueryClientProvider>
  );
}
