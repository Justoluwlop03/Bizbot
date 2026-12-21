"use client";

import { motion } from "framer-motion";
import { Check } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import AuthFrame from "@/components/AuthFrame";
import { Button, cn, Field, Input } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";

export default function SetupPage() {
  const router = useRouter();
  const { status, mutate } = useAuth();
  const [form, setForm] = useState({ name: "", email: "", password: "", confirm: "" });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (status && !status.setup_required) router.replace(status.user ? "/" : "/login");
  }, [status, router]);

  const checks = useMemo(
    () => [
      { ok: form.password.length >= 10, label: "10+ characters" },
      { ok: /[a-z]/.test(form.password) && /[A-Z]/.test(form.password), label: "Upper & lower case" },
      { ok: /\d/.test(form.password), label: "A number" },
      { ok: !!form.password && form.password === form.confirm, label: "Passwords match" },
    ],
    [form.password, form.confirm],
  );
  const strength = checks.filter((c) => c.ok).length;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (strength < 4) return setError("Please meet all the password rules.");
    setLoading(true);
    setError(null);
    try {
      await api("/api/auth/setup", { json: { name: form.name, email: form.email, password: form.password } });
      await mutate();
      toast.success("Owner account created. Welcome! ✨");
      toast("We recommend turning on two-factor login in Settings.", { duration: 8000 });
      router.replace("/");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Setup failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <AuthFrame title="Set up your shop" subtitle="Create the owner account. There is no default password — this is the only way in.">
      <form onSubmit={submit} className="space-y-4">
        <Field label="Your name">
          <Input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="Adaeze Okafor" />
        </Field>
        <Field label="Email">
          <Input type="email" required autoComplete="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="you@business.com" />
        </Field>
        <Field label="Password">
          <Input type="password" required autoComplete="new-password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
        </Field>
        <Field label="Confirm password">
          <Input type="password" required autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} />
        </Field>
        <div>
          <div className="mb-3 grid grid-cols-4 gap-1.5">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-1.5 overflow-hidden rounded-full bg-white/10">
                <motion.div className="h-full bg-gold" initial={false} animate={{ width: i < strength ? "100%" : "0%" }} transition={{ duration: 0.35 }} />
              </div>
            ))}
          </div>
          <ul className="grid grid-cols-2 gap-1.5 text-xs">
            {checks.map((c) => (
              <li key={c.label} className={cn("flex items-center gap-1.5 transition-colors", c.ok ? "text-emerald-300" : "text-white/35")}>
                <motion.span animate={{ scale: c.ok ? [1, 1.3, 1] : 1 }} className={cn("grid size-4 place-items-center rounded-full", c.ok ? "bg-emerald-400/20" : "bg-white/5")}>
                  <Check className="size-3" />
                </motion.span>
                {c.label}
              </li>
            ))}
          </ul>
        </div>
        {error && <p className="rounded-xl border border-rose-400/20 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">{error}</p>}
        <Button type="submit" size="lg" className="w-full" loading={loading}>
          Create owner account
        </Button>
      </form>
    </AuthFrame>
  );
}
