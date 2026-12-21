"use client";

import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, Bot, CalendarClock, Hand, NotebookPen, Plus, Send, ShoppingBag, UserRound, X } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { MessageBubble } from "@/components/Chat";
import { Badge, Button, Card, cn, Drawer, Field, Input, Select, Skeleton, Switch, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { fmtDateTime, naira, ORDER_COLORS, STAGE_COLORS, titleCase } from "@/lib/format";
import type { Customer, FollowUp, Msg, Order, Settings } from "@/lib/types";

type Conv = { customer: Customer; messages: Msg[]; orders: Order[]; followups: FollowUp[] };
const STAGES = ["new", "browsing", "interested", "negotiating", "ordered", "paid", "completed", "lost"];

export default function ConversationPage() {
  const { id } = useParams<{ id: string }>();
  const [messages, setMessages] = useState<Msg[]>([]);
  const lastId = useRef(0);
  const { data, mutate } = useSWR<Conv>(`/api/conversations/${id}`, { refreshInterval: 0 });
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const scroller = useRef<HTMLDivElement>(null);

  // Initial load.
  useEffect(() => {
    if (data && lastId.current === 0) {
      setMessages(data.messages);
      lastId.current = data.messages.at(-1)?.id ?? 0;
    }
  }, [data]);

  // Live: fetch only new messages every 3s.
  useEffect(() => {
    const t = setInterval(async () => {
      try {
        const d = await api<Conv>(`/api/conversations/${id}?after_id=${lastId.current}`);
        if (d.messages.length) {
          setMessages((m) => [...m, ...d.messages.filter((x) => !m.some((y) => y.id === x.id))]);
          lastId.current = d.messages.at(-1)!.id;
        }
        mutate({ ...d, messages: [] }, { revalidate: false });
      } catch {
        /* keep polling */
      }
    }, 3000);
    return () => clearInterval(t);
  }, [id, mutate]);

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight, behavior: messages.length > 30 ? "auto" : "smooth" });
  }, [messages.length]);

  const c = data?.customer;

  async function takeover(paused: boolean) {
    try {
      const updated = await api<Customer>(`/api/conversations/${id}/takeover?paused=${paused}`, { method: "POST" });
      mutate((d) => d && { ...d, customer: updated }, { revalidate: false });
      toast.success(paused ? "You're in control — the AI is paused for this customer" : "Handed back to the AI 🤖");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    }
  }

  async function send(e: React.FormEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    setSending(true);
    try {
      const m = await api<Msg>(`/api/conversations/${id}/messages`, { json: { text } });
      setMessages((x) => [...x, m]);
      lastId.current = Math.max(lastId.current, m.id);
      setText("");
      if (!c?.ai_paused) mutate();
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Not sent");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
      <Card className="flex h-[calc(100dvh-10rem)] min-h-[520px] flex-col overflow-hidden p-0 lg:h-[calc(100dvh-5rem)]">
        <div className="flex items-center gap-3 border-b border-white/[0.06] px-4 py-3">
          <Link href="/conversations" className="rounded-lg p-1.5 text-white/50 hover:bg-white/10 hover:text-white" aria-label="Back"><ArrowLeft className="size-4" /></Link>
          {c ? (
            <>
              <div className="grid size-10 place-items-center rounded-full bg-ink-700 ring-1 ring-white/10 font-semibold text-white">{(c.name || "?").slice(0, 1).toUpperCase()}</div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium text-white">{c.display_name}</p>
                <div className="flex items-center gap-1.5">
                  <Badge className={STAGE_COLORS[c.stage]}>{c.stage}</Badge>
                  <AnimatePresence mode="wait">
                    <motion.span key={String(c.ai_paused)} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -4 }} className={cn("text-[11px]", c.ai_paused ? "text-orange-300" : "text-emerald-300")}>
                      {c.ai_paused ? "● You're replying" : "● AI replying"}
                    </motion.span>
                  </AnimatePresence>
                </div>
              </div>
              <Button size="sm" variant={c.ai_paused ? "success" : "outline"} onClick={() => takeover(!c.ai_paused)} icon={c.ai_paused ? <Bot className="size-3.5" /> : <Hand className="size-3.5" />}>
                {c.ai_paused ? "Hand back" : "Take over"}
              </Button>
              <Button size="sm" variant="ghost" className="xl:hidden" onClick={() => setProfileOpen(true)} aria-label="Profile"><UserRound className="size-4" /></Button>
            </>
          ) : (
            <Skeleton className="h-10 flex-1" />
          )}
        </div>
        <div ref={scroller} className="flex-1 space-y-3 overflow-y-auto px-3 py-5 sm:px-5">
          {messages.map((m, i) => <MessageBubble key={m.id} m={m} index={i - messages.length + 6} />)}
          {data && messages.length === 0 && <p className="py-10 text-center text-sm text-white/35">No messages yet.</p>}
        </div>
        {c?.opted_out ? (
          <div className="border-t border-white/[0.06] p-4 text-center text-sm text-white/40">This customer opted out. They won't be messaged unless they send /start.</div>
        ) : (
          <form onSubmit={send} className="border-t border-white/[0.06] p-3">
            {!c?.ai_paused && <p className="mb-2 px-1 text-[11px] text-white/35">Sending a message will pause the AI for this customer.</p>}
            <div className="flex items-end gap-2">
              <Textarea value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(e); } }} placeholder="Reply as the business…" className="max-h-40 min-h-11 flex-1 py-2.5" rows={1} />
              <Button type="submit" loading={sending} disabled={!text.trim()} icon={!sending ? <Send className="size-4" /> : undefined} aria-label="Send"><span className="sr-only">Send</span></Button>
            </div>
          </form>
        )}
      </Card>

      <div className="hidden xl:block">{data && <ProfilePanel key={JSON.stringify(data.customer)} data={data} onChange={() => mutate()} />}</div>
      <Drawer open={profileOpen} onClose={() => setProfileOpen(false)} title="Customer profile">
        {data && <ProfilePanel key={JSON.stringify(data.customer)} data={data} onChange={() => mutate()} bare />}
      </Drawer>
    </div>
  );
}

