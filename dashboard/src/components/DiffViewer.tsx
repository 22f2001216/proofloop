interface DiffViewerProps {
  diff: string;
}

export function DiffViewer({ diff }: DiffViewerProps) {
  const lines = diff.replace(/\n$/, "").split("\n");

  return (
    <div className="mt-3 overflow-x-auto border border-rule bg-bg font-mono text-xs leading-normal print-reset-bg print-rule">
      {lines.map((line, index) => {
        const isHeader =
          line.startsWith("--- ") ||
          line.startsWith("+++ ") ||
          line.startsWith("@@");
        const isAdded = !isHeader && line.startsWith("+");
        const isRemoved = !isHeader && line.startsWith("-");

        let rowClass = "text-ink print-ink";
        if (isHeader) {
          rowClass = "text-muted print-muted bg-panel print-reset-bg";
        } else if (isAdded) {
          rowClass = "bg-verified/12 text-ink print-reset-bg print-ink";
        } else if (isRemoved) {
          rowClass = "bg-mismatch/12 text-ink print-reset-bg print-ink";
        }

        return (
          <div
            key={index}
            className={`whitespace-pre px-3 py-0.5 ${rowClass}`}
          >
            {line.length > 0 ? line : " "}
          </div>
        );
      })}
    </div>
  );
}
