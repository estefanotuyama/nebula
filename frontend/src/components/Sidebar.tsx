import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { PanelLeft, Pencil, Plus, Search, Trash2 } from "lucide-react";

import type { LibraryResponse } from "@/features/study/types";
import { navigate } from "@/lib/navigation";

export const NEW_STUDY_EVENT = "nebula:new-study";

// Matches the StudyTitle constraint the rename command validates (backend studies/schemas.py).
const STUDY_TITLE_MAX = 120;

export type DeleteTarget = { kind: "study" | "topic"; id: string; label: string };

type SidebarProps = {
  library: LibraryResponse | undefined;
  activeStudyId: string | null;
  activeTopicId: string | null;
  onCollapse: () => void;
  onDelete: (target: DeleteTarget) => void;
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
  const go = (to: string) => {
    navigate(to);
    onNavigate?.();
  };
  const startNewStudy = () => {
    navigate("/");
    window.dispatchEvent(new CustomEvent(NEW_STUDY_EVENT));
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

  // Titles are model-assigned, so the list fills with near-duplicates and greetings; the list was
  // also sliced to twelve, which made everything older than that unreachable. It is now the whole
  // library, ordered by recency, with a filter for the weeks-later return.
  const allStudies = [...(library?.studies ?? [])].sort((left, right) =>
    left.last_activity_at < right.last_activity_at ? 1 : -1,
  );
  const needle = query.trim().toLowerCase();
  const studies =
    needle === ""
      ? allStudies
      : allStudies.filter((study) => study.title.toLowerCase().includes(needle));
  // The field sits above both lists, so it narrows both. Topics match name *and* goal: a model-
  // assigned study title is not the words a learner typed when they named the topic.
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
    <nav aria-label="Library" className="flex h-full w-60 shrink-0 flex-col border-r border-edge-faint bg-bg-elev p-3">
      <div className="flex items-center justify-between">
        <button className="serif text-base text-fg" onClick={() => go("/")} type="button">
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
            className="w-full rounded-md border border-edge bg-bg py-1.5 pl-7 pr-2 text-[13px] text-fg outline-none placeholder:text-fg-muted focus-visible:ring-1 focus-visible:ring-ring"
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
            {/* Topics lead. Recents stays every study, uncapped, below. */}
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
                    onDelete={() => onDelete({ kind: "topic", id: topic.id, label: topic.name })}
                    onOpen={() => go(`/topics/${topic.id}`)}
                  />
                ))}
              </ul>
            )}
          </section>
        )}

        <section>
          <SectionLabel>Recents</SectionLabel>
          {/* Undefined is "nobody has read the library yet", which is not the same claim as "it is
              empty" -- flattening the two told a learner with 34 studies they had none. */}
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
                  key={study.id}
                  label={study.title}
                  meta={lastActive(study.last_activity_at)}
                  onDelete={() => onDelete({ kind: "study", id: study.id, label: study.title })}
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

// Titles are model-assigned and collide: the seeded library shows three rows literally called
// "Untitled study" and three called "A clear starting point", two of them nine minutes apart. Sort
// order encodes recency only relatively and a title filter cannot separate identical titles, so the
// row prints when it was last touched. Sub-day granularity is the load-bearing part -- a date alone
// reads the same on every study opened today.
function lastActive(iso: string): string {
  const minutes = Math.floor((Date.now() - new Date(iso).getTime()) / 60_000);
  if (minutes < 1) {
    return "now";
  }
  if (minutes < 60) {
    return `${minutes}m`;
  }
  if (minutes < 1_440) {
    return `${Math.floor(minutes / 60)}h`;
  }
  if (minutes < 10_080) {
    return `${Math.floor(minutes / 1_440)}d`;
  }
  return new Date(iso).toLocaleDateString();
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
  label: string;
  deleteLabel: string;
  meta?: string;
  onOpen: () => void;
  onDelete: () => void;
  renameLabel?: string;
  onRename?: (title: string) => Promise<void>;
};

function SidebarRow({
  active,
  label,
  deleteLabel,
  meta,
  onOpen,
  onDelete,
  renameLabel,
  onRename,
}: SidebarRowProps) {
  const [draft, setDraft] = useState<string | null>(null);
  // Enter, Escape and blur all leave through finish, and only Escape says "leave the name alone".
  // The flag survives the re-render because a keyboard exit can be followed by a blur on the way out.
  const keep = useRef(true);

  const finish = () => {
    const next = (draft ?? "").trim();
    const commit = keep.current;
    keep.current = true;
    setDraft(null);
    if (commit && next !== "" && next !== label) {
      void onRename?.(next);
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
          // The name being replaced is usually one the model picked, so typing replaces it.
          onFocus={(event) => event.currentTarget.select()}
          onKeyDown={onKeyDown}
          value={draft}
        />
      </li>
    );
  }

  return (
    <li className="group relative">
      <button
        className={`block w-full rounded-[7px] px-2 py-1.5 text-left text-[13px] transition-colors ${
          onRename === undefined ? "pr-8" : "pr-14"
        } ${active ? "bg-surface-2 text-fg" : "text-fg-muted hover:bg-surface-2 hover:text-fg"}`}
        onClick={onOpen}
        // The row is 240px wide and its titles are model-assigned, so six of them read "Canvas
        // block catalog ..." in the seeded library. The stamp beside them tells the learner *which*
        // row, which is what it was added for; it cannot tell them what the row is called.
        title={label}
        type="button"
      >
        <span className="block truncate">{label}</span>
        {/* Inside the button, so it names the row for a screen reader too: three rows all called
            "Untitled study" are three identical accessible names otherwise. It sits in the padding
            the hover actions already reserve and yields it to them, so the title keeps its width
            and §2.1's single-line row survives. */}
        {meta === undefined ? null : (
          <span className="absolute right-2 top-1/2 -translate-y-1/2 text-[11px] text-fg-faint transition-opacity group-hover:opacity-0 group-focus-within:opacity-0">
            {meta}
          </span>
        )}
      </button>
      {onRename === undefined || renameLabel === undefined ? null : (
        <RowAction label={renameLabel} onClick={() => setDraft(label)} right="right-7">
          <Pencil aria-hidden="true" size={14} />
        </RowAction>
      )}
      <RowAction label={deleteLabel} onClick={onDelete} right="right-1">
        <Trash2 aria-hidden="true" size={14} />
      </RowAction>
    </li>
  );
}

type RowActionProps = {
  label: string;
  right: string;
  onClick: () => void;
  children: ReactNode;
};

function RowAction({ label, right, onClick, children }: RowActionProps) {
  return (
    <button
      aria-label={label}
      className={`absolute ${right} top-1/2 flex size-6 -translate-y-1/2 items-center justify-center rounded-md text-fg-muted opacity-0 transition-opacity hover:text-fg group-hover:opacity-100 focus-visible:opacity-100`}
      onClick={onClick}
      type="button"
    >
      {children}
    </button>
  );
}
