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
import { deleteDocument, type Document } from "@/lib/api/documents";

type Props = {
  knowledgeBaseId: string;
  document: Document | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDeleted: (id: string) => void;
};

export function DeleteDocumentDialog({
  knowledgeBaseId,
  document,
  open,
  onOpenChange,
  onDeleted,
}: Props) {
  const [busy, setBusy] = useState(false);
  const handleSessionError = useSessionError();

  const onConfirm = async () => {
    if (!document) return;
    setBusy(true);
    try {
      await deleteDocument(knowledgeBaseId, document.id);
      toast.success("Document deleted");
      onOpenChange(false);
      onDeleted(document.id);
    } catch (error) {
      await handleSessionError(error, "Unable to delete document");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Delete document?</DialogTitle>
          <DialogDescription>
            This permanently deletes{" "}
            <span className="font-medium text-foreground">
              {document?.filename ?? "this document"}
            </span>{" "}
            and its stored content.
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
