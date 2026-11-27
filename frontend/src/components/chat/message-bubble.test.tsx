import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { MessageBubble } from "@/components/chat/message-bubble";

describe("MessageBubble", () => {
  it("renders user content", () => {
    render(
      <MessageBubble
        role="user"
        content="What is RAG?"
        createdAt="2026-11-28T12:00:00Z"
      />,
    );
    expect(screen.getByText("What is RAG?")).toBeInTheDocument();
  });

  it("shows streaming caret and hides copy while streaming", () => {
    render(<MessageBubble role="assistant" content="Partial" streaming />);
    expect(screen.getByText(/Partial/)).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /copy/i }),
    ).not.toBeInTheDocument();
  });

  it("shows copy control for completed assistant messages", () => {
    render(<MessageBubble role="assistant" content="Final answer" />);
    expect(screen.getByText("Final answer")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /copy/i })).toBeInTheDocument();
  });
});
