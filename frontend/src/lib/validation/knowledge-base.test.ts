import { describe, expect, it } from "vitest";

import { knowledgeBaseFormSchema } from "@/lib/validation/knowledge-base";

describe("knowledgeBaseFormSchema", () => {
  it("accepts a valid name and description", () => {
    const result = knowledgeBaseFormSchema.safeParse({
      name: "  Product docs  ",
      description: "Helpful context",
    });
    expect(result.success).toBe(true);
    if (result.success) {
      expect(result.data.name).toBe("Product docs");
      expect(result.data.description).toBe("Helpful context");
    }
  });

  it("rejects blank names", () => {
    expect(
      knowledgeBaseFormSchema.safeParse({ name: "   ", description: "" })
        .success,
    ).toBe(false);
  });

  it("rejects overly long names", () => {
    expect(
      knowledgeBaseFormSchema.safeParse({
        name: "x".repeat(256),
        description: "",
      }).success,
    ).toBe(false);
  });
});
