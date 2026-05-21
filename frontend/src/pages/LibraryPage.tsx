import { useState } from "react"
import { useLocation, useNavigate } from "react-router"
import { Folder as FolderIcon, Plus, Search } from "lucide-react"

import { Eyebrow, GlassButton, LumDivider } from "@/components/atmosphere"
import { Sidebar } from "@/components/Sidebar"
import { sidebarWidth, useSidebarMode } from "@/components/sidebar-mode"
import { NewStudyDialog } from "@/components/new-study-dialog"
import { ContinueCard } from "@/features/library/ContinueCard"
import { DeleteFolderDialog } from "@/features/library/DeleteFolderDialog"
import { DeleteStudyDialog } from "@/features/library/DeleteStudyDialog"
import { FolderTile } from "@/features/library/FolderTile"
import {
    LibraryBreadcrumb,
    type BreadcrumbSegment,
} from "@/features/library/LibraryBreadcrumb"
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
                        className="h-[130px] animate-pulse rounded-xl"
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
    const [sidebarMode] = useSidebarMode()

    const initialPath: BreadcrumbSegment[] =
        (location.state as { folderPath?: BreadcrumbSegment[] } | null)
            ?.folderPath ?? [{ id: null, name: "Library" }]

    const [path, setPath] = useState<BreadcrumbSegment[]>(initialPath)
    const [newStudyOpen, setNewStudyOpen] = useState(false)
    const [newFolderOpen, setNewFolderOpen] = useState(false)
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
        <div
            className="grid h-dvh w-full [grid-template-columns:1fr] md:[grid-template-columns:var(--sidebar-w)_1fr]"
            style={{
                ["--sidebar-w" as string]: `${sidebarWidth(sidebarMode)}px`,
                transition: "grid-template-columns 280ms cubic-bezier(0.32, 0.72, 0, 1)",
            }}
        >
            <Sidebar
                active="library"
                onLibraryClick={() => {
                    if (path.length > 1) navigateToPath(null)
                }}
            />

            <main className="overflow-y-auto px-6 pt-16 pb-20 md:px-16 md:pt-14">
                <div className="flex items-center justify-between">
                    <div>
                        <LibraryBreadcrumb
                            segments={path}
                            onNavigate={navigateToPath}
                        />
                        {isRoot && <Eyebrow>{formatToday()}</Eyebrow>}
                    </div>
                    <button
                        type="button"
                        title="Search (coming soon)"
                        disabled
                        className="flex size-[30px] items-center justify-center rounded-lg text-fg-muted opacity-60"
                        aria-label="Search"
                    >
                        <Search className="size-[15px]" strokeWidth={1.75} />
                    </button>
                </div>

                {isRoot ? (
                    <>
                        <h1
                            className="serif mt-3.5 text-fg"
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
                            className="mt-4 text-fg-muted"
                            style={{
                                fontSize: 14,
                                lineHeight: 1.55,
                                maxWidth: 540,
                            }}
                        >
                            Pick up where you left off, or start something new.
                        </p>
                    </>
                ) : (
                    <h1
                        className="serif serif-nums mt-3 text-fg"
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

                <div className="mt-8 flex gap-2.5">
                    <GlassButton primary onClick={() => setNewStudyOpen(true)}>
                        <Plus className="size-3" strokeWidth={2.5} />
                        New study
                    </GlassButton>
                    <GlassButton onClick={() => setNewFolderOpen(true)}>
                        <FolderIcon className="size-3" strokeWidth={1.75} />
                        New folder
                    </GlassButton>
                </div>

                {isRoot && <ContinueCard />}

                {isLoading && (
                    <div className="mt-12">
                        <LoadingShimmer />
                    </div>
                )}

                {!isLoading && hasStudies && (
                    <>
                        <LumDivider strength="faint" className="mt-12 mb-7" />
                        <div className="mb-[18px] flex items-baseline gap-3.5">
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
                        <div className="flex flex-col gap-1.5">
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
                        <LumDivider strength="faint" className="mt-12 mb-7" />
                        <div className="mb-[22px] flex items-baseline gap-3.5">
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
                        <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
                            {folders.map((f) => (
                                <FolderTile
                                    key={f.id}
                                    id={f.id}
                                    name={f.name}
                                    studyCount={f.study_count}
                                    subfolderCount={f.subfolder_count}
                                    updatedAt={f.updated_at}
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

            <NewStudyDialog
                open={newStudyOpen}
                onOpenChange={setNewStudyOpen}
                folderId={currentFolderId}
                folderPath={path}
            />
            <NewFolderDialog
                open={newFolderOpen}
                onOpenChange={setNewFolderOpen}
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
