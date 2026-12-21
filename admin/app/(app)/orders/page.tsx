"use client";

import { motion } from "framer-motion";
import { Banknote, Check, MapPin, ShoppingBag, Truck } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, Button, cn, Drawer, EmptyState, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { fmtDateTime, naira, ORDER_COLORS, titleCase } from "@/lib/format";
import type { Order } from "@/lib/types";

const FLOW = ["pending", "awaiting_payment", "paid", "ready", "delivered", "completed"];

function OrdersInner() {
  const params = useSearchParams();
  const router = useRouter();
  const [filter, setFilter] = useState<"open" | "all">("open");
  const { data, mutate, isLoading } = useSWR<{ items: Order[] }>(`/api/orders?status=${filter === "open" ? "open" : ""}`, { refreshInterval: 10000 });
  const openId = Number(params.get("open")) || null;
  const { data: open, mutate: mutateOpen } = useSWR<Order>(openId ? `/api/orders/${openId}` : null);
  const [busy, setBusy] = useState(false);

  async function act(path: string, body?: unknown, msg = "Updated") {
    setBusy(true);
    try {
      await api(path, { json: body ?? {} });
      toast.success(msg);
      mutate();
      mutateOpen();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader eyebrow="Sales" title="Orders" subtitle="From pending to completed. Marking as paid sends the customer a receipt and schedules the thank-you." actions={<Segmented value={filter} onChange={setFilter} options={[{ value: "open", label: "Open" }, { value: "all", label: "All" }]} />} />
      {isLoading && !data ? (
        <div className="space-y-2">{Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-20" />)}</div>
      ) : data?.items.length === 0 ? (
        <EmptyState icon={<ShoppingBag className="size-6" />} title="No orders yet" text="When the AI creates an order, it appears here and you'll get an approval to send bank details." />
      ) : (
        <div className="space-y-2.5">
          {data?.items.map((o, i) => {
            const step = FLOW.indexOf(o.status);
            return (
              <motion.button key={o.id} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i * 0.03, 0.3) }} whileHover={{ y: -2 }} onClick={() => router.push(`/orders?open=${o.id}`, { scroll: false })} className="glass w-full rounded-2xl p-4 text-left transition-shadow hover:gold-ring sm:p-5">
                <div className="flex flex-wrap items-center gap-3">
                  <div className="grid size-10 place-items-center rounded-xl bg-white/5 font-semibold text-white/80">#{o.id}</div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium text-white">{o.customer}</p>
                    <p className="truncate text-xs text-white/45">{o.items.map((it) => `${it.quantity}× ${it.name}`).join(", ")}</p>
                  </div>
                  <p className="font-semibold text-white">{naira(o.total)}</p>
                  <Badge className={ORDER_COLORS[o.status]}>{titleCase(o.status)}</Badge>
                </div>
                {o.status !== "cancelled" && (
                  <div className="mt-4 flex gap-1">
                    {FLOW.map((s, j) => (
                      <div key={s} className="h-1 flex-1 overflow-hidden rounded-full bg-white/[0.06]">
                        <motion.div className="h-full bg-gold" initial={{ width: 0 }} animate={{ width: j <= step ? "100%" : "0%" }} transition={{ duration: 0.6, delay: 0.2 + j * 0.08 }} />
                      </div>
                    ))}
                  </div>
                )}
              </motion.button>
            );
          })}
        </div>
      )}

      <Drawer open={!!openId} onClose={() => router.push("/orders", { scroll: false })} title={open ? `Order #${open.id}` : "Order"}>
        {!open ? (
          <Skeleton className="h-96" />
        ) : (
          <div className="space-y-5">
            <div className="flex items-center justify-between">
              <Link href={`/conversations/${open.customer_id}`} className="text-white/80 hover:text-white">{open.customer} →</Link>
              <Badge className={ORDER_COLORS[open.status]}>{titleCase(open.status)}</Badge>
            </div>
            <ol className="relative space-y-3 border-l border-white/10 pl-5">
              {FLOW.map((s, j) => {
                const done = FLOW.indexOf(open.status) >= j;
                return (
                  <motion.li key={s} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: j * 0.05 }} className="relative">
                    <span className={cn("absolute -left-[27px] top-0.5 grid size-4 place-items-center rounded-full border", done ? "border-gold-300 bg-gold text-ink-950" : "border-white/20 bg-ink-900")}>{done && <Check className="size-2.5" />}</span>
                    <span className={cn("text-sm", done ? "text-white" : "text-white/35")}>{titleCase(s)}</span>
                  </motion.li>
                );
              })}
            </ol>
            <div className="rounded-2xl border border-white/[0.07] p-4">
              {open.items.map((it) => (
                <div key={it.id} className="flex justify-between py-1.5 text-sm">
                  <span className="text-white/80">{it.quantity}× {it.name}</span>
                  <span className="tabular-nums text-white">{naira(it.unit_price * it.quantity)}</span>
                </div>
              ))}
              <div className="mt-2 space-y-1 border-t border-white/10 pt-2 text-sm">
                <div className="flex justify-between text-white/50"><span>Subtotal</span><span>{naira(open.subtotal)}</span></div>
                {open.discount > 0 && <div className="flex justify-between text-emerald-300"><span>Discount</span><span>−{naira(open.discount)}</span></div>}
                {open.delivery_fee > 0 && <div className="flex justify-between text-white/50"><span>Delivery</span><span>{naira(open.delivery_fee)}</span></div>}
                <div className="flex justify-between pt-1 text-base font-semibold"><span className="text-white">Total</span><span className="text-gold">{naira(open.total)}</span></div>
              </div>
            </div>
            <div className="space-y-1.5 text-sm text-white/60">
              <p className="flex items-center gap-2"><Truck className="size-4 text-white/35" /> {titleCase(open.delivery_method)} · {open.full_payment ? "Full payment" : "Part payment"}</p>
              {open.address && <p className="flex items-start gap-2"><MapPin className="mt-0.5 size-4 text-white/35" /> {open.address}</p>}
              {open.notes && <p className="text-xs text-white/40">{open.notes}</p>}
              <p className="text-xs text-white/35">Created {fmtDateTime(open.created_at)}{open.paid_at && ` · Paid ${fmtDateTime(open.paid_at)}`}</p>
              <p className="text-xs text-white/35">Bank details {open.bank_details_sent ? "sent ✓" : "not sent yet (needs approval)"}</p>
            </div>
            <div className="space-y-2">
              {["pending", "awaiting_payment"].includes(open.status) && (
                <Button size="lg" className="w-full" loading={busy} onClick={() => act(`/api/orders/${open.id}/mark-paid`, undefined, "Marked as paid — receipt sent 🧾")} icon={<Banknote className="size-5" />}>Mark as paid</Button>
              )}
              {open.status === "paid" && <Button className="w-full" variant="outline" loading={busy} onClick={() => act(`/api/orders/${open.id}/status`, { status: "ready" }, "Marked ready — customer told")}>Mark ready</Button>}
              {open.status === "ready" && <Button className="w-full" variant="outline" loading={busy} onClick={() => act(`/api/orders/${open.id}/status`, { status: "delivered" }, "Delivered — thank-you scheduled")}>Mark delivered</Button>}
              {open.status === "delivered" && <Button className="w-full" variant="outline" loading={busy} onClick={() => act(`/api/orders/${open.id}/status`, { status: "completed" }, "Completed 🎉")}>Mark completed</Button>}
              {!["completed", "cancelled"].includes(open.status) && <Button className="w-full" variant="ghost" loading={busy} onClick={() => act(`/api/orders/${open.id}/status`, { status: "cancelled" }, "Order cancelled")}>Cancel order</Button>}
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}

export default function OrdersPage() {
  return (
    <Suspense>
      <OrdersInner />
    </Suspense>
  );
}
