"use client";

import { ChevronLeft, ChevronRight, FileText, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { DeleteDocumentDialog } from "@/components/documents/delete-document-dialog";
import { DocumentStatusBadge } from "@/components/documents/document-status-badge";
import { DocumentUploadZone } from "@/components/documents/document-upload-zone";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useDocumentStatusPoll } from "@/hooks/use-document-status-poll";
import { useSessionError } from "@/hooks/use-session-error";
import { getErrorMessage } from "@/lib/api/error-ui";
import { listDocuments, type Document } from "@/lib/api/documents";
import { formatBytes, formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

type Props = {
  knowledgeBaseId: string;
};

export function DocumentList({ knowledgeBaseId }: Props) {
  const handleSessionError = useSessionError();
  const handleSessionErrorRef = useRef(handleSessionError);

  useEffect(() => {
    handleSessionErrorRef.current = handleSessionError;
  }, [handleSessionError]);

  const [items, setItems] = useState<Document[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Document | null>(null);

  const load = useCallback(
    async (pageIndex: number) => {
      setLoading(true);
      setError(null);
      try {
        const data = await listDocuments(knowledgeBaseId, {
          skip: pageIndex * PAGE_SIZE,
          limit: PAGE_SIZE,
        });
        setItems(data.items ?? []);
        setTotal(data.total ?? 0);
        setPage(pageIndex);
      } catch (err) {
        setError(getErrorMessage(err, "Unable to load documents"));
        await handleSessionErrorRef.current(err, "Unable to load documents");
      } finally {
        setLoading(false);
      }
    },
    [knowledgeBaseId],
  );

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- async data load
    void load(0);
  }, [load]);

  useDocumentStatusPoll({
    knowledgeBaseId,
    documents: items,
    enabled: !loading,
    onStatus: (documentId, update) => {
      setItems((prev) =>
        prev.map((doc) =>
          doc.id === documentId
            ? {
                ...doc,
                status: update.status,
                error_message: update.error_message,
                processing_started_at: update.processing_started_at,
                processing_completed_at: update.processing_completed_at,
                processing_attempts: update.processing_attempts,
                updated_at: update.updated_at,
              }
            : doc,
        ),
      );
    },
  });

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const canPrev = page > 0;
  const canNext = (page + 1) * PAGE_SIZE < total;

  const onUploaded = (document: Document) => {
    void document;
    void load(0);
  };

  const onDeleted = (id: string) => {
    void id;
    const remaining = items.length - 1;
    const nextPage = remaining <= 0 && page > 0 ? page - 1 : page;
    void load(nextPage);
  };

  return (
    <section className="space-y-4">
      <div className="space-y-1">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
          <FileText className="size-5 text-indigo-600" />
          Documents
        </h2>
        <p className="text-sm text-muted-foreground">
          Upload files for background extraction, chunking, and embedding.
        </p>
      </div>

      <DocumentUploadZone
        knowledgeBaseId={knowledgeBaseId}
        onUploaded={onUploaded}
      />

      {error && !loading ? (
        <Alert variant="destructive">
          <AlertDescription className="flex items-center justify-between gap-3">
            <span>{error}</span>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => void load(page)}
            >
              Retry
            </Button>
          </AlertDescription>
        </Alert>
      ) : null}

      {loading ? (
        <div className="space-y-3" aria-busy="true">
          {Array.from({ length: 3 }).map((_, index) => (
            <Card key={index} className="border-slate-200 shadow-sm">
              <CardHeader className="space-y-2 pb-2">
                <Skeleton className="h-5 w-56" />
                <Skeleton className="h-4 w-40" />
              </CardHeader>
              <CardContent>
                <Skeleton className="h-4 w-32" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}

      {!loading && !error && items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-200 bg-white px-4 py-10 text-center">
          <p className="text-sm font-medium text-slate-700">No documents yet</p>
          <p className="mt-1 text-sm text-muted-foreground">
            Upload a PDF, DOCX, TXT, or Markdown file to get started.
          </p>
        </div>
      ) : null}

      {!loading && items.length > 0 ? (
        <div className="space-y-3">
          {items.map((doc) => (
            <Card key={doc.id} className="border-slate-200 shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1">
                    <CardTitle className="truncate text-base">
                      {doc.filename}
                    </CardTitle>
                    <CardDescription className="flex flex-wrap gap-x-3 gap-y-1">
                      <span>{doc.file_type}</span>
                      <span>{formatBytes(doc.file_size)}</span>
                      <span>Uploaded {formatDateTime(doc.created_at)}</span>
                    </CardDescription>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <DocumentStatusBadge status={doc.status} />
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDeleteTarget(doc)}
                    >
                      <Trash2 className="size-3.5" />
                      Delete
                    </Button>
                  </div>
                </div>
              </CardHeader>
              {doc.status === "failed" && doc.error_message ? (
                <CardContent className="pt-0">
                  <p className="text-sm text-destructive">{doc.error_message}</p>
                </CardContent>
              ) : null}
            </Card>
          ))}

          <div className="flex items-center justify-between gap-3 pt-1">
            <p className="text-xs text-muted-foreground">
              {total === 0
                ? "0 documents"
                : `Showing ${page * PAGE_SIZE + 1}–${Math.min(
                    (page + 1) * PAGE_SIZE,
                    total,
                  )} of ${total}`}
            </p>
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={!canPrev || loading}
                onClick={() => void load(page - 1)}
              >
                <ChevronLeft className="size-4" />
                Prev
              </Button>
              <span className="text-xs text-muted-foreground">
                Page {page + 1} / {totalPages}
              </span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={!canNext || loading}
                onClick={() => void load(page + 1)}
              >
                Next
                <ChevronRight className="size-4" />
              </Button>
            </div>
          </div>
        </div>
      ) : null}

      <DeleteDocumentDialog
        knowledgeBaseId={knowledgeBaseId}
        document={deleteTarget}
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        onDeleted={onDeleted}
      />
    </section>
  );
}
