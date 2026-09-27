import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowUp, Check, Plus, Square, X, type LucideIcon } from "lucide-react";

import { NebulaMark } from "@/components/NebulaMark";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const ATTACH_ACCEPT =
  ".pdf,.pptx,application/pdf,application/vnd.openxmlformats-officedocument.presentationml.presentation";
const MAX_TEXTAREA_HEIGHT = 176;
const STOP_ARM_MS = 400;
const HINT_MS = 2600;
// framer-motion takes easing as numbers; these match --motion-enter and --motion-exit.
const ENTER_EASE = [0.22, 1, 0.36, 1] as const;
const EXIT_EASE = [0.4, 0, 1, 1] as const;

type ComposerChipBase = {
  id: string;
  label: string;
  icon?: LucideIcon;
  tone?: "default" | "warning";
};

export type ComposerChip = ComposerChipBase &
  (
    | { kind: "label" }
    | { kind: "remove"; onRemove: () => void; visibility: "always" | "quiet" }
    | {
        kind: "confirm";
        prompt: string;
        onConfirm: () => void;
        onCancel: () => void;
        busy: boolean;
        error: string | null;
      }
  );

type ComposerProps = {
  placeholder: string;
  onSubmit: (content: string) => void | Promise<void>;
  onAttach?: (file: File) => void;
  multipleAttachments?: boolean;
  chips?: ComposerChip[];
  error?: string | null;
  busy?: boolean;
  disabled?: boolean;
  autoFocus?: boolean;
  canSubmitEmpty?: boolean;
  focusSignal?: number;
  onStop?: () => void;
  stopping?: boolean;
  variant?: "rail" | "home";
  /** Clear the draft as soon as it is submitted and restore it if `onSubmit` rejects. */
  optimistic?: boolean;
  hints?: string[];
};

