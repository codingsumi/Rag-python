import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api/errors";
import { getErrorMessage, isUnauthorized } from "@/lib/api/error-ui";

describe("error-ui", () => {
  it("maps auth and not-found statuses", () => {
    expect(getErrorMessage(new ApiError(401, "x"), "fallback")).toMatch(
      /session expired/i,
    );
    expect(getErrorMessage(new ApiError(404, "Missing"), "fallback")).toBe(
      "Missing",
    );
    expect(isUnauthorized(new ApiError(401, "x"))).toBe(true);
  });

  it("maps network failures", () => {
    expect(getErrorMessage(new TypeError("Failed to fetch"), "fallback")).toMatch(
      /unable to reach/i,
    );
  });
});
