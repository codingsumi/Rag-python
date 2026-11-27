import { describe, expect, it } from "vitest";

import { ApiError, parseApiErrorDetail } from "@/lib/api/errors";

describe("parseApiErrorDetail", () => {
  it("reads string detail", () => {
    expect(parseApiErrorDetail({ detail: "Invalid email or password" }, "x")).toBe(
      "Invalid email or password",
    );
  });

  it("joins validation array detail", () => {
    expect(
      parseApiErrorDetail(
        { detail: [{ msg: "Field required" }, { msg: "Too short" }] },
        "fallback",
      ),
    ).toBe("Field required; Too short");
  });

  it("falls back when detail missing", () => {
    expect(parseApiErrorDetail({}, "Request failed")).toBe("Request failed");
  });
});

describe("ApiError", () => {
  it("exposes status and detail", () => {
    const error = new ApiError(401, "Unauthorized");
    expect(error.status).toBe(401);
    expect(error.detail).toBe("Unauthorized");
    expect(error.message).toBe("Unauthorized");
  });
});
