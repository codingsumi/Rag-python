import { apiRequest } from "@/lib/api/client";

/** Aligned with backend `app/schemas/knowledge_base.py`. */

export type KnowledgeBase = {
  id: string;
  user_id: string;
  name: string;
  description: string | null;
  created_at: string;
  updated_at: string;
};

export type KnowledgeBaseListResponse = {
  items: KnowledgeBase[];
  total: number;
  skip: number;
  limit: number;
};

export type KnowledgeBaseCreatePayload = {
  name: string;
  description?: string | null;
};

export type KnowledgeBaseUpdatePayload = {
  name?: string;
  description?: string | null;
};

export type ListKnowledgeBasesParams = {
  skip?: number;
  limit?: number;
};

export async function listKnowledgeBases(
  params: ListKnowledgeBasesParams = {},
): Promise<KnowledgeBaseListResponse> {
  const skip = params.skip ?? 0;
  const limit = params.limit ?? 20;
  const query = new URLSearchParams({
    skip: String(skip),
    limit: String(limit),
  });
  return apiRequest<KnowledgeBaseListResponse>(
    `/api/v1/knowledge-bases?${query.toString()}`,
    { auth: true },
  );
}

export async function getKnowledgeBase(id: string): Promise<KnowledgeBase> {
  return apiRequest<KnowledgeBase>(`/api/v1/knowledge-bases/${id}`, {
    auth: true,
  });
}

export async function createKnowledgeBase(
  payload: KnowledgeBaseCreatePayload,
): Promise<KnowledgeBase> {
  return apiRequest<KnowledgeBase>("/api/v1/knowledge-bases", {
    method: "POST",
    auth: true,
    body: payload,
  });
}

export async function updateKnowledgeBase(
  id: string,
  payload: KnowledgeBaseUpdatePayload,
): Promise<KnowledgeBase> {
  return apiRequest<KnowledgeBase>(`/api/v1/knowledge-bases/${id}`, {
    method: "PATCH",
    auth: true,
    body: payload,
  });
}

export async function deleteKnowledgeBase(id: string): Promise<void> {
  await apiRequest<void>(`/api/v1/knowledge-bases/${id}`, {
    method: "DELETE",
    auth: true,
  });
}
