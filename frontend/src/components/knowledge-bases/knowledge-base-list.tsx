"use client";

import { BookOpen, ChevronLeft, ChevronRight, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { CreateKnowledgeBaseDialog } from "@/components/knowledge-bases/create-knowledge-base-dialog";
import { DeleteKnowledgeBaseDialog } from "@/components/knowledge-bases/delete-knowledge-base-dialog";
import { EditKnowledgeBaseDialog } from "@/components/knowledge-bases/edit-knowledge-base-dialog";
import { KnowledgeBaseListSkeleton } from "@/components/knowledge-bases/knowledge-base-list-skeleton";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useSessionError } from "@/hooks/use-session-error";
import { getErrorMessage } from "@/lib/api/error-ui";
import {
  listKnowledgeBases,
  type KnowledgeBase,
} from "@/lib/api/knowledge-bases";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 10;

type Props = {
  title?: string;
  description?: string;
  showHeaderActions?: boolean;
};

export function KnowledgeBaseList({
  title = "Knowledge Bases",
  description = "Organize documents into searchable collections.",
  showHeaderActions = true,
}: Props) {
  const handleSessionError = useSessionError();
  const handleSessionErrorRef = useRef(handleSessionError);

  useEffect(() => {
    handleSessionErrorRef.current = handleSessionError;
  }, [handleSessionError]);

  const [items, setItems] = useState<KnowledgeBase[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editTarget, setEditTarget] = useState<KnowledgeBase | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<KnowledgeBase | null>(null);

  const load = useCallback(async (pageIndex: number) => {
    setLoading(true);
    setError(null);
    try {
      const data = await listKnowledgeBases({
        skip: pageIndex * PAGE_SIZE,
        limit: PAGE_SIZE,
      });
      setItems(data.items);
      setTotal(data.total);
      setPage(pageIndex);
    } catch (err) {
      setError(getErrorMessage(err, "Unable to load knowledge bases"));
      await handleSessionErrorRef.current(err, "Unable to load knowledge bases");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // Initial client fetch against FastAPI (auth-gated).
    // eslint-disable-next-line react-hooks/set-state-in-effect -- async data load
    void load(0);
  }, [load]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const canPrev = page > 0;
  const canNext = (page + 1) * PAGE_SIZE < total;

  const onCreated = (kb: KnowledgeBase) => {
    void load(0);
    // Ensure brand-new item is visible on first page.
    void kb;
  };

  const onUpdated = (kb: KnowledgeBase) => {
    setItems((prev) => prev.map((item) => (item.id === kb.id ? kb : item)));
  };

  const onDeleted = (id: string) => {
    const remainingOnPage = items.length - 1;
    const nextPage =
      remainingOnPage <= 0 && page > 0 ? page - 1 : page;
    void load(nextPage);
    void id;
  };

  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900 sm:text-xl">
            <BookOpen className="size-5 text-indigo-600" />
            {title}
          </h2>
          <p className="text-sm text-muted-foreground">{description}</p>
        </div>
        {showHeaderActions ? <CreateKnowledgeBaseDialog onCreated={onCreated} /> : null}
      </div>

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

      {loading ? <KnowledgeBaseListSkeleton /> : null}

      {!loading && !error && items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/80 px-4 py-12 text-center">
          <p className="text-sm font-medium text-slate-700">
            No knowledge bases yet
          </p>
          <p className="mt-1 text-sm text-muted-foreground">
            Create one to start organizing your documents.
          </p>
          <div className="mt-4 flex justify-center">
            <CreateKnowledgeBaseDialog onCreated={onCreated} />
          </div>
        </div>
      ) : null}

      {!loading && items.length > 0 ? (
        <div className="space-y-3">
          {items.map((kb) => (
            <Card key={kb.id} className="border-slate-200 shadow-sm">
              <CardHeader className="pb-2">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div className="min-w-0 space-y-1">
                    <CardTitle className="truncate text-base">
                      <Link
                        href={`/dashboard/knowledge-bases/${kb.id}`}
                        className="hover:text-indigo-700 hover:underline"
                      >
                        {kb.name}
                      </Link>
                    </CardTitle>
                    <CardDescription className="line-clamp-2">
                      {kb.description?.trim()
                        ? kb.description
                        : "No description"}
                    </CardDescription>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setEditTarget(kb)}
                    >
                      <Pencil className="size-3.5" />
                      Edit
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setDeleteTarget(kb)}
                    >
                      <Trash2 className="size-3.5" />
                      Delete
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                <span>Updated {formatDateTime(kb.updated_at)}</span>
                <Button asChild variant="link" size="sm" className="h-auto px-0">
                  <Link href={`/dashboard/knowledge-bases/${kb.id}`}>
                    View details
                  </Link>
                </Button>
              </CardContent>
            </Card>
          ))}

          <div className="flex items-center justify-between gap-3 pt-1">
            <p className="text-xs text-muted-foreground">
              {total === 0
                ? "0 knowledge bases"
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

      <EditKnowledgeBaseDialog
        knowledgeBase={editTarget}
        open={Boolean(editTarget)}
        onOpenChange={(open) => {
          if (!open) setEditTarget(null);
        }}
        onUpdated={onUpdated}
      />
      <DeleteKnowledgeBaseDialog
        knowledgeBase={deleteTarget}
        open={Boolean(deleteTarget)}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        onDeleted={onDeleted}
      />
    </section>
  );
}
