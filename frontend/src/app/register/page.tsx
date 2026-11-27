import { AuthShell } from "@/components/auth/auth-shell";
import { GuestGuard } from "@/components/auth/guest-guard";
import { RegisterForm } from "@/components/auth/register-form";

export default function RegisterPage() {
  return (
    <GuestGuard>
      <AuthShell
        title="Create account"
        description="Start building grounded knowledge bases."
      >
        <RegisterForm />
      </AuthShell>
    </GuestGuard>
  );
}
