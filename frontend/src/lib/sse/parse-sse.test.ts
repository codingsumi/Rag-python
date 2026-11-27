import { describe, expect, it } from "vitest";

import { parseSseBlocks } from "@/lib/sse/parse-sse";

describe("parseSseBlocks", () => {
  it("parses a complete event", () => {
    const { events, rest } = parseSseBlocks(
      'event: token\ndata: {"text":"Hi"}\n\n',
    );
    expect(rest).toBe("");
    expect(events).toEqual([
      { event: "token", data: '{"text":"Hi"}' },
    ]);
  });

  it("keeps incomplete events in the rest buffer", () => {
    const first = parseSseBlocks('event: token\ndata: {"tex');
    expect(first.events).toEqual([]);
    expect(first.rest).toContain('{"tex');

    const second = parseSseBlocks(`${first.rest}t":"Hi"}\n\n`);
    expect(second.events).toEqual([
      { event: "token", data: '{"text":"Hi"}' },
    ]);
    expect(second.rest).toBe("");
  });

  it("handles multiple events in one chunk", () => {
    const chunk =
      'event: start\ndata: {"session_id":"s1"}\n\n' +
      'event: token\ndata: {"text":"A"}\n\n' +
      'event: token\ndata: {"text":"B"}\n\n';
    const { events } = parseSseBlocks(chunk);
    expect(events.map((e) => e.event)).toEqual(["start", "token", "token"]);
  });

  it("joins multi-line data fields", () => {
    const { events } = parseSseBlocks(
      "event: error\ndata: {\"message\":\"line1\"}\n\n",
    );
    expect(events[0]?.data).toBe('{"message":"line1"}');
  });

  it("ignores comment lines", () => {
    const { events } = parseSseBlocks(
      ': keep-alive\n\nevent: token\ndata: {"text":"x"}\n\n',
    );
    expect(events).toHaveLength(1);
    expect(events[0]?.event).toBe("token");
  });
});
