"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Plus } from "lucide-react";
import { useState } from "react";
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
  DialogTrigger,
} from "@/components/ui/dialog";
import { useSessionError } from "@/hooks/use-session-error";
import {
  createKnowledgeBase,
  type KnowledgeBase,
} from "@/lib/api/knowledge-bases";
import {
  knowledgeBaseFormSchema,
  type KnowledgeBaseFormValues,
} from "@/lib/validation/knowledge-base";

type Props = {
  onCreated: (kb: KnowledgeBase) => void;
  triggerLabel?: string;
  triggerClassName?: string;
};

export function CreateKnowledgeBaseDialog({
  onCreated,
  triggerLabel = "Create Knowledge Base",
  triggerClassName,
}: Props) {
  const [open, setOpen] = useState(false);
  const handleSessionError = useSessionError();

  const form = useForm<KnowledgeBaseFormValues>({
    resolver: zodResolver(knowledgeBaseFormSchema),
    defaultValues: { name: "", description: "" },
  });

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const created = await createKnowledgeBase({
        name: values.name,
        description: values.description.trim() || null,
      });
      toast.success("Knowledge base created");
      form.reset({ name: "", description: "" });
      setOpen(false);
      onCreated(created);
    } catch (error) {
      await handleSessionError(error, "Unable to create knowledge base");
    }
  });

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (!next) {
          form.reset({ name: "", description: "" });
        }
      }}
    >
      <DialogTrigger asChild>
        <Button className={triggerClassName}>
          <Plus className="size-4" />
          {triggerLabel}
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Create knowledge base</DialogTitle>
          <DialogDescription>
            Give it a clear name. You can upload documents in a later phase.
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
              onClick={() => setOpen(false)}
              disabled={form.formState.isSubmitting}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={form.formState.isSubmitting}>
              {form.formState.isSubmitting ? "Creating…" : "Create"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
