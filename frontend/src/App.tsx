import { useEffect, useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { HomePage } from "@/pages/HomePage";
import { StudyPage } from "@/pages/StudyPage";

function routeFor(pathname: string) {
  const match = pathname.match(/^\/studies\/([^/]+)$/);
  return match === null ? { name: "home" as const } : { name: "study" as const, studyId: match[1] };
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
      {route.name === "study" ? <StudyPage studyId={route.studyId} /> : <HomePage />}
    </QueryClientProvider>
  );
}
