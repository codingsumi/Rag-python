"use client";

import { use } from "react";

import { KnowledgeBaseDetail } from "@/components/knowledge-bases/knowledge-base-detail";

export default function KnowledgeBaseDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  return <KnowledgeBaseDetail knowledgeBaseId={id} />;
}
