export function getApiBaseUrl(): string {
  const base = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (!base) {
    return "http://localhost:8000";
  }
  return base.replace(/\/+$/, "");
}
