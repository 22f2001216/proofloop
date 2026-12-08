import type { CheckId, Narrative } from "../types";

interface NarrativePanelProps {
  narrative: Narrative | null;
  onSelectCheck: (checkId: CheckId) => void;
}

const CITATION_REGEX = /(\[C[1-8](?:[^\]]*)\])/g;
const CHECK_ID_REGEX = /^\[(C[1-8])/;

export function NarrativePanel({
  narrative,
  onSelectCheck,
}: NarrativePanelProps) {
  return (
    <section aria-label="Explanation">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-md font-semibold text-ink print-ink">
          Explanation (cannot change the verdict)
        </h2>
        {narrative && (
          <span className="font-mono text-xs text-muted print-muted">
            {narrative.author}
          </span>
        )}
      </div>

      <div className="border border-rule bg-panel p-4 text-base leading-relaxed text-ink print-reset-bg print-rule print-ink">
        {narrative === null ? (
          <p className="text-muted print-muted">
            No explanation attached. Run{" "}
            <code className="font-mono text-ink print-ink">
              /proofloop:verify
            </code>{" "}
            in Claude Code to add one.
          </p>
        ) : (
          <p>
            {narrative.text.split(CITATION_REGEX).map((part, idx) => {
              const match = part.match(CHECK_ID_REGEX);
              if (!match) {
                return <span key={idx}>{part}</span>;
              }
              const checkId = match[1] as CheckId;
              return (
                <button
                  key={idx}
                  type="button"
                  onClick={() => onSelectCheck(checkId)}
                  className="mx-0.5 inline-block rounded-[4px] border border-rule bg-bg px-1.5 py-0.5 font-mono text-xs text-ink hover:border-ink print-reset-bg print-rule print-ink"
                >
                  {part}
                </button>
              );
            })}
          </p>
        )}
      </div>
    </section>
  );
}