export function Composer({
  placeholder,
  onSubmit,
  onAttach,
  multipleAttachments = false,
  chips = [],
  error = null,
  busy = false,
  disabled = false,
  autoFocus = false,
  canSubmitEmpty = false,
  focusSignal,
  onStop,
  stopping = false,
  variant = "rail",
  optimistic = false,
  hints,
}: ComposerProps) {
  const [content, setContent] = useState("");
  const [focused, setFocused] = useState(false);
  const [hintIndex, setHintIndex] = useState(0);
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

  // Development styles may arrive after mount, so measure again after the first paint.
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

  // Stop takes Send's place, so a double-click on Send must not cancel the turn it just started.
  const stopAvailable = onStop !== undefined;
  const stopArmedAt = useRef(0);
  useEffect(() => {
    if (stopAvailable) {
      stopArmedAt.current = Date.now() + STOP_ARM_MS;
    }
  }, [stopAvailable]);
  const [stopSeen, setStopSeen] = useState(false);
  if (stopAvailable && !stopSeen) {
    setStopSeen(true);
  }

  const hintCount = hints?.length ?? 0;
  const showHints = hintCount > 0 && content === "" && !focused;
  useEffect(() => {
    if (!showHints || hintCount < 2 || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const timer = window.setInterval(() => setHintIndex((index) => (index + 1) % hintCount), HINT_MS);
    return () => window.clearInterval(timer);
  }, [hintCount, showHints]);

  const canSubmit = !busy && !disabled && (content.trim() !== "" || canSubmitEmpty);

  const submit = async () => {
    if (!canSubmit) {
      return;
    }
    const draft = content;
    if (optimistic) {
      setContent("");
    }
    try {
      await onSubmit(draft.trim());
      // Home leaves the page on success; its text must survive to morph into the first message.
      if (!optimistic && variant !== "home") {
        setContent("");
      }
    } catch {
      // Restore the draft for a retry unless the learner has started a new one meanwhile.
      if (optimistic) {
        setContent((current) => (current === "" ? draft : current));
      }
    }
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      void submit();
    }
  };

  const pickFiles = (files: FileList | null) => {
    const selected = files === null ? [] : Array.from(files);
    if (fileInput.current) {
      fileInput.current.value = "";
    }
    if (onAttach) {
      for (const file of selected) {
        onAttach(file);
      }
    }
  };

  return (
    <form
      aria-busy={busy || disabled}
      className={cn(
        "border border-edge p-3 shadow-[var(--shadow-composer)] transition-[border-color] duration-200 [view-transition-name:composer] has-[textarea:focus-visible]:border-fg-faint",
        variant === "home" ? "rounded-[18px] bg-surface text-[15px]" : "rounded-2xl bg-bg",
      )}
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {chips.length === 0 ? null : (
        <ul className="mb-2 flex flex-wrap gap-2">
          {chips.map((chip) => (
            <li
              className={`group flex max-w-full items-center gap-1.5 bg-surface-2 px-2.5 py-1 text-xs ${
                chip.kind === "confirm" ? "w-full rounded-xl" : "rounded-full"
              } ${
                chip.tone === "warning" ? "text-warning" : "text-fg-muted"
              }`}
              key={chip.id}
            >
              {chip.icon ? <chip.icon aria-hidden="true" className="shrink-0" size={12} /> : null}
              {chip.kind === "confirm" ? (
                <span className="min-w-0 flex-1 leading-relaxed">
                  <span className="break-words">{chip.prompt}</span>
                  {chip.error === null ? null : (
                    <span className="mt-0.5 block text-warning" role="alert">
                      {chip.error}
                    </span>
                  )}
                </span>
              ) : (
                <span className="truncate">{chip.label}</span>
              )}
              {chip.kind === "remove" ? (
                <button
                  aria-label={`Remove ${chip.label}`}
                  className={`shrink-0 text-fg-muted transition hover:text-fg focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fg-faint ${
                    chip.visibility === "quiet"
                      ? "opacity-0 group-hover:opacity-100 [@media(pointer:coarse)]:opacity-100"
                      : ""
                  }`}
                  onClick={chip.onRemove}
                  type="button"
                >
                  <X aria-hidden="true" size={12} />
                </button>
              ) : chip.kind === "confirm" ? (
                <span className="flex shrink-0 items-center gap-1">
                  <button
                    aria-label={`Confirm removal of ${chip.label}`}
                    className="flex size-6 items-center justify-center rounded-md text-warning hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fg-faint disabled:opacity-50"
                    disabled={chip.busy}
                    onClick={chip.onConfirm}
                    type="button"
                  >
                    <Check aria-hidden="true" size={13} />
                  </button>
                  <button
                    aria-label={`Cancel removal of ${chip.label}`}
                    className="flex size-6 items-center justify-center rounded-md text-fg-muted hover:bg-surface hover:text-fg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-fg-faint disabled:opacity-50"
                    disabled={chip.busy}
                    onClick={chip.onCancel}
                    type="button"
                  >
                    <X aria-hidden="true" size={13} />
                  </button>
                </span>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <label className="sr-only" htmlFor={inputId}>
        {placeholder}
      </label>
      <div className={cn("relative", variant === "home" && "[view-transition-name:first-message]")}>
        <textarea
          autoFocus={autoFocus}
          className={cn(
            "block max-h-44 w-full resize-none overflow-y-auto bg-transparent text-fg outline-none placeholder:text-fg-faint disabled:cursor-not-allowed disabled:text-fg-muted",
            showHints && "placeholder:text-transparent",
          )}
          disabled={disabled}
          id={inputId}
          onBlur={() => setFocused(false)}
          onChange={(event) => setContent(event.target.value)}
          onFocus={() => setFocused(true)}
          onKeyDown={onKeyDown}
          placeholder={placeholder}
          ref={textareaRef}
          rows={1}
          value={content}
        />
        {/* This overlay draws the rolling hints; the real placeholder stays for assistive technology. */}
        {!showHints ? null : (
          <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden text-fg-faint">
            <AnimatePresence initial={false}>
              <motion.span
                animate={{ opacity: 1, y: 0 }}
                className="absolute inset-x-0 top-0 truncate"
                exit={{ opacity: 0, y: "-0.875rem", transition: { duration: 0.3, ease: EXIT_EASE } }}
                initial={{ opacity: 0, y: "0.875rem" }}
                key={hintIndex}
                transition={{ duration: 0.38, ease: ENTER_EASE }}
              >
                {hints?.[hintIndex % hintCount]}
              </motion.span>
            </AnimatePresence>
          </div>
        )}
      </div>
      <div className="mt-2 flex items-center justify-between">
        {onAttach ? (
          <>
            <input
              accept={ATTACH_ACCEPT}
              aria-label="Attach a slide deck or PDF"
              className="hidden"
              multiple={multipleAttachments}
              onChange={(event) => pickFiles(event.target.files)}
              ref={fileInput}
              type="file"
            />
            <button
              aria-label="Attach a source"
              className="flex size-7.5 items-center justify-center rounded-md text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg"
              onClick={() => fileInput.current?.click()}
              disabled={busy}
              type="button"
            >
              <Plus aria-hidden="true" size={16} />
            </button>
          </>
        ) : (
          <span />
        )}
        {onStop === undefined ? (
          <Button
            aria-label="Send message"
            className={cn(
              "size-7.5 rounded-full transition-[color,background-color,scale] duration-400 ease-spring active:scale-[0.86]",
              // A pending send is working, not unavailable, so it keeps the ink fill.
              busy && "disabled:bg-fg disabled:text-bg-deep disabled:hover:bg-fg",
            )}
            disabled={!canSubmit}
            size="icon"
            type="submit"
          >
            {busy ? (
              <NebulaMark mode="thinking" size={16} />
            ) : (
              <ArrowUp aria-hidden="true" className={cn(stopSeen && "motion-roll-in")} size={16} />
            )}
          </Button>
        ) : (
          <Button
            aria-label={stopping ? "Stopping the tutor" : "Stop the tutor"}
            className="size-7.5 rounded-full"
            disabled={stopping}
            onClick={() => {
              if (Date.now() >= stopArmedAt.current) {
                onStop();
              }
            }}
            size="icon"
          >
            <Square aria-hidden="true" className="motion-pop-in fill-current" size={10} />
          </Button>
        )}
      </div>
      {error === null ? null : (
        <p className="mt-2 text-sm text-warning" role="alert">
          {error}
        </p>
      )}
    </form>
  );
}
