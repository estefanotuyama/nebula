import { createBrowserRouter, Navigate, RouterProvider } from "react-router"
import AppLayout from "@/components/layout/AppLayout"
import LibraryPage from "@/pages/LibraryPage"
import LearnTopicPage from "@/pages/LearnTopicPage"
import SettingsPage from "@/pages/SettingsPage"
import StudyPage from "@/pages/StudyPage"
import UploadPage from "@/pages/UploadPage"

const router = createBrowserRouter([
  {
    path: "/",
    element: <AppLayout />,
    children: [
      { index: true, element: <Navigate to="/library" replace /> },
      { path: "library", element: <LibraryPage /> },
      { path: "upload", element: <UploadPage /> },
      { path: "learn", element: <LearnTopicPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "study/:id", element: <StudyPage /> },
    ],
  },
])

export default function App() {
  return <RouterProvider router={router} />
}
