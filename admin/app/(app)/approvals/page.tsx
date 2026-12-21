"use client";

import { AnimatePresence, motion } from "framer-motion";
import { BadgePercent, BellRing, Check, Landmark, MessageSquareQuote, Package, Pencil, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, Button, cn, EmptyState, Input, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { naira, timeAgo } from "@/lib/format";
import type { Approval } from "@/lib/types";

const ICONS: Record<string, typeof BellRing> = { discount: BadgePercent, custom_quote: MessageSquareQuote, price_on_request: MessageSquareQuote, bank_details: Landmark, large_order: Package };
const NEEDS_AMOUNT = ["discount", "custom_quote", "price_on_request"];

export default function ApprovalsPage() {
  const [status, setStatus] = useState<"pending" | "all">("pending");
  const { data, mutate, isLoading } = useSWR<Approval[]>(`/api/approvals?status=${status}`, { refreshInterval: 8000 });

  return (
    <div>
      <PageHeader eyebrow="Owner decisions" title="Approvals" subtitle="Discounts above your limit, custom quotes, bank details and big orders. Deciding here also updates the Telegram message." actions={<Segmented value={status} onChange={setStatus} options={[{ value: "pending", label: "Pending" }, { value: "all", label: "History" }]} />} />
      {isLoading && !data ? (
        <div className="space-y-3">{Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-36" />)}</div>
      ) : data?.length === 0 ? (
        <EmptyState icon={<Check className="size-6" />} title="All caught up" text="Nothing is waiting for you. New requests also arrive on Telegram with buttons." />
      ) : (
        <motion.div layout className="grid gap-3 lg:grid-cols-2">
          <AnimatePresence mode="popLayout">
            {data?.map((a, i) => <ApprovalCard key={a.id} a={a} index={i} onDone={() => mutate()} />)}
          </AnimatePresence>
        </motion.div>
      )}
    </div>
  );
}

function ApprovalCard({ a, index, onDone }: { a: Approval; index: number; onDone: () => void }) {
  const [amount, setAmount] = useState(a.amount ? String(a.amount) : "");
  const [editing, setEditing] = useState(NEEDS_AMOUNT.includes(a.type) && !a.amount);
  const [busy, setBusy] = useState<"approve" | "decline" | null>(null);
  const Icon = ICONS[a.type] ?? BellRing;
  const pending = a.status === "pending";

  async function decide(decision: "approve" | "decline") {
    setBusy(decision);
    try {
      await api(`/api/approvals/${a.id}/decide`, { json: { decision, amount: amount ? Number(amount) : null } });
      toast.success(decision === "approve" ? "Approved — the customer has been messaged" : "Declined — the customer has been told politely");
      onDone();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setBusy(null);
    }
  }

  return (
    <motion.div
      layout
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0, transition: { delay: Math.min(index * 0.05, 0.3) } }}
      exit={{ opacity: 0, scale: 0.9, x: 60, transition: { duration: 0.3 } }}
      className={cn("glass relative overflow-hidden rounded-2xl p-5", pending && "gold-ring")}
    >
      <div className="relative flex items-start gap-4">
        <div className={cn("grid size-11 shrink-0 place-items-center rounded-xl", pending ? "bg-gold text-ink-950" : "bg-white/5 text-white/50")}><Icon className="size-5" /></div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <p className="font-medium text-white">{a.type_label}</p>
            {a.is_test && <Badge className="bg-sky-400/10 text-sky-300 ring-sky-400/30">Test chat</Badge>}
            {!pending && <Badge className={a.status === "approved" ? "bg-emerald-400/10 text-emerald-300 ring-emerald-400/30" : "bg-rose-400/10 text-rose-300 ring-rose-400/30"}>{a.status}</Badge>}
            <span className="ml-auto text-xs text-white/35">{timeAgo(a.created_at)}</span>
          </div>
          <Link href={`/conversations/${a.customer_id}`} className="text-sm text-white/70 hover:text-white">{a.customer}</Link>
          <p className="mt-2 text-sm leading-relaxed text-white/65">{a.details}</p>
          <div className="mt-3 flex flex-wrap gap-2 text-xs">
            {a.order_id && <Badge>Order #{a.order_id} · {naira(a.order_total)}</Badge>}
            {a.amount && !editing && <Badge className="bg-white/[0.05] text-white ring-white/15">Amount {naira(a.amount)}</Badge>}
            {!pending && a.decided_by && <span className="text-white/35">by {a.decided_by} · {timeAgo(a.decided_at)}</span>}
          </div>
          {pending && (
            <>
              <AnimatePresence>
                {editing && (
                  <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                    <div className="mt-3">
                      <Input type="number" prefix="₦" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder={a.type === "discount" ? "Discount amount to approve" : "Price to quote"} autoFocus />
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button variant="success" size="sm" loading={busy === "approve"} onClick={() => decide("approve")} icon={<Check className="size-4" />}>Approve</Button>
                <Button variant="danger" size="sm" loading={busy === "decline"} onClick={() => decide("decline")} icon={<X className="size-4" />}>Decline</Button>
                {(NEEDS_AMOUNT.includes(a.type) || a.amount) && !editing && <Button variant="ghost" size="sm" onClick={() => setEditing(true)} icon={<Pencil className="size-3.5" />}>Edit amount</Button>}
                <Link href={`/conversations/${a.customer_id}`}><Button variant="ghost" size="sm">Reply myself</Button></Link>
              </div>
            </>
          )}
        </div>
      </div>
    </motion.div>
  );
}
