"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

import { CitationList } from "@/components/chat/citation-list";
import { Button } from "@/components/ui/button";
import type { Citation } from "@/lib/api/chat";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

type Props = {
  role: "user" | "assistant";
  content: string;
  createdAt?: string | null;
  citations?: Citation[];
  streaming?: boolean;
};

export function MessageBubble({
  role,
  content,
  createdAt,
  citations = [],
  streaming = false,
}: Props) {
  const [copied, setCopied] = useState(false);
  const isUser = role === "user";

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard may be unavailable in some environments.
    }
  };

  return (
    <div
      className={cn("flex w-full", isUser ? "justify-end" : "justify-start")}
    >
      <div
        className={cn(
          "max-w-[min(100%,42rem)] rounded-2xl px-4 py-3 text-sm shadow-sm",
          isUser
            ? "bg-indigo-600 text-white"
            : "border border-slate-200 bg-white text-slate-900",
        )}
      >
        <div className="whitespace-pre-wrap break-words leading-relaxed">
          {content || (streaming ? "…" : "")}
          {streaming ? (
            <span
              className="ml-0.5 inline-block h-4 w-1 animate-pulse bg-indigo-400 align-middle"
              aria-hidden
            />
          ) : null}
        </div>

        {!isUser && citations.length > 0 ? (
          <CitationList citations={citations} />
        ) : null}

        <div
          className={cn(
            "mt-2 flex items-center gap-2 text-[11px]",
            isUser ? "text-indigo-100" : "text-muted-foreground",
          )}
        >
          {createdAt ? <span>{formatDateTime(createdAt)}</span> : null}
          {!isUser && content && !streaming ? (
            <Button
              type="button"
              variant="ghost"
              size="xs"
              className={cn(
                "h-6 px-1.5",
                isUser ? "text-indigo-100 hover:bg-indigo-500" : "",
              )}
              onClick={() => void onCopy()}
            >
              {copied ? (
                <Check className="size-3.5" />
              ) : (
                <Copy className="size-3.5" />
              )}
              {copied ? "Copied" : "Copy"}
            </Button>
          ) : null}
        </div>
      </div>
    </div>
  );
}
