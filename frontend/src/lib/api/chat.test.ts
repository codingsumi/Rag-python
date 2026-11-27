import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  createChatSession,
  deleteChatSession,
  getChatSession,
  listChatSessions,
  sendChatMessage,
  streamChatMessage,
} from "@/lib/api/chat";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const session = {
  id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  user_id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
  knowledge_base_id: "cccccccc-cccc-cccc-cccc-cccccccccccc",
  title: "New chat",
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
};

const citation = {
  document_id: "dddddddd-dddd-dddd-dddd-dddddddddddd",
  chunk_id: "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
  chunk_index: 2,
  source_filename: "guide.pdf",
  source_format: "pdf",
  page_number: 3,
  page_numbers: [3],
  section_indexes: [],
  start_char: 10,
  end_char: 40,
};

describe("chat API", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("lists sessions with pagination", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({ items: [session], total: 1, skip: 0, limit: 50 }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const result = await listChatSessions({ skip: 0, limit: 50 });
    expect(result.items[0]?.title).toBe("New chat");
    expect(String(vi.mocked(fetch).mock.calls[0]?.[0])).toContain(
      "/api/v1/chat/sessions?",
    );
  });

  it("creates a session", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(JSON.stringify(session), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );

    await expect(
      createChatSession({
        knowledge_base_id: session.knowledge_base_id,
        title: "New chat",
      }),
    ).resolves.toMatchObject({ id: session.id });
  });

  it("loads session detail with messages", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          session,
          messages: {
            items: [
              {
                id: "msg-1",
                session_id: session.id,
                role: "user",
                content: "Hello",
                citations: [],
                metadata: {},
                created_at: "2026-11-28T00:01:00Z",
              },
            ],
            total: 1,
            skip: 0,
            limit: 100,
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const detail = await getChatSession(session.id);
    expect(detail.messages.items[0]?.content).toBe("Hello");
  });

  it("deletes a session", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteChatSession(session.id)).resolves.toBeUndefined();
  });

  it("sends a non-streaming message", async () => {
    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          user_message: {
            id: "u1",
            session_id: session.id,
            role: "user",
            content: "Q",
            citations: [],
            metadata: {},
            created_at: "2026-11-28T00:02:00Z",
          },
          assistant_message: {
            id: "a1",
            session_id: session.id,
            role: "assistant",
            content: "A",
            citations: [citation],
            metadata: {},
            created_at: "2026-11-28T00:02:01Z",
          },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const result = await sendChatMessage(session.id, "Q");
    expect(result.assistant_message.citations[0]?.source_filename).toBe(
      "guide.pdf",
    );
  });

  it("streams SSE events in order and maps payloads", async () => {
    const sse =
      `event: start\ndata: ${JSON.stringify({
        session_id: session.id,
        user_message_id: "u1",
        model: "gpt-4o-mini",
      })}\n\n` +
      `event: token\ndata: ${JSON.stringify({ text: "Hel" })}\n\n` +
      `event: token\ndata: ${JSON.stringify({ text: "lo" })}\n\n` +
      `event: citation\ndata: ${JSON.stringify(citation)}\n\n` +
      `event: complete\ndata: ${JSON.stringify({
        session_id: session.id,
        user_message_id: "u1",
        assistant_message_id: "a1",
        answer: "Hello",
        citations: [citation],
        metadata: {},
      })}\n\n`;

    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(new TextEncoder().encode(sse.slice(0, 40)));
        controller.enqueue(new TextEncoder().encode(sse.slice(40)));
        controller.close();
      },
    });

    vi.mocked(fetch).mockResolvedValueOnce(
      new Response(stream, {
        status: 200,
        headers: { "Content-Type": "text/event-stream" },
      }),
    );

    const events = [];
    for await (const event of streamChatMessage(session.id, "Hi")) {
      events.push(event);
    }

    expect(events.map((e) => e.type)).toEqual([
      "start",
      "token",
      "token",
      "citation",
      "complete",
    ]);
    expect(events[1]).toEqual({ type: "token", text: "Hel" });
    expect(events[3]).toMatchObject({
      type: "citation",
      citation: expect.objectContaining({ source_filename: "guide.pdf" }),
    });
    expect(events[4]).toMatchObject({
      type: "complete",
      answer: "Hello",
    });

    const init = vi.mocked(fetch).mock.calls[0]?.[1] as RequestInit;
    expect(init.method).toBe("POST");
    expect((init.headers as Record<string, string>).Authorization).toBe(
      "Bearer test-token",
    );
  });

  it("aborts streaming when signal fires", async () => {
    vi.mocked(fetch).mockImplementation((_url, init) => {
      const signal = init?.signal;
      return new Promise((_, reject) => {
        if (signal?.aborted) {
          reject(new DOMException("Aborted", "AbortError"));
          return;
        }
        signal?.addEventListener("abort", () => {
          reject(new DOMException("Aborted", "AbortError"));
        });
      });
    });

    const controller = new AbortController();
    const pending = streamChatMessage(session.id, "Hi", {
      signal: controller.signal,
    }).next();
    queueMicrotask(() => controller.abort());
    await expect(pending).rejects.toMatchObject({ name: "AbortError" });
  });
});
