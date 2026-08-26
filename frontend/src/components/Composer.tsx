import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { ArrowUp, Plus, Square, X, type LucideIcon } from "lucide-react";

const ATTACH_ACCEPT =
  ".pdf,.pptx,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation";
const MAX_TEXTAREA_HEIGHT = 176;

export type ComposerChip = {
  id: string;
  label: string;
  icon?: LucideIcon;
  tone?: "default" | "warning";
  onRemove?: () => void;
};

type ComposerProps = {
  placeholder: string;
  onSubmit: (content: string) => void | Promise<void>;
  onAttach?: (file: File) => void;
  chips?: ComposerChip[];
  error?: string | null;
  busy?: boolean;
  autoFocus?: boolean;
  // Home enables send with no text once a file is attached.
  canSubmitEmpty?: boolean;
  // Bumping this value refocuses the textarea (sidebar "New study" while already on Home).
  focusSignal?: number;
  // Present only while there is a run to stop; absent on Home, which has none.
  onStop?: () => void;
  stopping?: boolean;
};

export function Composer({
  placeholder,
  onSubmit,
  onAttach,
  chips = [],
  error = null,
  busy = false,
  autoFocus = false,
  canSubmitEmpty = false,
  focusSignal,
  onStop,
  stopping = false,
}: ComposerProps) {
  const [content, setContent] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  const inputId = useId();

  const autosize = useCallback(() => {
    const element = textareaRef.current;
    if (element === null) {
      return;
    }
    element.style.height = "auto";
    element.style.height = `${Math.min(element.scrollHeight, MAX_TEXTAREA_HEIGHT)}px`;
  }, []);

  useLayoutEffect(autosize, [autosize, content]);

  // In dev the stylesheet is injected after mount, so the first measure can read
  // an unstyled height and stick at the max. Re-measure once after the first paint.
  useEffect(() => {
    const frame = requestAnimationFrame(autosize);
    return () => cancelAnimationFrame(frame);
  }, [autosize]);

  useEffect(() => {
    if (focusSignal === undefined) {
      return;
    }
    textareaRef.current?.focus();
  }, [focusSignal]);

  const canSubmit = !busy && (content.trim() !== "" || canSubmitEmpty);

  const submit = async () => {
    if (!canSubmit) {
      return;
    }
    try {
      await onSubmit(content.trim());
      setContent("");
    } catch {
      // Keep the text so the learner can retry; the parent renders the error line.
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submit();
    }
  };

  const pickFile = (file: File | undefined) => {
    if (fileInput.current) {
      fileInput.current.value = "";
    }
    if (file && onAttach) {
      onAttach(file);
    }
  };

  // The textarea keeps outline-none, so the surface around it carries the focus indicator instead,
  // scoped to the textarea's own focus-visible because the docked icon buttons ring themselves.
  // --color-ring (white) rather than edge-strong: edge-strong measures ~2:1 against this surface.
  return (
    <form
      className="rounded-[14px] border border-edge bg-surface p-3 has-[textarea:focus-visible]:ring-1 has-[textarea:focus-visible]:ring-ring"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {chips.length === 0 ? null : (
        <ul className="mb-2 flex flex-wrap gap-2">
          {chips.map((chip) => (
            <li
              className={`flex max-w-full items-center gap-1.5 rounded-full bg-surface-2 px-2.5 py-1 text-xs ${
                chip.tone === "warning" ? "text-warning" : "text-fg-muted"
              }`}
              key={chip.id}
            >
              {chip.icon ? <chip.icon aria-hidden="true" className="shrink-0" size={12} /> : null}
              <span className="truncate">{chip.label}</span>
              {chip.onRemove ? (
                <button
                  aria-label={`Remove ${chip.label}`}
                  className="text-fg-muted hover:text-fg"
                  onClick={chip.onRemove}
                  type="button"
                >
                  <X aria-hidden="true" size={12} />
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <label className="sr-only" htmlFor={inputId}>
        {placeholder}
      </label>
      <textarea
        autoFocus={autoFocus}
        className="block max-h-44 w-full resize-none overflow-y-auto bg-transparent text-fg outline-none placeholder:text-fg-muted"
        id={inputId}
        onChange={(event) => setContent(event.target.value)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        ref={textareaRef}
        rows={1}
        value={content}
      />
      <div className="mt-2 flex items-center justify-between">
        {onAttach ? (
          <>
            <input
              accept={ATTACH_ACCEPT}
              aria-label="Attach a slide deck or PDF"
              className="hidden"
              onChange={(event) => pickFile(event.target.files?.[0])}
              ref={fileInput}
              type="file"
            />
            <button
              aria-label="Attach a source"
              className="flex size-7 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
              onClick={() => fileInput.current?.click()}
              type="button"
            >
              <Plus aria-hidden="true" size={16} />
            </button>
          </>
        ) : (
          <span />
        )}
        <div className="flex items-center gap-2">
          {/* Stop sits beside send rather than replacing it: sending mid-run is a supported way to
              redirect the tutor (the backend cancels the running turn and starts a new one), and a
              swap would take that away from anyone who has already typed. */}
          {onStop === undefined ? null : (
            <button
              aria-label={stopping ? "Stopping the tutor" : "Stop the tutor"}
              className="flex size-7 items-center justify-center rounded-md border border-edge text-fg-secondary transition-colors hover:bg-surface-2 hover:text-fg disabled:cursor-not-allowed disabled:text-fg-faint"
              disabled={stopping}
              onClick={onStop}
              type="button"
            >
              <Square aria-hidden="true" className="fill-current" size={12} />
            </button>
          )}
          <button
            aria-label="Send message"
            className={`flex size-7 items-center justify-center rounded-md transition-colors ${
              canSubmit ? "bg-fg text-bg-deep" : "bg-surface-3 text-fg-faint"
            } ${busy ? "animate-pulse" : ""} disabled:cursor-not-allowed`}
            disabled={!canSubmit}
            type="submit"
          >
            <ArrowUp aria-hidden="true" size={16} />
          </button>
        </div>
      </div>
      {error === null ? null : (
        <p className="mt-2 text-sm text-warning" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
