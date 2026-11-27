import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { KnowledgeBaseDetail } from "@/components/knowledge-bases/knowledge-base-detail";
import { clearAccessToken, setAccessToken } from "@/lib/auth/token-store";

const routerMocks = vi.hoisted(() => {
  const replace = vi.fn();
  const push = vi.fn();
  return { replace, push, router: { replace, push } };
});

vi.mock("next/navigation", () => ({
  useRouter: () => routerMocks.router,
}));

vi.mock("next/link", () => ({
  default: ({
    children,
    href,
  }: {
    children: React.ReactNode;
    href: string;
  }) => <a href={href}>{children}</a>,
}));

vi.mock("sonner", () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

vi.mock("@/lib/auth/auth-context", () => ({
  useAuth: () => ({
    logout: vi.fn(),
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
  description: "Helpful",
  created_at: "2026-11-28T00:00:00Z",
  updated_at: "2026-11-28T01:00:00Z",
};

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("KnowledgeBaseDetail", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
    routerMocks.replace.mockReset();
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("renders detail data", async () => {
    vi.mocked(fetch).mockResolvedValue(jsonResponse(kb));
    render(<KnowledgeBaseDetail knowledgeBaseId={kb.id} />);
    expect(
      await screen.findByRole("heading", { name: "Docs" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Helpful")).toBeInTheDocument();
  });

  it("shows ownership 404", async () => {
    vi.mocked(fetch).mockResolvedValue(
      jsonResponse({ detail: "Knowledge base not found" }, 404),
    );
    render(<KnowledgeBaseDetail knowledgeBaseId={kb.id} />);
    expect(
      await screen.findByText(/knowledge base not found/i),
    ).toBeInTheDocument();
  });

  it("deletes and returns to dashboard", async () => {
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "DELETE") {
        return new Response(null, { status: 204 });
      }
      if (url.includes(kb.id)) {
        return jsonResponse(kb);
      }
      return jsonResponse({ detail: "not found" }, 404);
    });

    const user = userEvent.setup();
    render(<KnowledgeBaseDetail knowledgeBaseId={kb.id} />);
    await screen.findByRole("heading", { name: "Docs" });

    await user.click(screen.getByRole("button", { name: /^delete$/i }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: /^delete$/i }));

    await waitFor(() => {
      expect(routerMocks.replace).toHaveBeenCalledWith("/dashboard");
    });
    expect(
      vi.mocked(fetch).mock.calls.some(([, init]) => init?.method === "DELETE"),
    ).toBe(true);
  });
});
