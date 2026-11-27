import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RegisterForm } from "@/components/auth/register-form";
import { ApiError } from "@/lib/api/errors";

const registerAccount = vi.fn();
const push = vi.fn();

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push }),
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

vi.mock("@/lib/auth/auth-context", () => ({
  useAuth: () => ({
    login: vi.fn(),
    register: registerAccount,
    logout: vi.fn(),
    user: null,
    status: "unauthenticated",
    refreshUser: vi.fn(),
  }),
}));

describe("RegisterForm", () => {
  beforeEach(() => {
    registerAccount.mockReset();
    push.mockReset();
  });

  it("rejects mismatched passwords", async () => {
    const user = userEvent.setup();
    render(<RegisterForm />);

    await user.type(screen.getByLabelText(/^email$/i), "user@example.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "password999");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(await screen.findByText(/passwords do not match/i)).toBeInTheDocument();
    expect(registerAccount).not.toHaveBeenCalled();
  });

  it("registers and redirects to login", async () => {
    registerAccount.mockResolvedValueOnce(undefined);
    const user = userEvent.setup();
    render(<RegisterForm />);

    await user.type(screen.getByLabelText(/^email$/i), "user@example.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "password123");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    await waitFor(() => {
      expect(registerAccount).toHaveBeenCalledWith({
        email: "user@example.com",
        password: "password123",
      });
    });
    expect(push).toHaveBeenCalledWith("/login?registered=1");
  });

  it("shows conflict errors from API", async () => {
    registerAccount.mockRejectedValueOnce(
      new ApiError(409, "Email already registered"),
    );
    const user = userEvent.setup();
    render(<RegisterForm />);

    await user.type(screen.getByLabelText(/^email$/i), "user@example.com");
    await user.type(screen.getByLabelText(/^password$/i), "password123");
    await user.type(screen.getByLabelText(/confirm password/i), "password123");
    await user.click(screen.getByRole("button", { name: /create account/i }));

    expect(
      await screen.findByText("Email already registered"),
    ).toBeInTheDocument();
  });
});
