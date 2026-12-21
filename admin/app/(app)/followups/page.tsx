"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Cake, CalendarClock, Gift, HeartHandshake, MessageCircle, PackageCheck, Tag, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, EmptyState, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDateTime, titleCase } from "@/lib/format";
import type { FollowUp } from "@/lib/types";

const ICON: Record<string, typeof Gift> = { nudge_1: MessageCircle, nudge_2: MessageCircle, thank_you: HeartHandshake, birthday: Cake, anniversary: Gift, back_in_stock: PackageCheck, on_sale: Tag, custom: CalendarClock };

export default function FollowupsPage() {
  const [show, setShow] = useState<"upcoming" | "past">("upcoming");
  const { data, mutate, isLoading } = useSWR<FollowUp[]>(`/api/followups?show=${show}`);

  async function cancel(f: FollowUp) {
    mutate((d) => d?.filter((x) => x.id !== f.id), { revalidate: false });
    await api(`/api/followups/${f.id}/cancel`, { method: "POST" });
    toast("Follow-up cancelled");
    mutate();
  }

  return (
    <div>
      <PageHeader eyebrow="Automation" title="Follow-ups" subtitle="Nudges, thank-yous, birthdays and back-in-stock alerts. Everything is visible and cancellable." actions={<Segmented value={show} onChange={setShow} options={[{ value: "upcoming", label: "Upcoming" }, { value: "past", label: "Sent & cancelled" }]} />} />
      {isLoading && !data ? (
        <Skeleton className="h-72" />
      ) : data?.length === 0 ? (
        <EmptyState icon={<CalendarClock className="size-6" />} title={show === "upcoming" ? "Nothing scheduled" : "No history yet"} text="Follow-ups are created automatically when interested customers go quiet, after delivery, and before birthdays." />
      ) : (
        <div className="relative space-y-3 pl-6 before:absolute before:bottom-2 before:left-[11px] before:top-2 before:w-px before:bg-white/[0.08]">
          <AnimatePresence initial={false}>
            {data?.map((f, i) => {
              const Icon = ICON[f.reason] ?? CalendarClock;
              return (
                <motion.div key={f.id} layout initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0, transition: { delay: Math.min(i * 0.03, 0.3) } }} exit={{ opacity: 0, x: 40, height: 0, marginTop: 0 }} className="relative">
                  <span className="absolute -left-6 top-4 grid size-6 place-items-center rounded-full border border-white/20 bg-ink-900 text-white/80"><Icon className="size-3" /></span>
                  <div className="glass rounded-2xl p-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link href={`/conversations/${f.customer_id}`} className="font-medium text-white hover:text-white">{f.customer}</Link>
                      <Badge>{titleCase(f.reason)}</Badge>
                      {f.sent && <Badge className="bg-emerald-400/10 text-emerald-300 ring-emerald-400/20">Sent {fmtDateTime(f.sent_at)}</Badge>}
                      {f.cancelled && <Badge className="bg-white/5 text-white/40 ring-white/10">Cancelled</Badge>}
                      <span className="ml-auto text-xs text-white/40">{fmtDateTime(f.send_at)}</span>
                      {!f.sent && !f.cancelled && (
                        <button onClick={() => cancel(f)} className="rounded-lg p-1 text-white/40 transition hover:bg-rose-500/15 hover:text-rose-300" aria-label="Cancel"><X className="size-4" /></button>
                      )}
                    </div>
                    <p className="mt-2 text-sm text-white/60">{f.message}</p>
                  </div>
                </motion.div>
              );
            })}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
