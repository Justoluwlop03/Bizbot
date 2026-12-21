"use client";

import { motion } from "framer-motion";
import { ArrowRight, Check } from "lucide-react";
import Link from "next/link";
import useSWR from "swr";
import { Card, cn, ease } from "./ui";

export type Step = { done: boolean; title: string; text: string; href: string; cta: string };

/** The shop's setup steps, or null while loading. */
export function useSetupSteps(ratesSet: boolean | undefined, isOwner: boolean): Step[] | null {
  const { data: settings } = useSWR<{ business_name?: string; delivery_fees?: Record<string, number>; pickup_available?: boolean }>("/api/settings");
  const { data: products } = useSWR<{ items: unknown[] }>("/api/products");
  const { data: knowledge } = useSWR<{ entries: { section: string }[]; faqs: unknown[] }>("/api/knowledge");
  const { data: bank } = useSWR<{ set: boolean }>(isOwner ? "/api/settings/bank" : null);

  if (!settings || !products || !knowledge || ratesSet === undefined || (isOwner && !bank)) return null;

  return [
    {
      done: !!settings.business_name?.trim() && (Object.keys(settings.delivery_fees ?? {}).length > 0 || !!settings.pickup_available),
      title: "Name your shop and set delivery fees",
      text: "The bot uses these exact fees. Areas without a fee can't be delivered to.",
      href: "/settings?tab=business",
      cta: "Open settings",
    },
    { done: ratesSet, title: "Enter today's gold rates", text: "Calculated prices use today's rate per gram.", href: "/rates", cta: "Set rates" },
    { done: products.items.length > 0, title: "Add your first product", text: "Photos, weight and pricing mode. The bot only sells what's listed.", href: "/products/new", cta: "Add product" },
    {
      done: knowledge.entries.some((e) => e.section !== "never_say") || knowledge.faqs.length > 0,
      title: "Tell the AI about your shop",
      text: "Address, opening hours, payment and return policy, FAQs.",
      href: "/knowledge",
      cta: "Teach the AI",
    },
    ...(isOwner ? [{ done: !!bank?.set, title: "Add your bank details", text: "Sent to customers only after you approve.", href: "/settings?tab=bank", cta: "Add details" }] : []),
  ];
}

/** Setup checklist shown on the dashboard until the shop is ready to sell. Each step links to where it's done. */
export default function GettingStarted({ steps }: { steps: Step[] | null }) {
  if (!steps) return null;
  const done = steps.filter((s) => s.done).length;
  if (done === steps.length) return null;
  const next = steps.findIndex((s) => !s.done);

  return (
    <Card className="overflow-hidden">
      <div className="flex items-center justify-between gap-4 border-b border-white/[0.06] px-5 py-4">
        <div>
          <p className="text-sm font-medium text-white">Get your shop ready</p>
          <p className="mt-0.5 text-xs text-white/40">
            {done} of {steps.length} done · the bot can sell once these are set
          </p>
        </div>
        <div className="h-1 w-28 overflow-hidden rounded-full bg-white/[0.07]">
          <motion.div className="h-full rounded-full bg-emerald-500" initial={{ width: 0 }} animate={{ width: `${(done / steps.length) * 100}%` }} transition={{ duration: 0.5, ease }} />
        </div>
      </div>
      <ol className="divide-y divide-white/[0.05]">
        {steps.map((s, i) => (
          <li key={s.title}>
            <Link href={s.href} className={cn("group flex items-center gap-4 px-5 py-3.5 transition-colors hover:bg-white/[0.02]", s.done && "opacity-55")}>
              <span
                className={cn(
                  "grid size-6 shrink-0 place-items-center rounded-full text-xs font-medium",
                  s.done ? "bg-emerald-500/15 text-emerald-400" : i === next ? "bg-white text-ink-950" : "border border-white/15 text-white/45",
                )}
              >
                {s.done ? <Check className="size-3.5" strokeWidth={2.5} /> : i + 1}
              </span>
              <span className="min-w-0 flex-1">
                <span className={cn("block text-sm", s.done ? "text-white/60 line-through decoration-white/20" : "text-white")}>{s.title}</span>
                {!s.done && <span className="block text-xs text-white/40">{s.text}</span>}
              </span>
              {!s.done && (
                <span className={cn("hidden items-center gap-1 text-xs sm:flex", i === next ? "text-white/80" : "text-white/35 group-hover:text-white/70")}>
                  {s.cta} <ArrowRight className="size-3.5" />
                </span>
              )}
            </Link>
          </li>
        ))}
      </ol>
    </Card>
  );
}
