"use client";

import { AnimatePresence, motion, Reorder } from "framer-motion";
import { Archive, ArchiveRestore, Bot, Calculator, Copy, GripVertical, ImagePlus, Lock, Sparkles, Star, Tag, Trash2, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { naira } from "@/lib/format";
import type { Photo, PriceQuote, Product, Settings } from "@/lib/types";
import { Badge, Button, Card, cn, Field, Input, Modal, Select, Switch, Textarea } from "./ui";

type FormState = {
  name: string; category: string; karat: string; weight_g: string; size: string; stones: string;
  pricing_mode: "calculated" | "fixed" | "on_request"; workmanship_fee: string; fixed_price: string; sale_price: string;
  sale_start: string; sale_end: string; floor_price: string; stock_qty: string; in_stock: boolean;
  public_description: string; ai_notes: string; tags: string[];
};

const empty: FormState = {
  name: "", category: "ring", karat: "21k", weight_g: "", size: "", stones: "", pricing_mode: "calculated", workmanship_fee: "0",
  fixed_price: "", sale_price: "", sale_start: "", sale_end: "", floor_price: "", stock_qty: "1", in_stock: true,
  public_description: "", ai_notes: "", tags: [],
};

function fromProduct(p: Product): FormState {
  const s = (v: number | string | null | undefined) => (v === null || v === undefined ? "" : String(v));
  return {
    name: p.name, category: p.category, karat: p.karat, weight_g: s(p.weight_g), size: s(p.size), stones: s(p.stones),
    pricing_mode: p.pricing_mode, workmanship_fee: s(p.workmanship_fee), fixed_price: s(p.fixed_price), sale_price: s(p.sale_price),
    sale_start: s(p.sale_start), sale_end: s(p.sale_end), floor_price: s(p.floor_price), stock_qty: s(p.stock_qty), in_stock: p.in_stock,
    public_description: p.public_description, ai_notes: p.ai_notes, tags: p.tags || [],
  };
}

function toPayload(f: FormState) {
  const n = (v: string) => (v.trim() === "" ? null : Number(v));
  return {
    name: f.name, category: f.category, karat: f.karat, weight_g: n(f.weight_g), size: f.size || null, stones: f.stones || null,
    pricing_mode: f.pricing_mode, workmanship_fee: n(f.workmanship_fee) ?? 0, fixed_price: n(f.fixed_price), sale_price: n(f.sale_price),
    sale_start: f.sale_start || null, sale_end: f.sale_end || null, floor_price: n(f.floor_price), stock_qty: n(f.stock_qty) ?? 0,
    in_stock: f.in_stock, public_description: f.public_description, ai_notes: f.ai_notes, tags: f.tags,
  };
}

const MODES = [
  { value: "calculated", title: "Calculated", desc: "Weight × today's rate + workmanship", icon: Calculator },
  { value: "fixed", title: "Fixed price tag", desc: "You type the exact price", icon: Tag },
  { value: "on_request", title: "Price on request", desc: "AI never quotes — asks you", icon: Lock },
] as const;

const TAG_SUGGESTIONS = ["wedding", "gift", "gift for wife", "men", "women", "everyday", "cuban link", "engagement", "luxury", "traditional"];

export default function ProductForm({ product, onSaved }: { product?: Product; onSaved?: (p: Product) => void }) {
  const router = useRouter();
  const { isOwner } = useAuth();
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const { data: settings } = useSWR<Settings>("/api/settings");
  const [f, setF] = useState<FormState>(product ? fromProduct(product) : empty);
  const [photos, setPhotos] = useState<Photo[]>(product?.photos ?? []);
  const [preview, setPreview] = useState<PriceQuote | null>(product?.price ?? null);
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [tagInput, setTagInput] = useState("");
  const [botPreview, setBotPreview] = useState<{ open: boolean; text: string; loading: boolean }>({ open: false, text: "", loading: false });
  const fileRef = useRef<HTMLInputElement>(null);
  const set = <K extends keyof FormState>(k: K, v: FormState[K]) => setF((s) => ({ ...s, [k]: v }));

  // Live price preview — debounced so typing stays smooth.
  useEffect(() => {
    const t = setTimeout(async () => {
      if (!f.name) return setPreview(null);
      try {
        setPreview(await api<PriceQuote>("/api/products/price-preview", { json: { ...toPayload(f), name: f.name || "x", id: product?.id ?? null } }));
      } catch {
        setPreview(null);
      }
    }, 350);
    return () => clearTimeout(t);
  }, [f, product?.id]);

  async function save() {
    setSaving(true);
    try {
      const body = toPayload(f);
      const saved = product
        ? await api<Product>(`/api/products/${product.id}`, { method: "PUT", json: body })
        : await api<Product>("/api/products", { json: body });
      toast.success(product ? "Saved — the bot is using it now" : "Product created. Now add photos ✨");
      if (!product) router.replace(`/products/${saved.id}`);
      else onSaved?.(saved);
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  async function upload(files: FileList) {
    if (!product) return;
    const fd = new FormData();
    Array.from(files).forEach((file) => fd.append("files", file));
    setUploading(true);
    try {
      const p = await api<Product>(`/api/products/${product.id}/photos`, { method: "POST", body: fd });
      setPhotos(p.photos);
      toast.success("Photos uploaded");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Upload failed");
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  }

  async function persistOrder(list: Photo[]) {
    if (!product) return;
    try {
      await api(`/api/products/${product.id}/photos/order`, { method: "PUT", json: { photo_ids: list.map((p) => p.id) } });
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Reorder failed");
    }
  }

  async function removePhoto(id: number) {
    if (!product) return;
    const p = await api<Product>(`/api/products/${product.id}/photos/${id}`, { method: "DELETE" });
    setPhotos(p.photos);
  }

  async function duplicate() {
    if (!product) return;
    const p = await api<Product>(`/api/products/${product.id}/duplicate`, { method: "POST" });
    toast.success("Duplicated");
    router.push(`/products/${p.id}`);
  }

  async function archive() {
    if (!product) return;
    const p = await api<Product>(`/api/products/${product.id}/archive?archived=${!product.archived}`, { method: "POST" });
    toast.success(p.archived ? "Archived — hidden from the bot" : "Restored");
    onSaved?.(p);
  }

  async function remove() {
    if (!product) return;
    setDeleting(true);
    try {
      await api(`/api/products/${product.id}`, { method: "DELETE" });
      toast.success(`${product.name} deleted`);
      setDeleteOpen(false);
      router.replace("/products");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Could not delete");
    } finally {
      setDeleting(false);
    }
  }

  async function runBotPreview() {
    if (!product) return;
    setBotPreview({ open: true, text: "", loading: true });
    try {
      const r = await api<{ text: string }>(`/api/products/${product.id}/bot-preview`, { method: "POST" });
      setBotPreview({ open: true, text: r.text, loading: false });
    } catch (e) {
      setBotPreview({ open: true, text: e instanceof ApiError ? e.message : "Preview failed", loading: false });
    }
  }

  function addTag(t: string) {
    const v = t.trim().toLowerCase();
    if (v && !f.tags.includes(v)) set("tags", [...f.tags, v]);
    setTagInput("");
  }

  const maxPhotos = settings?.max_photos ?? 6;

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_380px]">
      <div className="space-y-6">
        <Card className="p-5 sm:p-6">
          <h3 className="mb-4 text-[15px] font-semibold text-white">Details</h3>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Name" className="sm:col-span-2">
              <Input value={f.name} onChange={(e) => set("name", e.target.value)} placeholder="e.g. Classic Cuban Link Chain" />
            </Field>
            <Field label="Category">
              <Select value={f.category} onChange={(e) => set("category", e.target.value)}>
                {(settings?.categories ?? [f.category]).map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
            </Field>
            <Field label="Karat">
              <Select value={f.karat} onChange={(e) => set("karat", e.target.value)}>
                {(settings?.karats ?? [f.karat]).map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
            </Field>
            <Field label="Weight">
              <Input type="number" step="0.01" suffix="grams" value={f.weight_g} onChange={(e) => set("weight_g", e.target.value)} placeholder="4.2" />
            </Field>
            <Field label="Size or length">
              <Input value={f.size} onChange={(e) => set("size", e.target.value)} placeholder="e.g. 50cm, size 7" />
            </Field>
            <Field label="Stone details" className="sm:col-span-2">
              <Input value={f.stones} onChange={(e) => set("stones", e.target.value)} placeholder="e.g. 0.5ct lab diamond" />
            </Field>
          </div>
        </Card>

        <Card className="p-5 sm:p-6" delay={0.05}>
          <h3 className="mb-4 text-[15px] font-semibold text-white">Pricing</h3>
          <div className="grid gap-2 sm:grid-cols-3">
            {MODES.map((m) => {
              const active = f.pricing_mode === m.value;
              return (
                <button key={m.value} type="button" onClick={() => set("pricing_mode", m.value)} className={cn("relative rounded-lg border p-3.5 text-left transition-colors", active ? "border-white/30" : "border-white/[0.07] hover:border-white/15")}>
                  {active && <motion.span layoutId="mode-bg" className="absolute inset-0 rounded-lg bg-white/[0.05]" transition={{ type: "spring", stiffness: 500, damping: 40 }} />}
                  <m.icon className={cn("relative mb-2 size-5", active ? "text-white" : "text-white/40")} />
                  <p className="relative text-sm font-medium text-white">{m.title}</p>
                  <p className="relative text-xs text-white/45">{m.desc}</p>
                </button>
              );
            })}
          </div>
          <AnimatePresence mode="wait">
            <motion.div key={f.pricing_mode} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: 0.2 }} className="mt-5 grid gap-4 sm:grid-cols-2">
              {f.pricing_mode === "calculated" && (
                <Field label="Workmanship fee" hint="Added on top of weight × rate">
                  <Input type="number" prefix="₦" value={f.workmanship_fee} onChange={(e) => set("workmanship_fee", e.target.value)} />
                </Field>
              )}
              {f.pricing_mode === "fixed" && (
                <Field label="Selling price">
                  <Input type="number" prefix="₦" value={f.fixed_price} onChange={(e) => set("fixed_price", e.target.value)} />
                </Field>
              )}
              {f.pricing_mode !== "on_request" && (
                <Field label="Lowest acceptable price" hint="Private — the AI never reveals it">
                  <Input type="number" prefix="₦" value={f.floor_price} onChange={(e) => set("floor_price", e.target.value)} />
                </Field>
              )}
              {f.pricing_mode === "on_request" && <p className="text-sm text-white/50 sm:col-span-2">The AI will collect the customer's needs and send you an approval to quote. It never names a price.</p>}
            </motion.div>
          </AnimatePresence>
          {f.pricing_mode !== "on_request" && (
            <div className="mt-5 rounded-2xl border border-dashed border-white/10 p-4">
              <p className="mb-3 text-xs font-medium uppercase tracking-wider text-white/40">Sale (optional)</p>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Sale price"><Input type="number" prefix="₦" value={f.sale_price} onChange={(e) => set("sale_price", e.target.value)} /></Field>
                <Field label="Starts"><Input type="date" value={f.sale_start} onChange={(e) => set("sale_start", e.target.value)} /></Field>
                <Field label="Ends"><Input type="date" value={f.sale_end} onChange={(e) => set("sale_end", e.target.value)} /></Field>
              </div>
            </div>
          )}
        </Card>

        <Card className="p-5 sm:p-6" delay={0.1}>
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-[15px] font-semibold text-white">Photos</h3>
            <span className="text-xs text-white/40">{photos.length}/{maxPhotos} · drag to reorder · first is main</span>
          </div>
          {!product ? (
            <p className="rounded-xl border border-dashed border-white/10 p-6 text-center text-sm text-white/45">Save the product first, then add up to {maxPhotos} photos.</p>
          ) : (
            <>
              <Reorder.Group axis="x" values={photos} onReorder={setPhotos} className="flex gap-3 overflow-x-auto pb-2">
                {photos.map((ph, i) => (
                  <Reorder.Item key={ph.id} value={ph} onDragEnd={() => persistOrder(photos)} whileDrag={{ scale: 1.06, zIndex: 10, boxShadow: "0 20px 40px rgba(0,0,0,0.5)" }} className="group relative size-28 shrink-0 cursor-grab overflow-hidden rounded-xl border border-white/10 active:cursor-grabbing sm:size-32">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={ph.url} alt="" draggable={false} className="size-full object-cover" />
                    {i === 0 && <span className="absolute left-1.5 top-1.5 flex items-center gap-1 rounded-full bg-gold px-2 py-0.5 text-[10px] font-semibold text-ink-950"><Star className="size-2.5" /> Main</span>}
                    <GripVertical className="absolute bottom-1.5 left-1.5 size-4 text-white/70 opacity-0 transition group-hover:opacity-100" />
                    <button onClick={() => removePhoto(ph.id)} className="absolute right-1.5 top-1.5 grid size-6 place-items-center rounded-full bg-ink-950/80 text-white/80 opacity-0 transition hover:bg-rose-500 group-hover:opacity-100" aria-label="Delete photo">
                      <Trash2 className="size-3" />
                    </button>
                  </Reorder.Item>
                ))}
                {photos.length < maxPhotos && (
                  <motion.button type="button" whileTap={{ scale: 0.98 }} onClick={() => fileRef.current?.click()} className="grid size-28 shrink-0 place-items-center rounded-xl border-2 border-dashed border-white/15 text-white/80/70 transition hover:border-gold-300/60 hover:bg-gold-400/5 sm:size-32">
                    {uploading ? <span className="size-6 animate-spin rounded-full border-2 border-gold-300 border-t-transparent" /> : <div className="flex flex-col items-center gap-1 text-xs"><ImagePlus className="size-6" />Add photos</div>}
                  </motion.button>
                )}
              </Reorder.Group>
              <input ref={fileRef} type="file" accept="image/*" multiple hidden onChange={(e) => e.target.files && upload(e.target.files)} />
            </>
          )}
        </Card>

        <Card className="p-5 sm:p-6" delay={0.15}>
          <h3 className="mb-4 text-[15px] font-semibold text-white">Teach the AI about this piece</h3>
          <div className="space-y-4">
            <Field label="Customer description" hint="What the bot may say publicly.">
              <Textarea value={f.public_description} onChange={(e) => set("public_description", e.target.value)} placeholder="Solid 21k Cuban link chain with a secure box clasp…" />
            </Field>
            <Field label="Private AI notes" hint="Tell the AI anything that helps it sell this item. Customers never see this.">
              <Textarea value={f.ai_notes} onChange={(e) => set("ai_notes", e.target.value)} className="border-white/10" placeholder="Selling points, who it suits, styling tips, care, what to upsell with…" />
            </Field>
            <Field label="Tags">
              <div className="flex min-h-11 flex-wrap items-center gap-1.5 rounded-lg border border-white/10 bg-ink-950 px-2 py-1.5 focus-within:border-white/25">
                <AnimatePresence>
                  {f.tags.map((t) => (
                    <motion.span key={t} layout initial={{ scale: 0.6, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} exit={{ scale: 0.6, opacity: 0 }} className="flex items-center gap-1 rounded-full bg-white/[0.06] px-2.5 py-1 text-xs text-white">
                      {t}
                      <button type="button" onClick={() => set("tags", f.tags.filter((x) => x !== t))} aria-label={`Remove ${t}`}><X className="size-3" /></button>
                    </motion.span>
                  ))}
                </AnimatePresence>
                <input value={tagInput} onChange={(e) => setTagInput(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addTag(tagInput); } }} onBlur={() => tagInput && addTag(tagInput)} placeholder="Type and press Enter" className="min-w-32 flex-1 bg-transparent px-1 text-sm text-white outline-none placeholder:text-white/30" />
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {TAG_SUGGESTIONS.filter((t) => !f.tags.includes(t)).map((t) => (
                  <button key={t} type="button" onClick={() => addTag(t)} className="rounded-full border border-white/10 px-2.5 py-0.5 text-[11px] text-white/45 transition hover:border-white/20 hover:text-white/80">+ {t}</button>
                ))}
              </div>
            </Field>
          </div>
        </Card>
      </div>

      {/* Sticky preview column */}
      <div className="space-y-4 lg:sticky lg:top-8 lg:self-start">
        <Card className="overflow-hidden p-0" delay={0.1}>
          <div className="relative border-b border-white/[0.06] bg-ink-800/60 p-5">
            <div className="mb-3 flex items-center gap-2 text-xs font-medium text-white/50">
              <Sparkles className="size-3.5" /> What the bot says today
            </div>
            <AnimatePresence mode="wait">
              {preview?.available ? (
                <motion.div key={preview.total} initial={{ opacity: 0, y: 8, filter: "blur(4px)" }} animate={{ opacity: 1, y: 0, filter: "blur(0px)" }} exit={{ opacity: 0, y: -8 }}>
                  <p className="text-3xl font-semibold tracking-tight text-white">{naira(preview.total)}</p>
                  {preview.sale_active && <p className="text-sm text-white/40 line-through">{naira(preview.regular_price)}</p>}
                </motion.div>
              ) : (
                <motion.p key={preview?.reason ?? "none"} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className={cn("text-xl font-semibold tracking-tight", preview?.reason === "rate_missing" ? "text-rose-300" : "text-white/80")}>
                  {preview?.reason === "price_on_request" ? "Price on request" : preview?.reason === "rate_missing" ? "Today's rate not set" : preview?.reason === "missing_weight" ? "Add the weight" : preview?.reason === "missing_fixed_price" ? "Add a price" : "—"}
                </motion.p>
              )}
            </AnimatePresence>
          </div>
          {preview?.available && preview.mode === "calculated" && (
            <div className="space-y-2 p-5 text-sm">
              {[
                ["Weight", `${preview.weight_g}g`],
                [`${preview.karat} rate today`, `${naira(preview.rate_per_gram)}/g`],
                ["Gold value", naira(preview.gold_value)],
                ["Workmanship", naira(preview.workmanship)],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between"><span className="text-white/45">{k}</span><span className="tabular-nums text-white">{v}</span></div>
              ))}
              <div className="flex justify-between border-t border-white/10 pt-2 font-semibold"><span className="text-white/70">Total (rounded to ₦{preview.rounding})</span><span className="text-gold">{naira(preview.regular_price)}</span></div>
            </div>
          )}
          {preview?.explanation && <p className="border-t border-white/[0.06] px-5 py-3 text-xs leading-relaxed text-white/45">{preview.explanation}</p>}
        </Card>

        <Card className="space-y-4 p-5" delay={0.15}>
          <Field label="Stock quantity">
            <Input type="number" value={f.stock_qty} onChange={(e) => set("stock_qty", e.target.value)} />
          </Field>
          <Switch checked={f.in_stock} onChange={(v) => set("in_stock", v)} label={f.in_stock ? "In stock" : "Sold out"} />
          {product?.archived && <Badge className="bg-white/10 text-white/60 ring-white/10">Archived — hidden from the bot</Badge>}
          <Button size="lg" className="w-full" loading={saving} onClick={save} disabled={!f.name}>{product ? "Save changes" : "Create product"}</Button>
          {product && (
            <div className="grid grid-cols-3 gap-2">
              <Button variant="outline" size="sm" onClick={runBotPreview} icon={<Bot className="size-3.5" />}>Preview</Button>
              <Button variant="outline" size="sm" onClick={duplicate} icon={<Copy className="size-3.5" />}>Duplicate</Button>
              <Button variant="outline" size="sm" onClick={archive} icon={product.archived ? <ArchiveRestore className="size-3.5" /> : <Archive className="size-3.5" />}>{product.archived ? "Restore" : "Archive"}</Button>
            </div>
          )}
          {product && isOwner && (
            <Button variant="danger" size="sm" className="w-full" onClick={() => setDeleteOpen(true)} icon={<Trash2 className="size-3.5" />}>Delete product</Button>
          )}
        </Card>
      </div>

      <Modal open={botPreview.open} onClose={() => setBotPreview((b) => ({ ...b, open: false }))} title="How the bot describes this">
        <div className="flex gap-3">
          <div className="grid size-9 shrink-0 place-items-center rounded-full bg-gold text-ink-950"><Bot className="size-4" /></div>
          <div className="flex-1 rounded-2xl rounded-tl-sm border border-white/10 bg-white/[0.04] px-4 py-3 text-sm leading-relaxed text-white/90">
            {botPreview.loading ? (
              <div className="flex gap-1.5 py-1">
                {[0, 1, 2].map((i) => <motion.span key={i} className="size-2 rounded-full bg-gold-300" animate={{ y: [0, -5, 0], opacity: [0.4, 1, 0.4] }} transition={{ duration: 0.9, repeat: Infinity, delay: i * 0.15 }} />)}
              </div>
            ) : (
              <p className="whitespace-pre-wrap">{botPreview.text}</p>
            )}
          </div>
        </div>
        <p className="mt-4 text-xs text-white/35">Uses today's live price, your descriptions and the AI rules. Not sent to anyone.</p>
      </Modal>
      {product && (
        <Modal open={deleteOpen} onClose={() => setDeleteOpen(false)} title={`Delete ${product.name}?`} footer={<><Button variant="ghost" onClick={() => setDeleteOpen(false)}>Cancel</Button><Button variant="danger" loading={deleting} onClick={remove} icon={<Trash2 className="size-3.5" />}>Delete for good</Button></>}>
          <p className="text-sm text-white/70">This removes the product and its photos permanently. The bot will stop offering it. Past orders keep the item name and price.</p>
          <p className="mt-2 text-sm text-white/50">Only want to hide it for now? Use <b>Archive</b> instead. You can restore it later.</p>
        </Modal>
      )}
    </div>
  );
}
