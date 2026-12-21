"use client";

import { AnimatePresence, motion } from "framer-motion";
import { KeyRound, Lock, Mail } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import AuthFrame from "@/components/AuthFrame";
import { Button, Field, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function LoginPage() {
  const router = useRouter();
  const { status, mutate } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totp, setTotp] = useState("");
  const [needTotp, setNeedTotp] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (status?.setup_required) router.replace("/setup");
    else if (status?.user) router.replace("/");
  }, [status, router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await api<{ need_totp?: boolean; recommend_2fa?: boolean }>("/api/auth/login", { json: { email, password, totp: needTotp ? totp : undefined } });
      if (res.need_totp) {
        setNeedTotp(true);
        return;
      }
      await mutate();
      if (res.recommend_2fa) toast("Tip: turn on two-factor login in Settings for extra security 🔐");
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not sign in");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthFrame title="Welcome back" subtitle="Sign in to manage prices, products and your AI assistant.">
      <form onSubmit={submit} className="space-y-4">
        <AnimatePresence mode="wait" initial={false}>
          {!needTotp ? (
            <motion.div key="pw" initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }} className="space-y-4">
              <Field label="Email">
                <div className="relative">
                  <Mail className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-white/30" />
                  <Input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="pl-10" placeholder="you@business.com" />
                </div>
              </Field>
              <Field label="Password">
                <div className="relative">
                  <Lock className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-white/30" />
                  <Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} className="pl-10" placeholder="••••••••••" />
                </div>
              </Field>
            </motion.div>
          ) : (
            <motion.div key="totp" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 20 }}>
              <Field label="Authentication code" hint="Open your authenticator app and enter the 6-digit code.">
                <div className="relative">
                  <KeyRound className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-white/30" />
                  <Input autoFocus inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={totp} onChange={(e) => setTotp(e.target.value.replace(/\D/g, ""))} className="pl-10 text-lg tracking-[0.5em]" placeholder="000000" />
                </div>
              </Field>
            </motion.div>
          )}
        </AnimatePresence>
        <AnimatePresence>
          {error && (
            <motion.p initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto", x: [0, -6, 6, -4, 4, 0] }} exit={{ opacity: 0, height: 0 }} className="rounded-xl border border-rose-400/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">
              {error}
            </motion.p>
          )}
        </AnimatePresence>
        <Button type="submit" size="lg" className="w-full" loading={loading}>
          {needTotp ? "Verify & sign in" : "Sign in"}
        </Button>
        <div className="flex justify-between text-sm">
          {needTotp ? (
            <button type="button" onClick={() => setNeedTotp(false)} className="text-white/50 hover:text-white">← Back</button>
          ) : <span />}
          <Link href="/forgot" className="text-white/50 transition hover:text-white/80">Forgot password?</Link>
        </div>
      </form>
    </AuthFrame>
  );
}
