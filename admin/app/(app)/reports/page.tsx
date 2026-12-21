"use client";

import { motion } from "framer-motion";
import { HelpCircle, Plus, Target, TrendingUp, Trophy, Users } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Bar, BarChart, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import useSWR from "swr";
import { Badge, Card, CountUp, PageHeader, Segmented, Skeleton } from "@/components/ui";
import { compactNaira, naira, titleCase } from "@/lib/format";

type Report = {
  leads: number; buyers: number; converted: number; conversion_rate: number; revenue_total: number; orders_paid: number;
  revenue: { period: string; revenue: number }[]; best_products: { name: string; quantity: number; revenue: number }[];
  categories: { category: string; revenue: number }[]; questions: { question: string; count: number; has_faq: boolean }[]; stages: Record<string, number>;
};

const PIE = ["#f8de8e", "#e5b23a", "#cf9726", "#a9761c", "#82581a", "#fff3cf", "#b98cf0"];
const TT = { background: "rgba(21,18,26,0.95)", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 14, fontSize: 12 };

export default function ReportsPage() {
  const [days, setDays] = useState<"7" | "30" | "90" | "365">("30");
  const [period, setPeriod] = useState<"day" | "week" | "month">("day");
  const { data } = useSWR<Report>(`/api/reports?days=${days}&period=${period}`);

  const kpis = data
    ? [
        { label: "Leads", value: data.leads, icon: Users, fmt: (n: number) => Math.round(n).toString() },
        { label: "Conversion rate", value: data.conversion_rate, icon: Target, fmt: (n: number) => `${n.toFixed(1)}%` },
        { label: "Revenue", value: data.revenue_total, icon: TrendingUp, fmt: (n: number) => naira(n) },
        { label: "Paid orders", value: data.orders_paid, icon: Trophy, fmt: (n: number) => Math.round(n).toString() },
      ]
    : [];

  return (
    <div>
      <PageHeader eyebrow="Insights" title="Reports" actions={<Segmented value={days} onChange={setDays} options={[{ value: "7", label: "7d" }, { value: "30", label: "30d" }, { value: "90", label: "90d" }, { value: "365", label: "1y" }]} />} />
      <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        {data
          ? kpis.map((k, i) => (
              <Card key={k.label} delay={i * 0.05} className="relative overflow-hidden p-5">
                <k.icon className="mb-3 size-5 text-gold-300" />
                <p className="text-2xl font-semibold text-white sm:text-3xl"><CountUp value={k.value} format={k.fmt} /></p>
                <p className="text-xs text-white/45">{k.label}</p>
              </Card>
            ))
          : Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-32" />)}
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-2" delay={0.1}>
          <div className="mb-4 flex items-center justify-between">
            <p className="text-sm text-white/60">Revenue</p>
            <Segmented value={period} onChange={setPeriod} options={[{ value: "day", label: "Day" }, { value: "week", label: "Week" }, { value: "month", label: "Month" }]} />
          </div>
          <div className="h-64">
            {data ? (
              data.revenue.length ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.revenue}>
                    <defs>
                      <linearGradient id="bar" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#f8de8e" /><stop offset="100%" stopColor="#a9761c" /></linearGradient>
                    </defs>
                    <XAxis dataKey="period" tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 10 }} axisLine={false} tickLine={false} />
                    <YAxis tickFormatter={(v) => compactNaira(v)} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 10 }} axisLine={false} tickLine={false} width={56} />
                    <Tooltip cursor={{ fill: "rgba(255,255,255,0.03)" }} contentStyle={TT} formatter={(v) => [naira(Number(v)), "Revenue"]} />
                    <Bar dataKey="revenue" fill="url(#bar)" radius={[8, 8, 2, 2]} animationDuration={900} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <p className="grid h-full place-items-center text-sm text-white/35">No paid orders in this period.</p>
              )
            ) : (
              <Skeleton className="h-full" />
            )}
          </div>
        </Card>

        <Card className="p-5" delay={0.15}>
          <p className="mb-2 text-sm text-white/60">Revenue by category</p>
          <div className="h-56">
            {data?.categories.length ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={data.categories} dataKey="revenue" nameKey="category" innerRadius={55} outerRadius={85} paddingAngle={3} stroke="none" animationDuration={900}>
                    {data.categories.map((_, i) => <Cell key={i} fill={PIE[i % PIE.length]} />)}
                  </Pie>
                  <Tooltip contentStyle={TT} formatter={(v, n) => [naira(Number(v)), titleCase(String(n))]} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="grid h-full place-items-center text-sm text-white/35">No sales yet.</p>
            )}
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {data?.categories.map((c, i) => (
              <span key={c.category} className="flex items-center gap-1.5 text-xs capitalize text-white/55"><span className="size-2 rounded-full" style={{ background: PIE[i % PIE.length] }} />{c.category}</span>
            ))}
          </div>
        </Card>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card className="p-5" delay={0.2}>
          <p className="mb-4 text-sm text-white/60">Best-selling products</p>
          {data?.best_products.length === 0 && <p className="py-6 text-center text-sm text-white/35">No sales yet.</p>}
          <div className="space-y-3">
            {data?.best_products.map((p, i) => {
              const max = data.best_products[0].revenue || 1;
              return (
                <div key={p.name}>
                  <div className="mb-1 flex justify-between text-sm"><span className="text-white/85">{i + 1}. {p.name}</span><span className="text-white/50">{p.quantity} sold · {naira(p.revenue)}</span></div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.06]"><motion.div className="h-full rounded-full bg-gold" initial={{ width: 0 }} animate={{ width: `${(p.revenue / max) * 100}%` }} transition={{ duration: 0.9, delay: 0.2 + i * 0.06, ease: [0.22, 1, 0.36, 1] }} /></div>
                </div>
              );
            })}
          </div>
        </Card>

        <Card className="p-5" delay={0.25}>
          <div className="mb-4 flex items-center justify-between">
            <p className="flex items-center gap-1.5 text-sm text-white/60"><HelpCircle className="size-4" /> Most-asked questions</p>
            <Link href="/knowledge" className="text-xs text-white/50 hover:text-white/80">Add FAQs →</Link>
          </div>
          {data?.questions.length === 0 && <p className="py-6 text-center text-sm text-white/35">Questions customers ask will show up here.</p>}
          <ul className="space-y-2">
            {data?.questions.map((q, i) => (
              <motion.li key={q.question} initial={{ opacity: 0, x: 8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.3 + i * 0.04 }} className="flex items-center gap-3 rounded-xl bg-white/[0.03] px-3 py-2.5">
                <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-white/5 text-xs text-white/60">{q.count}×</span>
                <span className="flex-1 text-sm text-white/80">{q.question}</span>
                {q.has_faq ? <Badge className="bg-emerald-400/10 text-emerald-300 ring-emerald-400/20">Answered</Badge> : <Link href="/knowledge"><Badge className="bg-white/[0.06] text-white ring-white/15"><Plus className="size-3" /> FAQ idea</Badge></Link>}
              </motion.li>
            ))}
          </ul>
        </Card>
      </div>

      {data && (
        <Card className="mt-6 p-5" delay={0.3}>
          <p className="mb-4 text-sm text-white/60">Customer pipeline</p>
          <div className="flex flex-wrap gap-2">
            {Object.entries(data.stages).map(([stage, n], i) => (
              <motion.div key={stage} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: 0.35 + i * 0.04 }} className="min-w-28 flex-1 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3 text-center">
                <p className="text-2xl font-semibold text-white">{n}</p>
                <p className="text-xs capitalize text-white/45">{stage}</p>
              </motion.div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
