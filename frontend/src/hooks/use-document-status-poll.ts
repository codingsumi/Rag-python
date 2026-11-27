"use client";

import { useEffect, useRef } from "react";

import { getDocumentStatus, type Document } from "@/lib/api/documents";
import {
  isActiveIngestionStatus,
  type DocumentStatus,
} from "@/lib/documents/constants";

const POLL_INTERVAL_MS = 2500;

type Options = {
  knowledgeBaseId: string;
  documents: Document[];
  enabled?: boolean;
  onStatus: (
    documentId: string,
    update: {
      status: DocumentStatus;
      error_message: string | null;
      processing_started_at: string | null;
      processing_completed_at: string | null;
      processing_attempts: number;
      updated_at: string;
    },
  ) => void;
};

/**
 * Poll status for documents that are pending/processing.
 * Stops when none remain active or the component unmounts.
 */
export function useDocumentStatusPoll({
  knowledgeBaseId,
  documents,
  enabled = true,
  onStatus,
}: Options) {
  const onStatusRef = useRef(onStatus);
  useEffect(() => {
    onStatusRef.current = onStatus;
  }, [onStatus]);

  const activeIds = (documents ?? [])
    .filter((doc) => isActiveIngestionStatus(doc.status))
    .map((doc) => doc.id)
    .sort()
    .join(",");

  useEffect(() => {
    if (!enabled || !activeIds) return;

    let cancelled = false;
    const ids = activeIds.split(",");

    const tick = async () => {
      await Promise.all(
        ids.map(async (documentId) => {
          try {
            const status = await getDocumentStatus(
              knowledgeBaseId,
              documentId,
            );
            if (cancelled) return;
            onStatusRef.current(documentId, {
              status: status.status,
              error_message: status.error_message,
              processing_started_at: status.processing_started_at,
              processing_completed_at: status.processing_completed_at,
              processing_attempts: status.processing_attempts,
              updated_at: status.updated_at,
            });
          } catch {
            // Network blips should not tear down the page; next tick retries.
          }
        }),
      );
    };

    void tick();
    const timer = window.setInterval(() => {
      void tick();
    }, POLL_INTERVAL_MS);

    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeIds, enabled, knowledgeBaseId]);
}
