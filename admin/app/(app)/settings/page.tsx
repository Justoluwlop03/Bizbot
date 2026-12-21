"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Building2, KeyRound, Landmark, Lock, Plus, ShieldCheck, Trash2, UserPlus, Users } from "lucide-react";
import { QRCodeSVG } from "qrcode.react";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { toast } from "sonner";
import useSWR from "swr";
import { AiKeysTab } from "@/components/AiKeysTab";
import { Badge, Button, Card, cn, Field, Input, Modal, PageHeader, Segmented, Select, Switch } from "@/components/ui";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { naira, timeAgo } from "@/lib/format";
import type { Settings, User } from "@/lib/types";

type Tab = "account" | "business" | "bank" | "team" | "ai";

export default function SettingsPage() {
  return (
    <Suspense>
      <SettingsTabs />
    </Suspense>
  );
}

function SettingsTabs() {
  const { isOwner } = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  // The open tab lives in the URL (?tab=bank), so links and the back button land on the right tab.
  const requested = params.get("tab") as Tab | null;
  const tab: Tab = requested && (isOwner || requested === "account") && ["account", "business", "bank", "team", "ai"].includes(requested) ? requested : "account";
  const setTab = (t: Tab) => router.replace(t === "account" ? "/settings" : `/settings?tab=${t}`, { scroll: false });
  const tabs = [{ value: "account" as Tab, label: "Account & security" }, ...(isOwner ? [{ value: "business" as Tab, label: "Business" }, { value: "bank" as Tab, label: "Bank details" }, { value: "team" as Tab, label: "Team" }, { value: "ai" as Tab, label: "AI keys" }] : [])];
  return (
    <div>
      <PageHeader title="Settings" subtitle="Your account, business details, bank details, team and AI keys." />
      <div className="mb-6 overflow-x-auto pb-1"><Segmented value={tab} onChange={setTab} options={tabs} /></div>
      <AnimatePresence mode="wait">
        <motion.div key={tab} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.15 }}>
          {tab === "account" && <AccountTab />}
          {tab === "business" && <BusinessTab />}
          {tab === "bank" && <BankTab />}
          {tab === "team" && <TeamTab />}
          {tab === "ai" && <AiKeysTab />}
        </motion.div>
      </AnimatePresence>
    </div>
  );
}

