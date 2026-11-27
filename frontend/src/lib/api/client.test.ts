import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest, tryRefreshSession } from "@/lib/api/client";
import { ApiError } from "@/lib/api/errors";
import {
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from "@/lib/auth/token-store";

describe("apiRequest", () => {
  beforeEach(() => {
    clearAccessToken();
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("returns JSON on success", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(apiRequest<{ ok: boolean }>("/api/v1/health")).resolves.toEqual({
      ok: true,
    });
  });

  it("throws ApiError with detail", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Invalid email or password" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(
      apiRequest("/api/v1/auth/login", { method: "POST", body: {} }),
    ).rejects.toMatchObject({
      name: "ApiError",
      status: 401,
      detail: "Invalid email or password",
    } satisfies Partial<ApiError>);
  });

  it("refreshes once on 401 then retries", async () => {
    setAccessToken("expired");
    vi.mocked(fetch)
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Unauthorized" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({ access_token: "fresh", token_type: "bearer" }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: "1",
            email: "a@b.com",
            is_active: true,
            created_at: "2026-01-01T00:00:00Z",
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      );

    const user = await apiRequest<{ email: string }>("/api/v1/auth/me", {
      auth: true,
    });

    expect(user.email).toBe("a@b.com");
    expect(getAccessToken()).toBe("fresh");
    expect(fetch).toHaveBeenCalledTimes(3);
  });

  it("dedupes concurrent refresh calls", async () => {
    vi.mocked(fetch).mockResolvedValue(
      new Response(
        JSON.stringify({ access_token: "shared", token_type: "bearer" }),
        {
          status: 200,
          headers: { "Content-Type": "application/json" },
        },
      ),
    );

    const [a, b] = await Promise.all([
      tryRefreshSession(),
      tryRefreshSession(),
    ]);

    expect(a).toBe(true);
    expect(b).toBe(true);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(getAccessToken()).toBe("shared");
  });

  it("does not loop refresh when skipRefresh is set", async () => {
    setAccessToken("bad");
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Unauthorized" }), {
        status: 401,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(
      apiRequest("/api/v1/auth/me", { auth: true, skipRefresh: true }),
    ).rejects.toBeInstanceOf(ApiError);

    expect(fetch).toHaveBeenCalledTimes(1);
  });
});
