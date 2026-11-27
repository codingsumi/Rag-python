import { describe, expect, it } from "vitest";

import { loginSchema, registerSchema } from "@/lib/validation/auth";

describe("loginSchema", () => {
  it("accepts valid credentials", () => {
    const result = loginSchema.safeParse({
      email: "user@example.com",
      password: "secret",
    });
    expect(result.success).toBe(true);
  });

  it("rejects invalid email", () => {
    const result = loginSchema.safeParse({
      email: "not-an-email",
      password: "secret",
    });
    expect(result.success).toBe(false);
  });

  it("rejects empty password", () => {
    const result = loginSchema.safeParse({
      email: "user@example.com",
      password: "",
    });
    expect(result.success).toBe(false);
  });
});

describe("registerSchema", () => {
  it("requires matching passwords and min length", () => {
    expect(
      registerSchema.safeParse({
        email: "user@example.com",
        password: "short",
        confirmPassword: "short",
      }).success,
    ).toBe(false);

    expect(
      registerSchema.safeParse({
        email: "user@example.com",
        password: "longenough",
        confirmPassword: "different1",
      }).success,
    ).toBe(false);

    expect(
      registerSchema.safeParse({
        email: "user@example.com",
        password: "longenough",
        confirmPassword: "longenough",
      }).success,
    ).toBe(true);
  });
});
