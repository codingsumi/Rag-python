import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { CitationList } from "@/components/chat/citation-list";
import type { Citation } from "@/lib/api/chat";

const citation: Citation = {
  document_id: "d1",
  chunk_id: "c1",
  chunk_index: 4,
  source_filename: "handbook.pdf",
  source_format: "pdf",
  page_number: 12,
  page_numbers: [12, 13],
  section_indexes: [],
  start_char: null,
  end_char: null,
};

describe("CitationList", () => {
  it("renders nothing when empty", () => {
    const { container } = render(<CitationList citations={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows filename, chunk, and page numbers from backend metadata only", () => {
    render(<CitationList citations={[citation]} />);
    expect(screen.getByText("handbook.pdf")).toBeInTheDocument();
    expect(screen.getByText(/chunk 4/)).toBeInTheDocument();
    expect(screen.getByText(/p\. 12, 13/)).toBeInTheDocument();
  });

  it("falls back to Document when filename is missing", () => {
    render(
      <CitationList
        citations={[{ ...citation, source_filename: null, page_numbers: [] }]}
      />,
    );
    expect(screen.getByText("Document")).toBeInTheDocument();
    expect(screen.getByText(/p\. 12/)).toBeInTheDocument();
  });
});
