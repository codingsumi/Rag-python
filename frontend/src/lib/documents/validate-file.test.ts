import { describe, expect, it } from "vitest";

import { MAX_UPLOAD_BYTES } from "@/lib/documents/constants";
import { validateUploadFile } from "@/lib/documents/validate-file";

function makeFile(
  name: string,
  size: number,
  type = "application/pdf",
): File {
  const buffer = new Uint8Array(Math.max(size, 1));
  return new File([buffer], name, { type });
}

describe("validateUploadFile", () => {
  it("accepts supported formats", () => {
    for (const name of ["a.pdf", "a.docx", "a.txt", "a.md"]) {
      expect(validateUploadFile(makeFile(name, 10)).ok).toBe(true);
    }
  });

  it("rejects unsupported formats", () => {
    const result = validateUploadFile(makeFile("virus.exe", 10));
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.message).toMatch(/unsupported/i);
    }
  });

  it("rejects empty files", () => {
    const file = new File([], "empty.pdf", { type: "application/pdf" });
    const result = validateUploadFile(file);
    expect(result.ok).toBe(false);
  });

  it("rejects oversized files", () => {
    const result = validateUploadFile(
      makeFile("big.pdf", MAX_UPLOAD_BYTES + 1),
    );
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.message).toMatch(/maximum upload size/i);
    }
  });
});
