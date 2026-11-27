import type { Citation } from "@/lib/api/chat";

function pageLabel(citation: Citation): string | null {
  if (citation.page_numbers?.length) {
    return `p. ${citation.page_numbers.join(", ")}`;
  }
  if (citation.page_number != null) {
    return `p. ${citation.page_number}`;
  }
  return null;
}

export function CitationList({ citations }: { citations: Citation[] }) {
  if (!citations.length) return null;

  return (
    <div className="mt-3 space-y-2 border-t border-slate-200/80 pt-3">
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
        Sources
      </p>
      <ul className="space-y-1.5">
        {citations.map((citation) => {
          const pages = pageLabel(citation);
          const name = citation.source_filename?.trim() || "Document";
          return (
            <li
              key={`${citation.chunk_id}-${citation.chunk_index}`}
              className="rounded-md bg-slate-50 px-2.5 py-2 text-xs text-slate-700"
            >
              <span className="font-medium text-slate-900">{name}</span>
              <span className="text-muted-foreground">
                {" · "}
                chunk {citation.chunk_index}
                {pages ? ` · ${pages}` : ""}
              </span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
