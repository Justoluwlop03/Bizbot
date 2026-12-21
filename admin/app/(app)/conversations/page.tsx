"use client";

import { motion } from "framer-motion";
import { Briefcase, Hand, MessagesSquare, Search } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import useSWR from "swr";
import { Badge, cn, EmptyState, Input, PageHeader, Skeleton } from "@/components/ui";
import { STAGE_COLORS, timeAgo } from "@/lib/format";
import type { Customer } from "@/lib/types";

export default function InboxPage() {
  const [q, setQ] = useState("");
  const dq = useDeferredValue(q);
  const [stage, setStage] = useState("");
  const [paused, setPaused] = useState(false);
  const params = new URLSearchParams({ q: dq, stage, ...(paused ? { paused: "true" } : {}) });
  const { data, isLoading } = useSWR<{ items: Customer[]; stages: string[] }>(`/api/conversations?${params}`, { refreshInterval: 5000 });

  return (
    <div>
      <PageHeader eyebrow="Telegram" title="Conversations" subtitle="Every customer chat, live. Open one to read it, take over, or hand back to the AI." />
      <div className="glass mb-4 rounded-2xl p-3">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-white/30" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search names, usernames, phone or message text…" className="pl-10" />
        </div>
        <div className="mt-3 flex gap-1.5 overflow-x-auto pb-1">
          <FilterChip active={!stage && !paused} onClick={() => { setStage(""); setPaused(false); }}>All</FilterChip>
          <FilterChip active={paused} onClick={() => setPaused(!paused)}><Hand className="size-3" /> Human handling</FilterChip>
          {data?.stages.map((s) => (
            <FilterChip key={s} active={stage === s} onClick={() => setStage(stage === s ? "" : s)}>{s}</FilterChip>
          ))}
        </div>
      </div>

      {isLoading && !data ? (
        <div className="space-y-2">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div>
      ) : data?.items.length === 0 ? (
        <EmptyState icon={<MessagesSquare className="size-6" />} title="No conversations" text="When customers message your Telegram bot, they'll appear here in real time." />
      ) : (
        <div className="glass divide-y divide-white/[0.05] overflow-hidden rounded-2xl">
          {data?.items.map((c, i) => (
            <motion.div key={c.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: Math.min(i * 0.025, 0.35) }}>
              <Link href={`/conversations/${c.id}`} className="group flex items-center gap-3 px-4 py-3.5 transition hover:bg-white/[0.03] sm:px-5">
                <div className="relative">
                  <div className="grid size-11 place-items-center rounded-full bg-ink-700 ring-1 ring-white/10 font-semibold text-white transition-transform group-hover:scale-105">{(c.name || c.username || "?").slice(0, 1).toUpperCase()}</div>
                  {c.ai_paused && <span className="absolute -bottom-0.5 -right-0.5 grid size-4 place-items-center rounded-full bg-orange-400 text-[8px] text-ink-950"><Hand className="size-2.5" /></span>}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate font-medium text-white">{c.display_name}</p>
                    {c.business && <Briefcase className="size-3 text-white/30" aria-label="Business chat" />}
                    {c.opted_out && <Badge className="bg-white/5 text-white/40 ring-white/10">opted out</Badge>}
                  </div>
                  <p className="truncate text-sm text-white/45">
                    {c.last_message ? <><span className="text-white/30">{c.last_message.sender === "customer" ? "" : c.last_message.sender === "ai" ? "AI: " : "You: "}</span>{c.last_message.text}</> : "—"}
                  </p>
                </div>
                <div className="flex flex-col items-end gap-1.5">
                  <span className="text-[11px] text-white/35">{timeAgo(c.last_message_at)}</span>
                  <Badge className={STAGE_COLORS[c.stage]}>{c.stage}</Badge>
                </div>
              </Link>
            </motion.div>
          ))}
        </div>
      )}
    </div>
  );
}

function FilterChip({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button onClick={onClick} className={cn("flex shrink-0 items-center gap-1 rounded-full px-3 py-1.5 text-xs capitalize transition", active ? "bg-gold text-ink-950" : "bg-white/5 text-white/60 hover:bg-white/10")}>
      {children}
    </button>
  );
}
