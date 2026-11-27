import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AuthGuard } from "@/components/auth/auth-guard";

const replace = vi.fn();
let status: "loading" | "authenticated" | "unauthenticated" = "loading";

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace }),
}));

vi.mock("@/lib/auth/auth-context", () => ({
  useAuth: () => ({
    status,
    user: status === "authenticated" ? { email: "a@b.com" } : null,
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
    refreshUser: vi.fn(),
  }),
}));

describe("AuthGuard", () => {
  beforeEach(() => {
    replace.mockReset();
    status = "loading";
  });

  it("shows loading state", () => {
    status = "loading";
    render(
      <AuthGuard>
        <div>Secret</div>
      </AuthGuard>,
    );
    expect(screen.getByText(/checking session/i)).toBeInTheDocument();
    expect(screen.queryByText("Secret")).not.toBeInTheDocument();
  });

  it("renders children when authenticated", () => {
    status = "authenticated";
    render(
      <AuthGuard>
        <div>Secret</div>
      </AuthGuard>,
    );
    expect(screen.getByText("Secret")).toBeInTheDocument();
  });

  it("redirects when unauthenticated", async () => {
    status = "unauthenticated";
    render(
      <AuthGuard>
        <div>Secret</div>
      </AuthGuard>,
    );
    await waitFor(() => {
      expect(replace).toHaveBeenCalledWith("/login");
    });
    expect(screen.queryByText("Secret")).not.toBeInTheDocument();
  });
});
