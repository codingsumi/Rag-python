import { apiRequest, tryRefreshSession } from "@/lib/api/client";
import type {
  TokenResponse,
  UserLoginPayload,
  UserRegisterPayload,
  UserResponse,
} from "@/lib/api/types";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

export async function registerUser(
  payload: UserRegisterPayload,
): Promise<UserResponse> {
  return apiRequest<UserResponse>("/api/v1/auth/register", {
    method: "POST",
    body: payload,
  });
}

export async function loginUser(
  payload: UserLoginPayload,
): Promise<TokenResponse> {
  const token = await apiRequest<TokenResponse>("/api/v1/auth/login", {
    method: "POST",
    body: payload,
    credentials: "include",
  });
  setAccessToken(token.access_token);
  return token;
}

export async function fetchCurrentUser(): Promise<UserResponse> {
  return apiRequest<UserResponse>("/api/v1/auth/me", {
    auth: true,
  });
}

export async function logoutUser(): Promise<void> {
  try {
    await apiRequest<void>("/api/v1/auth/logout", {
      method: "POST",
      credentials: "include",
      skipRefresh: true,
    });
  } finally {
    clearAccessToken();
  }
}

export async function restoreSession(): Promise<UserResponse | null> {
  const refreshed = await tryRefreshSession();
  if (!refreshed) {
    return null;
  }
  try {
    return await fetchCurrentUser();
  } catch {
    clearAccessToken();
    return null;
  }
}
