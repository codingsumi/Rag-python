import {
  ALLOWED_EXTENSIONS,
  type AllowedExtension,
  MAX_UPLOAD_BYTES,
} from "@/lib/documents/constants";

export type FileValidationResult =
  | { ok: true; extension: AllowedExtension }
  | { ok: false; message: string };

export function getFileExtension(filename: string): string {
  const idx = filename.lastIndexOf(".");
  if (idx < 0) return "";
  return filename.slice(idx).toLowerCase();
}

export function validateUploadFile(file: File): FileValidationResult {
  if (!file || file.size <= 0) {
    return { ok: false, message: "Empty file" };
  }
  if (file.size > MAX_UPLOAD_BYTES) {
    return {
      ok: false,
      message: `File exceeds maximum upload size of ${MAX_UPLOAD_BYTES / (1024 * 1024)} MiB`,
    };
  }
  const extension = getFileExtension(file.name);
  if (
    !ALLOWED_EXTENSIONS.includes(extension as AllowedExtension)
  ) {
    return {
      ok: false,
      message: `Unsupported file type. Allowed: ${ALLOWED_EXTENSIONS.join(", ")}`,
    };
  }
  return { ok: true, extension: extension as AllowedExtension };
}
