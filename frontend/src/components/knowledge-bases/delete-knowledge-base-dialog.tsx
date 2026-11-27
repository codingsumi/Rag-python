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
import {
  deleteKnowledgeBase,
  type KnowledgeBase,
} from "@/lib/api/knowledge-bases";

type Props = {
  knowledgeBase: KnowledgeBase | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted: (id: string) => void;
};

export function DeleteKnowledgeBaseDialog({
  knowledgeBase,
  open,
  onOpenChange,
  onDeleted,
}: Props) {
  const [busy, setBusy] = useState(false);
  const handleSessionError = useSessionError();

  const onConfirm = async () => {
    if (!knowledgeBase) return;
    setBusy(true);
    try {
      await deleteKnowledgeBase(knowledgeBase.id);
      toast.success("Knowledge base deleted");
      onOpenChange(false);
      onDeleted(knowledgeBase.id);
    } catch (error) {
      await handleSessionError(error, "Unable to delete knowledge base");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Delete knowledge base?</DialogTitle>
          <DialogDescription>
            This permanently deletes{" "}
            <span className="font-medium text-foreground">
              {knowledgeBase?.name ?? "this knowledge base"}
            </span>{" "}
            and its documents. This cannot be undone.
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
