"use client";

import { AnimatePresence, motion } from "framer-motion";
import { MailCheck } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import AuthFrame from "@/components/AuthFrame";
import { Button, Field, Input } from "@/components/ui";
import { api } from "@/lib/api";

export default function ForgotPage() {
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [loading, setLoading] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setLoading(true);
    await api("/api/auth/forgot", { json: { email } }).catch(() => undefined);
    setLoading(false);
    setSent(true);
  }

  return (
    <AuthFrame title="Reset your password" subtitle="We'll send a reset link by email — or to the owner's Telegram if email isn't set up.">
      <AnimatePresence mode="wait">
        {sent ? (
          <motion.div key="sent" initial={{ opacity: 0, scale: 0.95 }} animate={{ opacity: 1, scale: 1 }} className="py-4 text-center">
            <motion.div initial={{ rotate: -20, scale: 0 }} animate={{ rotate: 0, scale: 1 }} transition={{ type: "spring", stiffness: 260, damping: 15 }} className="mx-auto mb-4 grid size-14 place-items-center rounded-2xl bg-gold text-ink-950">
              <MailCheck className="size-7" />
            </motion.div>
            <p className="text-white">Check your inbox (or Telegram).</p>
            <p className="mt-1 text-sm text-white/50">If that account exists, a link valid for 1 hour is on its way.</p>
            <Link href="/login" className="mt-6 inline-block text-sm text-white/50 hover:text-white">← Back to sign in</Link>
          </motion.div>
        ) : (
          <motion.form key="form" onSubmit={submit} exit={{ opacity: 0, y: -10 }} className="space-y-4">
            <Field label="Email">
              <Input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@business.com" />
            </Field>
            <Button type="submit" size="lg" className="w-full" loading={loading}>Send reset link</Button>
            <Link href="/login" className="block text-center text-sm text-white/50 hover:text-white">← Back to sign in</Link>
          </motion.form>
        )}
      </AnimatePresence>
    </AuthFrame>
  );
}
