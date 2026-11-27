"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { useSessionError } from "@/hooks/use-session-error";
import { deleteChatSession, type ChatSession } from "@/lib/api/chat";

type Props = {
  session: ChatSession | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted: (id: string) => void;
};

export function DeleteSessionDialog({
  session,
  open,
  onOpenChange,
  onDeleted,
}: Props) {
  const [busy, setBusy] = useState(false);
  const handleSessionError = useSessionError();

  const onConfirm = async () => {
    if (!session) return;
    setBusy(true);
    try {
      await deleteChatSession(session.id);
      toast.success("Chat deleted");
      onOpenChange(false);
      onDeleted(session.id);
    } catch (error) {
      await handleSessionError(error, "Unable to delete chat");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Delete chat?</DialogTitle>
          <DialogDescription>
            This permanently deletes{" "}
            <span className="font-medium text-foreground">
              {session?.title ?? "this chat"}
            </span>{" "}
            and all of its messages.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={busy}
          >
            Cancel
          </Button>
          <Button
            type="button"
            variant="destructive"
            onClick={() => void onConfirm()}
            disabled={busy}
          >
            {busy ? "Deleting…" : "Delete"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
