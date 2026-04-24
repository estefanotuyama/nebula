import { useEffect, useState } from "react"

import { apiFetch, type FolderResponse, type StudyListItem } from "@/lib/api"

interface LibraryData {
  folders: FolderResponse[]
  studies: StudyListItem[]
  isLoading: boolean
  error: Error | null
  addFolder: (folder: FolderResponse) => void
  updateFolder: (id: string, newName: string) => void
  removeFolder: (id: string) => void
  updateStudy: (id: string, newTitle: string) => void
  removeStudy: (id: string) => void
}

export function useLibraryData(folderId: string | null): LibraryData {
  const [folders, setFolders] = useState<FolderResponse[]>([])
  const [studies, setStudies] = useState<StudyListItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<Error | null>(null)

  useEffect(() => {
    setFolders([])
    setStudies([])
    setIsLoading(true)
    setError(null)

    const controller = new AbortController()

    async function fetchData() {
      try {
        const foldersPath =
          folderId === null ? "/folders" : `/folders?parent_id=${folderId}`

        if (folderId === null) {
          const folders = await apiFetch<FolderResponse[]>(foldersPath, {
            signal: controller.signal,
          })
          setFolders(folders)
        } else {
          const [folders, studies] = await Promise.all([
            apiFetch<FolderResponse[]>(foldersPath, {
              signal: controller.signal,
            }),
            apiFetch<StudyListItem[]>(`/studies?folder_id=${folderId}`, {
              signal: controller.signal,
            }),
          ])
          setFolders(folders)
          setStudies(studies)
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err : new Error(String(err)))
        }
      } finally {
        if (!controller.signal.aborted) {
          setIsLoading(false)
        }
      }
    }

    fetchData()

    return () => controller.abort()
  }, [folderId])

  function addFolder(folder: FolderResponse) {
    setFolders((prev) => [...prev, folder])
  }

  function updateFolder(id: string, newName: string) {
    setFolders((prev) =>
      prev.map((f) => (f.id === id ? { ...f, name: newName } : f)),
    )
  }

  function removeFolder(id: string) {
    setFolders((prev) => prev.filter((f) => f.id !== id))
  }

  function updateStudy(id: string, newTitle: string) {
    setStudies((prev) =>
      prev.map((s) => (s.id === id ? { ...s, title: newTitle } : s)),
    )
  }

  function removeStudy(id: string) {
    setStudies((prev) => prev.filter((s) => s.id !== id))
  }

  return { folders, studies, isLoading, error, addFolder, updateFolder, removeFolder, updateStudy, removeStudy }
}
