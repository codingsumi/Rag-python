"use client";

import type { UseFormRegister, FieldErrors } from "react-hook-form";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { KnowledgeBaseFormValues } from "@/lib/validation/knowledge-base";

type Props = {
  register: UseFormRegister<KnowledgeBaseFormValues>;
  errors: FieldErrors<KnowledgeBaseFormValues>;
  disabled?: boolean;
};

export function KnowledgeBaseFormFields({
  register,
  errors,
  disabled = false,
}: Props) {
  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <Label htmlFor="kb-name">Name</Label>
        <Input
          id="kb-name"
          placeholder="Product docs"
          disabled={disabled}
          aria-invalid={Boolean(errors.name)}
          {...register("name")}
        />
        {errors.name ? (
          <p className="text-sm text-destructive">{errors.name.message}</p>
        ) : null}
      </div>
      <div className="space-y-2">
        <Label htmlFor="kb-description">Description</Label>
        <Textarea
          id="kb-description"
          placeholder="Optional context for this knowledge base"
          rows={4}
          disabled={disabled}
          aria-invalid={Boolean(errors.description)}
          {...register("description")}
        />
        {errors.description ? (
          <p className="text-sm text-destructive">
            {errors.description.message}
          </p>
        ) : null}
      </div>
    </div>
  );
}
