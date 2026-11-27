"use client";

import { Loader2, Square, SendHorizontal } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

type Props = {
  disabled?: boolean;
  streaming?: boolean;
  onSend: (content: string) => void;
  onStop?: () => void;
};

const MAX_LENGTH = 2000;

export function ChatComposer({
  disabled = false,
  streaming = false,
  onSend,
  onStop,
}: Props) {
  const [value, setValue] = useState("");

  const trimmed = value.trim();
  const canSend = !disabled && !streaming && trimmed.length > 0;

  const submit = () => {
    if (!canSend) return;
    onSend(trimmed);
    setValue("");
  };

  return (
    <div className="border-t border-slate-200 bg-white p-3 sm:p-4">
      <div className="mx-auto flex max-w-3xl gap-2">
        <Textarea
          value={value}
          onChange={(event) => setValue(event.target.value.slice(0, MAX_LENGTH))}
          placeholder="Ask a question about your knowledge base…"
          rows={2}
          disabled={disabled || streaming}
          className="min-h-[56px] resize-none"
          onKeyDown={(event) => {
            if (event.key === "Enter" && !event.shiftKey) {
              event.preventDefault();
              submit();
            }
          }}
        />
        {streaming ? (
          <Button
            type="button"
            variant="outline"
            className="self-end"
            onClick={onStop}
          >
            <Square className="size-4" />
            Stop
          </Button>
        ) : (
          <Button
            type="button"
            className="self-end"
            disabled={!canSend}
            onClick={submit}
          >
            {disabled ? (
              <Loader2 className="size-4 animate-spin" />
            ) : (
              <SendHorizontal className="size-4" />
            )}
            Send
          </Button>
        )}
      </div>
      <p className="mx-auto mt-1 max-w-3xl text-right text-[11px] text-muted-foreground">
        {trimmed.length}/{MAX_LENGTH}
      </p>
    </div>
  );
}
