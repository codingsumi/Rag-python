import { beforeEach, describe, expect, it } from "vitest";

import {
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from "@/lib/auth/token-store";

describe("token-store", () => {
  beforeEach(() => {
    clearAccessToken();
  });

  it("stores access token in memory only", () => {
    expect(getAccessToken()).toBeNull();
    setAccessToken("access-abc");
    expect(getAccessToken()).toBe("access-abc");
    clearAccessToken();
    expect(getAccessToken()).toBeNull();
  });
});
