import { useState } from "react"
import { useLocation, useNavigate } from "react-router"

import { Eyebrow, LumDivider } from "@/components/atmosphere"
import { Button } from "@/components/ui/button"
import { DeleteFolderDialog } from "@/features/library/DeleteFolderDialog"
import { DeleteStudyDialog } from "@/features/library/DeleteStudyDialog"
import { FolderTile } from "@/features/library/FolderTile"
import {
    LibraryBreadcrumb,
    type BreadcrumbSegment,
} from "@/features/library/LibraryBreadcrumb"
import { LibraryNav } from "@/features/library/LibraryNav"
import { LibraryTutorRail } from "@/features/library/LibraryTutorRail"
import { NewFolderDialog } from "@/features/library/NewFolderDialog"
import { RenameFolderDialog } from "@/features/library/RenameFolderDialog"
import { RenameStudyDialog } from "@/features/library/RenameStudyDialog"
import { StudyRow } from "@/features/library/StudyRow"
import { useLibraryData } from "@/features/library/useLibraryData"

const WEEKDAYS = [
    "Sunday",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
]

const MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]

function formatToday(): string {
    const d = new Date()
    return `${WEEKDAYS[d.getDay()]}, ${d.getDate()} ${MONTHS[d.getMonth()]}`
}

function LoadingShimmer() {
    return (
        <div className="space-y-10">
            <div
                className="h-[60px] animate-pulse rounded-lg"
                style={{ background: "rgba(255, 255, 255, 0.03)" }}
            />
            <div className="grid grid-cols-3 gap-4">
                {Array.from({ length: 3 }).map((_, i) => (
                    <div
                        key={i}
                        className="h-[150px] animate-pulse rounded-xl"
                        style={{ background: "rgba(255, 255, 255, 0.03)" }}
                    />
                ))}
            </div>
        </div>
    )
}

function EmptyState() {
    return (
        <div
            className="rounded-xl px-6 py-20 text-center"
            style={{
                boxShadow: "inset 0 0 0 1px var(--edge-faint)",
            }}
        >
            <p
                className="serif italic text-fg-muted"
                style={{ fontSize: 22 }}
            >
                Nothing here yet.
            </p>
            <p
                className="mx-auto mt-2 max-w-sm text-fg-muted"
                style={{ fontSize: 13.5, lineHeight: 1.6 }}
            >
                Upload a slide deck or PDF to generate your first study, or
                create a folder to organize what's coming.
            </p>
        </div>
    )
}

