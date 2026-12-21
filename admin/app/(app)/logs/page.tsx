"use client";

import { AnimatePresence, motion } from "framer-motion";
import { AlertOctagon, ChevronDown, History, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, Button, Card, EmptyState, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { fmtDateTime, titleCase } from "@/lib/format";

type Audit = { id: number; actor: string; action: string; entity: string; entity_id: string | null; old: unknown; new: unknown; created_at: string };
type Err = { id: number; level: string; logger: string; message: string; traceback: string | null; created_at: string };

const show = (v: unknown) => (v === null || v === undefined ? "—" : typeof v === "object" ? JSON.stringify(v) : String(v));

export default function LogsPage() {
  const [tab, setTab] = useState<"audit" | "errors">("audit");
  const { data: audit } = useSWR<Audit[]>(tab === "audit" ? "/api/audit?limit=300" : null);
  const { data: errors, mutate } = useSWR<Err[]>(tab === "errors" ? "/api/errors" : null);
  const [open, setOpen] = useState<number | null>(null);

  return (
    <div>
      <PageHeader eyebrow="Owner" title="Audit & errors" subtitle="Every price change, product edit, approval and settings change — who, what, old value, new value, when." actions={<Segmented value={tab} onChange={setTab} options={[{ value: "audit", label: "Audit log" }, { value: "errors", label: "Error log" }]} />} />
      {tab === "audit" ? (
        !audit ? <Skeleton className="h-96" /> : audit.length === 0 ? <EmptyState icon={<History className="size-6" />} title="No activity yet" /> : (
          <Card className="overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs uppercase tracking-wider text-white/35"><th className="px-4 py-3">When</th><th className="px-4 py-3">Who</th><th className="px-4 py-3">What</th><th className="px-4 py-3">Old</th><th className="px-4 py-3">New</th></tr></thead>
                <tbody>
                  {audit.map((a, i) => (
                    <motion.tr key={a.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: Math.min(i * 0.01, 0.3) }} className="border-t border-white/[0.04] align-top hover:bg-white/[0.02]">
                      <td className="whitespace-nowrap px-4 py-3 text-white/50">{fmtDateTime(a.created_at)}</td>
                      <td className="px-4 py-3 text-white/80">{a.actor}</td>
                      <td className="px-4 py-3"><span className="text-white">{titleCase(a.action)}</span><span className="block text-xs text-white/35">{a.entity}{a.entity_id ? ` · ${a.entity_id}` : ""}</span></td>
                      <td className="max-w-56 px-4 py-3 font-mono text-[11px] text-rose-200/70"><span className="line-clamp-3 break-all">{show(a.old)}</span></td>
                      <td className="max-w-56 px-4 py-3 font-mono text-[11px] text-emerald-200/80"><span className="line-clamp-3 break-all">{show(a.new)}</span></td>
                    </motion.tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )
      ) : !errors ? <Skeleton className="h-96" /> : errors.length === 0 ? (
        <EmptyState icon={<AlertOctagon className="size-6" />} title="No errors 🎉" text="Problems with Telegram, Claude or the database will be listed here." />
      ) : (
        <>
          <div className="mb-3 flex justify-end"><Button variant="danger" size="sm" icon={<Trash2 className="size-3.5" />} onClick={async () => { await api("/api/errors", { method: "DELETE" }); toast("Error log cleared"); mutate(); }}>Clear</Button></div>
          <div className="space-y-2">
            {errors.map((e) => (
              <Card key={e.id} className="overflow-hidden p-0">
                <button onClick={() => setOpen(open === e.id ? null : e.id)} className="flex w-full items-start gap-3 p-4 text-left">
                  <Badge className="bg-rose-500/15 text-rose-200 ring-rose-400/30">{e.level}</Badge>
                  <div className="min-w-0 flex-1"><p className="text-sm text-white">{e.message}</p><p className="text-xs text-white/35">{e.logger} · {fmtDateTime(e.created_at)}</p></div>
                  {e.traceback && <ChevronDown className={`size-4 text-white/40 transition-transform ${open === e.id ? "rotate-180" : ""}`} />}
                </button>
                <AnimatePresence>
                  {open === e.id && e.traceback && (
                    <motion.pre initial={{ height: 0 }} animate={{ height: "auto" }} exit={{ height: 0 }} className="overflow-hidden border-t border-white/[0.06] bg-black/30 text-[11px] leading-relaxed text-white/60">
                      <code className="block overflow-x-auto p-4">{e.traceback}</code>
                    </motion.pre>
                  )}
                </AnimatePresence>
              </Card>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
