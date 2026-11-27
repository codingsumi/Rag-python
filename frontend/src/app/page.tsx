"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useAuth } from "@/lib/auth/auth-context";

export default function HomePage() {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") {
      router.replace("/dashboard");
    } else if (status === "unauthenticated") {
      router.replace("/login");
    }
  }, [status, router]);

  return (
    <div className="flex min-h-full flex-1 items-center justify-center">
      <span
        className="size-8 animate-spin rounded-full border-2 border-indigo-600 border-t-transparent"
        aria-label="Loading"
      />
    </div>
  );
}
