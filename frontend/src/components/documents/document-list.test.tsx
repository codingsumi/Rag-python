import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentList } from "@/components/documents/document-list";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const authMocks = vi.hoisted(() => {
  const replace = vi.fn();
  const push = vi.fn();
  return {
    logout: vi.fn(),
    replace,
    push,
    router: { replace, push },
  };
});

vi.mock("next/navigation", () => ({
  useRouter: () => authMocks.router,
}));

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn(), message: vi.fn() },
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

const kbId = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const doc = {
  id: "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb",
  knowledge_base_id: kbId,
  filename: "notes.pdf",
  file_type: "application/pdf",
  file_size: 2048,
  status: "completed" as const,
  error_message: null,
  processing_started_at: null,
  processing_completed_at: "2026-11-28T00:02:00Z",
  processing_attempts: 1,
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T00:02:00Z",
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("DocumentList", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("token");
    authMocks.logout.mockReset();
    authMocks.replace.mockReset();
    authMocks.logout.mockResolvedValue(undefined);
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("shows empty state", async () => {
    vi.mocked(fetch).mockResolvedValue(
      jsonResponse({ items: [], total: 0, skip: 0, limit: 10 }),
    );
    render(<DocumentList knowledgeBaseId={kbId} />);
    expect(await screen.findByText(/no documents yet/i)).toBeInTheDocument();
  });

  it("lists documents with status", async () => {
    vi.mocked(fetch).mockResolvedValue(
      jsonResponse({ items: [doc], total: 1, skip: 0, limit: 10 }),
    );
    render(<DocumentList knowledgeBaseId={kbId} />);
    expect(await screen.findByText("notes.pdf")).toBeInTheDocument();
    expect(screen.getByText("Completed")).toBeInTheDocument();
  });

  it("deletes a document and refreshes", async () => {
    let deleted = false;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "DELETE") {
        deleted = true;
        return new Response(null, { status: 204 });
      }
      if (url.includes("/documents") && !url.includes("/status")) {
        return jsonResponse({
          items: deleted ? [] : [doc],
          total: deleted ? 0 : 1,
          skip: 0,
          limit: 10,
        });
      }
      return jsonResponse({ detail: "not found" }, 404);
    });

    const user = userEvent.setup();
    render(<DocumentList knowledgeBaseId={kbId} />);
    await screen.findByText("notes.pdf");
    await user.click(screen.getByRole("button", { name: /^delete$/i }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /^delete$/i }));

    await waitFor(() => {
      expect(screen.getByText(/no documents yet/i)).toBeInTheDocument();
    });
  });

  it("logs out on 401 when listing", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/auth/refresh")) {
        return jsonResponse({ detail: "Invalid refresh token" }, 401);
      }
      return jsonResponse({ detail: "Unauthorized" }, 401);
    });

    render(<DocumentList knowledgeBaseId={kbId} />);
    expect(await screen.findByText(/session expired/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(authMocks.logout).toHaveBeenCalled();
      expect(authMocks.replace).toHaveBeenCalledWith("/login");
    });
  });
});