function AccountTab() {
  const { user, mutate } = useAuth();
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null);
  const [code, setCode] = useState("");
  const [disableOpen, setDisableOpen] = useState(false);
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [busy, setBusy] = useState(false);

  async function call(fn: () => Promise<unknown>, ok: string) {
    setBusy(true);
    try {
      await fn();
      toast.success(ok);
      return true;
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
      return false;
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card className="p-6">
        <div className="mb-4 flex items-center gap-3">
          <div className={cn("grid size-11 place-items-center rounded-xl", user?.totp_enabled ? "bg-emerald-500/20 text-emerald-300" : "bg-white/[0.06] text-white/80")}><ShieldCheck className="size-5" /></div>
          <div>
            <p className="text-[15px] font-semibold text-white">Two-factor login</p>
            <p className="text-sm text-white/45">{user?.totp_enabled ? "On — your account is protected with an authenticator app." : "Recommended. Protects your shop even if your password leaks."}</p>
          </div>
        </div>
        {user?.totp_enabled ? (
          <Button variant="danger" onClick={() => setDisableOpen(true)}>Turn off</Button>
        ) : setup ? (
          <motion.div initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} className="space-y-4">
            <div className="flex flex-col items-center gap-4 sm:flex-row">
              <div className="rounded-2xl bg-white p-3"><QRCodeSVG value={setup.uri} size={148} /></div>
              <div className="text-sm text-white/60">
                <p>1. Scan with Google Authenticator, Authy or 1Password.</p>
                <p className="mt-2">2. Or enter this key:</p>
                <code className="mt-1 block break-all rounded-lg bg-white/5 px-2 py-1 text-xs text-white">{setup.secret}</code>
              </div>
            </div>
            <div className="flex gap-2">
              <Input inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} placeholder="6-digit code" className="tracking-[0.3em]" />
              <Button loading={busy} disabled={code.length !== 6} onClick={async () => { if (await call(() => api("/api/auth/2fa/enable", { json: { code } }), "Two-factor login is on 🔐")) { setSetup(null); setCode(""); mutate(); } }}>Verify</Button>
            </div>
          </motion.div>
        ) : (
          <Button icon={<KeyRound className="size-4" />} loading={busy} onClick={async () => { setBusy(true); try { setSetup(await api("/api/auth/2fa/setup", { method: "POST" })); } catch (e) { toast.error(e instanceof ApiError ? e.message : "Failed"); } finally { setBusy(false); } }}>Set up two-factor login</Button>
        )}
      </Card>

      <Card className="p-6" delay={0.05}>
        <div className="mb-4 flex items-center gap-3">
          <div className="grid size-11 place-items-center rounded-xl bg-white/5 text-white/70"><Lock className="size-5" /></div>
          <div><p className="text-[15px] font-semibold text-white">Change password</p><p className="text-sm text-white/45">{user?.email}</p></div>
        </div>
        <div className="space-y-3">
          <Field label="Current password"><Input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
          <Field label="New password" hint="10+ characters, upper & lower case and a number"><Input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
          <Button loading={busy} disabled={!pw.current_password || !pw.new_password} onClick={async () => { if (await call(() => api("/api/auth/password", { json: pw }), "Password changed")) setPw({ current_password: "", new_password: "" }); }}>Update password</Button>
        </div>
      </Card>

      <Modal open={disableOpen} onClose={() => setDisableOpen(false)} title="Turn off two-factor login" footer={<><Button variant="ghost" onClick={() => setDisableOpen(false)}>Cancel</Button><Button variant="danger" loading={busy} onClick={async () => { if (await call(() => api("/api/auth/2fa/disable", { json: { code } }), "Two-factor login turned off")) { setDisableOpen(false); setCode(""); mutate(); } }}>Turn off</Button></>}>
        <Field label="Enter a code from your authenticator app"><Input inputMode="numeric" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} autoFocus /></Field>
      </Modal>
    </div>
  );
}

function BusinessTab() {
  const { data, mutate } = useSWR<Settings>("/api/settings");
  if (!data) return null;
  return <BusinessForm key={JSON.stringify(data)} data={data} onSaved={() => mutate()} />;
}

