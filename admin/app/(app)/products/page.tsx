"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Archive, Check, Download, FileText, Gem, ImageOff, PackageCheck, PackageX, Plus, Search, Trash2, Upload, Wrench, X } from "lucide-react";
import Link from "next/link";
import { useDeferredValue, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { Badge, Button, cn, EmptyState, Input, Modal, PageHeader, Select, Skeleton, Switch } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { naira } from "@/lib/format";
import type { Product } from "@/lib/types";

type ListResp = { items: Product[]; categories: string[]; karats: string[] };

const MODE_LABEL: Record<string, string> = { calculated: "Calculated", fixed: "Fixed tag", on_request: "On request" };

export default function ProductsPage() {
  const [q, setQ] = useState("");
  const dq = useDeferredValue(q);
  const [category, setCategory] = useState("");
  const [karat, setKarat] = useState("");
  const [stock, setStock] = useState("");
  const [archived, setArchived] = useState(false);
  const [selected, setSelected] = useState<number[]>([]);
  const [wmOpen, setWmOpen] = useState(false);
  const [delOpen, setDelOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const { isOwner } = useAuth();
  const [wm, setWm] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const params = new URLSearchParams({ q: dq, category, karat, stock, archived: String(archived) });
  const { data, mutate, isLoading } = useSWR<ListResp>(`/api/products?${params}`);

  async function toggleStock(p: Product, v: boolean) {
    mutate((d) => d && { ...d, items: d.items.map((x) => (x.id === p.id ? { ...x, in_stock: v } : x)) }, { revalidate: false });
    try {
      await api("/api/products/bulk", { json: { ids: [p.id], in_stock: v } });
      toast.success(`${p.name} marked ${v ? "in stock" : "sold out"}`);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    }
    mutate();
  }

  async function bulk(body: Record<string, unknown>, msg: string) {
    try {
      await api("/api/products/bulk", { json: { ids: selected, ...body } });
      toast.success(msg);
      setSelected([]);
      mutate();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    }
  }

  async function bulkDelete() {
    setDeleting(true);
    try {
      const r = await api<{ deleted: number }>("/api/products/bulk-delete", { json: { ids: selected } });
      toast.success(`${r.deleted} product${r.deleted === 1 ? "" : "s"} deleted`);
      setSelected([]);
      setDelOpen(false);
      mutate();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not delete");
    } finally {
      setDeleting(false);
    }
  }

  async function importCsv(file: File) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await api<{ created: number; updated: number; errors: string[] }>("/api/products/import", { method: "POST", body: fd });
      toast.success(`Imported: ${r.created} new, ${r.updated} updated`);
      r.errors.slice(0, 3).forEach((e) => toast.error(e));
      mutate();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Import failed");
    }
  }

  const toggleSel = (id: number) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));

  return (
    <div>
      <PageHeader
        eyebrow="Catalogue"
        title="Products"
        subtitle="Your price tags. Everything here is what the bot can sell — changes apply instantly."
        actions={
          <>
            <input ref={fileRef} type="file" accept=".csv" hidden onChange={(e) => e.target.files?.[0] && importCsv(e.target.files[0])} />
            <Button variant="outline" icon={<Upload className="size-4" />} onClick={() => fileRef.current?.click()}>Import</Button>
            <a href="/api/products/export.csv" title="Spreadsheet of all products (for editing and re-importing)">
              <Button variant="outline" icon={<Download className="size-4" />}>Export CSV</Button>
            </a>
            <a href="/api/products/catalogue.pdf" title="Customer catalogue grouped by category, priced at today's rates">
              <Button variant="outline" icon={<FileText className="size-4" />}>Catalogue PDF</Button>
            </a>
            <Link href="/products/new">
              <Button icon={<Plus className="size-4" />}>Add product</Button>
            </Link>
          </>
        }
      />

      <div className="glass mb-5 flex flex-col gap-3 rounded-2xl p-3 md:flex-row md:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute left-3.5 top-1/2 size-4 -translate-y-1/2 text-white/30" />
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, stones, description…" className="pl-10" />
        </div>
        <div className="grid grid-cols-3 gap-2 md:flex">
          <Select value={category} onChange={(e) => setCategory(e.target.value)} className="md:w-36">
            <option value="">All categories</option>
            {data?.categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select value={karat} onChange={(e) => setKarat(e.target.value)} className="md:w-28">
            <option value="">All karats</option>
            {data?.karats.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select value={stock} onChange={(e) => setStock(e.target.value)} className="md:w-32">
            <option value="">Any stock</option>
            <option value="in">In stock</option>
            <option value="out">Sold out</option>
          </Select>
        </div>
        <Switch checked={archived} onChange={setArchived} label="Archived" size="sm" />
      </div>

      {isLoading && !data ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-80" />)}
        </div>
      ) : data?.items.length === 0 ? (
        <EmptyState icon={<Gem className="size-6" />} title={archived ? "No archived products" : "No products found"} text="Add your first piece with photos, a price tag and notes that help the AI sell it." action={<Link href="/products/new"><Button icon={<Plus className="size-4" />}>Add product</Button></Link>} />
      ) : (
        <motion.div layout className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          <AnimatePresence mode="popLayout">
            {data?.items.map((p, i) => {
              const sel = selected.includes(p.id);
              const photo = p.photos[0]?.url;
              return (
                <motion.div
                  key={p.id}
                  layout
                  initial={{ opacity: 0, y: 16, scale: 0.98 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, scale: 0.95 }}
                  transition={{ duration: 0.4, delay: Math.min(i * 0.03, 0.3), ease: [0.22, 1, 0.36, 1] }}
                  whileHover={{ y: -4 }}
                  className={cn("glass group relative overflow-hidden rounded-2xl transition-shadow", sel ? "gold-ring" : "hover:gold-ring")}
                >
                  <Link href={`/products/${p.id}`} className="block">
                    <div className="relative aspect-[4/3] overflow-hidden bg-ink-800">
                      {photo ? (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img src={photo} alt={p.name} loading="lazy" className="size-full object-cover transition-transform duration-700 group-hover:scale-105" />
                      ) : (
                        <div className="grid size-full place-items-center text-white/20"><ImageOff className="size-8" /></div>
                      )}
                      <div className="absolute inset-0 bg-gradient-to-t from-ink-950/90 via-ink-950/10 to-transparent" />
                      <div className="absolute left-3 top-3 flex gap-1.5">
                        <Badge className="bg-ink-950/70 text-white/80 ring-white/15">{p.karat}</Badge>
                        <Badge className="bg-ink-950/70 text-white/70 ring-white/10">{MODE_LABEL[p.pricing_mode]}</Badge>
                        {p.price.sale_active && <Badge className="bg-rose-500/80 text-white ring-rose-300/40">Sale</Badge>}
                      </div>
                      {p.photos.length > 1 && <span className="absolute right-3 top-3 rounded-full bg-ink-950/70 px-2 py-0.5 text-[10px] text-white/70">{p.photos.length} photos</span>}
                      <div className="absolute inset-x-4 bottom-3">
                        <p className="truncate text-[15px] font-semibold text-white">{p.name}</p>
                        <p className="text-xs capitalize text-white/50">{p.category}{p.weight_g ? ` · ${p.weight_g}g` : ""}{p.size ? ` · ${p.size}` : ""}</p>
                      </div>
                    </div>
                  </Link>
                  <div className="flex items-center justify-between gap-3 px-4 py-3.5">
                    <div>
                      {p.price.available ? (
                        <p className="text-lg font-semibold text-white">
                          {naira(p.price.total)}
                          {p.price.sale_active && <span className="ml-2 text-xs font-normal text-white/35 line-through">{naira(p.price.regular_price)}</span>}
                        </p>
                      ) : (
                        <p className={cn("text-sm font-medium", p.price.reason === "rate_missing" ? "text-rose-300" : "text-white/70")}>
                          {p.price.reason === "price_on_request" ? "Price on request" : p.price.reason === "rate_missing" ? "Rate not set today" : "Incomplete price"}
                        </p>
                      )}
                      <p className="text-[11px] text-white/35">Stock: {p.stock_qty}</p>
                    </div>
                    <div className="flex items-center gap-2" onClick={(e) => e.stopPropagation()}>
                      <Switch checked={p.in_stock} onChange={(v) => toggleStock(p, v)} size="sm" />
                    </div>
                  </div>
                  <button onClick={() => toggleSel(p.id)} aria-label="Select" className={cn("absolute right-3 top-11 grid size-7 place-items-center rounded-lg border transition-all", sel ? "border-gold-300 bg-gold text-ink-950" : "border-white/20 bg-ink-950/50 text-transparent opacity-0 group-hover:opacity-100")}>
                    <Check className="size-4" />
                  </button>
                </motion.div>
              );
            })}
          </AnimatePresence>
        </motion.div>
      )}

      {/* Bulk bar */}
      <AnimatePresence>
        {selected.length > 0 && (
          <motion.div initial={{ y: 100, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 100, opacity: 0 }} transition={{ type: "spring", stiffness: 320, damping: 30 }} className="fixed inset-x-3 bottom-24 z-50 mx-auto flex max-w-2xl flex-wrap items-center gap-2 rounded-2xl border border-white/15 bg-ink-800/95 p-2.5 shadow-2xl lg:bottom-6 lg:left-64">
            <span className="px-2 text-sm text-white"><b>{selected.length}</b> selected</span>
            <div className="flex flex-1 flex-wrap justify-end gap-1.5">
              <Button size="sm" variant="success" icon={<PackageCheck className="size-3.5" />} onClick={() => bulk({ in_stock: true }, "Marked in stock")}>In stock</Button>
              <Button size="sm" variant="outline" icon={<PackageX className="size-3.5" />} onClick={() => bulk({ in_stock: false }, "Marked sold out")}>Sold out</Button>
              <Button size="sm" variant="outline" icon={<Wrench className="size-3.5" />} onClick={() => setWmOpen(true)}>Workmanship</Button>
              <Button size="sm" variant="danger" icon={<Archive className="size-3.5" />} onClick={() => bulk({ archived: !archived }, archived ? "Restored" : "Archived")}>{archived ? "Restore" : "Archive"}</Button>
              {isOwner && <Button size="sm" variant="danger" icon={<Trash2 className="size-3.5" />} onClick={() => setDelOpen(true)}>Delete</Button>}
              <Button size="sm" variant="ghost" onClick={() => setSelected([])} aria-label="Clear"><X className="size-4" /></Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      <Modal open={delOpen} onClose={() => setDelOpen(false)} title={`Delete ${selected.length} product${selected.length === 1 ? "" : "s"}?`} footer={<><Button variant="ghost" onClick={() => setDelOpen(false)}>Cancel</Button><Button variant="danger" loading={deleting} onClick={bulkDelete} icon={<Trash2 className="size-3.5" />}>Delete for good</Button></>}>
        <p className="text-sm text-white/70">These products and their photos will be removed permanently and the bot will stop offering them. Past orders keep the item names and prices.</p>
        <p className="mt-2 text-sm text-white/50">To hide them for now instead, use <b>Archive</b>.</p>
      </Modal>

      <Modal open={wmOpen} onClose={() => setWmOpen(false)} title={`Set workmanship fee for ${selected.length} products`} footer={<><Button variant="ghost" onClick={() => setWmOpen(false)}>Cancel</Button><Button onClick={() => { bulk({ workmanship_fee: Number(wm) }, "Workmanship fee updated"); setWmOpen(false); }} disabled={!wm}>Apply</Button></>}>
        <Input type="number" prefix="₦" value={wm} onChange={(e) => setWm(e.target.value)} placeholder="e.g. 25000" autoFocus />
      </Modal>
    </div>
  );
}
