"use client";

import { ArrowLeft, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { DeleteKnowledgeBaseDialog } from "@/components/knowledge-bases/delete-knowledge-base-dialog";
import { EditKnowledgeBaseDialog } from "@/components/knowledge-bases/edit-knowledge-base-dialog";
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
import { useSessionError } from "@/hooks/use-session-error";
import { ApiError } from "@/lib/api/errors";
import { getErrorMessage } from "@/lib/api/error-ui";
import {
  getKnowledgeBase,
  type KnowledgeBase,
} from "@/lib/api/knowledge-bases";
import { formatDateTime } from "@/lib/format";

type Props = {
  knowledgeBaseId: string;
};

export function KnowledgeBaseDetail({ knowledgeBaseId }: Props) {
  const router = useRouter();
  const handleSessionError = useSessionError();
  const handleSessionErrorRef = useRef(handleSessionError);

  useEffect(() => {
    handleSessionErrorRef.current = handleSessionError;
  }, [handleSessionError]);

  const [kb, setKb] = useState<KnowledgeBase | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notFound, setNotFound] = useState(false);
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    setNotFound(false);
    try {
      const data = await getKnowledgeBase(knowledgeBaseId);
      setKb(data);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        setNotFound(true);
        setKb(null);
        setError("Knowledge base not found");
      } else {
        setError(getErrorMessage(err, "Unable to load knowledge base"));
        await handleSessionErrorRef.current(
          err,
          "Unable to load knowledge base",
        );
      }
    } finally {
      setLoading(false);
    }
  }, [knowledgeBaseId]);

  useEffect(() => {
    // Client fetch for one owned knowledge base.
    // eslint-disable-next-line react-hooks/set-state-in-effect -- async data load
    void load();
  }, [load]);

  if (loading) {
    return (
      <div className="space-y-4" aria-busy="true">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-40" />
        <Card className="border-slate-200 shadow-sm">
          <CardHeader className="space-y-2">
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-4 w-full max-w-lg" />
          </CardHeader>
          <CardContent className="space-y-2">
            <Skeleton className="h-4 w-56" />
            <Skeleton className="h-4 w-56" />
          </CardContent>
        </Card>
      </div>
    );
  }

  if (notFound || (!kb && error)) {
    return (
      <div className="space-y-4">
        <Button asChild variant="ghost" size="sm" className="w-fit px-0">
          <Link href="/dashboard">
            <ArrowLeft className="size-4" />
            Back to dashboard
          </Link>
        </Button>
        <Alert variant="destructive">
          <AlertDescription>
            {error ?? "Knowledge base not found"}
          </AlertDescription>
        </Alert>
      </div>
    );
  }

  if (!kb) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-2">
          <Button asChild variant="ghost" size="sm" className="w-fit px-0">
            <Link href="/dashboard">
              <ArrowLeft className="size-4" />
              Back to dashboard
            </Link>
          </Button>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
            {kb.name}
          </h1>
        </div>
        <div className="flex gap-2">
          <Button
            type="button"
            variant="outline"
            onClick={() => setEditOpen(true)}
          >
            <Pencil className="size-4" />
            Edit
          </Button>
          <Button
            type="button"
            variant="outline"
            onClick={() => setDeleteOpen(true)}
          >
            <Trash2 className="size-4" />
            Delete
          </Button>
        </div>
      </div>

      <Card className="border-slate-200 shadow-sm">
        <CardHeader>
          <CardTitle className="text-base">Details</CardTitle>
          <CardDescription>
            {kb.description?.trim()
              ? kb.description
              : "No description provided."}
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 text-sm sm:grid-cols-2">
          <div>
            <p className="text-muted-foreground">Created</p>
            <p className="font-medium text-slate-800">
              {formatDateTime(kb.created_at)}
            </p>
          </div>
          <div>
            <p className="text-muted-foreground">Updated</p>
            <p className="font-medium text-slate-800">
              {formatDateTime(kb.updated_at)}
            </p>
          </div>
          <div className="sm:col-span-2">
            <p className="text-muted-foreground">ID</p>
            <p className="break-all font-mono text-xs text-slate-700">{kb.id}</p>
          </div>
        </CardContent>
      </Card>

      <Card className="border-dashed border-slate-200 bg-slate-50/70 shadow-none">
        <CardContent className="py-6 text-sm text-muted-foreground">
          Document upload and chat for this knowledge base will arrive in later
          phases.
        </CardContent>
      </Card>

      <EditKnowledgeBaseDialog
        knowledgeBase={kb}
        open={editOpen}
        onOpenChange={setEditOpen}
        onUpdated={setKb}
      />
      <DeleteKnowledgeBaseDialog
        knowledgeBase={kb}
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        onDeleted={() => {
          router.replace("/dashboard");
        }}
      />
    </div>
  );
}
