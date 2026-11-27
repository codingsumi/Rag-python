"use client";

import { FileUp, Loader2 } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useSessionError } from "@/hooks/use-session-error";
import { uploadDocument, type Document } from "@/lib/api/documents";
import {
  ACCEPT_ATTRIBUTE,
  MAX_UPLOAD_BYTES,
} from "@/lib/documents/constants";
import { validateUploadFile } from "@/lib/documents/validate-file";
import { cn } from "@/lib/utils";

type Props = {
  knowledgeBaseId: string;
  disabled?: boolean;
  onUploaded: (document: Document) => void;
};

export function DocumentUploadZone({
  knowledgeBaseId,
  disabled = false,
  onUploaded,
}: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const handleSessionError = useSessionError();
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState<number | null>(null);

  const processFile = async (file: File) => {
    if (uploading || disabled) return;

    const validation = validateUploadFile(file);
    if (!validation.ok) {
      toast.error(validation.message);
      return;
    }

    setUploading(true);
    setProgress(0);
    try {
      const created = await uploadDocument(knowledgeBaseId, file, {
        onProgress: setProgress,
      });
      toast.success(`Uploaded ${created.filename}`);
      onUploaded(created);
    } catch (error) {
      await handleSessionError(error, "Unable to upload document");
    } finally {
      setUploading(false);
      setProgress(null);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    }
  };

  const onFiles = (files: FileList | null) => {
    const file = files?.[0];
    if (!file) return;
    if (files.length > 1) {
      toast.message("Upload one file at a time");
    }
    void processFile(file);
  };

  return (
    <div className="space-y-3">
      <div
        role="button"
        tabIndex={0}
        aria-disabled={uploading || disabled}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") {
            event.preventDefault();
            if (!uploading && !disabled) inputRef.current?.click();
          }
        }}
        onDragEnter={(event) => {
          event.preventDefault();
          event.stopPropagation();
          if (!uploading && !disabled) setDragging(true);
        }}
        onDragOver={(event) => {
          event.preventDefault();
          event.stopPropagation();
        }}
        onDragLeave={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setDragging(false);
        }}
        onDrop={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setDragging(false);
          if (uploading || disabled) return;
          onFiles(event.dataTransfer.files);
        }}
        className={cn(
          "rounded-xl border border-dashed px-4 py-8 text-center transition-colors",
          dragging
            ? "border-indigo-400 bg-indigo-50/70"
            : "border-slate-200 bg-slate-50/80",
          (uploading || disabled) && "pointer-events-none opacity-60",
        )}
      >
        <FileUp className="mx-auto size-8 text-indigo-600" />
        <p className="mt-3 text-sm font-medium text-slate-800">
          Drag and drop a document here
        </p>
        <p className="mt-1 text-xs text-muted-foreground">
          PDF, DOCX, TXT, or MD · max {MAX_UPLOAD_BYTES / (1024 * 1024)} MiB
        </p>
        <div className="mt-4 flex justify-center">
          <Button
            type="button"
            variant="outline"
            disabled={uploading || disabled}
            onClick={() => inputRef.current?.click()}
          >
            {uploading ? (
              <>
                <Loader2 className="size-4 animate-spin" />
                Uploading…
              </>
            ) : (
              "Choose file"
            )}
          </Button>
        </div>
        <input
          ref={inputRef}
          type="file"
          className="sr-only"
          accept={ACCEPT_ATTRIBUTE}
          disabled={uploading || disabled}
          onChange={(event) => onFiles(event.target.files)}
        />
      </div>

      {uploading && progress !== null ? (
        <div className="space-y-1" aria-live="polite">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Upload progress</span>
            <span>{progress}%</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-slate-200">
            <div
              className="h-full rounded-full bg-indigo-600 transition-[width]"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}
