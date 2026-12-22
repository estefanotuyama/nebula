import { useState } from "react";
import { Check } from "lucide-react";

import { PhraseMarkdown } from "@/components/Markdown";
import { NebulaMark } from "@/components/NebulaMark";
import { Button } from "@/components/ui/button";

import type { CanvasBlock } from "../types";
import { BLOCK_CARD } from "./containers";
import { optionalString, records } from "./payload";
import { BLOCK_EYEBROW, BLOCK_SUBTITLE, BlockTitle } from "./typography";

type PlanBlockProps = {
  block: CanvasBlock;
  onAcceptPlan?: (planId: string, version: number) => Promise<void>;
};

export function PlanBlock({ block, onAcceptPlan }: PlanBlockProps) {
  const [isAccepting, setIsAccepting] = useState(false);
  const [acceptedVersion, setAcceptedVersion] = useState<number | null>(null);
  const [acceptError, setAcceptError] = useState<string | null>(null);
  const planId = optionalString(block.payload, "plan_id");
  const version = optionalNumber(block.payload, "version");
  const canAccept = block.payload.status === "validated" && planId !== undefined && version !== undefined;

  const accept = async () => {
    if (!canAccept || onAcceptPlan === undefined || isAccepting) {
      return;
    }
    setIsAccepting(true);
    setAcceptError(null);
    try {
      await onAcceptPlan(planId, version);
      setAcceptedVersion(version);
    } catch {
      setAcceptError("The plan could not be accepted. Please try again.");
    } finally {
      setIsAccepting(false);
    }
  };

  return (
    <section className={BLOCK_CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className={`${BLOCK_EYEBROW} text-brand`}>Learning plan</p>
          <BlockTitle className="mt-2">{optionalString(block.payload, "title")}</BlockTitle>
        </div>
        {/* The Study learns about its new Topic later than this, so acceptance settles here. */}
        {acceptedVersion !== null && acceptedVersion === version ? (
          <p className="flex h-8 items-center gap-1.5 text-sm font-medium text-fg-secondary" role="status">
            <Check aria-hidden="true" className="motion-pop-in" size={16} />
            Accepted
          </p>
        ) : canAccept && onAcceptPlan !== undefined ? (
          <Button className="gap-2" disabled={isAccepting} onClick={() => void accept()} surface="canvas">
            {isAccepting ? (
              <>
                <NebulaMark mode="thinking" size={14} />
                Accepting…
              </>
            ) : (
              "Accept plan"
            )}
          </Button>
        ) : null}
      </div>
      <ol className="mt-4 space-y-3">
        {records(block.payload.items).map((item, index) => (
          <li
            className="flex gap-3"
            key={optionalString(item, "item_key") ?? index}
          >
            <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-surface-2 text-xs text-fg-muted">
              {index + 1}
            </span>
            <div>
              <div className="flex items-center gap-2">
                <h4 className={BLOCK_SUBTITLE}>
                  <PhraseMarkdown>{optionalString(item, "title")}</PhraseMarkdown>
                </h4>
                <span className="text-xs text-fg-muted">
                  {statusLabel(optionalString(item, "status"))}
                </span>
              </div>
              <p className="mt-1 text-sm text-fg-secondary">
                <PhraseMarkdown>{optionalString(item, "objective")}</PhraseMarkdown>
              </p>
            </div>
          </li>
        ))}
      </ol>
      {records(block.payload.changes).length === 0 ? null : (
        <section aria-label="What changed" className="mt-5 border-t border-edge pt-4">
          <h4 className={BLOCK_SUBTITLE}>What changed</h4>
          <ul className="mt-2 space-y-1 text-sm text-fg-secondary">
            {records(block.payload.changes).map((change, index) => (
              <li key={`${optionalString(change, "kind")}-${optionalString(change, "title")}-${index}`}>
                {changeLabel(optionalString(change, "kind"))}:{" "}
                <PhraseMarkdown>{optionalString(change, "title")}</PhraseMarkdown>
              </li>
            ))}
          </ul>
        </section>
      )}
      {acceptError === null ? null : <p className="mt-3 text-sm text-warning" role="alert">{acceptError}</p>}
    </section>
  );
}

function optionalNumber(payload: Record<string, unknown>, key: string): number | undefined {
  const value = payload[key];
  return typeof value === "number" ? value : undefined;
}

function statusLabel(status: string | undefined): string {
  if (status === "in_progress") {
    return "In progress";
  }
  if (status === "covered") {
    return "Covered";
  }
  return "Not started";
}

function changeLabel(kind: string | undefined): string {
  if (kind === "added") {
    return "Added";
  }
  if (kind === "removed") {
    return "Removed";
  }
  return "Updated";
}
