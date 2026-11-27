"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { AuthShell } from "@/components/auth/auth-shell";
import { GuestGuard } from "@/components/auth/guest-guard";
import { LoginForm } from "@/components/auth/login-form";
import { Alert, AlertDescription } from "@/components/ui/alert";

function LoginContent() {
  const searchParams = useSearchParams();
  const registered = searchParams.get("registered") === "1";

  return (
    <AuthShell
      title="Sign in"
      description="Access your SumitRag workspace."
    >
      {registered ? (
        <Alert className="mb-5 border-indigo-200 bg-indigo-50 text-indigo-900">
          <AlertDescription>
            Account created. Sign in with your new credentials.
          </AlertDescription>
        </Alert>
      ) : null}
      <LoginForm />
    </AuthShell>
  );
}

export default function LoginPage() {
  return (
    <GuestGuard>
      <Suspense
        fallback={
          <div className="flex min-h-[50vh] items-center justify-center">
            <span className="size-8 animate-spin rounded-full border-2 border-indigo-600 border-t-transparent" />
          </div>
        }
      >
        <LoginContent />
      </Suspense>
    </GuestGuard>
  );
}
