"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { ChatComposer } from "@/components/chat/chat-composer";
import { ChatSidebar } from "@/components/chat/chat-sidebar";
import { DeleteSessionDialog } from "@/components/chat/delete-session-dialog";
import { MessageBubble } from "@/components/chat/message-bubble";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useSessionError } from "@/hooks/use-session-error";
import {
  createChatSession,
  getChatSession,
  listChatSessions,
  streamChatMessage,
  type ChatMessage,
  type ChatSession,
  type Citation,
} from "@/lib/api/chat";
import { getErrorMessage } from "@/lib/api/error-ui";
import {
  listKnowledgeBases,
  type KnowledgeBase,
} from "@/lib/api/knowledge-bases";
import { ApiError } from "@/lib/api/errors";

type LocalMessage = {
  key: string;
  id?: string;
  role: "user" | "assistant";
  content: string;
  createdAt?: string | null;
  citations?: Citation[];
  streaming?: boolean;
};

export function ChatWorkspace() {
  const handleSessionError = useSessionError();
  const handleSessionErrorRef = useRef(handleSessionError);
  useEffect(() => {
    handleSessionErrorRef.current = handleSessionError;
  }, [handleSessionError]);

  const [knowledgeBases, setKnowledgeBases] = useState<KnowledgeBase[]>([]);
  const [selectedKbId, setSelectedKbId] = useState("");
  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [selectedSessionId, setSelectedSessionId] = useState<string | null>(
    null,
  );
  const [messages, setMessages] = useState<LocalMessage[]>([]);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [creating, setCreating] = useState(false);
  const [streaming, setStreaming] = useState(false);
  const [bootstrapError, setBootstrapError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<ChatSession | null>(null);

  const abortRef = useRef<AbortController | null>(null);
  const sendingRef = useRef(false);
  const loadGenerationRef = useRef(0);
  const bottomRef = useRef<HTMLDivElement | null>(null);

  const scrollToBottom = useCallback(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, scrollToBottom]);

  const refreshSessions = useCallback(async () => {
    const data = await listChatSessions({ skip: 0, limit: 50 });
    setSessions(data.items ?? []);
    return data.items ?? [];
  }, []);

  const bootstrap = useCallback(async () => {
    setSessionsLoading(true);
    setBootstrapError(null);
    try {
      const [kbData, sessionItems] = await Promise.all([
        listKnowledgeBases({ skip: 0, limit: 100 }),
        refreshSessions(),
      ]);
      const kbs = kbData.items ?? [];
      setKnowledgeBases(kbs);
      if (kbs[0]) setSelectedKbId(kbs[0].id);
      if (sessionItems[0]) setSelectedSessionId(sessionItems[0].id);
    } catch (error) {
      setBootstrapError(getErrorMessage(error, "Unable to load chat"));
      await handleSessionErrorRef.current(error, "Unable to load chat");
    } finally {
      setSessionsLoading(false);
    }
  }, [refreshSessions]);

  useEffect(() => {
    // Initial authenticated bootstrap for KB + session lists.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- async data load
    void bootstrap();
    return () => {
      abortRef.current?.abort();
    };
  }, [bootstrap]);

  const loadMessages = useCallback(
    async (sessionId: string, generation: number) => {
      setMessagesLoading(true);
      try {
        const detail = await getChatSession(sessionId, {
          skip: 0,
          limit: 100,
        });
        if (loadGenerationRef.current !== generation) return;
        // Do not clobber an in-flight stream for this session.
        if (sendingRef.current) return;
        setMessages(
          (detail.messages.items ?? []).map((message: ChatMessage) => ({
            key: message.id,
            id: message.id,
            role: message.role,
            content: message.content,
            createdAt: message.created_at,
            citations: message.citations ?? [],
          })),
        );
      } catch (error) {
        if (loadGenerationRef.current !== generation) return;
        if (error instanceof ApiError && error.status === 404) {
          setSelectedSessionId(null);
          setMessages([]);
          toast.error("Chat session not found");
          void refreshSessions();
        } else {
          await handleSessionErrorRef.current(
            error,
            "Unable to load messages",
          );
        }
      } finally {
        if (loadGenerationRef.current === generation) {
          setMessagesLoading(false);
        }
      }
    },
    [refreshSessions],
  );

  useEffect(() => {
    if (!selectedSessionId) {
      return;
    }
    const generation = loadGenerationRef.current + 1;
    loadGenerationRef.current = generation;
    void loadMessages(selectedSessionId, generation);
  }, [selectedSessionId, loadMessages]);

  const onNewChat = async () => {
    if (!selectedKbId || creating) return;
    setCreating(true);
    try {
      const kb = knowledgeBases.find((item) => item.id === selectedKbId);
      const session = await createChatSession({
        knowledge_base_id: selectedKbId,
        title: kb ? `Chat · ${kb.name}` : "New chat",
      });
      await refreshSessions();
      setSelectedSessionId(session.id);
      setMessages([]);
      toast.success("Chat created");
    } catch (error) {
      await handleSessionError(error, "Unable to create chat");
    } finally {
      setCreating(false);
    }
  };

  const onStop = () => {
    abortRef.current?.abort();
  };

  const onSend = async (content: string) => {
    if (sendingRef.current || streaming) return;
    if (!selectedSessionId) {
      toast.error("Create or select a chat first");
      return;
    }

    sendingRef.current = true;
    setStreaming(true);

    const userKey = `local-user-${Date.now()}`;
    const assistantKey = `local-assistant-${Date.now()}`;

    setMessages((prev) => [
      ...prev,
      {
        key: userKey,
        role: "user",
        content,
        createdAt: new Date().toISOString(),
      },
      {
        key: assistantKey,
        role: "assistant",
        content: "",
        citations: [],
        streaming: true,
      },
    ]);

    const controller = new AbortController();
    abortRef.current = controller;

    let sawComplete = false;
    let streamError: string | null = null;

    try {
      for await (const event of streamChatMessage(
        selectedSessionId,
        content,
        { signal: controller.signal },
      )) {
        if (event.type === "start") {
          setMessages((prev) =>
            prev.map((message) =>
              message.key === userKey
                ? { ...message, id: event.user_message_id }
                : message,
            ),
          );
        } else if (event.type === "token") {
          setMessages((prev) =>
            prev.map((message) =>
              message.key === assistantKey
                ? {
                    ...message,
                    content: `${message.content}${event.text}`,
                    streaming: true,
                  }
                : message,
            ),
          );
        } else if (event.type === "citation") {
          setMessages((prev) =>
            prev.map((message) =>
              message.key === assistantKey
                ? {
                    ...message,
                    citations: [...(message.citations ?? []), event.citation],
                  }
                : message,
            ),
          );
        } else if (event.type === "complete") {
          sawComplete = true;
          setMessages((prev) =>
            prev.map((message) =>
              message.key === assistantKey
                ? {
                    ...message,
                    id: event.assistant_message_id,
                    content: event.answer,
                    citations: event.citations,
                    streaming: false,
                    createdAt: new Date().toISOString(),
                  }
                : message.key === userKey
                  ? { ...message, id: event.user_message_id }
                  : message,
            ),
          );
          void refreshSessions();
        } else if (event.type === "error") {
          streamError = event.message;
        }
      }

      if (!sawComplete) {
        setMessages((prev) =>
          prev.filter((message) => message.key !== assistantKey),
        );
        if (streamError) {
          toast.error(streamError);
        } else if (!controller.signal.aborted) {
          toast.error("Answer stream ended before completion");
        } else {
          toast.message("Generation stopped");
        }
      }
    } catch (error) {
      setMessages((prev) =>
        prev.filter((message) => message.key !== assistantKey),
      );
      if ((error as Error)?.name === "AbortError") {
        toast.message("Generation stopped");
      } else {
        await handleSessionError(error, "Unable to stream answer");
      }
    } finally {
      sendingRef.current = false;
      setStreaming(false);
      abortRef.current = null;
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-3.5rem)] flex-col md:flex-row">
      <div className="h-64 shrink-0 border-b border-slate-200 md:h-auto md:border-b-0">
        <ChatSidebar
          sessions={sessions}
          knowledgeBases={knowledgeBases}
          selectedSessionId={selectedSessionId}
          selectedKbId={selectedKbId}
          loading={sessionsLoading}
          creating={creating}
          onSelectSession={(id) => {
            if (streaming) onStop();
            setSelectedSessionId(id);
          }}
          onSelectKb={setSelectedKbId}
          onNewChat={() => void onNewChat()}
          onDeleteSession={setDeleteTarget}
        />
      </div>

      <section className="flex min-h-0 flex-1 flex-col bg-slate-50/60">
        {bootstrapError ? (
          <div className="p-4">
            <Alert variant="destructive">
              <AlertDescription>{bootstrapError}</AlertDescription>
            </Alert>
          </div>
        ) : null}

        {!selectedSessionId && !sessionsLoading ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 px-4 text-center">
            <p className="text-base font-medium text-slate-800">
              Start a grounded conversation
            </p>
            <p className="max-w-md text-sm text-muted-foreground">
              Select a knowledge base and create a new chat to ask questions
              about your documents.
            </p>
            <Button
              type="button"
              onClick={() => void onNewChat()}
              disabled={!selectedKbId || creating}
            >
              New chat
            </Button>
          </div>
        ) : null}

        {selectedSessionId ? (
          <>
            <div className="flex-1 space-y-4 overflow-y-auto px-3 py-4 sm:px-6">
              {messagesLoading ? (
                <div className="mx-auto max-w-3xl space-y-3">
                  <Skeleton className="h-16 w-2/3 ml-auto" />
                  <Skeleton className="h-24 w-3/4" />
                </div>
              ) : null}

              {!messagesLoading && messages.length === 0 ? (
                <div className="mx-auto flex max-w-3xl flex-col items-center justify-center py-16 text-center">
                  <p className="text-sm font-medium text-slate-800">
                    No messages yet
                  </p>
                  <p className="mt-1 text-sm text-muted-foreground">
                    Ask a question to retrieve grounded answers with citations.
                  </p>
                </div>
              ) : null}

              {!messagesLoading
                ? messages.map((message) => (
                    <div key={message.key} className="mx-auto max-w-3xl">
                      <MessageBubble
                        role={message.role}
                        content={message.content}
                        createdAt={message.createdAt}
                        citations={message.citations}
                        streaming={message.streaming}
                      />
                    </div>
                  ))
                : null}
              <div ref={bottomRef} />
            </div>
            <ChatComposer
              disabled={!selectedSessionId || messagesLoading}
              streaming={streaming}
              onSend={(content) => void onSend(content)}
              onStop={onStop}
            />
          </>
        ) : null}
      </section>

      <DeleteSessionDialog
        session={deleteTarget}
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        onDeleted={(id) => {
          setSessions((prev) => prev.filter((session) => session.id !== id));
          if (selectedSessionId === id) {
            setSelectedSessionId(null);
            setMessages([]);
          }
        }}
      />
    </div>
  );
}
