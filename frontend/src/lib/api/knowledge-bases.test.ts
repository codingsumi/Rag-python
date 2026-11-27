import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  createKnowledgeBase,
  deleteKnowledgeBase,
  getKnowledgeBase,
  listKnowledgeBases,
  updateKnowledgeBase,
} from "@/lib/api/knowledge-bases";
import { ApiError } from "@/lib/api/errors";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const sampleKb = {
  id: "11111111-1111-1111-1111-111111111111",
  user_id: "22222222-2222-2222-2222-222222222222",
  name: "Docs",
  description: "Product documentation",
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
};

describe("knowledge-bases API", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("lists with pagination query params", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          items: [sampleKb],
          total: 1,
          skip: 10,
          limit: 10,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const result = await listKnowledgeBases({ skip: 10, limit: 10 });
    expect(result.total).toBe(1);
    expect(result.items[0]?.name).toBe("Docs");
    expect(String(vi.mocked(fetch).mock.calls[0]?.[0])).toContain(
      "skip=10&limit=10",
    );
  });

  it("creates a knowledge base", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(sampleKb), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(
      createKnowledgeBase({ name: "Docs", description: "Product documentation" }),
    ).resolves.toMatchObject({ id: sampleKb.id, name: "Docs" });
  });

  it("gets one knowledge base", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(sampleKb), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(getKnowledgeBase(sampleKb.id)).resolves.toEqual(sampleKb);
  });

  it("updates a knowledge base", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ ...sampleKb, name: "Renamed" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(
      updateKnowledgeBase(sampleKb.id, { name: "Renamed" }),
    ).resolves.toMatchObject({ name: "Renamed" });
  });

  it("deletes a knowledge base", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteKnowledgeBase(sampleKb.id)).resolves.toBeUndefined();
  });

  it("surfaces ownership 404s", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "Knowledge base not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(getKnowledgeBase(sampleKb.id)).rejects.toMatchObject({
      name: "ApiError",
      status: 404,
      detail: "Knowledge base not found",
    } satisfies Partial<ApiError>);
  });

  it("surfaces unauthorized errors after failed refresh", async () => {
    vi.mocked(fetch)
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Unauthorized" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: "Invalid refresh token" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      );

    await expect(listKnowledgeBases()).rejects.toBeInstanceOf(ApiError);
  });
});
