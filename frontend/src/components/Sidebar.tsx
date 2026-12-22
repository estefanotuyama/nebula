import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { motion } from "framer-motion";
import { Check, PanelLeft, Pencil, Plus, Search, Trash2, X } from "lucide-react";

import { NebulaMark } from "@/components/NebulaMark";
import type { LibraryResponse } from "@/features/study/types";
import { navigate } from "@/lib/navigation";

export const NEW_STUDY_EVENT = "nebula:new-study";
const HIGHLIGHT_MS = 1800;

// Must match the backend StudyTitle constraint.
const STUDY_TITLE_MAX = 120;

export type DeleteTarget = { kind: "study" | "topic"; id: string; label: string };

type SidebarProps = {
  library: LibraryResponse | undefined;
  activeStudyId: string | null;
  activeTopicId: string | null;
  onCollapse: () => void;
  onDelete: (target: DeleteTarget) => Promise<void>;
  onRenameStudy: (studyId: string, title: string) => Promise<void>;
  onNavigate?: () => void;
};

export function Sidebar({
  library,
  activeStudyId,
  activeTopicId,
  onCollapse,
  onDelete,
  onRenameStudy,
  onNavigate,
}: SidebarProps) {
  const [query, setQuery] = useState("");
  const [renameError, setRenameError] = useState<string | null>(null);
  const newStudyRef = useRef<HTMLButtonElement>(null);
  // Studies present when the library first loads are not new; later arrivals get a brief highlight.
  const knownStudyIds = useRef<Set<string> | null>(null);
  if (knownStudyIds.current === null && library !== undefined) {
    knownStudyIds.current = new Set(library.studies.map((study) => study.id));
  }
  // Once a new row has had its highlight, it is known, so a later remount (search) does not replay it.
  useEffect(() => {
    if (library === undefined) {
      return;
    }
    const timer = window.setTimeout(() => {
      for (const study of library.studies) {
        knownStudyIds.current?.add(study.id);
      }
    }, HIGHLIGHT_MS);
    return () => window.clearTimeout(timer);
  }, [library]);
  const go = (to: string) => {
    navigate(to);
    onNavigate?.();
  };
  const startNewStudy = () => {
    const onHome = window.location.pathname === "/";
    // A mounting Home reads the request from history state; a mounted one hears the event.
    navigate("/", { focusComposer: true });
    if (onHome) {
      window.dispatchEvent(new CustomEvent(NEW_STUDY_EVENT));
    }
    onNavigate?.();
  };

  const rename = async (studyId: string, title: string) => {
    setRenameError(null);
    try {
      await onRenameStudy(studyId, title);
    } catch {
      setRenameError("That study could not be renamed. Try again.");
    }
  };

  const remove = async (target: DeleteTarget) => {
    await onDelete(target);
    newStudyRef.current?.focus();
  };

  // Search covers the full library while resting navigation stays bounded.
  const allStudies = [...(library?.studies ?? [])].sort((left, right) =>
    left.last_activity_at < right.last_activity_at ? 1 : -1,
  );
  const needle = query.trim().toLowerCase();
  const studies =
    needle === ""
      ? allStudies.slice(0, 12)
      : allStudies.filter((study) => study.title.toLowerCase().includes(needle));
  const allTopics = library?.topics ?? [];
  const topics =
    needle === ""
      ? allTopics
      : allTopics.filter(
          (topic) =>
            topic.name.toLowerCase().includes(needle) ||
            topic.goal.toLowerCase().includes(needle),
        );

  return (
    <nav aria-label="Library" className="flex h-full w-60 shrink-0 flex-col bg-bg-elev p-3 [view-transition-name:sidebar]">
      <div className="flex items-center justify-between">
        <button
          className="serif flex items-center gap-2 px-1 text-[1.1875rem] tracking-tight text-fg"
          onClick={() => go("/")}
          type="button"
        >
          <NebulaMark size={18} />
          Nebula
        </button>
        <button
          aria-label="Collapse sidebar"
          className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
          onClick={onCollapse}
          type="button"
        >
          <PanelLeft aria-hidden="true" size={16} />
        </button>
      </div>

      <button
        className="mt-3 flex items-center gap-2 rounded-md px-2 py-1.5 text-sm font-medium text-fg transition-colors hover:bg-surface-2"
        onClick={startNewStudy}
        ref={newStudyRef}
        type="button"
      >
        <Plus aria-hidden="true" size={16} />
        New study
      </button>

      {allStudies.length + allTopics.length < 2 ? null : (
        <div className="relative mt-3">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute left-2 top-1/2 -translate-y-1/2 text-fg-muted"
            size={14}
          />
          <input
            aria-label="Search the library"
            className="w-full rounded-[9px] border border-edge bg-transparent py-1.5 pl-7 pr-2 text-[13px] text-fg outline-none placeholder:text-fg-muted focus-visible:ring-1 focus-visible:ring-ring"
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search"
            type="text"
            value={query}
          />
        </div>
      )}

      <div className="mt-5 min-h-0 flex-1 space-y-5 overflow-y-auto">
        {allTopics.length === 0 ? null : (
          <section>
            <SectionLabel>Topics</SectionLabel>
            {topics.length === 0 ? (
              <p className="mt-2 px-2 text-xs text-fg-faint">No topics match that search</p>
            ) : (
              <ul className="mt-1 space-y-0.5">
                {topics.map((topic) => (
                  <SidebarRow
                    active={topic.id === activeTopicId}
                    deleteLabel={`Delete topic ${topic.name}`}
                    key={topic.id}
                    label={topic.name}
                    onDelete={() => remove({ kind: "topic", id: topic.id, label: topic.name })}
                    onOpen={() => go(`/topics/${topic.id}`)}
                  />
                ))}
              </ul>
            )}
          </section>
        )}

        <section>
          <SectionLabel>Recents</SectionLabel>
          {library === undefined ? (
            <LibraryLoading />
          ) : studies.length === 0 ? (
            <p className="mt-2 px-2 text-xs text-fg-faint">
              {allStudies.length === 0 ? "Your studies will appear here" : "No studies match that search"}
            </p>
          ) : (
            <ul className="mt-1 space-y-0.5">
              {studies.map((study) => (
                <SidebarRow
                  active={study.id === activeStudyId}
                  deleteLabel={`Delete study ${study.title}`}
                  fresh={knownStudyIds.current?.has(study.id) === false}
                  key={study.id}
                  label={study.title}
                  onDelete={() => remove({ kind: "study", id: study.id, label: study.title })}
                  onOpen={() => go(`/studies/${study.id}`)}
                  onRename={(title) => rename(study.id, title)}
                  renameLabel={`Rename study ${study.title}`}
                />
              ))}
            </ul>
          )}
          {renameError === null ? null : (
            <p className="mt-2 px-2 text-xs text-warning" role="alert">
              {renameError}
            </p>
          )}
        </section>
      </div>
    </nav>
  );
}

