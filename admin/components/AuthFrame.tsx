"use client";

import { motion } from "framer-motion";
import { ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import Logo from "./Logo";
import { ease } from "./ui";

export default function AuthFrame({ title, subtitle, children }: { title: string; subtitle: ReactNode; children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center px-5 py-12">
      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3, ease }} className="w-full max-w-[380px]">
        <div className="mb-8 flex flex-col items-center text-center">
          <Logo size={40} />
          <h1 className="mt-5 text-xl font-semibold tracking-tight text-white">{title}</h1>
          <p className="mt-1.5 text-sm text-white/45">{subtitle}</p>
        </div>
        <div className="glass rounded-xl p-6">{children}</div>
        <p className="mt-6 flex items-center justify-center gap-1.5 text-xs text-white/30">
          <ShieldCheck className="size-3.5" /> Encrypted sessions · optional two-factor login
        </p>
      </motion.div>
    </div>
  );
}
