"use client";

import { use } from "react";

import { KnowledgeBaseDetail } from "@/components/knowledge-bases/knowledge-base-detail";

export default function KnowledgeBaseDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = use(params);
  return (
    <div className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6">
      <KnowledgeBaseDetail knowledgeBaseId={id} />
    </div>
  );
}
