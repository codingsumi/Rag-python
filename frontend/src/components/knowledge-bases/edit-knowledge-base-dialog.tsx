"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { KnowledgeBaseFormFields } from "@/components/knowledge-bases/knowledge-base-form-fields";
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
  updateKnowledgeBase,
  type KnowledgeBase,
} from "@/lib/api/knowledge-bases";
import {
  knowledgeBaseFormSchema,
  type KnowledgeBaseFormValues,
} from "@/lib/validation/knowledge-base";

type Props = {
  knowledgeBase: KnowledgeBase | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onUpdated: (kb: KnowledgeBase) => void;
};

export function EditKnowledgeBaseDialog({
  knowledgeBase,
  open,
  onOpenChange,
  onUpdated,
}: Props) {
  const handleSessionError = useSessionError();
  const form = useForm<KnowledgeBaseFormValues>({
    resolver: zodResolver(knowledgeBaseFormSchema),
    defaultValues: { name: "", description: "" },
  });

  useEffect(() => {
    if (knowledgeBase && open) {
      form.reset({
        name: knowledgeBase.name,
        description: knowledgeBase.description ?? "",
      });
    }
  }, [knowledgeBase, open, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    if (!knowledgeBase) return;
    try {
      const updated = await updateKnowledgeBase(knowledgeBase.id, {
        name: values.name,
        description: values.description.trim() || null,
      });
      toast.success("Knowledge base updated");
      onOpenChange(false);
      onUpdated(updated);
    } catch (error) {
      await handleSessionError(error, "Unable to update knowledge base");
    }
  });

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Edit knowledge base</DialogTitle>
          <DialogDescription>
            Update the name or description for this collection.
          </DialogDescription>
        </DialogHeader>
        <form onSubmit={onSubmit} className="space-y-5" noValidate>
          <KnowledgeBaseFormFields
            register={form.register}
            errors={form.formState.errors}
            disabled={form.formState.isSubmitting}
          />
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={form.formState.isSubmitting}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={form.formState.isSubmitting}>
              {form.formState.isSubmitting ? "Saving…" : "Save changes"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
