/**
 * Incremental Server-Sent Events parser.
 * Does not assume each network chunk contains a complete event.
 */

export type SseBlock = {
  event: string;
  data: string;
};

/**
 * Parse complete SSE blocks from a buffer.
 * Returns remaining incomplete text in `rest`.
 */
export function parseSseBlocks(
  buffer: string,
  options: { flush?: boolean } = {},
): { events: SseBlock[]; rest: string } {
  const normalized = buffer.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  const events: SseBlock[] = [];

  let splitAt = 0;
  while (true) {
    const separator = normalized.indexOf("\n\n", splitAt);
    if (separator === -1) break;
    const raw = normalized.slice(splitAt, separator);
    splitAt = separator + 2;
    const parsed = parseOneBlock(raw);
    if (parsed) events.push(parsed);
  }

  let rest = normalized.slice(splitAt);
  if (options.flush && rest.trim()) {
    const parsed = parseOneBlock(rest);
    if (parsed) events.push(parsed);
    rest = "";
  }

  return { events, rest };
}

function parseOneBlock(raw: string): SseBlock | null {
  if (!raw.trim()) return null;

  let event = "message";
  const dataLines: string[] = [];

  for (const line of raw.split("\n")) {
    if (!line || line.startsWith(":")) continue;
    if (line.startsWith("event:")) {
      event = line.slice(6).trim();
      continue;
    }
    if (line.startsWith("data:")) {
      // Spec: optional single space after colon
      const value = line.slice(5).startsWith(" ")
        ? line.slice(6)
        : line.slice(5);
      dataLines.push(value);
    }
  }

  if (dataLines.length === 0 && event === "message") {
    return null;
  }

  return {
    event,
    data: dataLines.join("\n"),
  };
}
