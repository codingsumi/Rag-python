import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  deleteDocument,
  getDocument,
  getDocumentStatus,
  listDocuments,
  uploadDocument,
} from "@/lib/api/documents";
import { ApiError } from "@/lib/api/errors";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const kbId = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const docId = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";

const sampleDoc = {
  id: docId,
  knowledge_base_id: kbId,
  filename: "notes.pdf",
  file_type: "application/pdf",
  file_size: 1234,
  status: "pending" as const,
  error_message: null,
  processing_started_at: null,
  processing_completed_at: null,
  processing_attempts: 0,
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
};

describe("documents API", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("lists documents with pagination", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          items: [sampleDoc],
          total: 1,
          skip: 0,
          limit: 20,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const result = await listDocuments(kbId, { skip: 0, limit: 20 });
    expect(result.items[0]?.filename).toBe("notes.pdf");
    expect(String(vi.mocked(fetch).mock.calls[0]?.[0])).toContain(
      `/knowledge-bases/${kbId}/documents?skip=0&limit=20`,
    );
  });

  it("gets document and status", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce(
        new Response(JSON.stringify(sampleDoc), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: docId,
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

    await expect(getDocument(kbId, docId)).resolves.toMatchObject({
      filename: "notes.pdf",
    });
    await expect(getDocumentStatus(kbId, docId)).resolves.toMatchObject({
      status: "processing",
    });
  });

  it("deletes a document", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteDocument(kbId, docId)).resolves.toBeUndefined();
  });

  it("surfaces ownership 404s", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Document not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );
    await expect(getDocument(kbId, docId)).rejects.toMatchObject({
      status: 404,
      detail: "Document not found",
    } satisfies Partial<ApiError>);
  });
});

describe("uploadDocument", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
  });

  afterEach(() => {
    clearAccessToken();
    vi.unstubAllGlobals();
  });

  it("posts multipart FormData without forcing Content-Type", async () => {
    const open = vi.fn();
    const setRequestHeader = vi.fn();
    const send = vi.fn(function send(this: {
      onload: (() => void) | null;
    }) {
      queueMicrotask(() => this.onload?.());
    });

    vi.stubGlobal(
      "XMLHttpRequest",
      vi.fn(function MockXHR(this: Record<string, unknown>) {
        this.open = open;
        this.setRequestHeader = setRequestHeader;
        this.send = send;
        this.upload = { onprogress: null };
        this.responseType = "";
        this.status = 201;
        this.responseText = JSON.stringify(sampleDoc);
        this.statusText = "Created";
        this.onload = null;
        this.onerror = null;
      }),
    );

    const file = new File([new Uint8Array([1, 2, 3])], "notes.pdf", {
      type: "application/pdf",
    });
    const result = await uploadDocument(kbId, file);

    expect(result.filename).toBe("notes.pdf");
    expect(open).toHaveBeenCalledWith(
      "POST",
      expect.stringContaining(`/knowledge-bases/${kbId}/documents`),
    );
    expect(setRequestHeader).toHaveBeenCalledWith(
      "Authorization",
      "Bearer test-token",
    );
    expect(
      setRequestHeader.mock.calls.some(([key]) => key === "Content-Type"),
    ).toBe(false);
    expect(send).toHaveBeenCalledWith(expect.any(FormData));
  });
});