function LibraryLoading() {
  return (
    <ul className="mt-1 space-y-0.5" data-testid="library-loading">
      {["w-8/12", "w-6/12", "w-9/12", "w-5/12"].map((width) => (
        <li className="px-2 py-[7px]" key={width}>
          <div className={`h-3.5 animate-pulse rounded bg-surface-2 ${width}`} />
        </li>
      ))}
    </ul>
  );
}

function SectionLabel({ children }: { children: ReactNode }) {
  return (
    <p className="px-2 text-[11px] font-medium uppercase tracking-[0.14em] text-fg-faint">{children}</p>
  );
}

type SidebarRowProps = {
  active: boolean;
  fresh?: boolean;
  label: string;
  deleteLabel: string;
  onOpen: () => void;
  onDelete: () => Promise<void>;
  renameLabel?: string;
  onRename?: (title: string) => Promise<void>;
};

function SidebarRow({
  active,
  fresh = false,
  label,
  deleteLabel,
  onOpen,
  onDelete,
  renameLabel,
  onRename,
}: SidebarRowProps) {
  const [draft, setDraft] = useState<string | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  // The new name shows at once and holds until the library has it, or the rename fails.
  const [renamedTo, setRenamedTo] = useState<string | null>(null);
  // A keyboard exit can be followed by blur, so cancellation must survive the re-render.
  const keep = useRef(true);

  const finish = () => {
    const next = (draft ?? "").trim();
    const commit = keep.current;
    keep.current = true;
    setDraft(null);
    if (commit && next !== "" && next !== label) {
      setRenamedTo(next);
      void onRename?.(next).finally(() => setRenamedTo(null));
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Escape") {
      keep.current = false;
      finish();
    }
    if (event.key === "Enter") {
      finish();
    }
  };

  if (draft !== null) {
    return (
      <li>
        <input
          aria-label="Study title"
          autoFocus
          className="w-full rounded-[7px] border border-edge bg-bg px-2 py-1.5 text-[13px] text-fg outline-none focus-visible:ring-1 focus-visible:ring-ring"
          maxLength={STUDY_TITLE_MAX}
          onBlur={finish}
          onChange={(event) => setDraft(event.target.value)}
          onFocus={(event) => event.currentTarget.select()}
          onKeyDown={onKeyDown}
          value={draft}
        />
      </li>
    );
  }

  const actions = confirmingDelete ? (
    <>
      <RowAction
        destructive
        key="delete"
        label={`Confirm deletion of ${label}`}
        onClick={() => void onDelete()}
      >
        <Check aria-hidden="true" size={14} />
      </RowAction>
      <RowAction key="cancel" label={`Cancel deletion of ${label}`} onClick={() => setConfirmingDelete(false)}>
        <X aria-hidden="true" size={14} />
      </RowAction>
    </>
  ) : (
    <>
      {onRename === undefined || renameLabel === undefined ? null : (
        <RowAction key="rename" label={renameLabel} onClick={() => setDraft(label)}>
          <Pencil aria-hidden="true" size={14} />
        </RowAction>
      )}
      <RowAction key="delete" label={deleteLabel} onClick={() => setConfirmingDelete(true)}>
        <Trash2 aria-hidden="true" size={14} />
      </RowAction>
    </>
  );

  return (
    <motion.li
      className={`contextual-row flex items-center rounded-[7px] pr-1 ${
        active ? "bg-surface ring-1 ring-edge-faint" : "hover:bg-surface"
      } ${fresh ? "motion-highlight" : ""}`}
      layout="position"
      transition={{ duration: 0.46, ease: [0.2, 0, 0, 1] }}
      onKeyDown={(event) => {
        if (event.key === "Escape" && confirmingDelete) {
          event.preventDefault();
          event.stopPropagation();
          setConfirmingDelete(false);
          return;
        }
        moveAlongRow(event);
      }}
    >
      <button
        className={`min-w-0 flex-1 px-2 py-1.5 text-left text-[13px] transition-colors ${
          active ? "text-fg" : "text-fg-muted hover:text-fg"
        }`}
        onClick={onOpen}
        title={label}
        type="button"
      >
        <span className="block truncate">{renamedTo ?? label}</span>
      </button>
      {actions}
    </motion.li>
  );
}

function moveAlongRow(event: KeyboardEvent<HTMLLIElement>) {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") {
    return;
  }
  const target = (event.target as HTMLElement).closest("button");
  if (target === null || !event.currentTarget.contains(target)) {
    return;
  }
  const stops = [...event.currentTarget.querySelectorAll("button")];
  const index = stops.indexOf(target);
  if (index === -1) {
    return;
  }
  event.preventDefault();
  const delta = event.key === "ArrowRight" ? 1 : -1;
  stops[(index + delta + stops.length) % stops.length]?.focus();
}

type RowActionProps = {
  label: string;
  onClick: () => void;
  children: ReactNode;
  destructive?: boolean;
};

function RowAction({ label, onClick, children, destructive = false }: RowActionProps) {
  return (
    <button
      aria-label={label}
      className={`contextual-row-action flex size-6 shrink-0 items-center justify-center rounded-md hover:bg-surface-2 ${
        destructive ? "text-warning" : "text-fg-muted hover:text-fg"
      }`}
      onClick={onClick}
      // Row arrows expose these actions without adding them to sequential tab order.
      tabIndex={-1}
      type="button"
    >
      {children}
    </button>
  );
}
