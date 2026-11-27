import { getApiBaseUrl } from "@/lib/api/config";
import { ApiError, parseApiErrorDetail } from "@/lib/api/errors";
import type { TokenResponse } from "@/lib/api/types";
import {
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from "@/lib/auth/token-store";

type RequestOptions = {
  method?: string;
  body?: unknown;
  /** Attach Bearer access token when available. */
  auth?: boolean;
  /** Send cookies (required for refresh/logout). */
  credentials?: RequestCredentials;
  /** Skip automatic refresh-on-401 (used by refresh itself). */
  skipRefresh?: boolean;
  headers?: Record<string, string>;
};

type FormUploadOptions = {
  auth?: boolean;
  skipRefresh?: boolean;
  onProgress?: (percent: number) => void;
};

let refreshPromise: Promise<string | null> | null = null;

async function readError(response: Response): Promise<ApiError> {
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  const detail = parseApiErrorDetail(
    payload,
    response.statusText || "Request failed",
  );
  return new ApiError(response.status, detail);
}

function parseXhrError(xhr: XMLHttpRequest): ApiError {
  let payload: unknown = null;
  try {
    payload = xhr.responseText ? JSON.parse(xhr.responseText) : null;
  } catch {
    payload = null;
  }
  const detail = parseApiErrorDetail(
    payload,
    xhr.statusText || "Request failed",
  );
  return new ApiError(xhr.status || 0, detail);
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const response = await fetch(`${getApiBaseUrl()}/api/v1/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: { Accept: "application/json" },
      });
      if (!response.ok) {
        clearAccessToken();
        return null;
      }
      const data = (await response.json()) as TokenResponse;
      if (!data.access_token) {
        clearAccessToken();
        return null;
      }
      setAccessToken(data.access_token);
      return data.access_token;
    } catch {
      clearAccessToken();
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    method = "GET",
    body,
    auth = false,
    credentials = "omit",
    skipRefresh = false,
    headers = {},
  } = options;

  const url = `${getApiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`;
  const requestHeaders: Record<string, string> = {
    Accept: "application/json",
    ...headers,
  };

  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json";
  }

  if (auth) {
    const token = getAccessToken();
    if (token) {
      requestHeaders.Authorization = `Bearer ${token}`;
    }
  }

  const response = await fetch(url, {
    method,
    headers: requestHeaders,
    credentials,
    body: body === undefined ? undefined : JSON.stringify(body),
  });

  if (response.status === 401 && auth && !skipRefresh) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, skipRefresh: true });
    }
  }

  if (!response.ok) {
    throw await readError(response);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

/**
 * Multipart upload. Do not set Content-Type — the browser sets the boundary.
 * Uses XHR so upload progress events are available.
 */
export async function apiUploadFormData<T>(
  path: string,
  formData: FormData,
  options: FormUploadOptions = {},
): Promise<T> {
  const { auth = true, skipRefresh = false, onProgress } = options;
  const url = `${getApiBaseUrl()}${path.startsWith("/") ? path : `/${path}`}`;

  const send = (): Promise<T> =>
    new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", url);
      xhr.responseType = "text";
      xhr.setRequestHeader("Accept", "application/json");

      if (auth) {
        const token = getAccessToken();
        if (token) {
          xhr.setRequestHeader("Authorization", `Bearer ${token}`);
        }
      }

      xhr.upload.onprogress = (event) => {
        if (!onProgress || !event.lengthComputable || event.total <= 0) return;
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)));
      };

      xhr.onload = () => {
        if (xhr.status === 401 && auth && !skipRefresh) {
          void refreshAccessToken()
            .then((refreshed) => {
              if (!refreshed) {
                reject(parseXhrError(xhr));
                return;
              }
              void apiUploadFormData<T>(path, formData, {
                ...options,
                skipRefresh: true,
              }).then(resolve, reject);
            })
            .catch(reject);
          return;
        }

        if (xhr.status >= 200 && xhr.status < 300) {
          if (xhr.status === 204 || !xhr.responseText) {
            resolve(undefined as T);
            return;
          }
          try {
            resolve(JSON.parse(xhr.responseText) as T);
          } catch {
            reject(new ApiError(xhr.status, "Invalid JSON response"));
          }
          return;
        }

        reject(parseXhrError(xhr));
      };

      xhr.onerror = () => {
        reject(new ApiError(0, "Unable to reach the server"));
      };

      xhr.send(formData);
    });

  return send();
}

export async function tryRefreshSession(): Promise<boolean> {
  const token = await refreshAccessToken();
  return Boolean(token);
}
