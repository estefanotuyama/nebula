import { useState } from "react"
import { useNavigate, useLocation } from "react-router"

import { Button } from "@/components/ui/button"
import {
  LibraryBreadcrumb,
  type BreadcrumbSegment,
} from "@/features/library/LibraryBreadcrumb"
import { DeleteFolderDialog } from "@/features/library/DeleteFolderDialog"
import { DeleteStudyDialog } from "@/features/library/DeleteStudyDialog"
import { FolderCard } from "@/features/library/FolderCard"
import { NewFolderDialog } from "@/features/library/NewFolderDialog"
import { RenameFolderDialog } from "@/features/library/RenameFolderDialog"
import { RenameStudyDialog } from "@/features/library/RenameStudyDialog"
import { StudyCard } from "@/features/library/StudyCard"
import { useLibraryData } from "@/features/library/useLibraryData"

function SectionLabel({ children }: { children: React.ReactNode }) {
  return (
    <p className="mb-2.5 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
      {children}
    </p>
  )
}

function LoadingSkeleton() {
  return (
    <div className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-2.5">
      {Array.from({ length: 4 }).map((_, i) => (
        <div
          key={i}
          className="h-[110px] animate-pulse rounded-xl bg-surface"
        />
      ))}
    </div>
  )
}

function EmptyState() {
  return (
    <div className="py-15 text-center">
      <p className="text-sm text-text-muted">This folder is empty</p>
      <p className="mt-1 text-[13px] text-text-muted">
        Upload slides to create your first study
      </p>
    </div>
  )
}

export default function LibraryPage() {
  const navigate = useNavigate()
  const location = useLocation()

  // When navigating back from a study, restore the folder path the user was in.
  const initialPath: BreadcrumbSegment[] = (
    location.state as { folderPath?: BreadcrumbSegment[] } | null
  )?.folderPath ?? [{ id: null, name: "Library" }]

  const [path, setPath] = useState<BreadcrumbSegment[]>(initialPath)

  const [dialogOpen, setDialogOpen] = useState(false)
  const [renamingFolder, setRenamingFolder] = useState<{ id: string; name: string } | null>(null)
  const [deletingFolder, setDeletingFolder] = useState<{ id: string; name: string } | null>(null)
  const [renamingStudy, setRenamingStudy] = useState<{ id: string; title: string } | null>(null)
  const [deletingStudy, setDeletingStudy] = useState<{ id: string; title: string } | null>(null)
  const currentFolderId = path[path.length - 1].id
  const { folders, studies, isLoading, addFolder, updateFolder, removeFolder, updateStudy, removeStudy } =
    useLibraryData(currentFolderId)

  const hasFolders = folders.length > 0
  const hasStudies = studies.length > 0
  const isEmpty = !hasFolders && !hasStudies && !isLoading
  const showSectionLabels = hasFolders && hasStudies

  function navigateTo(folderId: string, folderName: string) {
    setPath((prev) => [...prev, { id: folderId, name: folderName }])
  }

  function navigateToPath(folderId: string | null) {
    setPath((prev) => {
      const idx = prev.findIndex((s) => s.id === folderId)
      return idx >= 0 ? prev.slice(0, idx + 1) : prev
    })
  }

  return (
    <div>
      {/* Header */}
      <div className="mb-7 flex items-center justify-between">
        <LibraryBreadcrumb segments={path} onNavigate={navigateToPath} />
        <div className="flex gap-2">
          <Button
            onClick={() => {
              const targetFolderId = currentFolderId ?? undefined
              navigate(targetFolderId ? `/upload?folder_id=${targetFolderId}` : "/upload")
            }}
          >
            New study
          </Button>
          <Button variant="outline" onClick={() => setDialogOpen(true)}>
            New folder
          </Button>
        </div>
      </div>

      {/* Loading */}
      {isLoading && <LoadingSkeleton />}

      {/* Folders */}
      {!isLoading && hasFolders && (
        <div className={hasStudies ? "mb-7" : ""}>
          {showSectionLabels && <SectionLabel>Folders</SectionLabel>}
          <div className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-2.5">
            {folders.map((f) => (
              <FolderCard
                key={f.id}
                id={f.id}
                name={f.name}
                itemCount={f.item_count}
                onClick={() => navigateTo(f.id, f.name)}
                onRename={(id, name) => setRenamingFolder({ id, name })}
                onDelete={(id, name) => setDeletingFolder({ id, name })}
              />
            ))}
          </div>
        </div>
      )}

      {/* Studies */}
      {!isLoading && hasStudies && (
        <div>
          {showSectionLabels && <SectionLabel>Studies</SectionLabel>}
          <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-2.5">
            {studies.map((s) => (
              <StudyCard
                key={s.id}
                id={s.id}
                title={s.title}
                summary={s.summary}
                totalSlides={s.total_slides}
                language={s.language}
                createdAt={s.created_at}
                onClick={() => navigate(`/study/${s.id}`, { state: { folderPath: path } })}
                onRename={(id, title) => setRenamingStudy({ id, title })}
                onDelete={(id, title) => setDeletingStudy({ id, title })}
              />
            ))}
          </div>
        </div>
      )}

      {/* Empty */}
      {isEmpty && <EmptyState />}

      <NewFolderDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        parentId={currentFolderId}
        onCreated={addFolder}
      />
      <RenameFolderDialog
        folder={renamingFolder}
        onOpenChange={(open) => { if (!open) setRenamingFolder(null) }}
        onRenamed={updateFolder}
      />
      <DeleteFolderDialog
        folder={deletingFolder}
        onOpenChange={(open) => { if (!open) setDeletingFolder(null) }}
        onDeleted={removeFolder}
      />
      <RenameStudyDialog
        study={renamingStudy}
        onOpenChange={(open) => { if (!open) setRenamingStudy(null) }}
        onRenamed={updateStudy}
      />
      <DeleteStudyDialog
        study={deletingStudy}
        onOpenChange={(open) => { if (!open) setDeletingStudy(null) }}
        onDeleted={removeStudy}
      />
    </div>
  )
}
