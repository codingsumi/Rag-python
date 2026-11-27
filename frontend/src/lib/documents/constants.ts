/** Match backend `upload_validation.ALLOWED_EXTENSIONS` + Settings.max_upload_bytes. */

export const MAX_UPLOAD_BYTES = 10 * 1024 * 1024; // 10 MiB

export const ALLOWED_EXTENSIONS = [".pdf", ".docx", ".txt", ".md"] as const;

export type AllowedExtension = (typeof ALLOWED_EXTENSIONS)[number];

export const ACCEPT_ATTRIBUTE = ALLOWED_EXTENSIONS.join(",");

export type DocumentStatus =
  | "pending"
  | "processing"
  | "completed"
  | "failed";

export function isActiveIngestionStatus(status: DocumentStatus): boolean {
  return status === "pending" || status === "processing";
}
