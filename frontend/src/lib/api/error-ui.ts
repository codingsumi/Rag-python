import { ApiError } from "@/lib/api/errors";

/** Map API failures to short user-facing copy (no secrets/paths). */
export function getErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.status === 401) {
      return "Your session expired. Please sign in again.";
    }
    if (error.status === 403) {
      return "You do not have permission to perform this action.";
    }
    if (error.status === 404) {
      return error.detail || "Resource not found.";
    }
    return error.detail || fallback;
  }
  if (error instanceof TypeError) {
    return "Unable to reach the server. Check your connection and try again.";
  }
  return fallback;
}

export function isUnauthorized(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401;
}
