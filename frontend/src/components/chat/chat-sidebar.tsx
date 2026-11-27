"use client";

import { MessageSquarePlus, Trash2 } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { ChatSession } from "@/lib/api/chat";
import type { KnowledgeBase } from "@/lib/api/knowledge-bases";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

type Props = {
  sessions: ChatSession[];
  knowledgeBases: KnowledgeBase[];
  selectedSessionId: string | null;
  selectedKbId: string;
  loading?: boolean;
  creating?: boolean;
  onSelectSession: (id: string) => void;
  onSelectKb: (id: string) => void;
  onNewChat: () => void;
  onDeleteSession: (session: ChatSession) => void;
};

export function ChatSidebar({
  sessions,
  knowledgeBases,
  selectedSessionId,
  selectedKbId,
  loading = false,
  creating = false,
  onSelectSession,
  onSelectKb,
  onNewChat,
  onDeleteSession,
}: Props) {
  return (
    <aside className="flex h-full w-full flex-col border-r border-slate-200 bg-white md:w-72">
      <div className="space-y-3 border-b border-slate-200 p-4">
        <div className="space-y-1.5">
          <label
            htmlFor="chat-kb"
            className="text-xs font-medium text-muted-foreground"
          >
            Knowledge Base
          </label>
          <select
            id="chat-kb"
            className="h-9 w-full rounded-lg border border-input bg-transparent px-2.5 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
            value={selectedKbId}
            onChange={(event) => onSelectKb(event.target.value)}
            disabled={!knowledgeBases.length}
          >
            {knowledgeBases.length === 0 ? (
              <option value="">No knowledge bases</option>
            ) : (
              knowledgeBases.map((kb) => (
                <option key={kb.id} value={kb.id}>
                  {kb.name}
                </option>
              ))
            )}
          </select>
        </div>
        <Button
          type="button"
          className="w-full"
          onClick={onNewChat}
          disabled={!selectedKbId || creating}
        >
          <MessageSquarePlus className="size-4" />
          {creating ? "Creating…" : "New chat"}
        </Button>
      </div>

      <div className="flex-1 overflow-y-auto p-2">
        {loading ? (
          <div className="space-y-2 p-2">
            {Array.from({ length: 4 }).map((_, index) => (
              <Skeleton key={index} className="h-14 w-full" />
            ))}
          </div>
        ) : null}

        {!loading && sessions.length === 0 ? (
          <p className="px-3 py-6 text-center text-sm text-muted-foreground">
            No chats yet. Start a new conversation.
          </p>
        ) : null}

        {!loading
          ? sessions.map((session) => (
              <div
                key={session.id}
                className={cn(
                  "group mb-1 flex items-start gap-1 rounded-lg px-2 py-2",
                  selectedSessionId === session.id
                    ? "bg-indigo-50"
                    : "hover:bg-slate-50",
                )}
              >
                <button
                  type="button"
                  className="min-w-0 flex-1 text-left"
                  onClick={() => onSelectSession(session.id)}
                >
                  <p className="truncate text-sm font-medium text-slate-900">
                    {session.title}
                  </p>
                  <p className="truncate text-[11px] text-muted-foreground">
                    {formatDateTime(session.updated_at)}
                  </p>
                </button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-xs"
                  className="opacity-70 group-hover:opacity-100"
                  aria-label={`Delete ${session.title}`}
                  onClick={() => onDeleteSession(session)}
                >
                  <Trash2 className="size-3.5" />
                </Button>
              </div>
            ))
          : null}
      </div>
    </aside>
  );
}
