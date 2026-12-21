"use client";

import { motion } from "framer-motion";
import { Bot, Cog, Mic, UserRound } from "lucide-react";
import { fmtDateTime } from "@/lib/format";
import type { Msg } from "@/lib/types";
import { cn } from "./ui";

const SENDER: Record<Msg["sender"], { label: string; icon: typeof Bot; bubble: string }> = {
  customer: { label: "Customer", icon: UserRound, bubble: "bg-ink-800 border-white/[0.08] text-white/90 rounded-tl-sm" },
  ai: { label: "AI", icon: Bot, bubble: "bg-[#2a2520] border-gold-300/15 text-white rounded-tr-sm" },
  human: { label: "You / team", icon: UserRound, bubble: "bg-sky-500/10 border-sky-400/20 text-white rounded-tr-sm" },
  system: { label: "System", icon: Cog, bubble: "bg-emerald-500/[0.07] border-emerald-400/15 text-emerald-50 rounded-tr-sm" },
};

export function MessageBubble({ m, index = 0 }: { m: Msg; index?: number }) {
  const out = m.direction === "out";
  const s = SENDER[m.sender] ?? SENDER.system;
  return (
    <motion.div
      layout="position"
      initial={{ opacity: 0, y: 12, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 380, damping: 30, delay: Math.min(index * 0.015, 0.25) }}
      className={cn("flex w-full gap-2", out ? "justify-end" : "justify-start")}
    >
      {!out && (
        <div className="mt-auto grid size-7 shrink-0 place-items-center rounded-full bg-white/10 text-white/60">
          <s.icon className="size-3.5" />
        </div>
      )}
      <div className={cn("max-w-[82%] sm:max-w-[70%]", out && "items-end")}>
        {m.photo_urls.length > 0 && (
          <div className={cn("mb-1 grid gap-1 overflow-hidden rounded-2xl", m.photo_urls.length > 1 ? "grid-cols-2" : "grid-cols-1")}>
            {m.photo_urls.map((u) => (
              // eslint-disable-next-line @next/next/no-img-element
              <img key={u} src={u} alt="" loading="lazy" className="aspect-square w-full max-w-56 object-cover" />
            ))}
          </div>
        )}
        {m.audio_url && (
          <div className={cn("mb-1 flex items-center gap-2", out && "justify-end")}>
            <Mic className="size-3.5 shrink-0 text-white/40" />
            <audio controls preload="none" src={m.audio_url} className="h-8 w-56 max-w-full" />
          </div>
        )}
        {m.text && !(m.photo_urls.length && m.text.startsWith("[Photos:")) && (
          <div className={cn("whitespace-pre-wrap rounded-2xl border px-3.5 py-2.5 text-sm leading-relaxed", s.bubble)}>{m.text}</div>
        )}
        <p className={cn("mt-1 px-1 text-[10px] text-white/30", out ? "text-right" : "text-left")}>
          {out && <span className="mr-1 font-medium text-white/45">{s.label}</span>}
          {fmtDateTime(m.created_at)}
        </p>
      </div>
      {out && (
        <div className={cn("mt-auto grid size-7 shrink-0 place-items-center rounded-full", m.sender === "ai" ? "bg-gold text-ink-950" : "bg-white/10 text-white/70")}>
          <s.icon className="size-3.5" />
        </div>
      )}
    </motion.div>
  );
}

export function TypingBubble() {
  return (
    <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="flex justify-end gap-2">
      <div className="flex items-center gap-1.5 rounded-2xl rounded-tr-md border border-white/10 bg-white/[0.05] px-4 py-3">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="size-1.5 rounded-full bg-gold-200" animate={{ y: [0, -4, 0], opacity: [0.4, 1, 0.4] }} transition={{ duration: 0.9, repeat: Infinity, delay: i * 0.15 }} />
        ))}
      </div>
      <div className="mt-auto grid size-7 place-items-center rounded-full bg-gold text-ink-950"><Bot className="size-3.5" /></div>
    </motion.div>
  );
}
