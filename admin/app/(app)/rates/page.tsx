"use client";

import { AnimatePresence, motion } from "framer-motion";
import { AlertTriangle, CheckCircle2, Coins, TrendingDown, TrendingUp } from "lucide-react";
import { useMemo, useState } from "react";
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, Button, Card, cn, Modal, PageHeader, Segmented, Skeleton, Switch } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { fmtDate, naira } from "@/lib/format";

type RateRow = { karat: string; price_per_gram: number | null; buyback_per_gram: number | null; previous: number | null; previous_buyback: number | null; set_by: string | null; updated_at: string | null; change?: number; change_pct?: number };
type Today = { date: string; previous_date: string | null; all_set: boolean; missing: string[]; rates: RateRow[]; warn_pct: number };
type History = { karats: string[]; rows: Record<string, number | string>[] };
type Warning = { karat: string; previous: number; new: number; change_pct: number };

const LINE_COLORS = ["#d2b16f", "#7dd3fc", "#a3e635", "#f0abfc", "#fca5a5", "#e4e4e7"];

export default function RatesPage() {
  const { isOwner } = useAuth();
  const { data, mutate } = useSWR<Today>("/api/rates/today");
  const [days, setDays] = useState<"14" | "30" | "90">("30");
  const { data: hist, mutate: mutateHist } = useSWR<History>(`/api/rates/history?days=${days}`);
  // Inputs show the user's edits on top of server values (today's, else yesterday's), so nothing is copied in an effect.
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [buybackEdits, setBuybackEdits] = useState<Record<string, string>>({});
  const [showBuybackPref, setShowBuyback] = useState<boolean | null>(null);
  const [saving, setSaving] = useState(false);
  const [warnings, setWarnings] = useState<Warning[] | null>(null);
  const [selectedKarat, setSelectedKarat] = useState<string | null>(null);

  const values = useMemo(() => {
    const v: Record<string, string> = {};
    for (const r of data?.rates ?? []) v[r.karat] = edits[r.karat] ?? String(r.price_per_gram ?? r.previous ?? "");
    return v;
  }, [data, edits]);
  const buyback = useMemo(() => {
    const b: Record<string, string> = {};
    for (const r of data?.rates ?? []) b[r.karat] = buybackEdits[r.karat] ?? String(r.buyback_per_gram ?? r.previous_buyback ?? "");
    return b;
  }, [data, buybackEdits]);
  const showBuyback = showBuybackPref ?? !!data?.rates.some((r) => r.buyback_per_gram || r.previous_buyback);
  const setValues = (v: Record<string, string>) => setEdits(v);
  const setBuyback = (v: Record<string, string>) => setBuybackEdits(v);

  const changes = useMemo(() => {
    const out: Record<string, { diff: number; pct: number } | null> = {};
    for (const r of data?.rates ?? []) {
      const v = Number(values[r.karat]);
      out[r.karat] = r.previous && v ? { diff: v - r.previous, pct: ((v - r.previous) / r.previous) * 100 } : null;
    }
    return out;
  }, [values, data]);

  async function save(confirm = false) {
    if (!data) return;
    const rates = data.rates
      .filter((r) => Number(values[r.karat]) > 0)
      .map((r) => ({ karat: r.karat, price_per_gram: Number(values[r.karat]), buyback_per_gram: showBuyback && Number(buyback[r.karat]) > 0 ? Number(buyback[r.karat]) : null }));
    if (!rates.length) return toast.error("Enter at least one rate");
    setSaving(true);
    try {
      const res = await api<{ needs_confirmation: boolean; warnings: Warning[] }>("/api/rates", { json: { rates, confirm_big_changes: confirm } });
      if (res.needs_confirmation) {
        setWarnings(res.warnings);
        return;
      }
      setWarnings(null);
      toast.success("Today's rates saved — the bot is using them now ✨");
      await mutate();
      setEdits({});
      setBuybackEdits({});
      mutateHist();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  const chartKarats = selectedKarat ? [selectedKarat] : hist?.karats ?? [];
  const chartRows = useMemo(() => [...(hist?.rows ?? [])].reverse(), [hist]);

  return (
    <div>
      <PageHeader eyebrow="Daily" title="Gold rates" subtitle="Price per gram for each karat. Calculated products update instantly in the bot and on the website." />

      <div className="grid gap-6 lg:grid-cols-5">
        <Card className="p-5 sm:p-6 lg:col-span-3">
          <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-lg font-semibold text-white">{data ? fmtDate(data.date, { weekday: "long", day: "numeric", month: "long" }) : "Today"}</p>
              <p className="text-xs text-white/40">{data?.previous_date ? `Pre-filled from ${fmtDate(data.previous_date)}` : "First time? Enter today's rates."}</p>
            </div>
            <AnimatePresence mode="wait">
              {data &&
                (data.all_set ? (
                  <motion.div key="ok" initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }}>
                    <Badge className="bg-emerald-400/10 text-emerald-300 ring-emerald-400/30">
                      <CheckCircle2 className="size-3.5" /> All set for today
                    </Badge>
                  </motion.div>
                ) : (
                  <motion.div key="no" initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }}>
                    <Badge className="bg-rose-500/15 text-rose-200 ring-rose-400/40">
                      <AlertTriangle className="size-3.5" /> Not saved yet today
                    </Badge>
                  </motion.div>
                ))}
            </AnimatePresence>
          </div>

          <div className="space-y-3">
            {!data && Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-20" />)}
            {data?.rates.map((r, i) => {
              const ch = changes[r.karat];
              const big = ch && Math.abs(ch.pct) > data.warn_pct;
              const saved = r.price_per_gram !== null && Number(values[r.karat]) === r.price_per_gram;
              return (
                <motion.div key={r.karat} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.03, duration: 0.2 }} className={cn("rounded-xl border p-4 transition-colors", big ? "border-amber-400/40 bg-amber-400/[0.05]" : "border-white/[0.07] bg-ink-900")}>
                  <div className="flex flex-wrap items-center gap-4">
                    <div className="grid size-11 shrink-0 place-items-center rounded-lg border border-white/10 bg-ink-800 text-sm font-semibold text-gold-300">{r.karat}</div>
                    <div className="min-w-[180px] flex-1">
                      <div className="relative">
                        <span className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-white/40">₦</span>
                        <input
                          type="number"
                          inputMode="numeric"
                          disabled={!isOwner}
                          value={values[r.karat] ?? ""}
                          onChange={(e) => setValues({ ...values, [r.karat]: e.target.value })}
                          className="h-11 w-full rounded-lg border border-white/10 bg-ink-950 pl-8 pr-16 text-lg font-semibold tabular-nums text-white outline-none transition-[border-color,box-shadow] hover:border-white/15 focus:border-white/25 focus:ring-2 focus:ring-white/[0.06] disabled:opacity-70"
                          placeholder="0"
                        />
                        <span className="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-xs text-white/35">/ gram</span>
                      </div>
                    </div>
                    <div className="w-32 text-right">
                      <AnimatePresence mode="popLayout">
                        {ch ? (
                          <motion.div key={Math.round(ch.diff)} initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: 6 }} className={cn("text-sm font-medium", ch.diff > 0 ? "text-emerald-300" : ch.diff < 0 ? "text-rose-300" : "text-white/40")}>
                            <span className="inline-flex items-center gap-1">
                              {ch.diff > 0 ? <TrendingUp className="size-3.5" /> : ch.diff < 0 ? <TrendingDown className="size-3.5" /> : null}
                              {ch.diff > 0 ? "+" : ""}
                              {naira(ch.diff)}
                            </span>
                            <p className="text-xs opacity-80">
                              {ch.pct > 0 ? "+" : ""}
                              {ch.pct.toFixed(2)}%
                            </p>
                          </motion.div>
                        ) : (
                          <p className="text-xs text-white/30">No previous rate</p>
                        )}
                      </AnimatePresence>
                    </div>
                  </div>
                  <AnimatePresence>
                    {showBuyback && (
                      <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }} className="overflow-hidden">
                        <div className="mt-3 flex items-center gap-3 pl-16">
                          <span className="text-xs text-white/45">Buy-back / exchange</span>
                          <div className="relative flex-1">
                            <span className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-sm text-white/40">₦</span>
                            <input type="number" disabled={!isOwner} value={buyback[r.karat] ?? ""} onChange={(e) => setBuyback({ ...buyback, [r.karat]: e.target.value })} className="h-9 w-full rounded-lg border border-white/10 bg-ink-950 pl-7 pr-3 text-sm tabular-nums text-white outline-none focus:border-white/25" placeholder="optional" />
                          </div>
                        </div>
                      </motion.div>
                    )}
                  </AnimatePresence>
                  {saved && r.set_by && <p className="mt-2 pl-16 text-[11px] text-white/30">Saved by {r.set_by}</p>}
                </motion.div>
              );
            })}
          </div>

          {isOwner ? (
            <div className="mt-5 flex flex-col-reverse gap-4 sm:flex-row sm:items-center sm:justify-between">
              <Switch checked={showBuyback} onChange={setShowBuyback} label="We buy / exchange old gold" size="sm" />
              <Button size="lg" className="w-full sm:w-auto sm:min-w-48" loading={saving} onClick={() => save(false)} icon={<Coins className="size-5" />}>
                Save today's rates
              </Button>
            </div>
          ) : (
            <p className="mt-5 text-center text-sm text-white/40">Only the owner can change gold rates.</p>
          )}
        </Card>

        <Card className="p-5 sm:p-6 lg:col-span-2" delay={0.1}>
          <div className="mb-4 flex items-center justify-between gap-2">
            <p className="text-sm text-white/60">Trend</p>
            <Segmented value={days} onChange={setDays} options={[{ value: "14", label: "14d" }, { value: "30", label: "30d" }, { value: "90", label: "90d" }]} />
          </div>
          <div className="mb-3 flex flex-wrap gap-1.5">
            <button onClick={() => setSelectedKarat(null)} className={cn("rounded-full px-3 py-1 text-xs transition", !selectedKarat ? "bg-gold text-ink-950" : "bg-white/5 text-white/60 hover:bg-white/10")}>All</button>
            {hist?.karats.map((k) => (
              <button key={k} onClick={() => setSelectedKarat(k)} className={cn("rounded-full px-3 py-1 text-xs transition", selectedKarat === k ? "bg-gold text-ink-950" : "bg-white/5 text-white/60 hover:bg-white/10")}>{k}</button>
            ))}
          </div>
          <div className="h-64">
            {hist && hist.rows.length === 0 ? (
              <div className="grid h-full place-items-center rounded-lg border border-dashed border-white/[0.08] px-6 text-center text-sm text-white/35">
                The trend appears here once you've saved rates on a few days.
              </div>
            ) : hist ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartRows} margin={{ top: 5, right: 5, left: -10, bottom: 0 }}>
                  <CartesianGrid stroke="rgba(255,255,255,0.04)" vertical={false} />
                  <XAxis dataKey="date" tickFormatter={(d) => fmtDate(d, { day: "numeric", month: "short" })} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 10 }} axisLine={false} tickLine={false} minTickGap={20} />
                  <YAxis domain={["auto", "auto"]} tickFormatter={(v) => `${Math.round(v / 1000)}k`} tick={{ fill: "rgba(255,255,255,0.35)", fontSize: 10 }} axisLine={false} tickLine={false} width={44} />
                  <Tooltip contentStyle={{ background: "#18181b", border: "1px solid rgba(255,255,255,0.1)", borderRadius: 8, fontSize: 12 }} labelFormatter={(d) => fmtDate(String(d))} formatter={(v, n) => [naira(Number(v)), String(n)]} />
                  {chartKarats.map((k) => (
                    <Line key={k} type="monotone" dataKey={k} stroke={LINE_COLORS[(hist.karats.indexOf(k)) % LINE_COLORS.length]} strokeWidth={1.75} dot={false} activeDot={{ r: 3, strokeWidth: 0 }} animationDuration={600} connectNulls />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <Skeleton className="h-full" />
            )}
          </div>
        </Card>
      </div>

      <Card className="mt-6 overflow-hidden" delay={0.15}>
        <div className="border-b border-white/[0.06] px-5 py-3.5 text-sm text-white/60">Price history</div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-white/35">
                <th className="px-5 py-3 font-medium">Date</th>
                {hist?.karats.map((k) => <th key={k} className="px-5 py-3 text-right font-medium">{k}</th>)}
                <th className="px-5 py-3 font-medium">Set by</th>
              </tr>
            </thead>
            <tbody>
              {hist?.rows.map((r, i) => (
                <motion.tr key={String(r.date)} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: Math.min(i * 0.02, 0.4) }} className="border-t border-white/[0.04] hover:bg-white/[0.02]">
                  <td className="px-5 py-3 text-white/80">{fmtDate(String(r.date), { weekday: "short", day: "numeric", month: "short" })}</td>
                  {hist.karats.map((k) => <td key={k} className="px-5 py-3 text-right tabular-nums text-white">{r[k] ? naira(Number(r[k])) : <span className="text-white/25">—</span>}</td>)}
                  <td className="px-5 py-3 text-xs text-white/40">{String(r.set_by ?? "")}</td>
                </motion.tr>
              ))}
            </tbody>
          </table>
          {hist && hist.rows.length === 0 && <p className="border-t border-white/[0.04] px-5 py-8 text-center text-sm text-white/35">No rates saved yet. Each day you save appears here.</p>}
        </div>
      </Card>

      <Modal
        open={!!warnings}
        onClose={() => setWarnings(null)}
        title="Big price change — please double-check"
        footer={
          <>
            <Button variant="ghost" onClick={() => setWarnings(null)}>Let me fix it</Button>
            <Button loading={saving} onClick={() => save(true)}>Yes, these are correct</Button>
          </>
        }
      >
        <p className="mb-4 text-sm text-white/60">These rates moved more than {data?.warn_pct}% since the last saved day. This often means a typing mistake.</p>
        <div className="space-y-2">
          {warnings?.map((w) => (
            <motion.div key={w.karat} initial={{ x: -10, opacity: 0 }} animate={{ x: 0, opacity: 1 }} className="flex items-center justify-between rounded-xl border border-amber-400/30 bg-amber-400/10 px-4 py-3">
              <span className="font-semibold text-white">{w.karat}</span>
              <span className="text-sm text-white/60">{naira(w.previous)} → <b className="text-white">{naira(w.new)}</b></span>
              <span className={cn("text-sm font-semibold", w.change_pct > 0 ? "text-emerald-300" : "text-rose-300")}>{w.change_pct > 0 ? "+" : ""}{w.change_pct}%</span>
            </motion.div>
          ))}
        </div>
      </Modal>
    </div>
  );
}
