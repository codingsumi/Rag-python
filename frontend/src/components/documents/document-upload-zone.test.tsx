import { fireEvent, render, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentUploadZone } from "@/components/documents/document-upload-zone";
import { MAX_UPLOAD_BYTES } from "@/lib/documents/constants";

const toastError = vi.fn();
const onUploaded = vi.fn();

const docsMocks = vi.hoisted(() => ({
  uploadDocument: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: (...args: unknown[]) => toastError(...args),
    message: vi.fn(),
  },
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
}));

vi.mock("@/lib/auth/auth-context", () => ({
  useAuth: () => ({
    logout: vi.fn(),
    user: null,
    status: "authenticated",
    login: vi.fn(),
    register: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

vi.mock("@/lib/api/documents", () => docsMocks);

describe("DocumentUploadZone", () => {
  beforeEach(() => {
    toastError.mockReset();
    onUploaded.mockReset();
    docsMocks.uploadDocument.mockReset();
  });

  it("rejects unsupported formats before upload", () => {
    render(
      <DocumentUploadZone knowledgeBaseId="kb" onUploaded={onUploaded} />,
    );

    const input = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement;
    const bad = new File([new Uint8Array([1])], "bad.exe", {
      type: "application/octet-stream",
    });
    fireEvent.change(input, { target: { files: [bad] } });

    expect(toastError).toHaveBeenCalledWith(
      expect.stringMatching(/unsupported/i),
    );
    expect(docsMocks.uploadDocument).not.toHaveBeenCalled();
  });

  it("rejects oversized files before upload", () => {
    render(
      <DocumentUploadZone knowledgeBaseId="kb" onUploaded={onUploaded} />,
    );

    const input = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement;
    const big = new File([new Uint8Array(MAX_UPLOAD_BYTES + 1)], "big.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(input, { target: { files: [big] } });

    expect(toastError).toHaveBeenCalledWith(
      expect.stringMatching(/maximum upload size/i),
    );
    expect(docsMocks.uploadDocument).not.toHaveBeenCalled();
  });

  it("uploads a valid file", async () => {
    docsMocks.uploadDocument.mockResolvedValue({
      id: "1",
      knowledge_base_id: "kb",
      filename: "notes.pdf",
      file_type: "application/pdf",
      file_size: 3,
      status: "pending",
      error_message: null,
      processing_started_at: null,
      processing_completed_at: null,
      processing_attempts: 0,
      created_at: "2026-11-28T00:00:00Z",
      updated_at: "2026-11-28T00:00:00Z",
    });

    render(
      <DocumentUploadZone knowledgeBaseId="kb" onUploaded={onUploaded} />,
    );

    const input = document.querySelector(
      'input[type="file"]',
    ) as HTMLInputElement;
    const file = new File([new Uint8Array([1, 2, 3])], "notes.pdf", {
      type: "application/pdf",
    });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => {
      expect(docsMocks.uploadDocument).toHaveBeenCalled();
      expect(onUploaded).toHaveBeenCalledWith(
        expect.objectContaining({ filename: "notes.pdf" }),
      );
    });
  });
});
