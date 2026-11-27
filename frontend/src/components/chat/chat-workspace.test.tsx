import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ChatWorkspace } from "@/components/chat/chat-workspace";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const authMocks = vi.hoisted(() => {
  const replace = vi.fn();
  return {
    logout: vi.fn(),
    replace,
    router: { replace, push: vi.fn() },
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => authMocks.router,
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
    message: vi.fn(),
  },
}));

vi.mock("@/lib/auth/auth-context", () => ({
  useAuth: () => ({
    logout: authMocks.logout,
    user: { email: "user@example.com" },
    status: "authenticated",
    login: vi.fn(),
    register: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

const kb = {
  id: "11111111-1111-1111-1111-111111111111",
  user_id: "22222222-2222-2222-2222-222222222222",
  name: "Docs",
  description: null,
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
};

const session = {
  id: "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa",
  user_id: kb.user_id,
  knowledge_base_id: kb.id,
  title: "Chat · Docs",
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:00:00Z",
};

const citation = {
  document_id: "dddddddd-dddd-dddd-dddd-dddddddddddd",
  chunk_id: "eeeeeeee-eeee-eeee-eeee-eeeeeeeeeeee",
  chunk_index: 1,
  source_filename: "policy.pdf",
  source_format: "pdf",
  page_number: 2,
  page_numbers: [2],
  section_indexes: [],
  start_char: null,
  end_char: null,
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function sseResponse(chunks: string[]) {
  const stream = new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(new TextEncoder().encode(chunk));
      }
      controller.close();
    },
  });
  return new Response(stream, {
    status: 200,
    headers: { "Content-Type": "text/event-stream" },
  });
}

describe("ChatWorkspace", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
    authMocks.logout.mockReset();
    authMocks.replace.mockReset();
    authMocks.logout.mockResolvedValue(undefined);
    Element.prototype.scrollIntoView = vi.fn();
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("bootstraps empty state when there are no sessions", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/knowledge-bases")) {
        return jsonResponse({ items: [kb], total: 1, skip: 0, limit: 100 });
      }
      if (url.includes("/chat/sessions") && !url.includes("/messages")) {
        return jsonResponse({ items: [], total: 0, skip: 0, limit: 50 });
      }
      return jsonResponse({ detail: "unexpected" }, 500);
    });

    render(<ChatWorkspace />);

    expect(
      await screen.findByText(/start a grounded conversation/i),
    ).toBeInTheDocument();
    const newChatButtons = screen.getAllByRole("button", {
      name: /new chat/i,
    });
    expect(newChatButtons.length).toBeGreaterThan(0);
    expect(newChatButtons[0]).toBeEnabled();
  });

  it("creates a session, streams tokens, and shows citations", async () => {
    const user = userEvent.setup();
    let created = false;
    let listedAfterCreate = false;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.includes("/knowledge-bases")) {
        return jsonResponse({ items: [kb], total: 1, skip: 0, limit: 100 });
      }

      if (
        url.includes("/chat/sessions") &&
        method === "POST" &&
        !url.includes("/messages")
      ) {
        created = true;
        return jsonResponse(session, 201);
      }

      if (
        url.includes(`/chat/sessions/${session.id}`) &&
        !url.includes("/messages") &&
        method === "GET"
      ) {
        return jsonResponse({
          session,
          messages: { items: [], total: 0, skip: 0, limit: 100 },
        });
      }

      if (
        (url.includes("/chat/sessions?") || /\/chat\/sessions\/?$/.test(url)) &&
        method === "GET"
      ) {
        if (created) listedAfterCreate = true;
        return jsonResponse({
          items: created ? [session] : [],
          total: created ? 1 : 0,
          skip: 0,
          limit: 50,
        });
      }

      if (url.includes("/messages/stream") && method === "POST") {
        const sse =
          `event: start\ndata: ${JSON.stringify({
            session_id: session.id,
            user_message_id: "u1",
            model: "gpt-4o-mini",
          })}\n\n` +
          `event: token\ndata: ${JSON.stringify({ text: "Grounded " })}\n\n` +
          `event: token\ndata: ${JSON.stringify({ text: "answer" })}\n\n` +
          `event: citation\ndata: ${JSON.stringify(citation)}\n\n` +
          `event: complete\ndata: ${JSON.stringify({
            session_id: session.id,
            user_message_id: "u1",
            assistant_message_id: "a1",
            answer: "Grounded answer",
            citations: [citation],
            metadata: {},
          })}\n\n`;
        return sseResponse([sse]);
      }

      return jsonResponse({ detail: `unexpected ${method} ${url}` }, 500);
    });

    render(<ChatWorkspace />);

    const newChatButtons = await screen.findAllByRole("button", {
      name: /new chat/i,
    });
    await user.click(newChatButtons[0]!);

    await waitFor(() => expect(listedAfterCreate).toBe(true));
    expect(await screen.findByText(/no messages yet/i)).toBeInTheDocument();

    const composer = await screen.findByPlaceholderText(/ask a question/i);
    await waitFor(() => expect(composer).toBeEnabled());
    await user.type(composer, "What is the policy?");
    await user.click(screen.getByRole("button", { name: /^send$/i }));

    expect(await screen.findByText("What is the policy?")).toBeInTheDocument();
    expect(await screen.findByText("Grounded answer")).toBeInTheDocument();
    expect(screen.getByText("policy.pdf")).toBeInTheDocument();
    expect(screen.getByText(/chunk 1/)).toBeInTheDocument();
  });

  it("prevents duplicate submissions while streaming", async () => {
    const user = userEvent.setup();
    let streamStarts = 0;
    const streamGate: { release: (() => void) | null } = { release: null };

    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.includes("/knowledge-bases")) {
        return jsonResponse({ items: [kb], total: 1, skip: 0, limit: 100 });
      }
      if (
        (url.includes("/chat/sessions?") || /\/chat\/sessions\/?$/.test(url)) &&
        method === "GET"
      ) {
        return jsonResponse({ items: [session], total: 1, skip: 0, limit: 50 });
      }
      if (
        url.includes(`/chat/sessions/${session.id}`) &&
        !url.includes("/messages") &&
        method === "GET"
      ) {
        return jsonResponse({
          session,
          messages: { items: [], total: 0, skip: 0, limit: 100 },
        });
      }
      if (url.includes("/messages/stream") && method === "POST") {
        streamStarts += 1;
        const stream = new ReadableStream({
          start(controller) {
            controller.enqueue(
              new TextEncoder().encode(
                `event: start\ndata: ${JSON.stringify({
                  session_id: session.id,
                  user_message_id: "u1",
                  model: "m",
                })}\n\n`,
              ),
            );
            streamGate.release = () => {
              controller.enqueue(
                new TextEncoder().encode(
                  `event: token\ndata: ${JSON.stringify({ text: "x" })}\n\n` +
                    `event: complete\ndata: ${JSON.stringify({
                      session_id: session.id,
                      user_message_id: "u1",
                      assistant_message_id: "a1",
                      answer: "x",
                      citations: [],
                      metadata: {},
                    })}\n\n`,
                ),
              );
              controller.close();
            };
          },
        });
        return new Response(stream, {
          status: 200,
          headers: { "Content-Type": "text/event-stream" },
        });
      }
      return jsonResponse({ detail: "unexpected" }, 500);
    });

    render(<ChatWorkspace />);

    expect(await screen.findByText(/no messages yet/i)).toBeInTheDocument();
    const composer = await screen.findByPlaceholderText(/ask a question/i);
    await waitFor(() => expect(composer).toBeEnabled());
    await user.type(composer, "First");
    await user.click(screen.getByRole("button", { name: /^send$/i }));

    expect(await screen.findByRole("button", { name: /stop/i })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^send$/i })).not.toBeInTheDocument();

    await user.type(composer, "Second");
    expect(streamStarts).toBe(1);

    streamGate.release?.();
    await waitFor(() =>
      expect(screen.getByRole("button", { name: /^send$/i })).toBeInTheDocument(),
    );
  });

  it("deletes a session after confirmation", async () => {
    const user = userEvent.setup();
    let deleted = false;

    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.includes("/knowledge-bases")) {
        return jsonResponse({ items: [kb], total: 1, skip: 0, limit: 100 });
      }
      if (url.includes(`/chat/sessions/${session.id}`) && method === "DELETE") {
        deleted = true;
        return new Response(null, { status: 204 });
      }
      if (
        url.includes(`/chat/sessions/${session.id}`) &&
        !url.includes("/messages") &&
        method === "GET"
      ) {
        return jsonResponse({
          session,
          messages: { items: [], total: 0, skip: 0, limit: 100 },
        });
      }
      if (url.includes("/chat/sessions")) {
        return jsonResponse({
          items: deleted ? [] : [session],
          total: deleted ? 0 : 1,
          skip: 0,
          limit: 50,
        });
      }
      return jsonResponse({ detail: "unexpected" }, 500);
    });

    render(<ChatWorkspace />);

    expect(await screen.findByText("Chat · Docs")).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: /delete chat · docs/i }),
    );

    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /^delete$/i }));

    await waitFor(() =>
      expect(screen.queryByText("Chat · Docs")).not.toBeInTheDocument(),
    );
  });
});
