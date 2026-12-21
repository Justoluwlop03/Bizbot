"use client";

import { AnimatePresence, motion, Reorder } from "framer-motion";
import { BookOpenText, GripVertical, MessageCircleQuestion, Pencil, Plus, ShieldAlert, Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Button, Card, cn, EmptyState, Field, Input, Modal, PageHeader, Segmented, Select, Skeleton, Switch, Textarea } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { timeAgo } from "@/lib/format";

type Entry = { id: number; section: string; title: string; content: string; enabled: boolean; updated_at: string | null };
type Faq = { id: number; question: string; answer: string; enabled: boolean; position: number; updated_at: string | null };
type KB = { sections: Record<string, string>; entries: Entry[]; faqs: Faq[] };

export default function KnowledgePage() {
  const { isOwner } = useAuth();
  const { data, mutate } = useSWR<KB>("/api/knowledge");
  const [tab, setTab] = useState<"info" | "faq">("info");
  const [editEntry, setEditEntry] = useState<Partial<Entry> | null>(null);
  const [editFaq, setEditFaq] = useState<Partial<Faq> | null>(null);
  // Local order only while dragging; otherwise the server order is shown.
  const [dragOrder, setFaqs] = useState<Faq[] | null>(null);
  const faqs = dragOrder ?? data?.faqs ?? [];
  const [saving, setSaving] = useState(false);

  async function run(fn: () => Promise<unknown>, msg: string) {
    setSaving(true);
    try {
      await fn();
      toast.success(msg);
      await mutate();
      return true;
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
      return false;
    } finally {
      setSaving(false);
    }
  }

  const saveEntry = async () => {
    if (!editEntry) return;
    const body = { section: editEntry.section, title: editEntry.title, content: editEntry.content ?? "", enabled: editEntry.enabled ?? true };
    const ok = await run(() => (editEntry.id ? api(`/api/knowledge/entries/${editEntry.id}`, { method: "PUT", json: body }) : api("/api/knowledge/entries", { json: body })), "Saved — the AI reads this before every reply");
    if (ok) setEditEntry(null);
  };

  const saveFaq = async () => {
    if (!editFaq) return;
    const body = { question: editFaq.question, answer: editFaq.answer, enabled: editFaq.enabled ?? true };
    const ok = await run(() => (editFaq.id ? api(`/api/knowledge/faqs/${editFaq.id}`, { method: "PUT", json: body }) : api("/api/knowledge/faqs", { json: body })), "FAQ saved");
    if (ok) setEditFaq(null);
  };

  const toggleEntry = (e: Entry, enabled: boolean) => run(() => api(`/api/knowledge/entries/${e.id}`, { method: "PUT", json: { ...e, enabled } }), enabled ? "Turned on" : "Turned off");
  const toggleFaq = (f: Faq, enabled: boolean) => run(() => api(`/api/knowledge/faqs/${f.id}`, { method: "PUT", json: { question: f.question, answer: f.answer, enabled } }), enabled ? "Turned on" : "Turned off");

  const grouped = data ? Object.entries(data.sections).map(([key, label]) => ({ key, label, items: data.entries.filter((e) => e.section === key) })) : [];

  return (
    <div>
      <PageHeader
        eyebrow="Teach the AI"
        title="Knowledge base"
        subtitle="The assistant reads every enabled entry before it replies. Write it the way you'd brief a new salesperson."
        actions={
          isOwner && (
            <Button icon={<Plus className="size-4" />} onClick={() => (tab === "info" ? setEditEntry({ section: "about", enabled: true }) : setEditFaq({ enabled: true }))}>
              {tab === "info" ? "Add entry" : "Add FAQ"}
            </Button>
          )
        }
      />
      <Segmented className="mb-6" value={tab} onChange={setTab} options={[{ value: "info", label: "Business info & policies" }, { value: "faq", label: `FAQs${data ? ` (${data.faqs.length})` : ""}` }]} />
      {!isOwner && <p className="mb-4 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-2.5 text-sm text-white/50">View only — the owner manages what the AI is taught.</p>}

      <AnimatePresence mode="wait">
        {tab === "info" ? (
          <motion.div key="info" initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 12 }} className="space-y-6">
            {!data && <Skeleton className="h-64" />}
            {grouped.map((g, gi) => (
              <motion.section key={g.key} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: gi * 0.04 }}>
                <div className="mb-2 flex items-center gap-2">
                  {g.key === "never_say" ? <ShieldAlert className="size-4 text-rose-300" /> : <BookOpenText className="size-4 text-white/45" />}
                  <h2 className={cn("text-sm font-medium", g.key === "never_say" ? "text-rose-200" : "text-white/70")}>{g.label}</h2>
                  {isOwner && (
                    <button onClick={() => setEditEntry({ section: g.key, enabled: true })} className="ml-auto text-xs text-white/45 hover:text-white/80">+ Add</button>
                  )}
                </div>
                {g.items.length === 0 ? (
                  <div className="rounded-2xl border border-dashed border-white/[0.08] px-4 py-5 text-sm text-white/30">Nothing yet — the AI will say it needs to check with the team.</div>
                ) : (
                  <div className="grid gap-3 md:grid-cols-2">
                    {g.items.map((e) => (
                      <Card key={e.id} hover className={cn("p-4", !e.enabled && "opacity-50", g.key === "never_say" && "border-rose-400/20")}>
                        <div className="flex items-start gap-3">
                          <div className="min-w-0 flex-1">
                            <p className="font-medium text-white">{e.title}</p>
                            <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-sm text-white/55">{e.content}</p>
                            <p className="mt-2 text-[11px] text-white/30">Updated {timeAgo(e.updated_at)}</p>
                          </div>
                          {isOwner && (
                            <div className="flex flex-col items-end gap-2">
                              <Switch size="sm" checked={e.enabled} onChange={(v) => toggleEntry(e, v)} />
                              <button onClick={() => setEditEntry(e)} className="rounded-lg p-1.5 text-white/40 hover:bg-white/10 hover:text-white" aria-label="Edit"><Pencil className="size-3.5" /></button>
                            </div>
                          )}
                        </div>
                      </Card>
                    ))}
                  </div>
                )}
              </motion.section>
            ))}
          </motion.div>
        ) : (
          <motion.div key="faq" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -12 }}>
            {data && faqs.length === 0 ? (
              <EmptyState icon={<MessageCircleQuestion className="size-6" />} title="No FAQs yet" text="Add the questions customers ask most. Check Reports → most-asked questions for ideas." />
            ) : (
              <Reorder.Group
                axis="y"
                values={faqs}
                onReorder={setFaqs}
                className="space-y-2.5"
              >
                {faqs.map((f) => (
                  <Reorder.Item
                    key={f.id}
                    value={f}
                    dragListener={isOwner}
                    onDragEnd={async () => { await run(() => api("/api/knowledge/faqs-order", { method: "PUT", json: { ids: faqs.map((x) => x.id) } }), "Order saved"); setFaqs(null); }}
                    whileDrag={{ scale: 1.02, boxShadow: "0 20px 40px rgba(0,0,0,0.45)" }}
                    className={cn("glass flex items-start gap-3 rounded-2xl p-4", !f.enabled && "opacity-50")}
                  >
                    {isOwner && <GripVertical className="mt-0.5 size-4 shrink-0 cursor-grab text-white/25 active:cursor-grabbing" />}
                    <div className="min-w-0 flex-1">
                      <p className="font-medium text-white">{f.question}</p>
                      <p className="mt-1 whitespace-pre-wrap text-sm text-white/55">{f.answer}</p>
                    </div>
                    {isOwner && (
                      <div className="flex items-center gap-1">
                        <Switch size="sm" checked={f.enabled} onChange={(v) => toggleFaq(f, v)} />
                        <button onClick={() => setEditFaq(f)} className="rounded-lg p-1.5 text-white/40 hover:bg-white/10 hover:text-white" aria-label="Edit"><Pencil className="size-3.5" /></button>
                      </div>
                    )}
                  </Reorder.Item>
                ))}
              </Reorder.Group>
            )}
          </motion.div>
        )}
      </AnimatePresence>

      <Modal
        open={!!editEntry}
        onClose={() => setEditEntry(null)}
        title={editEntry?.id ? "Edit entry" : "New entry"}
        wide
        footer={
          <>
            {editEntry?.id && (
              <Button variant="danger" className="mr-auto" icon={<Trash2 className="size-4" />} onClick={async () => { if (await run(() => api(`/api/knowledge/entries/${editEntry.id}`, { method: "DELETE" }), "Deleted")) setEditEntry(null); }}>Delete</Button>
            )}
            <Button variant="ghost" onClick={() => setEditEntry(null)}>Cancel</Button>
            <Button loading={saving} onClick={saveEntry} disabled={!editEntry?.title}>Save</Button>
          </>
        }
      >
        {editEntry && data && (
          <div className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Section">
                <Select value={editEntry.section} onChange={(e) => setEditEntry({ ...editEntry, section: e.target.value })}>
                  {Object.entries(data.sections).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </Select>
              </Field>
              <Field label="Title"><Input value={editEntry.title ?? ""} onChange={(e) => setEditEntry({ ...editEntry, title: e.target.value })} /></Field>
            </div>
            <Field label="Content" hint={editEntry.section === "never_say" ? "One rule the AI must never break." : "Plain, specific facts. The AI quotes this to customers."}>
              <Textarea className="min-h-48" value={editEntry.content ?? ""} onChange={(e) => setEditEntry({ ...editEntry, content: e.target.value })} />
            </Field>
            <Switch checked={editEntry.enabled ?? true} onChange={(v) => setEditEntry({ ...editEntry, enabled: v })} label="Enabled" />
          </div>
        )}
      </Modal>

      <Modal
        open={!!editFaq}
        onClose={() => setEditFaq(null)}
        title={editFaq?.id ? "Edit FAQ" : "New FAQ"}
        footer={
          <>
            {editFaq?.id && (
              <Button variant="danger" className="mr-auto" icon={<Trash2 className="size-4" />} onClick={async () => { if (await run(() => api(`/api/knowledge/faqs/${editFaq.id}`, { method: "DELETE" }), "Deleted")) setEditFaq(null); }}>Delete</Button>
            )}
            <Button variant="ghost" onClick={() => setEditFaq(null)}>Cancel</Button>
            <Button loading={saving} onClick={saveFaq} disabled={!editFaq?.question || !editFaq?.answer}>Save</Button>
          </>
        }
      >
        {editFaq && (
          <div className="space-y-4">
            <Field label="Question"><Input value={editFaq.question ?? ""} onChange={(e) => setEditFaq({ ...editFaq, question: e.target.value })} placeholder="Is your gold original?" /></Field>
            <Field label="Answer"><Textarea value={editFaq.answer ?? ""} onChange={(e) => setEditFaq({ ...editFaq, answer: e.target.value })} /></Field>
            <Switch checked={editFaq.enabled ?? true} onChange={(v) => setEditFaq({ ...editFaq, enabled: v })} label="Enabled" />
          </div>
        )}
      </Modal>
    </div>
  );
}
