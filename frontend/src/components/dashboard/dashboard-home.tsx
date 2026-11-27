"use client";

import { BookOpen, MessageSquare, Plus } from "lucide-react";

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
          Manage knowledge bases and chat with your documents. Knowledge Base
          management and chat arrive in upcoming phases.
        </p>
      </section>

      <section className="grid gap-4 md:grid-cols-2">
        <Card className="border-slate-200 shadow-sm">
          <CardHeader className="pb-3">
            <div className="flex items-start justify-between gap-3">
              <div className="space-y-1">
                <CardTitle className="flex items-center gap-2 text-lg">
                  <BookOpen className="size-5 text-indigo-600" />
                  Knowledge Bases
                </CardTitle>
                <CardDescription>
                  Organize documents into searchable collections.
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/80 px-4 py-8 text-center">
              <p className="text-sm font-medium text-slate-700">
                No knowledge bases yet
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                Create one to start uploading documents.
              </p>
            </div>
            <Button className="w-full sm:w-auto" disabled title="Coming soon">
              <Plus className="size-4" />
              Create Knowledge Base
            </Button>
            <p className="text-xs text-muted-foreground">
              Knowledge Base CRUD will be enabled in Phase 5.2.
            </p>
          </CardContent>
        </Card>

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
