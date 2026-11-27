import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useDocumentStatusPoll } from "@/hooks/use-document-status-poll";
import type { Document } from "@/lib/api/documents";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const kbId = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";

function doc(
  partial: Partial<Document> & Pick<Document, "id" | "status">,
): Document {
  return {
    knowledge_base_id: kbId,
    filename: "notes.pdf",
    file_type: "application/pdf",
    file_size: 10,
    error_message: null,
    processing_started_at: null,
    processing_completed_at: null,
    processing_attempts: 0,
    created_at: "2026-11-28T00:00:00Z",
    updated_at: "2026-11-28T00:00:00Z",
    ...partial,
  };
}

describe("useDocumentStatusPoll", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("token");
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("polls active documents", async () => {
    const onStatus = vi.fn();
    vi.mocked(fetch).mockResolvedValue(
      new Response(
        JSON.stringify({
          id: "1",
          knowledge_base_id: kbId,
          status: "processing",
          error_message: null,
          processing_started_at: "2026-11-28T00:01:00Z",
          processing_completed_at: null,
          processing_attempts: 1,
          updated_at: "2026-11-28T00:01:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const { unmount } = renderHook(() =>
      useDocumentStatusPoll({
        knowledgeBaseId: kbId,
        documents: [doc({ id: "1", status: "pending" })],
        onStatus,
      }),
    );

    await waitFor(() => {
      expect(onStatus).toHaveBeenCalledWith(
        "1",
        expect.objectContaining({ status: "processing" }),
      );
    });

    unmount();
  });

  it("does not poll completed documents", async () => {
    const onStatus = vi.fn();
    vi.mocked(fetch).mockResolvedValue(
      new Response("{}", {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderHook(() =>
      useDocumentStatusPoll({
        knowledgeBaseId: kbId,
        documents: [doc({ id: "1", status: "completed" })],
        onStatus,
      }),
    );

    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(fetch).not.toHaveBeenCalled();
    expect(onStatus).not.toHaveBeenCalled();
  });

  it("survives network errors during polling", async () => {
    const onStatus = vi.fn();
    vi.mocked(fetch).mockRejectedValue(new TypeError("Failed to fetch"));

    const { unmount } = renderHook(() =>
      useDocumentStatusPoll({
        knowledgeBaseId: kbId,
        documents: [doc({ id: "1", status: "pending" })],
        onStatus,
      }),
    );

    await waitFor(() => {
      expect(fetch).toHaveBeenCalled();
    });
    expect(onStatus).not.toHaveBeenCalled();
    unmount();
  });
});
