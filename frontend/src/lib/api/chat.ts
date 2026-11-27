import { apiRequest, tryRefreshSession } from "@/lib/api/client";
import { getApiBaseUrl } from "@/lib/api/config";
import { ApiError, parseApiErrorDetail } from "@/lib/api/errors";
import { getAccessToken } from "@/lib/auth/token-store";
import { parseSseBlocks, type SseBlock } from "@/lib/sse/parse-sse";

/** Aligned with backend `app/schemas/chat.py`. */

export type ChatSession = {
  id: string;
  user_id: string;
  knowledge_base_id: string;
  title: string;
  created_at: string;
  updated_at: string;
};

export type ChatSessionListResponse = {
  items: ChatSession[];
  total: number;
  skip: number;
  limit: number;
};

export type Citation = {
  document_id: string;
  chunk_id: string;
  chunk_index: number;
  source_filename: string | null;
  source_format: string | null;
  page_number: number | null;
  page_numbers: number[];
  section_indexes: number[];
  start_char: number | null;
  end_char: number | null;
};

export type ChatMessage = {
  id: string;
  session_id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  metadata: Record<string, unknown>;
  created_at: string;
};

export type ChatMessageListResponse = {
  items: ChatMessage[];
  total: number;
  skip: number;
  limit: number;
};

export type ChatSessionDetailResponse = {
  session: ChatSession;
  messages: ChatMessageListResponse;
};

export type ChatMessageExchangeResponse = {
  user_message: ChatMessage;
  assistant_message: ChatMessage;
};

export type StreamStartEvent = {
  type: "start";
  session_id: string;
  user_message_id: string;
  model: string;
};

export type StreamTokenEvent = {
  type: "token";
  text: string;
};

export type StreamCitationEvent = {
  type: "citation";
  citation: Citation;
};

export type StreamCompleteEvent = {
  type: "complete";
  session_id: string;
  user_message_id: string;
  assistant_message_id: string;
  answer: string;
  citations: Citation[];
  metadata: Record<string, unknown>;
};

export type StreamErrorEvent = {
  type: "error";
  message: string;
};

export type StreamChatEvent =
  | StreamStartEvent
  | StreamTokenEvent
  | StreamCitationEvent
  | StreamCompleteEvent
  | StreamErrorEvent;

export async function listChatSessions(params: {
  skip?: number;
  limit?: number;
} = {}): Promise<ChatSessionListResponse> {
  const skip = params.skip ?? 0;
  const limit = params.limit ?? 50;
  const query = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  return apiRequest<ChatSessionListResponse>(
    `/api/v1/chat/sessions?${query.toString()}`,
    { auth: true },
  );
}

export async function createChatSession(payload: {
  knowledge_base_id: string;
  title?: string;
}): Promise<ChatSession> {
  return apiRequest<ChatSession>("/api/v1/chat/sessions", {
    method: "POST",
    auth: true,
    body: {
      knowledge_base_id: payload.knowledge_base_id,
      title: payload.title ?? "New chat",
    },
  });
}

export async function getChatSession(
  sessionId: string,
  params: { skip?: number; limit?: number } = {},
): Promise<ChatSessionDetailResponse> {
  const skip = params.skip ?? 0;
  const limit = params.limit ?? 100;
  const query = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  return apiRequest<ChatSessionDetailResponse>(
    `/api/v1/chat/sessions/${sessionId}?${query.toString()}`,
    { auth: true },
  );
}

export async function deleteChatSession(sessionId: string): Promise<void> {
  await apiRequest<void>(`/api/v1/chat/sessions/${sessionId}`, {
    method: "DELETE",
    auth: true,
  });
}

export async function sendChatMessage(
  sessionId: string,
  content: string,
): Promise<ChatMessageExchangeResponse> {
  return apiRequest<ChatMessageExchangeResponse>(
    `/api/v1/chat/sessions/${sessionId}/messages`,
    {
      method: "POST",
      auth: true,
      body: { content },
    },
  );
}

function mapSseBlock(block: SseBlock): StreamChatEvent | null {
  let payload: unknown = {};
  try {
    payload = block.data ? JSON.parse(block.data) : {};
  } catch {
    payload = {};
  }
  const data = (payload ?? {}) as Record<string, unknown>;

  switch (block.event) {
    case "start":
      return {
        type: "start",
        session_id: String(data.session_id ?? ""),
        user_message_id: String(data.user_message_id ?? ""),
        model: String(data.model ?? ""),
      };
    case "token":
      return {
        type: "token",
        text: String(data.text ?? ""),
      };
    case "citation":
      return {
        type: "citation",
        citation: data as unknown as Citation,
      };
    case "complete":
      return {
        type: "complete",
        session_id: String(data.session_id ?? ""),
        user_message_id: String(data.user_message_id ?? ""),
        assistant_message_id: String(data.assistant_message_id ?? ""),
        answer: String(data.answer ?? ""),
        citations: Array.isArray(data.citations)
          ? (data.citations as Citation[])
          : [],
        metadata:
          data.metadata && typeof data.metadata === "object"
            ? (data.metadata as Record<string, unknown>)
            : {},
      };
    case "error":
      return {
        type: "error",
        message: String(data.message ?? "Failed to generate an answer"),
      };
    default:
      return null;
  }
}

async function openStream(
  sessionId: string,
  content: string,
  signal: AbortSignal | undefined,
  skipRefresh: boolean,
): Promise<Response> {
  const headers: Record<string, string> = {
    Accept: "text/event-stream",
    "Content-Type": "application/json",
  };
  const token = getAccessToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const response = await fetch(
    `${getApiBaseUrl()}/api/v1/chat/sessions/${sessionId}/messages/stream`,
    {
      method: "POST",
      headers,
      body: JSON.stringify({ content }),
      signal,
    },
  );

  if (response.status === 401 && !skipRefresh) {
    const refreshed = await tryRefreshSession();
    if (refreshed) {
      return openStream(sessionId, content, signal, true);
    }
  }

  return response;
}

/**
 * Stream a chat turn via SSE. Uses fetch + AbortSignal (not EventSource)
 * so Bearer auth works on POST.
 */
export async function* streamChatMessage(
  sessionId: string,
  content: string,
  options: { signal?: AbortSignal } = {},
): AsyncGenerator<StreamChatEvent> {
  const response = await openStream(
    sessionId,
    content,
    options.signal,
    false,
  );

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      payload = null;
    }
    throw new ApiError(
      response.status,
      parseApiErrorDetail(payload, response.statusText || "Stream failed"),
    );
  }

  if (!response.body) {
    throw new ApiError(0, "Streaming response body missing");
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const { events, rest } = parseSseBlocks(buffer);
      buffer = rest;
      for (const block of events) {
        const mapped = mapSseBlock(block);
        if (mapped) yield mapped;
      }
    }
    buffer += decoder.decode();
    const { events } = parseSseBlocks(buffer, { flush: true });
    for (const block of events) {
      const mapped = mapSseBlock(block);
      if (mapped) yield mapped;
    }
  } finally {
    reader.releaseLock();
  }
}
