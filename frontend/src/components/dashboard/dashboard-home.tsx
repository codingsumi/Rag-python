"use client";

import { MessageSquare } from "lucide-react";

import { KnowledgeBaseList } from "@/components/knowledge-bases/knowledge-base-list";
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
          Manage knowledge bases and upload documents for grounded answers. Chat
          arrives in an upcoming phase.
        </p>
      </section>

      <KnowledgeBaseList />

      <section>
        <Card className="border-slate-200 shadow-sm">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-lg">
              <MessageSquare className="size-5 text-indigo-600" />
              Recent chats
            </CardTitle>
            <CardDescription>
              Continue conversations grounded in your knowledge bases.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/80 px-4 py-8 text-center">
              <p className="text-sm font-medium text-slate-700">
                No recent chats
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                Chat UI ships in a later frontend phase.
              </p>
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
