"use client";

import Link from "next/link";
import { MessageSquare } from "lucide-react";

import { KnowledgeBaseList } from "@/components/knowledge-bases/knowledge-base-list";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useAuth } from "@/lib/auth/auth-context";

export function DashboardHome() {
  const { user } = useAuth();
  const greetingName = user?.email?.split("@")[0] ?? "there";

  return (
    <div className="space-y-8">
      <section className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">
          Welcome back, {greetingName}
        </h1>
        <p className="max-w-2xl text-sm text-muted-foreground sm:text-base">
          Manage knowledge bases, upload documents, and ask grounded questions
          with citations.
        </p>
      </section>

      <KnowledgeBaseList />

      <section>
        <Card className="border-slate-200 shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-lg">
              <MessageSquare className="size-5 text-indigo-600" />
              Chat
            </CardTitle>
            <CardDescription>
              Ask questions grounded in your knowledge bases with streaming
              answers and source citations.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link href="/dashboard/chat">Open chat</Link>
            </Button>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
