import type { ReactNode } from "react";
import { PanelLeft, Plus, Trash2 } from "lucide-react";

import type { LibraryResponse } from "@/features/study/types";
import { navigate } from "@/lib/navigation";

export const NEW_STUDY_EVENT = "nebula:new-study";

export type DeleteTarget = { kind: "study" | "topic"; id: string; label: string };

type SidebarProps = {
  library: LibraryResponse | undefined;
  activeStudyId: string | null;
  activeTopicId: string | null;
  onCollapse: () => void;
  onDelete: (target: DeleteTarget) => void;
  onNavigate?: () => void;
};

export function Sidebar({
  library,
  activeStudyId,
  activeTopicId,
  onCollapse,
  onDelete,
  onNavigate,
}: SidebarProps) {
  const go = (to: string) => {
    navigate(to);
    onNavigate?.();
  };
  const startNewStudy = () => {
    navigate("/");
    window.dispatchEvent(new CustomEvent(NEW_STUDY_EVENT));
    onNavigate?.();
  };

  const studies = [...(library?.studies ?? [])]
    .sort((left, right) => (left.last_activity_at < right.last_activity_at ? 1 : -1))
    .slice(0, 12);
  const topics = library?.topics ?? [];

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

      <div className="mt-5 min-h-0 flex-1 space-y-5 overflow-y-auto">
        <section>
          <SectionLabel>Recents</SectionLabel>
          {studies.length === 0 ? (
            <p className="mt-2 px-2 text-xs text-fg-faint">Your studies will appear here</p>
          ) : (
            <ul className="mt-1 space-y-0.5">
              {studies.map((study) => (
                <SidebarRow
                  active={study.id === activeStudyId}
                  deleteLabel={`Delete study ${study.title}`}
                  key={study.id}
                  label={study.title}
                  onDelete={() => onDelete({ kind: "study", id: study.id, label: study.title })}
                  onOpen={() => go(`/studies/${study.id}`)}
                />
              ))}
            </ul>
          )}
        </section>

        {topics.length === 0 ? null : (
          <section>
            <SectionLabel>Topics</SectionLabel>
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
          </section>
        )}
      </div>
    </nav>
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
  onOpen: () => void;
  onDelete: () => void;
};

function SidebarRow({ active, label, deleteLabel, onOpen, onDelete }: SidebarRowProps) {
  return (
    <li className="group relative">
      <button
        className={`w-full truncate rounded-[7px] px-2 py-1.5 pr-8 text-left text-[13px] transition-colors ${
          active ? "bg-surface-2 text-fg" : "text-fg-muted hover:bg-surface-2 hover:text-fg"
        }`}
        onClick={onOpen}
        type="button"
      >
        {label}
      </button>
      <button
        aria-label={deleteLabel}
        className="absolute right-1 top-1/2 flex size-6 -translate-y-1/2 items-center justify-center rounded-md text-fg-muted opacity-0 transition-opacity hover:text-fg group-hover:opacity-100 focus-visible:opacity-100"
        onClick={onDelete}
        type="button"
      >
        <Trash2 aria-hidden="true" size={14} />
      </button>
    </li>
  );
}