function BusinessForm({ data, onSaved }: { data: Settings; onSaved: () => void }) {
  const [s, setS] = useState<Settings>(data);
  const [fees, setFees] = useState(() => Object.entries(data.delivery_fees).map(([area, fee]) => ({ area, fee: String(fee) })));
  const [busy, setBusy] = useState(false);

  async function save() {
    setBusy(true);
    try {
      await api("/api/settings", {
        method: "PUT",
        json: {
          values: {
            business_name: s.business_name, karats: s.karats, categories: s.categories, price_rounding: s.price_rounding,
            rate_change_warn_pct: s.rate_change_warn_pct, pickup_available: s.pickup_available, max_photos: s.max_photos,
            rates_reminder_hour: s.rates_reminder_hour, daily_summary_hour: s.daily_summary_hour,
            delivery_fees: Object.fromEntries(fees.filter((f) => f.area.trim()).map((f) => [f.area.trim(), Number(f.fee) || 0])),
          },
        },
      });
      toast.success("Business settings saved");
      onSaved();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card className="space-y-4 p-6">
        <p className="flex items-center gap-2 text-[15px] font-semibold text-white"><Building2 className="size-4 text-gold-300" /> Business</p>
        <Field label="Business name" hint="Customers see this in the bot's messages."><Input value={s.business_name} placeholder="e.g. Adeola Gold & Jewellery" onChange={(e) => setS({ ...s, business_name: e.target.value })} /></Field>
        <Field label="Karats you sell" hint="Comma separated, e.g. 18k, 21k, 22k, 24k"><Input value={s.karats.join(", ")} onChange={(e) => setS({ ...s, karats: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} /></Field>
        <Field label="Categories"><Input value={s.categories.join(", ")} onChange={(e) => setS({ ...s, categories: e.target.value.split(",").map((x) => x.trim()).filter(Boolean) })} /></Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Round prices to nearest"><Input type="number" prefix="₦" value={s.price_rounding} onChange={(e) => setS({ ...s, price_rounding: Number(e.target.value) })} /></Field>
          <Field label="Confirm rate moves above"><Input type="number" suffix="%" value={s.rate_change_warn_pct} onChange={(e) => setS({ ...s, rate_change_warn_pct: Number(e.target.value) })} /></Field>
          <Field label="Rates reminder (hour)"><Select value={s.rates_reminder_hour} onChange={(e) => setS({ ...s, rates_reminder_hour: Number(e.target.value) })}>{Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>)}</Select></Field>
          <Field label="Daily summary (hour)"><Select value={s.daily_summary_hour} onChange={(e) => setS({ ...s, daily_summary_hour: Number(e.target.value) })}>{Array.from({ length: 24 }, (_, h) => <option key={h} value={h}>{String(h).padStart(2, "0")}:00</option>)}</Select></Field>
          <Field label="Max photos per product"><Input type="number" value={s.max_photos} onChange={(e) => setS({ ...s, max_photos: Number(e.target.value) })} /></Field>
        </div>
      </Card>
      <Card className="space-y-4 p-6" delay={0.05}>
        <p className="text-[15px] font-semibold text-white">Delivery</p>
        <Switch checked={s.pickup_available} onChange={(v) => setS({ ...s, pickup_available: v })} label="Pickup available" />
        <div className="space-y-2">
          <AnimatePresence initial={false}>
            {fees.map((f, i) => (
              <motion.div key={i} layout initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="flex gap-2">
                <Input value={f.area} onChange={(e) => setFees(fees.map((x, j) => (j === i ? { ...x, area: e.target.value } : x)))} placeholder="Area" />
                <Input type="number" prefix="₦" value={f.fee} onChange={(e) => setFees(fees.map((x, j) => (j === i ? { ...x, fee: e.target.value } : x)))} className="w-36" />
                <Button variant="ghost" onClick={() => setFees(fees.filter((_, j) => j !== i))} aria-label="Remove"><Trash2 className="size-4" /></Button>
              </motion.div>
            ))}
          </AnimatePresence>
          <Button variant="outline" size="sm" icon={<Plus className="size-3.5" />} onClick={() => setFees([...fees, { area: "", fee: "" }])}>Add area</Button>
        </div>
        <p className="text-xs text-white/35">
          {Object.keys(data.delivery_fees).length
            ? <>The AI only quotes these fees. Saved: {Object.entries(data.delivery_fees).map(([a, f]) => `${a} ${naira(f)}`).join(" · ")}</>
            : "No delivery areas yet. Add each area you deliver to with its fee — until then the bot only offers pickup."}
        </p>
      </Card>
      <div className="lg:col-span-2"><Button size="lg" loading={busy} onClick={save}>Save business settings</Button></div>
    </div>
  );
}

type Bank = { set: boolean; bank_name?: string; account_name?: string; account_number?: string };

function BankTab() {
  const { data, mutate } = useSWR<Bank>("/api/settings/bank");
  if (!data) return null;
  return <BankForm key={JSON.stringify(data)} data={data} onSaved={() => mutate()} />;
}

function BankForm({ data, onSaved }: { data: Bank; onSaved: () => void }) {
  const [form, setForm] = useState({ bank_name: data.bank_name ?? "", account_name: data.account_name ?? "", account_number: data.account_number ?? "" });
  const [busy, setBusy] = useState(false);

  return (
    <Card className="max-w-xl p-6">
      <div className="mb-5 flex items-center gap-3">
        <div className="grid size-11 place-items-center rounded-xl bg-gold text-ink-950"><Landmark className="size-5" /></div>
        <div>
          <p className="text-[15px] font-semibold text-white">Bank details</p>
          <p className="text-sm text-white/45">Stored encrypted. Visible to the owner only. Sent to a customer only after you approve.</p>
        </div>
      </div>
      <div className="space-y-3">
        <Field label="Bank"><Input value={form.bank_name} onChange={(e) => setForm({ ...form, bank_name: e.target.value })} placeholder="e.g. GTBank" /></Field>
        <Field label="Account name"><Input value={form.account_name} onChange={(e) => setForm({ ...form, account_name: e.target.value })} /></Field>
        <Field label="Account number (10 digits)"><Input inputMode="numeric" maxLength={10} value={form.account_number} onChange={(e) => setForm({ ...form, account_number: e.target.value.replace(/\D/g, "") })} /></Field>
        <Button loading={busy} onClick={async () => { setBusy(true); try { await api("/api/settings/bank", { method: "PUT", json: form }); toast.success("Bank details saved securely 🔒"); onSaved(); } catch (e) { toast.error(e instanceof ApiError ? e.message : "Failed"); } finally { setBusy(false); } }}>Save bank details</Button>
      </div>
    </Card>
  );
}

function TeamTab() {
  const { user } = useAuth();
  const { data, mutate } = useSWR<User[]>("/api/users");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ name: "", email: "", password: "", role: "staff" });
  const [busy, setBusy] = useState(false);

  async function patch(u: User, body: Record<string, unknown>, msg: string) {
    try {
      await api(`/api/users/${u.id}`, { method: "PATCH", json: body });
      toast.success(msg);
      mutate();
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Failed");
    }
  }

  return (
    <div>
      <div className="mb-4 flex items-center justify-between">
        <p className="flex items-center gap-2 text-sm text-white/55"><Users className="size-4" /> Staff can manage products, conversations and orders. They can't see bank details, change AI rules or manage users.</p>
        <Button icon={<UserPlus className="size-4" />} onClick={() => setOpen(true)}>Add staff</Button>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        {data?.map((u, i) => (
          <Card key={u.id} delay={i * 0.04} className={cn("flex items-center gap-4 p-4", !u.active && "opacity-50")}>
            <div className="grid size-11 place-items-center rounded-full bg-gold font-semibold text-ink-950">{u.name.slice(0, 1).toUpperCase()}</div>
            <div className="min-w-0 flex-1">
              <p className="flex items-center gap-2 text-white">{u.name} {u.id === user?.id && <span className="text-xs text-white/35">(you)</span>}</p>
              <p className="truncate text-xs text-white/45">{u.email} · last login {u.last_login ? timeAgo(u.last_login) : "never"}</p>
              <div className="mt-1.5 flex gap-1.5">
                <Badge className={u.role === "owner" ? "bg-white/[0.06] text-white ring-white/15" : undefined}>{u.role}</Badge>
                {u.totp_enabled && <Badge className="bg-emerald-400/10 text-emerald-300 ring-emerald-400/20">2FA</Badge>}
              </div>
            </div>
            {u.id !== user?.id && <Switch size="sm" checked={u.active} onChange={(v) => patch(u, { active: v }, v ? "Reactivated" : "Deactivated and signed out")} />}
          </Card>
        ))}
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Add a team member" footer={<><Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button><Button loading={busy} onClick={async () => { setBusy(true); try { await api("/api/users", { json: form }); toast.success("Account created — share the password with them privately"); setOpen(false); setForm({ name: "", email: "", password: "", role: "staff" }); mutate(); } catch (e) { toast.error(e instanceof ApiError ? e.message : "Failed"); } finally { setBusy(false); } }}>Create</Button></>}>
        <div className="space-y-3">
          <Field label="Name"><Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Email"><Input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <Field label="Temporary password" hint="They can change it after signing in."><Input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="Role"><Select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}><option value="staff">Staff</option><option value="owner">Owner</option></Select></Field>
        </div>
      </Modal>
    </div>
  );
}
