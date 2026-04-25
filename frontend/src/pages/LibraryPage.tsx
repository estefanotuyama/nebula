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

// v2: section labels become small all-caps eyebrows that sit above
// generous gaps between the folders grid and the studies list. They no
// longer compete with the page H1 for hierarchy.
function SectionLabel({
  children,
  count,
}: {
  children: React.ReactNode
  count?: number
}) {
  return (
    <div className="mb-3 flex items-baseline gap-2">
      <p className="text-[10.5px] font-semibold uppercase tracking-[0.16em] text-text-muted">
        {children}
      </p>
      {count !== undefined && (
        <span className="font-sans text-[10.5px] text-text-muted/70">
          {count}
        </span>
      )}
      <div className="ml-1 flex-1 border-t border-dashed border-border" />
    </div>
  )
}

function LoadingSkeleton() {
  return (
    <div className="space-y-7">
      <div className="grid grid-cols-[repeat(auto-fill,minmax(180px,1fr))] gap-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <div
            key={i}
            className="h-[124px] animate-pulse rounded-xl bg-surface"
          />
        ))}
      </div>
      <div className="space-y-2">
        {Array.from({ length: 3 }).map((_, i) => (
          <div
            key={i}
            className="h-[72px] animate-pulse rounded-xl bg-surface"
          />
        ))}
      </div>
    </div>
  )
}

// v2: empty states are now a quiet editorial moment instead of a flat
// muted line. Centered, generous padding, and a serif heading echoing the
// rest of the editorial system.
function EmptyState() {
  return (
    <div className="rounded-2xl border border-dashed border-border px-6 py-20 text-center">
      <p className="font-editorial text-[22px] font-medium text-foreground">
        Nothing here yet
      </p>
      <p className="mx-auto mt-2 max-w-sm text-[13.5px] leading-relaxed text-text-muted">
        Upload a slide deck or PDF to generate your first study, or create a
        folder to organize what's coming.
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
    // v2: Library now runs to 1080 (was 720) so we can show a folder grid
    // and a studies list comfortably without forcing each study into a
    // narrow tile.
    <div className="mx-auto w-full max-w-[1080px] px-8 py-10">
      {/* Header */}
      <div className="mb-9 flex items-end justify-between gap-6">
        <LibraryBreadcrumb segments={path} onNavigate={navigateToPath} />
        <div className="flex shrink-0 gap-2">
          <Button
            onClick={() => {
              const targetFolderId = currentFolderId ?? undefined
              navigate(targetFolderId ? `/upload?folder_id=${targetFolderId}` : "/upload", {
                state: { folderPath: path },
              })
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

      {/* Folders — grid of tinted cards. Slightly larger min cell so the
          editorial title type has room without truncating common names. */}
      {!isLoading && hasFolders && (
        <div className={hasStudies ? "mb-10" : ""}>
          {showSectionLabels && (
            <SectionLabel count={folders.length}>Folders</SectionLabel>
          )}
          <div className="grid grid-cols-[repeat(auto-fill,minmax(180px,1fr))] gap-3">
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

      {/* Studies — vertical list of full-width rows. */}
      {!isLoading && hasStudies && (
        <div>
          {showSectionLabels && (
            <SectionLabel count={studies.length}>Studies</SectionLabel>
          )}
          <div className="flex flex-col gap-2">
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