export default function LibraryPage() {
    const navigate = useNavigate()
    const location = useLocation()

    const initialPath: BreadcrumbSegment[] =
        (location.state as { folderPath?: BreadcrumbSegment[] } | null)
            ?.folderPath ?? [{ id: null, name: "Library" }]

    const [path, setPath] = useState<BreadcrumbSegment[]>(initialPath)
    const [dialogOpen, setDialogOpen] = useState(false)
    const [renamingFolder, setRenamingFolder] = useState<{
        id: string
        name: string
    } | null>(null)
    const [deletingFolder, setDeletingFolder] = useState<{
        id: string
        name: string
    } | null>(null)
    const [renamingStudy, setRenamingStudy] = useState<{
        id: string
        title: string
    } | null>(null)
    const [deletingStudy, setDeletingStudy] = useState<{
        id: string
        title: string
    } | null>(null)

    const currentFolderId = path[path.length - 1].id
    const isRoot = currentFolderId === null
    const currentFolderName = path[path.length - 1].name

    const {
        folders,
        studies,
        isLoading,
        addFolder,
        updateFolder,
        removeFolder,
        updateStudy,
        removeStudy,
    } = useLibraryData(currentFolderId)

    const hasFolders = folders.length > 0
    const hasStudies = studies.length > 0
    const isEmpty = !hasFolders && !hasStudies && !isLoading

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
        <div className="grid h-dvh w-full grid-cols-[200px_1fr_280px]">
            <LibraryNav
                activeRoute="library"
                onLibraryClick={() => {
                    if (path.length > 1) {
                        navigateToPath(null)
                    }
                }}
            />

            <main className="overflow-y-auto px-16 pt-14 pb-20">
                <LibraryBreadcrumb segments={path} onNavigate={navigateToPath} />
                {!isRoot ? null : <Eyebrow>{formatToday()}</Eyebrow>}

                {isRoot ? (
                    <>
                        <h1
                            className="serif mt-4 text-fg"
                            style={{
                                fontSize: 56,
                                lineHeight: 1.04,
                                fontWeight: 400,
                                letterSpacing: "-0.028em",
                            }}
                        >
                            Welcome back,{" "}
                            <em
                                className="italic text-fg-secondary"
                                style={{ fontStyle: "italic" }}
                            >
                                Estéfano.
                            </em>
                        </h1>
                        <p
                            className="serif mt-5 italic text-fg-secondary"
                            style={{
                                fontSize: 18,
                                lineHeight: 1.55,
                                maxWidth: 540,
                            }}
                        >
                            Pick up where you left off, or start something new.
                        </p>
                    </>
                ) : (
                    <h1
                        className="serif mt-3 text-fg"
                        style={{
                            fontSize: 44,
                            lineHeight: 1.1,
                            fontWeight: 400,
                            letterSpacing: "-0.025em",
                        }}
                    >
                        {currentFolderName}
                    </h1>
                )}

                <div className="mt-9 flex gap-2.5">
                    <Button
                        onClick={() => {
                            const targetFolderId = currentFolderId ?? undefined
                            navigate(
                                targetFolderId
                                    ? `/upload?folder_id=${targetFolderId}`
                                    : "/upload",
                                { state: { folderPath: path } },
                            )
                        }}
                    >
                        New study
                    </Button>
                    <Button variant="outline" onClick={() => setDialogOpen(true)}>
                        New folder
                    </Button>
                </div>

                {isLoading && (
                    <div className="mt-12">
                        <LoadingShimmer />
                    </div>
                )}

                {!isLoading && hasStudies && (
                    <>
                        <LumDivider
                            strength="faint"
                            className="mt-12 mb-7"
                        />
                        <div className="mb-4 flex items-baseline gap-3.5">
                            <h2
                                className="serif text-fg"
                                style={{
                                    margin: 0,
                                    fontSize: 24,
                                    fontWeight: 400,
                                    letterSpacing: "-0.015em",
                                }}
                            >
                                {isRoot ? "Recently studied" : "Studies"}
                            </h2>
                            <Eyebrow as="span">
                                · {String(studies.length).padStart(2, "0")}
                            </Eyebrow>
                        </div>
                        <div className="flex flex-col">
                            {studies.map((s) => (
                                <StudyRow
                                    key={s.id}
                                    id={s.id}
                                    title={s.title}
                                    summary={s.summary}
                                    totalSlides={s.total_slides}
                                    language={s.language}
                                    createdAt={s.created_at}
                                    onClick={() =>
                                        navigate(`/study/${s.id}`, {
                                            state: { folderPath: path },
                                        })
                                    }
                                    onRename={(id, title) =>
                                        setRenamingStudy({ id, title })
                                    }
                                    onDelete={(id, title) =>
                                        setDeletingStudy({ id, title })
                                    }
                                />
                            ))}
                        </div>
                    </>
                )}

                {!isLoading && hasFolders && (
                    <>
                        <LumDivider
                            strength="faint"
                            className="mt-14 mb-7"
                        />
                        <div className="mb-5 flex items-baseline gap-3.5">
                            <h2
                                className="serif text-fg"
                                style={{
                                    margin: 0,
                                    fontSize: 24,
                                    fontWeight: 400,
                                    letterSpacing: "-0.015em",
                                }}
                            >
                                Folders
                            </h2>
                            <Eyebrow as="span">
                                · {String(folders.length).padStart(2, "0")}
                            </Eyebrow>
                        </div>
                        <div className="grid grid-cols-3 gap-4">
                            {folders.map((f) => (
                                <FolderTile
                                    key={f.id}
                                    id={f.id}
                                    name={f.name}
                                    itemCount={f.item_count}
                                    onClick={() => navigateTo(f.id, f.name)}
                                    onRename={(id, name) =>
                                        setRenamingFolder({ id, name })
                                    }
                                    onDelete={(id, name) =>
                                        setDeletingFolder({ id, name })
                                    }
                                />
                            ))}
                        </div>
                    </>
                )}

                {isEmpty && (
                    <div className="mt-12">
                        <EmptyState />
                    </div>
                )}
            </main>

            <LibraryTutorRail />

            <NewFolderDialog
                open={dialogOpen}
                onOpenChange={setDialogOpen}
                parentId={currentFolderId}
                onCreated={addFolder}
            />
            <RenameFolderDialog
                folder={renamingFolder}
                onOpenChange={(open) => {
                    if (!open) setRenamingFolder(null)
                }}
                onRenamed={updateFolder}
            />
            <DeleteFolderDialog
                folder={deletingFolder}
                onOpenChange={(open) => {
                    if (!open) setDeletingFolder(null)
                }}
                onDeleted={removeFolder}
            />
            <RenameStudyDialog
                study={renamingStudy}
                onOpenChange={(open) => {
                    if (!open) setRenamingStudy(null)
                }}
                onRenamed={updateStudy}
            />
            <DeleteStudyDialog
                study={deletingStudy}
                onOpenChange={(open) => {
                    if (!open) setDeletingStudy(null)
                }}
                onDeleted={removeStudy}
            />
        </div>
    )
}