function ProfilePanel({ data, onChange, bare }: { data: Conv; onChange: () => void; bare?: boolean }) {
  const c = data.customer;
  const { data: settings } = useSWR<Settings>("/api/settings");
  const [form, setForm] = useState(c);
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);

  async function save(patch: Partial<Customer>) {
    setSaving(true);
    try {
      await api(`/api/customers/${c.id}`, { method: "PATCH", json: patch });
      toast.success("Profile updated");
      onChange();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setSaving(false);
    }
  }

  async function cancelFollowUp(fid: number) {
    await api(`/api/followups/${fid}/cancel`, { method: "POST" });
    toast("Follow-up cancelled");
    onChange();
  }

  const notes = c.notes ?? [];
  const Wrap = bare ? "div" : Card;

  return (
    <div className="space-y-4 xl:sticky xl:top-8">
      <Wrap className={bare ? "" : "p-5"}>
        <p className="mb-3 text-xs uppercase tracking-wider text-white/40">Profile</p>
        <div className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label="Name"><Input value={form.name ?? ""} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
            <Field label="Phone"><Input value={form.phone ?? ""} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
            <Field label="Stage">
              <Select value={form.stage} onChange={(e) => setForm({ ...form, stage: e.target.value })}>{STAGES.map((s) => <option key={s}>{s}</option>)}</Select>
            </Field>
            <Field label="Karat">
              <Select value={form.preferred_karat ?? ""} onChange={(e) => setForm({ ...form, preferred_karat: e.target.value || null })}>
                <option value="">—</option>
                {settings?.karats.map((k) => <option key={k}>{k}</option>)}
              </Select>
            </Field>
            <Field label="Budget"><Input type="number" prefix="₦" value={form.budget ?? ""} onChange={(e) => setForm({ ...form, budget: e.target.value ? Number(e.target.value) : null })} /></Field>
            <Field label="Birthday"><Input type="date" value={form.birthday ?? ""} onChange={(e) => setForm({ ...form, birthday: e.target.value || null })} /></Field>
          </div>
          <Field label="Anniversary"><Input type="date" value={form.anniversary ?? ""} onChange={(e) => setForm({ ...form, anniversary: e.target.value || null })} /></Field>
          <p className="text-xs text-white/35">Telegram: {c.username ? `@${c.username}` : c.telegram_id}</p>
          <div className="flex items-center justify-between">
            <Switch size="sm" checked={form.opted_out} onChange={(v) => setForm({ ...form, opted_out: v })} label="Opted out" />
            <Button size="sm" loading={saving} onClick={() => save({ name: form.name, phone: form.phone, stage: form.stage, preferred_karat: form.preferred_karat, budget: form.budget, birthday: form.birthday, anniversary: form.anniversary, opted_out: form.opted_out })}>Save</Button>
          </div>
        </div>
      </Wrap>

      <Wrap className={bare ? "mt-6" : "p-5"}>
        <p className="mb-3 flex items-center gap-1.5 text-xs uppercase tracking-wider text-white/40"><NotebookPen className="size-3.5" /> AI-saved notes</p>
        <ul className="space-y-1.5">
          <AnimatePresence initial={false}>
            {notes.map((n, i) => (
              <motion.li key={n.at + n.text} layout initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 8, height: 0 }} className="group flex items-start gap-2 rounded-lg bg-white/[0.03] px-3 py-2 text-sm text-white/75">
                <span className="flex-1">{n.text}<span className="ml-1.5 text-[10px] text-white/25">{n.by}</span></span>
                <button onClick={() => save({ notes: notes.filter((_, j) => j !== i) })} className="text-white/30 opacity-0 transition hover:text-rose-300 group-hover:opacity-100" aria-label="Delete note"><X className="size-3.5" /></button>
              </motion.li>
            ))}
          </AnimatePresence>
          {notes.length === 0 && <li className="text-sm text-white/30">No notes yet.</li>}
        </ul>
        <form onSubmit={(e) => { e.preventDefault(); if (note.trim()) { save({ notes: [...notes, { text: note, at: "", by: "" }] }); setNote(""); } }} className="mt-3 flex gap-2">
          <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Add a note…" className="h-9" />
          <Button size="sm" variant="outline" type="submit" aria-label="Add note"><Plus className="size-3.5" /></Button>
        </form>
      </Wrap>

      <Wrap className={bare ? "mt-6" : "p-5"}>
        <p className="mb-3 flex items-center gap-1.5 text-xs uppercase tracking-wider text-white/40"><ShoppingBag className="size-3.5" /> Orders</p>
        {data.orders.length === 0 && <p className="text-sm text-white/30">No orders.</p>}
        <div className="space-y-2">
          {data.orders.map((o) => (
            <Link key={o.id} href={`/orders?open=${o.id}`} className="flex items-center justify-between rounded-xl border border-white/[0.06] px-3 py-2.5 transition hover:border-white/15">
              <span className="text-sm text-white">#{o.id} · {naira(o.total)}</span>
              <Badge className={ORDER_COLORS[o.status]}>{titleCase(o.status)}</Badge>
            </Link>
          ))}
        </div>
      </Wrap>

      <Wrap className={bare ? "mt-6" : "p-5"}>
        <p className="mb-3 flex items-center gap-1.5 text-xs uppercase tracking-wider text-white/40"><CalendarClock className="size-3.5" /> Follow-ups</p>
        {data.followups.length === 0 && <p className="text-sm text-white/30">None scheduled.</p>}
        <div className="space-y-2">
          {data.followups.map((f) => (
            <div key={f.id} className="rounded-xl border border-white/[0.06] px-3 py-2.5 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-white/80">{titleCase(f.reason)}</span>
                {f.sent ? <Badge className="bg-emerald-400/10 text-emerald-300 ring-emerald-400/20">Sent</Badge> : f.cancelled ? <Badge>Cancelled</Badge> : <button onClick={() => cancelFollowUp(f.id)} className="text-xs text-rose-300/80 hover:text-rose-200">Cancel</button>}
              </div>
              <p className="text-[11px] text-white/35">{fmtDateTime(f.send_at)}</p>
            </div>
          ))}
        </div>
      </Wrap>
    </div>
  );
}
