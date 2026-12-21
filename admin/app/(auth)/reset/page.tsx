"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";
import AuthFrame from "@/components/AuthFrame";
import { Button, Field, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

function ResetForm() {
  const token = useSearchParams().get("token") || "";
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (password !== confirm) return setError("Passwords don't match");
    setLoading(true);
    setError(null);
    try {
      await api("/api/auth/reset", { json: { token, password } });
      toast.success("Password changed. Please sign in.");
      router.replace("/login");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Reset failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <Field label="New password" hint="10+ characters with upper and lower case letters and a number.">
        <Input type="password" required autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <Field label="Confirm new password">
        <Input type="password" required autoComplete="new-password" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </Field>
      {error && <p className="rounded-xl border border-rose-400/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">{error}</p>}
      <Button type="submit" size="lg" className="w-full" loading={loading} disabled={!token}>Set new password</Button>
      {!token && <p className="text-center text-sm text-rose-300">This link is missing its token.</p>}
    </form>
  );
}

export default function ResetPage() {
  return (
    <AuthFrame title="Choose a new password" subtitle="All your other sessions will be signed out.">
      <Suspense>
        <ResetForm />
      </Suspense>
    </AuthFrame>
  );
}
