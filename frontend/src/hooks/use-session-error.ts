"use client";

import { useRouter } from "next/navigation";
import { useCallback } from "react";
import { toast } from "sonner";

import { getErrorMessage, isUnauthorized } from "@/lib/api/error-ui";
import { useAuth } from "@/lib/auth/auth-context";

/** Toast API errors; on 401 clear session and send user to login. */
export function useSessionError() {
  const { logout } = useAuth();
  const router = useRouter();
  const replace = router.replace;

  return useCallback(
    async (error: unknown, fallback: string) => {
      const message = getErrorMessage(error, fallback);
      toast.error(message);
      if (isUnauthorized(error)) {
        await logout();
        replace("/login");
      }
    },
    [logout, replace],
  );
}
