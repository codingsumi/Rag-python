import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { KnowledgeBaseList } from "@/components/knowledge-bases/knowledge-base-list";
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

describe("KnowledgeBaseList", () => {
  beforeEach(() => {
    clearAccessToken();
    setAccessToken("test-token");
    authMocks.logout.mockReset();
    authMocks.replace.mockReset();
    authMocks.logout.mockResolvedValue(undefined);
    vi.stubGlobal("fetch", vi.fn());
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    clearAccessToken();
  });

  it("shows empty state when there are no knowledge bases", async () => {
    vi.mocked(fetch).mockResolvedValue(
      jsonResponse({ items: [], total: 0, skip: 0, limit: 10 }),
    );

    render(<KnowledgeBaseList />);

    expect(
      await screen.findByText(/no knowledge bases yet/i),
    ).toBeInTheDocument();
  });

  it("lists knowledge bases and supports pagination controls", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("skip=10")) {
        return jsonResponse({
          items: [
            {
              ...kb,
              id: "33333333-3333-3333-3333-333333333333",
              name: "More",
            },
          ],
          total: 11,
          skip: 10,
          limit: 10,
        });
      }
      return jsonResponse({ items: [kb], total: 11, skip: 0, limit: 10 });
    });

    render(<KnowledgeBaseList />);

    expect(await screen.findByText("Docs")).toBeInTheDocument();
    expect(screen.getByText(/showing 1–10 of 11/i)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /next/i }));
    expect(await screen.findByText("More")).toBeInTheDocument();
  });

  it("creates a knowledge base and refreshes the list", async () => {
    let listed = false;
    vi.mocked(fetch).mockImplementation(async (input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";
      if (method === "POST" && url.endsWith("/api/v1/knowledge-bases")) {
        return jsonResponse(kb, 201);
      }
      if (url.includes("/api/v1/knowledge-bases")) {
        if (!listed) {
          listed = true;
          return jsonResponse({ items: [], total: 0, skip: 0, limit: 10 });
        }
        return jsonResponse({ items: [kb], total: 1, skip: 0, limit: 10 });
      }
      return jsonResponse({ detail: "not found" }, 404);
    });

    const user = userEvent.setup();
    render(<KnowledgeBaseList />);

    await screen.findByText(/no knowledge bases yet/i);
    await user.click(
      screen.getAllByRole("button", { name: /create knowledge base/i })[0]!,
    );

    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText(/^name$/i), "Docs");
    await user.type(within(dialog).getByLabelText(/description/i), "Helpful");
    await user.click(within(dialog).getByRole("button", { name: /^create$/i }));

    expect(await screen.findByText("Docs")).toBeInTheDocument();
    expect(vi.mocked(fetch).mock.calls.some(([, init]) => init?.method === "POST")).toBe(
      true,
    );
  });

  it("shows API failures and logs out on 401", async () => {
    vi.mocked(fetch).mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/auth/refresh")) {
        return jsonResponse({ detail: "Invalid refresh token" }, 401);
      }
      return jsonResponse({ detail: "Unauthorized" }, 401);
    });

    render(<KnowledgeBaseList />);

    expect(await screen.findByText(/session expired/i)).toBeInTheDocument();
    await waitFor(() => {
      expect(authMocks.logout).toHaveBeenCalled();
      expect(authMocks.replace).toHaveBeenCalledWith("/login");
    });
  });
});
