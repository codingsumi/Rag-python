import { apiRequest, apiUploadFormData } from "@/lib/api/client";
import type { DocumentStatus } from "@/lib/documents/constants";

/** Aligned with backend `app/schemas/document.py`. */

export type Document = {
  id: string;
  knowledge_base_id: string;
  filename: string;
  file_type: string;
  file_size: number;
  status: DocumentStatus;
  error_message: string | null;
  processing_started_at: string | null;
  processing_completed_at: string | null;
  processing_attempts: number;
  created_at: string;
  updated_at: string;
};

export type DocumentListResponse = {
  items: Document[];
  total: number;
  skip: number;
  limit: number;
};

export type DocumentStatusResponse = {
  id: string;
  knowledge_base_id: string;
  status: DocumentStatus;
  error_message: string | null;
  processing_started_at: string | null;
  processing_completed_at: string | null;
  processing_attempts: number;
  updated_at: string;
};

export type ListDocumentsParams = {
  skip?: number;
  limit?: number;
};

function documentsBase(knowledgeBaseId: string): string {
  return `/api/v1/knowledge-bases/${knowledgeBaseId}/documents`;
}

export async function listDocuments(
  knowledgeBaseId: string,
  params: ListDocumentsParams = {},
): Promise<DocumentListResponse> {
  const skip = params.skip ?? 0;
  const limit = params.limit ?? 20;
  const query = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  return apiRequest<DocumentListResponse>(
    `${documentsBase(knowledgeBaseId)}?${query.toString()}`,
    { auth: true },
  );
}

export async function getDocument(
  knowledgeBaseId: string,
  documentId: string,
): Promise<Document> {
  return apiRequest<Document>(
    `${documentsBase(knowledgeBaseId)}/${documentId}`,
    { auth: true },
  );
}

export async function getDocumentStatus(
  knowledgeBaseId: string,
  documentId: string,
): Promise<DocumentStatusResponse> {
  return apiRequest<DocumentStatusResponse>(
    `${documentsBase(knowledgeBaseId)}/${documentId}/status`,
    { auth: true },
  );
}

export async function uploadDocument(
  knowledgeBaseId: string,
  file: File,
  options: { onProgress?: (percent: number) => void } = {},
): Promise<Document> {
  const formData = new FormData();
  formData.append("file", file);
  return apiUploadFormData<Document>(
    documentsBase(knowledgeBaseId),
    formData,
    { auth: true, onProgress: options.onProgress },
  );
}

export async function deleteDocument(
  knowledgeBaseId: string,
  documentId: string,
): Promise<void> {
  await apiRequest<void>(
    `${documentsBase(knowledgeBaseId)}/${documentId}`,
    { method: "DELETE", auth: true },
  );
}
