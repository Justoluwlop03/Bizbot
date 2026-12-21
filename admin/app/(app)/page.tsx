"use client";

import { AlertTriangle, ArrowRight, ArrowUpRight, BellRing, Coins, MessageSquareText, Plus, Sparkles } from "lucide-react";
import Link from "next/link";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import useSWR from "swr";
import GettingStarted, { useSetupSteps } from "@/components/GettingStarted";
import { Badge, Card, CountUp, Skeleton, cn } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { compactNaira, naira, STAGE_COLORS, timeAgo } from "@/lib/format";

type Dash = {
  date: string;
  rates: { karat: string; price_per_gram: number | null }[];
  rates_missing: string[];
  cards: { new_chats_today: number; new_customers_today: number; active_leads: number; pending_approvals: number; open_orders: number; revenue_week: number };
  last7: { date: string; revenue: number; chats: number }[];
  recent_chats: { id: number; name: string; stage: string; ai_paused: boolean; last_message_at: string | null }[];
};

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

const GOLD = "#d2b16f";

export default function Dashboard() {
  const { user, isOwner } = useAuth();
  const { data } = useSWR<Dash>("/api/dashboard", { refreshInterval: 15_000 });
  const steps = useSetupSteps(data ? data.rates_missing.length === 0 : undefined, isOwner);
  const settingUp = !steps || steps.some((s) => !s.done);

  const kpis = data
    ? [
        { label: "New chats today", value: data.cards.new_chats_today, href: "/conversations", note: `${data.cards.new_customers_today} new customers` },
        { label: "Active leads", value: data.cards.active_leads, href: "/conversations", note: "Interested or negotiating" },
        { label: "Pending approvals", value: data.cards.pending_approvals, href: "/approvals", note: data.cards.pending_approvals ? "Waiting for you" : "All clear", alert: data.cards.pending_approvals > 0 },
        { label: "Open orders", value: data.cards.open_orders, href: "/orders", note: "Not yet completed" },
      ]
    : null;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 border-b border-white/[0.06] pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <p className="mb-1.5 text-xs font-medium text-white/40">{new Date().toLocaleDateString("en-NG", { weekday: "long", day: "numeric", month: "long" })}</p>
          <h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">
            {greeting()}, {user?.name.split(" ")[0]}
          </h1>
        </div>
        <div className="flex gap-2">
          <Link href="/ai-settings#test" className="inline-flex h-9 items-center gap-2 rounded-lg border border-white/10 bg-ink-800 px-3.5 text-sm font-medium text-white/85 transition-colors hover:border-white/20 hover:bg-ink-700">
            <Sparkles className="size-4 text-white/50" /> Test the bot
          </Link>
          <Link href="/products/new" className="inline-flex h-9 items-center gap-2 rounded-lg bg-gold px-3.5 text-sm font-medium text-ink-950 transition-colors hover:bg-white">
            <Plus className="size-4" /> Add product
          </Link>
        </div>
      </div>

      <GettingStarted steps={steps} />

      {/* Missing rates */}
      {data && data.rates_missing.length > 0 && !settingUp && (
        <div className="flex flex-col gap-3 rounded-xl border border-rose-500/25 bg-rose-500/[0.06] px-4 py-3.5 sm:flex-row sm:items-center">
          <AlertTriangle className="size-[18px] shrink-0 text-rose-400" />
          <div className="flex-1 text-sm">
            <p className="font-medium text-white">Today's gold rates aren't set</p>
            <p className="text-white/50">Missing {data.rates_missing.join(", ")}. The bot won't quote calculated prices until they're updated.</p>
          </div>
          {isOwner && (
            <Link href="/rates" className="inline-flex h-8 items-center gap-1.5 self-start rounded-lg bg-gold px-3 text-[13px] font-medium text-ink-950 transition-colors hover:bg-white sm:self-auto">
              Update rates <ArrowRight className="size-3.5" />
            </Link>
          )}
        </div>
      )}

      {/* KPI strip */}
      <Card className="grid grid-cols-2 overflow-hidden lg:grid-cols-4">
        {kpis
          ? kpis.map((k, i) => (
              <Link
                key={k.label}
                href={k.href}
                className={cn(
                  "group relative p-4 transition-colors hover:bg-white/[0.02] sm:p-5",
                  i % 2 === 1 && "border-l border-white/[0.06]",
                  i >= 2 && "border-t border-white/[0.06] lg:border-t-0",
                  i === 2 && "lg:border-l",
                )}
              >
                <div className="flex items-center justify-between">
                  <p className="text-[13px] text-white/50">{k.label}</p>
                  <ArrowUpRight className="size-3.5 text-white/0 transition-colors group-hover:text-white/40" />
                </div>
                <p className="mt-2 text-2xl font-semibold tracking-tight text-white sm:text-[28px]">
                  <CountUp value={k.value} />
                </p>
                <p className={cn("mt-1 flex items-center gap-1.5 text-xs", k.alert ? "text-amber-300/90" : "text-white/35")}>
                  {k.alert && <span className="size-1.5 rounded-full bg-amber-400" />}
                  {k.note}
                </p>
              </Link>
            ))
          : Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className={cn("p-5", i > 0 && "border-l border-white/[0.06]")}>
                <Skeleton className="h-4 w-24" />
                <Skeleton className="mt-3 h-7 w-16" />
              </div>
            ))}
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Revenue */}
        <Card className="p-5 lg:col-span-2">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-[13px] text-white/50">Revenue · last 7 days</p>
              <p className="mt-1.5 text-2xl font-semibold tracking-tight text-white sm:text-[28px]">{data ? <CountUp value={data.cards.revenue_week} format={(n) => naira(n)} /> : "—"}</p>
            </div>
            <div className="flex items-center gap-4 text-xs text-white/40">
              <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 rounded-full" style={{ background: GOLD }} />Revenue</span>
              <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 rounded-full bg-white/30" />Chats</span>
            </div>
          </div>
          <div className="mt-5 h-56">
            {data ? (
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={data.last7} margin={{ left: 0, right: 0, top: 6, bottom: 0 }}>
                  <defs>
                    <linearGradient id="rev" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={GOLD} stopOpacity={0.18} />
                      <stop offset="100%" stopColor={GOLD} stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid vertical={false} stroke="rgba(255,255,255,0.05)" />
                  <XAxis dataKey="date" tickFormatter={(d) => new Date(d).toLocaleDateString("en-NG", { weekday: "short" })} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 11 }} axisLine={false} tickLine={false} dy={6} />
                  <YAxis hide />
                  <YAxis yAxisId="c" hide orientation="right" />
                  <Tooltip
                    cursor={{ stroke: "rgba(255,255,255,0.15)" }}
                    contentStyle={{ background: "#18181b", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, fontSize: 12, padding: "8px 10px" }}
                    labelStyle={{ color: "rgba(255,255,255,0.5)", marginBottom: 4 }}
                    itemStyle={{ color: "#fff", padding: 0 }}
                    labelFormatter={(d) => new Date(String(d)).toLocaleDateString("en-NG", { weekday: "long", day: "numeric", month: "short" })}
                    formatter={(v, name) => (name === "revenue" ? [naira(Number(v)), "Revenue"] : [String(v), "Chats"])}
                  />
                  <Area type="monotone" dataKey="chats" stroke="rgba(255,255,255,0.3)" strokeWidth={1.25} fill="transparent" yAxisId="c" animationDuration={600} dot={false} />
                  <Area type="monotone" dataKey="revenue" stroke={GOLD} strokeWidth={1.75} fill="url(#rev)" animationDuration={700} dot={false} activeDot={{ r: 3, strokeWidth: 0, fill: GOLD }} />
                </AreaChart>
              </ResponsiveContainer>
            ) : (
              <Skeleton className="h-full" />
            )}
          </div>
        </Card>

        {/* Today's rates */}
        <Card className="flex flex-col">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
            <p className="flex items-center gap-2 text-[13px] font-medium text-white/80">
              <Coins className="size-4 text-gold-300" /> Gold rates today
            </p>
            <Link href="/rates" className="text-xs text-white/40 transition-colors hover:text-white">
              {isOwner ? "Edit" : "View"}
            </Link>
          </div>
          <ul className="flex-1 divide-y divide-white/[0.05]">
            {(data?.rates ?? Array.from({ length: 4 }, (_, i) => ({ karat: `k${i}`, price_per_gram: null }))).map((r) => (
              <li key={r.karat} className="flex items-center justify-between px-5 py-3">
                {data ? (
                  <>
                    <span className="text-sm text-white/60">{r.karat}</span>
                    {r.price_per_gram ? (
                      <span className="text-sm font-medium tabular-nums text-white">
                        {naira(r.price_per_gram)}
                        <span className="ml-1 text-xs font-normal text-white/30">/g</span>
                      </span>
                    ) : (
                      <span className="text-sm text-rose-400/90">Not set</span>
                    )}
                  </>
                ) : (
                  <Skeleton className="h-5 w-full" />
                )}
              </li>
            ))}
          </ul>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Recent conversations */}
        <Card className="lg:col-span-2">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
            <p className="flex items-center gap-2 text-[13px] font-medium text-white/80">
              <MessageSquareText className="size-4 text-white/40" /> Latest conversations
            </p>
            <Link href="/conversations" className="text-xs text-white/40 transition-colors hover:text-white">
              Open inbox
            </Link>
          </div>
          {data && data.recent_chats.length === 0 && <p className="px-5 py-10 text-center text-sm text-white/40">No chats yet. Share your bot link to get started.</p>}
          {!data && (
            <div className="space-y-3 p-5">
              {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-8" />)}
            </div>
          )}
          <ul className="divide-y divide-white/[0.05]">
            {data?.recent_chats.map((c) => (
              <li key={c.id}>
                <Link href={`/conversations/${c.id}`} className="flex items-center gap-3 px-5 py-3 transition-colors hover:bg-white/[0.02]">
                  <div className="grid size-7 shrink-0 place-items-center rounded-full bg-ink-700 text-xs font-medium text-white/75 ring-1 ring-white/10">{c.name.slice(0, 1).toUpperCase()}</div>
                  <p className="min-w-0 flex-1 truncate text-sm text-white/90">{c.name}</p>
                  {c.ai_paused && <Badge className="bg-amber-400/10 text-amber-300 ring-amber-400/20">You're replying</Badge>}
                  <Badge className={STAGE_COLORS[c.stage]}>{c.stage}</Badge>
                  <span className="hidden w-16 text-right text-xs tabular-nums text-white/35 sm:block">{timeAgo(c.last_message_at)}</span>
                </Link>
              </li>
            ))}
          </ul>
        </Card>

        {/* Shortcuts */}
        <Card>
          <div className="border-b border-white/[0.06] px-5 py-3.5">
            <p className="text-[13px] font-medium text-white/80">Shortcuts</p>
          </div>
          <ul className="p-2">
            {[
              isOwner && { href: "/rates", label: "Update today's rates", icon: Coins },
              { href: "/products/new", label: "Add a product", icon: Plus },
              isOwner && { href: "/approvals", label: "Review approvals", icon: BellRing, count: data?.cards.pending_approvals },
              { href: "/ai-settings#test", label: "Test the bot", icon: Sparkles },
            ]
              .filter(Boolean)
              .map((a) => {
                const act = a as { href: string; label: string; icon: typeof Coins; count?: number };
                return (
                  <li key={act.href}>
                    <Link href={act.href} className="group flex h-10 items-center gap-3 rounded-md px-3 text-sm text-white/70 transition-colors hover:bg-white/[0.04] hover:text-white">
                      <act.icon className="size-4 text-white/35 group-hover:text-white/70" />
                      <span className="flex-1">{act.label}</span>
                      {act.count ? <span className="rounded px-1.5 text-[11px] tabular-nums text-white/70 ring-1 ring-inset ring-white/15">{act.count}</span> : null}
                      <ArrowRight className="size-3.5 text-white/0 transition-colors group-hover:text-white/40" />
                    </Link>
                  </li>
                );
              })}
          </ul>
        </Card>
      </div>

      <p className="text-center text-xs text-white/25">Revenue counts paid orders · {data ? compactNaira(data.cards.revenue_week) : "—"} this week</p>
    </div>
  );
}
